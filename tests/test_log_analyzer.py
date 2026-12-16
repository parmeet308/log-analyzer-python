"""Tests for all tasks and challenges. Run: python3 -m unittest -v"""

import csv
import doctest
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO

import challenges
import error_patterns
import streaming_analyzer
from challenges import export_logs_to_csv, filter_logs_by_date_range
from error_patterns import (SAMPLE_LOGS_WITH_ERRORS, detect_error_spikes, detect_repeated_errors,
                            error_signature, generate_alert_report)
from log_parser import SAMPLE_LOGS, count_log_levels, parse_log_line, parse_logs
from streaming_analyzer import StreamingLogAnalyzer, analyze_log_file, chunked, generate_large_log_file

COMPARED = ("total_entries", "total_errors", "level_counts", "top_errors", "repeated_errors", "spikes")


def load_tests(loader, tests, ignore):
    for module in (error_patterns, streaming_analyzer, challenges):
        tests.addTests(doctest.DocTestSuite(module))   # run the examples in the docstrings
    return tests


def logs(*lines):
    return parse_logs("\n".join(lines))[0]


class Task1ParserTests(unittest.TestCase):
    def test_parses_a_line(self):
        self.assertEqual(parse_log_line("2025-10-09 10:15:23 INFO User login successful - user_id: 12345"),
                         {"timestamp": "2025-10-09 10:15:23", "level": "INFO",
                          "message": "User login successful - user_id: 12345"})

    def test_rejects_bad_lines(self):
        for bad in ["", "not a log", "2025-10-09 INFO missing time", "2025-13-01 10:00:00 INFO bad month",
                    "2025-10-09 25:00:00 INFO bad hour", "2025-1-5 1:2:3 INFO short form",
                    "2025-10-09 10:15:23 info lowercase", "2025-10-09 10:15:23 INFO", None, 42]:
            self.assertIsNone(parse_log_line(bad), repr(bad))

    def test_parse_logs_reports_malformed_lines(self):
        entries, malformed = parse_logs(SAMPLE_LOGS)
        self.assertEqual(len(entries), 5)
        self.assertEqual(malformed, [(6, "this line is not a log entry")])
        self.assertEqual(len(parse_logs("2025-10-09 10:00:00 INFO a\r\n\r\n2025-10-09 10:00:01 INFO b")[0]), 2)

    def test_count_levels(self):
        entries = logs("2025-10-09 10:00:00 CRITICAL x", "2025-10-09 10:00:01 INFO y")
        self.assertEqual(count_log_levels(entries), {"INFO": 1, "ERROR": 0, "WARNING": 0, "DEBUG": 0, "CRITICAL": 1})


class Task2PatternTests(unittest.TestCase):
    def test_signature(self):
        self.assertEqual(error_signature("Payment failed - order_id: 1204"), "Payment failed - order_id: #")

    def test_repeated_errors(self):
        repeated = detect_repeated_errors(parse_logs(SAMPLE_LOGS_WITH_ERRORS)[0])
        self.assertEqual([(r["count"], r["message"]) for r in repeated],
                         [(5, "Database connection failed - error: timeout"), (2, "Payment failed - order_id: #")])
        self.assertEqual(repeated[1]["example"], "Payment failed - order_id: 991")

    def test_spikes_in_sample(self):
        self.assertEqual(detect_error_spikes(parse_logs(SAMPLE_LOGS_WITH_ERRORS)[0]), [
            {"start": "2025-10-09 10:16:45", "end": "2025-10-09 10:20:40", "count": 5},
            {"start": "2025-10-09 11:30:00", "end": "2025-10-09 11:32:30", "count": 3},
        ])

    def test_window_edge(self):
        at = lambda t: f"2025-10-09 {t} ERROR x"
        self.assertEqual(len(detect_error_spikes(logs(at("10:00:00"), at("10:02:00"), at("10:05:00")))), 1)
        self.assertEqual(len(detect_error_spikes(logs(at("10:00:00"), at("10:02:00"), at("10:05:01")))), 0)

    def test_separate_bursts_and_options(self):
        at = lambda t: f"2025-10-09 {t} ERROR x"
        burst = logs(*(at(t) for t in ["10:00:00", "10:01:00", "10:02:00", "11:00:00", "11:01:00", "11:02:00"]))
        self.assertEqual([s["count"] for s in detect_error_spikes(burst)], [3, 3])
        self.assertEqual(detect_error_spikes(burst, threshold=4), [])
        self.assertEqual(len(detect_error_spikes(burst, threshold=6, window_minutes=120)), 1)

    def test_out_of_order_input_is_sorted(self):
        entries = logs("2025-10-09 10:02:00 ERROR c", "2025-10-09 10:00:00 ERROR a", "2025-10-09 10:01:00 ERROR b")
        self.assertEqual(detect_error_spikes(entries)[0]["start"], "2025-10-09 10:00:00")

    def test_report(self):
        report = generate_alert_report(parse_logs(SAMPLE_LOGS_WITH_ERRORS)[0])
        self.assertEqual(report["total_errors"], 9)
        self.assertEqual(len(report["top_errors"]), 3)
        self.assertTrue(report["needs_attention"])
        clean = generate_alert_report(logs("2025-10-09 10:00:00 INFO ok", "2025-10-09 10:01:00 ERROR once"))
        self.assertFalse(clean["needs_attention"])


