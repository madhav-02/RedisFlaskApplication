"""Stops calling a service for a while after it fails."""

import threading
import time


class CircuitBreaker:
    """Like a fuse: a failure switches calls off, and a success switches them on."""

    def __init__(self, seconds):
        self.seconds = seconds
        self._lock = threading.Lock()
        self._off_until = None  # None means calls are on.

    def allows_call(self):
        """Return True if the service should be called now."""
        with self._lock:
            if self._off_until is None:
                return True
            if time.monotonic() < self._off_until:
                return False
            # Time is up. Let this one call test the service, and keep the others
            # off until it succeeds, so they don't all wait if it is still down.
            self._off_until = time.monotonic() + self.seconds
            return True

    def record_failure(self):
        with self._lock:
            self._off_until = time.monotonic() + self.seconds

    def record_success(self):
        with self._lock:
            self._off_until = None
