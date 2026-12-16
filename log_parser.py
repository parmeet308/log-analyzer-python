"""
Task 1: Basic log parser.

Parses lines in the format "YYYY-MM-DD HH:MM:SS LEVEL Message" using only basic
Python: strings, dictionaries, lists and loops (as the prompt asks), plus one
datetime.strptime call to reject impossible dates such as month 13.

Run: python3 log_parser.py
"""

from datetime import datetime

# The levels we always report, even when their count is 0. Other levels
# (for example CRITICAL) are still parsed and counted when they appear.
KNOWN_LEVELS = ["INFO", "ERROR", "WARNING", "DEBUG"]

TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"


# -----------------------------------------------------------------------------
# Parse one line
# -----------------------------------------------------------------------------

def parse_log_line(line):
    """Parse one log line into a dictionary.

    Args:
        line: e.g. "2025-10-09 10:15:23 INFO User login successful - user_id: 12345"

    Returns:
        {"timestamp": "2025-10-09 10:15:23", "level": "INFO",
         "message": "User login successful - user_id: 12345"}
        or None if the line is blank or not in the expected format.
    """
    if not isinstance(line, str):
        return None

    # split(maxsplit=3) gives at most 4 parts: date, time, level, and the rest.
    # The message can contain spaces, so it must stay in one piece.
    parts = line.strip().split(maxsplit=3)
    if len(parts) < 4:
        return None

    date_part, time_part, level, message = parts
    timestamp = date_part + " " + time_part

    # The level must be a word in capital letters, like INFO or ERROR
    if not (level.isalpha() and level.isupper()):
        return None

    # Exact layout: "YYYY-MM-DD" is 10 characters, "HH:MM:SS" is 8.
    # (strptime alone would also accept short forms like "2025-1-5 1:2:3".)
    if len(date_part) != 10 or len(time_part) != 8:
        return None

    # Check the timestamp is a real date and time (rejects "2025-13-01" or "25:00:00")
    try:
        datetime.strptime(timestamp, TIMESTAMP_FORMAT)
    except ValueError:
        return None

    return {"timestamp": timestamp, "level": level, "message": message.strip()}


# -----------------------------------------------------------------------------
# Parse many lines
# -----------------------------------------------------------------------------

def parse_logs(log_data):
    """Parse many log lines.

    Args:
        log_data: The whole log as one string, or a list of lines.

    Returns:
        A tuple (entries, malformed):
          entries   - list of parsed dictionaries, in order
          malformed - list of (line_number, line) for lines that could not be parsed
        Blank lines are skipped silently.
    """
    if isinstance(log_data, str):
        lines = log_data.splitlines()   # handles \n and \r\n
    else:
        lines = list(log_data)

    entries = []
    malformed = []
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        entry = parse_log_line(line)
        if entry:
            entries.append(entry)
        else:
            malformed.append((line_number, line))
    return entries, malformed


def read_log_file(filename):
    """Read a log file and parse it (Task 1 version: reads the whole file at once)."""
    with open(filename, encoding="utf-8") as f:
        return parse_logs(f.read())


# -----------------------------------------------------------------------------
# Count levels
# -----------------------------------------------------------------------------

def count_log_levels(entries):
    """Count entries per level, e.g. {"INFO": 2, "ERROR": 1, "WARNING": 1, "DEBUG": 0}."""
    counts = {}
    for level in KNOWN_LEVELS:          # start every known level at 0
        counts[level] = 0
    for entry in entries:
        level = entry["level"]
        counts[level] = counts.get(level, 0) + 1
    return counts


# -----------------------------------------------------------------------------
# Display
# -----------------------------------------------------------------------------

def display_logs(entries, malformed=None):
    """Print the parsed logs as a table, then the level counts."""
    print("=== Parsed Logs ===")
    print(f"{'#':<3} {'Timestamp':<20} {'Level':<8} Message")
    print("-" * 75)
    for number, entry in enumerate(entries, start=1):
        print(f"{number:<3} {entry['timestamp']:<20} {entry['level']:<8} {entry['message']}")

    print("\n=== Log Level Summary ===")
    for level, count in count_log_levels(entries).items():
        print(f"{level:<8} {count:>4}")
    print(f"{'TOTAL':<8} {len(entries):>4}")

    if malformed:
        print(f"\n{len(malformed)} line(s) could not be parsed:")
        for line_number, line in malformed:
            print(f"  line {line_number}: {line}")


# -----------------------------------------------------------------------------
# Sample data and demo
# -----------------------------------------------------------------------------

SAMPLE_LOGS = """2025-10-09 10:15:23 INFO User login successful - user_id: 12345
2025-10-09 10:16:45 ERROR Database connection failed - error: timeout
2025-10-09 10:17:02 WARNING High memory usage detected - 85%
2025-10-09 10:18:30 INFO API request completed - endpoint: /api/users
2025-10-09 10:19:10 DEBUG Cache hit ratio - 0.92
this line is not a log entry"""

if __name__ == "__main__":
    parsed, bad_lines = parse_logs(SAMPLE_LOGS)
    display_logs(parsed, bad_lines)