class Task3StreamingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.big = os.path.join(cls.dir, "big.log")
        generate_large_log_file(cls.big, 60_000, seed=7)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_streaming_equals_in_memory(self):
        streamed = analyze_log_file(self.big, chunk_size=1000)
        with open(self.big, encoding="utf-8") as f:
            in_memory = generate_alert_report(parse_logs(f.read())[0])
        for field in COMPARED:
            self.assertEqual(streamed[field], in_memory[field], field)
        self.assertEqual(streamed["total_entries"], 60_000)
        self.assertEqual(streamed["chunks"], 60)
        self.assertGreaterEqual(len(streamed["spikes"]), 3)

    def test_chunk_size_does_not_matter(self):
        a = analyze_log_file(self.big, chunk_size=1)
        b = analyze_log_file(self.big, chunk_size=25_000)
        for field in COMPARED:
            self.assertEqual(a[field], b[field], field)
        self.assertEqual(b["chunks"], 3)

    def test_chunked_rejects_bad_size(self):
        with self.assertRaises(ValueError):
            list(chunked(["a"], 0))

    def test_crlf_blank_and_malformed_lines(self):
        path = os.path.join(self.dir, "crlf.log")
        with open(path, "w", newline="", encoding="utf-8") as f:
            f.write("\r\n".join(["2025-10-09 10:00:00 ERROR a", ""] + [f"garbage {i}" for i in range(15)]
                                + ["2025-10-09 10:01:00 INFO b"]))
        report = analyze_log_file(path)
        self.assertEqual(report["total_entries"], 2)
        self.assertEqual(report["top_errors"][0]["message"], "a")
        self.assertEqual(report["malformed_count"], 15)
        self.assertEqual(len(report["malformed_samples"]), 10)

    def test_out_of_order_counted(self):
        analyzer = StreamingLogAnalyzer()
        analyzer.add_chunk(["2025-10-09 10:05:00 ERROR late", "2025-10-09 10:00:00 ERROR early"])
        self.assertEqual(analyzer.report()["out_of_order_errors"], 1)

    def test_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            analyze_log_file(os.path.join(self.dir, "nope.log"))

    def test_generator_is_reproducible(self):
        a, b = os.path.join(self.dir, "a.log"), os.path.join(self.dir, "b.log")
        generate_large_log_file(a, 500, seed=1)
        generate_large_log_file(b, 500, seed=1)
        with open(a) as fa, open(b) as fb:
            self.assertEqual(fa.read(), fb.read())


class ChallengeTests(unittest.TestCase):
    ENTRIES = logs("2025-10-08 23:59:59 INFO before", "2025-10-09 00:00:00 INFO first",
                   "2025-10-10 23:59:59 ERROR last", "2025-10-11 00:00:00 INFO after")

    def test_filter_inclusive_to_the_second(self):
        found = filter_logs_by_date_range(self.ENTRIES, "2025-10-09", "2025-10-10")
        self.assertEqual([e["message"] for e in found], ["first", "last"])

    def test_filter_empty_and_unchanged_input(self):
        before = list(self.ENTRIES)
        self.assertEqual(filter_logs_by_date_range(self.ENTRIES, "2026-01-01", "2026-12-31"), [])
        self.assertEqual(self.ENTRIES, before)

    def test_filter_bad_input(self):
        for start, end in [("2025-02-30", "2025-03-01"), ("10/09/2025", "2025-10-10"),
                           ("2025-10-10", "2025-10-09"), ("2025-1-5", "2025-10-10")]:
            with self.assertRaises(ValueError, msg=(start, end)):
                filter_logs_by_date_range(self.ENTRIES, start, end)
        with self.assertRaises(TypeError):
            filter_logs_by_date_range(None, "2025-10-09", "2025-10-10")

    def test_csv_export(self):
        tricky = logs("2025-10-09 10:00:00 ERROR timeout, retrying",
                      '2025-10-09 10:00:01 ERROR said "hi"',
                      "2025-10-09 10:00:02 ERROR =SUM(A1:A9)",
                      "2025-10-09 10:00:03 INFO -5 degrees")
        path = os.path.join(tempfile.mkdtemp(), "out.csv")
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(export_logs_to_csv(tricky, path), 4)
        self.assertIn("Exported 4 logs", out.getvalue())
        with open(path, newline="", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[0], ["Timestamp", "Level", "Message"])
        self.assertEqual([r[2] for r in rows[1:]], ["timeout, retrying", 'said "hi"', "'=SUM(A1:A9)", "'-5 degrees"])
        shutil.rmtree(os.path.dirname(path))

    def test_csv_empty_and_bad_args(self):
        path = os.path.join(tempfile.mkdtemp(), "empty.csv")
        with redirect_stdout(StringIO()):
            self.assertEqual(export_logs_to_csv([], path), 0)
        with open(path, newline="", encoding="utf-8") as f:   # newline="" keeps the raw \r\n
            self.assertEqual(f.read(), "Timestamp,Level,Message\r\n")
        with self.assertRaises(TypeError):
            export_logs_to_csv("nope", "x.csv")
        with self.assertRaises(ValueError):
            export_logs_to_csv([], "")


if __name__ == "__main__":
    unittest.main()
