"""
Task 3: Handle large log files efficiently.

Optimization techniques used:
  1. Lazy file reading: `for line in file` reads the file a buffer at a time, so a
     2 GB file is never fully in memory (f.read() or f.readlines() would load it all).
  2. Generators: read_log_lines() and chunked() yield data on demand instead of
     building big lists.
  3. Chunked processing: lines are handled in batches (default 1,000). Each batch
     is discarded once processed, so memory stays flat.
  4. Aggregation instead of storage: only running totals are kept (level counts,
     a dict of error signatures, and a deque of the error times still inside the
     spike window), never the parsed entries themselves.
  5. Same building blocks as Task 2 (ErrorCounter, SpikeDetector, build_report),
     so the streaming report is identical to the in-memory one.
"""

import random
from datetime import datetime, timedelta
from itertools import islice

from error_patterns import (MIN_REPEATS, SPIKE_THRESHOLD, SPIKE_WINDOW_MINUTES, TOP_N,
                            ErrorCounter, SpikeDetector, build_report, is_error)
from log_parser import KNOWN_LEVELS, TIMESTAMP_FORMAT, parse_log_line

MAX_MALFORMED_SAMPLES = 10   # keep a few examples, not every bad line


# -----------------------------------------------------------------------------
# Memory-efficient aggregation
# -----------------------------------------------------------------------------

class StreamingLogAnalyzer:
    """Collects statistics one line at a time.

    Memory used depends on the number of DIFFERENT error messages, not on the
    number of lines in the file.
    """

    def __init__(self, threshold=SPIKE_THRESHOLD, window_minutes=SPIKE_WINDOW_MINUTES, top_n=TOP_N):
        self.top_n = top_n
        self.level_counts = {level: 0 for level in KNOWN_LEVELS}
        self.total_entries = 0
        self.lines_read = 0
        self.malformed_count = 0
        self.malformed_samples = []
        self.out_of_order_errors = 0
        self.last_error_timestamp = ""
        self.error_counter = ErrorCounter()
        self.spike_detector = SpikeDetector(threshold, window_minutes)

    def add_line(self, line):
        """Process one raw line."""
        self.lines_read += 1
        if not line.strip():
            return

        entry = parse_log_line(line)
        if entry is None:
            self.malformed_count += 1
            if len(self.malformed_samples) < MAX_MALFORMED_SAMPLES:
                self.malformed_samples.append((self.lines_read, line.rstrip("\r\n")))
            return

        self.total_entries += 1
        level = entry["level"]
        self.level_counts[level] = self.level_counts.get(level, 0) + 1

        if is_error(entry):
            self.error_counter.add(entry)
            # Spike detection needs time order. Log files are written in order, but
            # count any exceptions so the report can say if spikes may be off.
            if entry["timestamp"] < self.last_error_timestamp:
                self.out_of_order_errors += 1
            self.last_error_timestamp = max(self.last_error_timestamp, entry["timestamp"])
            self.spike_detector.add(entry)

    def add_chunk(self, lines):
        """Process a batch of lines."""
        for line in lines:
            self.add_line(line)

    def report(self):
        """Same report as Task 2's generate_alert_report(), plus a few stream stats."""
        report = build_report(
            total_entries=self.total_entries,
            level_counts=self.level_counts,
            top_errors=self.error_counter.top(self.top_n),
            repeated_errors=self.error_counter.repeated(MIN_REPEATS),
            spikes=self.spike_detector.result(),
        )
        report.update({
            "lines_read": self.lines_read,
            "malformed_count": self.malformed_count,
            "malformed_samples": self.malformed_samples,
            "out_of_order_errors": self.out_of_order_errors,
        })
        return report


# -----------------------------------------------------------------------------
# Chunked reading (generators)
# -----------------------------------------------------------------------------

def read_log_lines(filename):
    """Yield the lines of a file one at a time. Never loads the whole file."""
    with open(filename, encoding="utf-8", errors="replace") as f:
        for line in f:   # Python reads the file lazily, a buffer at a time
            yield line


def chunked(iterable, chunk_size=1000):
    """Group any iterable into lists of up to chunk_size items.

    >>> list(chunked(["a", "b", "c", "d", "e"], 2))
    [['a', 'b'], ['c', 'd'], ['e']]
    """
    if not isinstance(chunk_size, int) or chunk_size < 1:
        raise ValueError("chunk_size must be a positive integer")
    iterator = iter(iterable)
    while True:
        chunk = list(islice(iterator, chunk_size))
        if not chunk:
            return
        yield chunk


def read_log_file_in_chunks(filename, chunk_size=1000):
    """Yield chunks of lines from a file on disk."""
    yield from chunked(read_log_lines(filename), chunk_size)


def analyze_log_file(filename, chunk_size=1000, on_chunk=None, **options):
    """Analyze a log file of any size with constant memory.

    Args:
        filename: Path to the log file.
        chunk_size: Lines per chunk.
        on_chunk: Optional callback(chunks_done, lines_read) for progress.
        **options: threshold, window_minutes, top_n (same as Task 2).

    Returns:
        The alert report (same shape as Task 2) plus "chunks" and stream stats.

    Raises:
        FileNotFoundError: If the file does not exist.
    """
    analyzer = StreamingLogAnalyzer(**options)
    chunks = 0
    for chunk in read_log_file_in_chunks(filename, chunk_size):
        analyzer.add_chunk(chunk)
        chunks += 1
        if on_chunk:
            on_chunk(chunks, analyzer.lines_read)
    report = analyzer.report()
    report["chunks"] = chunks
    return report


# -----------------------------------------------------------------------------
# Large simulated log file
# -----------------------------------------------------------------------------

MESSAGES = {
    "INFO": ["User login successful - user_id: {n}", "API request completed - endpoint: /api/users",
             "Health check passed"],
    "DEBUG": ["Cache hit ratio - 0.{n}", "Query executed in {n} ms"],
    "WARNING": ["High memory usage detected - {n}%", "Slow response - {n} ms"],
    "ERROR": ["Database connection failed - error: timeout", "Payment failed - order_id: {n}",
              "Cache server unreachable - host: 10.0.0.{n}"],
}


def generate_large_log_file(filename, line_count, seed=42, start="2025-10-09 00:00:00"):
    """Write a realistic log file line by line (never building it in memory).

    Mostly INFO/DEBUG, some WARNING, rare random errors (~0.1%), and a burst of
    10 errors every 20,000 lines so there are spikes to find. The same seed always
    produces the same file.
    """
    rng = random.Random(seed)
    when = datetime.strptime(start, TIMESTAMP_FORMAT)
    with open(filename, "w", encoding="utf-8") as f:
        for i in range(line_count):
            in_burst = i % 20000 >= 19990
            when += timedelta(seconds=5 if in_burst else rng.randint(1, 4))
            roll = rng.random()
            if in_burst:
                level = "ERROR"
            elif roll < 0.6:
                level = "INFO"
            elif roll < 0.85:
                level = "DEBUG"
            elif roll < 0.999:
                level = "WARNING"
            else:
                level = "ERROR"
            message = rng.choice(MESSAGES[level]).replace("{n}", str(rng.randint(0, 999)))
            f.write(f"{when.strftime(TIMESTAMP_FORMAT)} {level} {message}\n")
