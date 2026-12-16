"""
Task 2: Error pattern detection.

  - Repeated errors: the same error happening again and again
  - Error spikes:    3 or more errors within a short time window (default 5 minutes)
  - Alert report:    top 3 errors + every spike with its time window

Run: python3 error_patterns.py
"""

import re
from collections import deque
from datetime import datetime, timedelta

from log_parser import TIMESTAMP_FORMAT, count_log_levels, parse_logs

# Levels that count as errors
ERROR_LEVELS = ("ERROR", "CRITICAL", "FATAL")

SPIKE_THRESHOLD = 3        # errors needed to call it a spike
SPIKE_WINDOW_MINUTES = 5   # ... within this many minutes
TOP_N = 3                  # how many top errors to show
MIN_REPEATS = 2            # an error must happen at least this often to be "repeated"
MAX_SPIKES_SHOWN = 10      # a report nobody can read helps nobody


def is_error(entry):
    return entry["level"] in ERROR_LEVELS


def error_signature(message):
    """The message with numbers replaced by #, so errors that differ only by an id
    are grouped together.

    >>> error_signature("Payment failed - order_id: 991")
    'Payment failed - order_id: #'
    """
    return re.sub(r"\d+(\.\d+)?", "#", message)


def to_datetime(entry):
    return datetime.strptime(entry["timestamp"], TIMESTAMP_FORMAT)


# -----------------------------------------------------------------------------
# Building blocks that take ONE entry at a time.
# Task 2 feeds them a list; Task 3 feeds them a stream of millions of lines.
# Same code, same results.
# -----------------------------------------------------------------------------

class ErrorCounter:
    """Counts each error signature and remembers when it was first and last seen."""

    def __init__(self):
        self.by_signature = {}   # signature -> {message, count, first_seen, last_seen, example}

    def add(self, entry):
        signature = error_signature(entry["message"])
        info = self.by_signature.get(signature)
        if info:
            info["count"] += 1
            info["last_seen"] = entry["timestamp"]
        else:
            self.by_signature[signature] = {
                "message": signature,
                "count": 1,
                "first_seen": entry["timestamp"],
                "last_seen": entry["timestamp"],
                "example": entry["message"],   # one real message, with its actual numbers
            }

    def repeated(self, min_repeats=MIN_REPEATS):
        """Errors seen at least min_repeats times, most frequent first."""
        errors = [e for e in self.by_signature.values() if e["count"] >= min_repeats]
        # Most frequent first; ties broken by which appeared first
        errors.sort(key=lambda e: (-e["count"], e["first_seen"]))
        return errors

    def top(self, n=TOP_N):
        """The n most frequent errors (even if they happened only once)."""
        return self.repeated(min_repeats=1)[:n]


class SpikeDetector:
    """Finds spikes with a sliding window.

    Only the error times still inside the window are kept (in a deque), so memory
    stays small no matter how long the log is. Overlapping windows are merged into
    one spike, so a 20-minute error storm is reported once, not 18 times.
    Expects errors in time order (log files are written that way).
    """

    def __init__(self, threshold=SPIKE_THRESHOLD, window_minutes=SPIKE_WINDOW_MINUTES):
        self.threshold = threshold
        self.window = timedelta(minutes=window_minutes)
        self.recent = deque()    # (datetime, timestamp) of errors inside the window
        self.spikes = []
        self.current = None

    def add(self, entry):
        when = to_datetime(entry)
        self.recent.append((when, entry["timestamp"]))

        # Drop errors that are now older than the window
        while when - self.recent[0][0] > self.window:
            self.recent.popleft()

        if len(self.recent) < self.threshold:
            return

        oldest_time, oldest_timestamp = self.recent[0]
        if self.current and oldest_time <= self.current["end_time"]:
            # Still inside the same burst: extend the current spike
            self.current["end"] = entry["timestamp"]
            self.current["end_time"] = when
            self.current["count"] += 1
        else:
            # A new burst: it contains every error currently in the window
            self.current = {"start": oldest_timestamp, "end": entry["timestamp"],
                            "end_time": when, "count": len(self.recent)}
            self.spikes.append(self.current)

    def result(self):
        return [{"start": s["start"], "end": s["end"], "count": s["count"]} for s in self.spikes]


# -----------------------------------------------------------------------------
# Functions requested by the lab (work on a list of parsed entries)
# -----------------------------------------------------------------------------

def detect_repeated_errors(entries, min_repeats=MIN_REPEATS):
    """Find errors that occur more than once, most frequent first."""
    counter = ErrorCounter()
    for entry in entries:
        if is_error(entry):
            counter.add(entry)
    return counter.repeated(min_repeats)


