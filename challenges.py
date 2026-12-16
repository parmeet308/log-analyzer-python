"""
Practice challenges.

  1. filter_logs_by_date_range(parsed_logs, start_date, end_date)
  2. export_logs_to_csv(parsed_logs, filename)

Run: python3 challenges.py
"""

import csv
import os
import tempfile
from datetime import datetime

from log_parser import parse_logs

DATE_FORMAT = "%Y-%m-%d"


# -----------------------------------------------------------------------------
# Challenge 1: filter by date range
# -----------------------------------------------------------------------------

def _parse_date(value, name):
    """Turn "YYYY-MM-DD" into a date, with a clear error for anything else."""
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError(f"{name} must be a date in YYYY-MM-DD format, got {value!r}")
    try:
        return datetime.strptime(value, DATE_FORMAT).date()
    except ValueError:
        raise ValueError(f"{name} is not a real date: {value!r}") from None


def filter_logs_by_date_range(parsed_logs, start_date, end_date):
    """Return only the logs whose date is between start_date and end_date (inclusive).

    Args:
        parsed_logs: List of parsed log dictionaries (from parse_logs()).
        start_date: "YYYY-MM-DD", inclusive.
        end_date: "YYYY-MM-DD", inclusive.

    Returns:
        A new list (possibly empty). The input list is not changed.

    Raises:
        ValueError: If a date is not a real YYYY-MM-DD date, or start_date is after end_date.
        TypeError: If parsed_logs is not a list.

    Example:
        >>> logs, _ = parse_logs("2025-10-09 10:00:00 INFO a\\n2025-10-12 09:00:00 INFO b")
        >>> [log["message"] for log in filter_logs_by_date_range(logs, "2025-10-09", "2025-10-10")]
        ['a']
    """
    if not isinstance(parsed_logs, list):
        raise TypeError("parsed_logs must be a list of parsed log entries")
    start = _parse_date(start_date, "start_date")
    end = _parse_date(end_date, "end_date")
    if start > end:
        raise ValueError(f"start_date ({start_date}) is after end_date ({end_date})")

    result = []
    for log in parsed_logs:
        # "2025-10-09 10:15:23" -> first 10 characters -> date(2025, 10, 9)
        log_date = datetime.strptime(log["timestamp"][:10], DATE_FORMAT).date()
        if start <= log_date <= end:
            result.append(log)
    return result


# -----------------------------------------------------------------------------
# Challenge 2: export to CSV
# -----------------------------------------------------------------------------

def _safe_cell(value):
    """Protect against spreadsheet formula injection.

    Excel and Google Sheets run cells that start with = + - @ as formulas. Log
    messages can contain user input, so such cells get a leading ' to stay text.
    (The csv module already handles commas, quotes and line breaks.)
    """
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def export_logs_to_csv(parsed_logs, filename):
    """Write parsed logs to a CSV file with the columns Timestamp, Level, Message.

    Args:
        parsed_logs: List of parsed log dictionaries (from parse_logs()).
        filename: Path of the CSV file to create (overwritten if it exists).

    Returns:
        The number of logs written.

    Example:
        export_logs_to_csv(logs, "logs.csv")   # ✅ Exported 5 logs to logs.csv
    """
    if not isinstance(parsed_logs, list):
        raise TypeError("parsed_logs must be a list of parsed log entries")
    if not isinstance(filename, str) or not filename.strip():
        raise ValueError("filename is required")

    # newline="" is required by the csv module, otherwise Windows gets blank lines between rows
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Timestamp", "Level", "Message"])
        for log in parsed_logs:
            writer.writerow([_safe_cell(log["timestamp"]), _safe_cell(log["level"]),
                             _safe_cell(log["message"])])

    count = len(parsed_logs)
    print(f"✅ Exported {count} log{'' if count == 1 else 's'} to {filename}")
    return count


# -----------------------------------------------------------------------------
# Demo
# -----------------------------------------------------------------------------

MULTI_DAY_LOGS = """2025-10-08 23:59:59 INFO Nightly backup finished
2025-10-09 00:00:00 INFO New day - log rotated
2025-10-09 10:16:45 ERROR Database connection failed - error: timeout, retrying
2025-10-10 08:00:00 WARNING Disk usage at 91%
2025-10-10 23:59:59 ERROR Request failed - message: "invalid token"
2025-10-11 00:00:01 INFO Service restarted
2025-10-11 09:00:00 ERROR =HYPERLINK("http://evil.example","click") in user field"""

if __name__ == "__main__":
    logs, _ = parse_logs(MULTI_DAY_LOGS)

    print("=== Challenge 1: filter_logs_by_date_range ===")
    for start, end in [("2025-10-09", "2025-10-10"), ("2025-10-11", "2025-10-11"), ("2025-12-01", "2025-12-31")]:
        found = filter_logs_by_date_range(logs, start, end)
        print(f"\n{start} → {end}: {len(found)} log(s)")
        if not found:
            print("  No logs found in this date range.")
        for log in found:
            print(f"  {log['timestamp']} {log['level']} {log['message']}")

    print("\n=== Challenge 2: export_logs_to_csv ===")
    path = os.path.join(tempfile.gettempdir(), "logs-export-demo.csv")
    export_logs_to_csv(logs, path)
    with open(path, encoding="utf-8") as f:
        print(f.read())
    os.remove(path)
