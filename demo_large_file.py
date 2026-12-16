"""
Task 3 demo: in-memory vs streaming on a large simulated log file.

Run: python3 demo_large_file.py [line_count]     (default 500,000 lines)

Memory is measured with tracemalloc, Python's built-in allocation tracker. It
reports the PEAK memory allocated while each approach runs, which is exactly the
number that decides whether a big file crashes the program.
"""

import os
import sys
import tempfile
import time
import tracemalloc

from error_patterns import generate_alert_report, print_alert_report
from log_parser import read_log_file
from streaming_analyzer import analyze_log_file, generate_large_log_file

MB = 1024 * 1024

COMPARED_FIELDS = ("total_entries", "total_errors", "level_counts",
                   "top_errors", "repeated_errors", "spikes")


def measure(function, *args, **kwargs):
    """Run function and return (result, seconds, peak MB allocated while it ran)."""
    tracemalloc.start()
    start = time.perf_counter()
    result = function(*args, **kwargs)
    seconds = time.perf_counter() - start
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return result, seconds, peak / MB


def in_memory_analysis(filename):
    """Approach A (Task 1 + 2 code): read the whole file, keep every parsed line."""
    entries, _ = read_log_file(filename)
    return generate_alert_report(entries)


def main():
    line_count = int(sys.argv[1]) if len(sys.argv) > 1 else 500_000
    fd, filename = tempfile.mkstemp(suffix=".log", prefix="log-analyzer-demo-")
    os.close(fd)

    try:
        print(f"Generating {line_count:,} log lines...")
        generate_large_log_file(filename, line_count)
        print(f"File size: {os.path.getsize(filename) / MB:.1f} MB\n")

        # Timing is measured without tracemalloc (it slows Python down), memory with it.
        start = time.perf_counter()
        report_a = in_memory_analysis(filename)
        seconds_a = time.perf_counter() - start
        _, _, peak_a = measure(in_memory_analysis, filename)

        start = time.perf_counter()
        report_b = analyze_log_file(filename, chunk_size=1000)
        seconds_b = time.perf_counter() - start
        _, _, peak_b = measure(analyze_log_file, filename, chunk_size=1000)

        # Same answers, or the demo fails
        for field in COMPARED_FIELDS:
            assert report_a[field] == report_b[field], f"{field} differs!"

        print(f"{'Approach':<34} {'Time':>8}  {'Peak memory':>11}")
        print(f"{'-' * 34} {'-' * 8}  {'-' * 11}")
        print(f"{'A. Load whole file into memory':<34} {seconds_a:>6.2f} s  {peak_a:>8.1f} MB")
        print(f"{'B. Stream in 1,000-line chunks':<34} {seconds_b:>6.2f} s  {peak_b:>8.1f} MB")
        print(f"\nStreaming uses {peak_a / max(peak_b, 0.01):,.0f}x less memory "
              f"({report_b['chunks']:,} chunks). Both reports are identical ✔\n")

        print_alert_report(report_b)
    finally:
        os.remove(filename)


if __name__ == "__main__":
    main()
