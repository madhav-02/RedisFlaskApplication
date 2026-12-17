"""Adds up clicks in memory, so they can be saved together."""

import threading
from collections import Counter


class ClickBuffer:
    """Collects clicks, and saves them a short time after the first one arrives."""

    def __init__(self, seconds, save):
        self._seconds = seconds  # 0 means save every click right away.
        self._save = save  # Called with {code: clicks}.
        self._lock = threading.Lock()
        self._clicks = Counter()

    def add(self, code):
        with self._lock:
            is_first = not self._clicks
            self._clicks[code] += 1

        if self._seconds == 0:
            self.flush()
        elif is_first:
            # Later clicks join this batch, so there is only one timer at a time.
            timer = threading.Timer(self._seconds, self.flush)
            timer.daemon = True  # Don't keep the program running just for this.
            timer.start()

    def flush(self):
        """Save all the clicks collected so far, and start again from nothing."""
        with self._lock:
            clicks, self._clicks = self._clicks, Counter()
        if clicks:
            self._save(clicks)