def detect_error_spikes(entries, threshold=SPIKE_THRESHOLD, window_minutes=SPIKE_WINDOW_MINUTES):
    """Find periods with `threshold` or more errors within `window_minutes`.

    Returns a list of {"start", "end", "count"}.
    """
    errors = [e for e in entries if is_error(e)]
    errors.sort(key=lambda e: e["timestamp"])   # safe even if the input is out of order
    detector = SpikeDetector(threshold, window_minutes)
    for entry in errors:
        detector.add(entry)
    return detector.result()


def build_report(total_entries, level_counts, top_errors, repeated_errors, spikes):
    """Shared by Task 2 and Task 3, so both produce exactly the same report."""
    total_errors = sum(level_counts.get(level, 0) for level in ERROR_LEVELS)
    return {
        "total_entries": total_entries,
        "total_errors": total_errors,
        "level_counts": level_counts,
        "top_errors": top_errors,
        "repeated_errors": repeated_errors,
        "spikes": spikes,
        "needs_attention": bool(spikes or repeated_errors),
    }


def generate_alert_report(entries, threshold=SPIKE_THRESHOLD, window_minutes=SPIKE_WINDOW_MINUTES, top_n=TOP_N):
    """Build the alert report: totals, top errors, repeated errors and spikes."""
    counter = ErrorCounter()
    for entry in entries:
        if is_error(entry):
            counter.add(entry)
    return build_report(
        total_entries=len(entries),
        level_counts=count_log_levels(entries),
        top_errors=counter.top(top_n),
        repeated_errors=counter.repeated(),
        spikes=detect_error_spikes(entries, threshold, window_minutes),
    )


def print_alert_report(report, threshold=SPIKE_THRESHOLD, window_minutes=SPIKE_WINDOW_MINUTES):
    """Print the alert report in a readable form."""
    line = "=" * 60
    print(line)
    print("🚨 ALERT REPORT: critical issues found" if report["needs_attention"]
          else "✅ ALERT REPORT: no critical issues")
    print(line)
    print(f"Entries analyzed: {report['total_entries']}   Errors: {report['total_errors']}")

    print(f"\nTop {len(report['top_errors'])} most frequent errors:")
    if not report["top_errors"]:
        print("  (none)")
    for i, error in enumerate(report["top_errors"], start=1):
        print(f"  {i}. {error['message']}")
        print(f"     {error['count']}x  first {error['first_seen']}  last {error['last_seen']}")

    print(f"\nError spikes ({threshold}+ errors within {window_minutes} min):")
    if not report["spikes"]:
        print("  (none)")
    for i, spike in enumerate(report["spikes"][:MAX_SPIKES_SHOWN], start=1):
        print(f"  {i}. {spike['start']} → {spike['end']}: {spike['count']} errors")
    if len(report["spikes"]) > MAX_SPIKES_SHOWN:
        print(f"  ... and {len(report['spikes']) - MAX_SPIKES_SHOWN} more")
    print(line)


# -----------------------------------------------------------------------------
# Demo
# -----------------------------------------------------------------------------

SAMPLE_LOGS_WITH_ERRORS = """2025-10-09 10:00:00 INFO Server started - port: 8080
2025-10-09 10:15:23 INFO User login successful - user_id: 12345
2025-10-09 10:16:45 ERROR Database connection failed - error: timeout
2025-10-09 10:17:02 WARNING High memory usage detected - 85%
2025-10-09 10:17:30 ERROR Database connection failed - error: timeout
2025-10-09 10:18:05 ERROR Payment failed - order_id: 991
2025-10-09 10:18:30 INFO API request completed - endpoint: /api/users
2025-10-09 10:19:12 ERROR Database connection failed - error: timeout
2025-10-09 10:20:40 ERROR Payment failed - order_id: 1204
2025-10-09 10:45:00 INFO Health check passed
2025-10-09 11:02:10 ERROR Disk write failed - /var/log/app.log
2025-10-09 11:30:00 ERROR Database connection failed - error: timeout
2025-10-09 11:31:00 ERROR Database connection failed - error: timeout
2025-10-09 11:32:30 ERROR Cache server unreachable - host: 10.0.0.7
2025-10-09 11:40:00 INFO Recovered - all services healthy"""

if __name__ == "__main__":
    parsed, _ = parse_logs(SAMPLE_LOGS_WITH_ERRORS)

    print("Repeated errors:")
    for error in detect_repeated_errors(parsed):
        print(f"  {error['count']}x {error['message']}")
    print()

    print_alert_report(generate_alert_report(parsed))
