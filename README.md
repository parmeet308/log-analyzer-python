# Log Analyzer (Python): GenAI coding-problem lab, Option B

A log analyzer built step by step with Generative AI prompts. It uses only the Python standard library, so there is nothing to install. It needs Python 3.9 or later.

| File | Lab task | What it does |
|---|---|---|
| `log_parser.py` | Task 1: basic parser | Parses `YYYY-MM-DD HH:MM:SS LEVEL message` lines, counts levels and reports malformed lines |
| `error_patterns.py` | Task 2: error patterns | Finds repeated errors (digits normalised, e.g. `order_id: #`), error spikes (≥3 errors in 5 minutes, sliding window) and the top 3 errors |
| `streaming_analyzer.py` | Task 3: large files | Reads the file line by line with a generator and processes it in chunks, so memory stays flat |
| `demo_large_file.py` | Task 3: proof | Generates a large log and compares memory use (tracemalloc) for whole-file vs streaming reads |
| `challenges.py` | Challenges | `filter_logs_by_date_range()` and `export_logs_to_csv()` |
| `tests/` | Quality | 26 unit tests plus the doctests in the docstrings |

## Run it

```bash
python3 log_parser.py          # Task 1 demo
python3 error_patterns.py      # Task 2 alert report
python3 demo_large_file.py           # Task 3: 500k lines (~27 MB temp file, deleted afterwards)
python3 demo_large_file.py 1000000   # 1M lines (~54 MB)
python3 challenges.py          # date filter + CSV export
python3 -m unittest -v         # all tests
```

## Prompts used

1. **Task 1:** "Write a Python function that parses log lines in the format `2025-10-09 10:15:23 INFO message` into timestamp, level and message, and counts entries per level. Use only basic Python concepts (split, dicts, loops), no regex, and handle malformed lines."
2. **Task 2:** "Extend the analyzer to detect repeated error messages, error spikes (3 or more errors within 5 minutes) and the most common errors, and print an alert report."
3. **Task 3:** "Make the analyzer handle very large log files without loading them into memory: use generators, process the lines in chunks and show the memory difference."
4. **Challenges:** "Add a function that filters logs by a date range" and "Add a function that exports logs to CSV."

## Results (Task 3)

Measured with `tracemalloc` (peak Python allocations) on Python 3.9:

| Lines | File size | A: read whole file | B: streaming (chunks of 1000) |
|---|---|---|---|
| 500,000 | 26.9 MB | 1.96 s, **290.8 MB** peak | 1.92 s, **0.2 MB** peak |
| 1,000,000 | 53.8 MB | 3.91 s, **582.0 MB** peak | 4.03 s, **0.3 MB** peak |

Both approaches produce identical reports; the demo asserts this. Memory for A grows with the file. Memory for B stays constant because it only keeps counters, a small sliding window of recent error timestamps, and the spikes it found.

## Design notes: what the AI output needed

- **Validation:** a plain `split()` accepts lines such as `2025-13-45 99:99:99 INFO x`. The parser checks each timestamp with `datetime.strptime`. A bad line is reported with its line number instead of crashing the run.
- **Repeated errors:** messages that differ only in IDs (`order_id: 1204` and `order_id: 991`) are grouped by replacing digits with `#`.
- **Spikes:** the window is inclusive (3 errors exactly 5:00 apart count as a spike), and overlapping windows are merged into one spike. Without merging, one burst would be reported many times.
- **Streaming:** the streaming analyzer expects time-ordered logs and counts any out-of-order errors, rather than silently giving wrong spikes. The in-memory version sorts its input first.
- **Dates:** unlike JavaScript's `new Date("YYYY-MM-DD")`, which is UTC midnight, `strptime` produces naive local datetimes. Date-range filtering therefore has no timezone off-by-one. The end date is inclusive up to `23:59:59`.
- **CSV security:** `csv.writer` handles commas, quotes and newlines (RFC 4180). Cells that start with `= + - @` (or a tab or carriage return) get a `'` prefix to prevent formula injection when the CSV is opened in Excel.
