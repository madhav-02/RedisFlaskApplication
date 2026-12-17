"""Lets threads that need the same answer at the same time share one call."""

import threading
from concurrent.futures import Future


class SharedCalls:
    def __init__(self):
        self._lock = threading.Lock()
        self._running = {}  # One Future, a result to wait for, per key.

    def run(self, key, function):
        """Run the function and return its result.

        If another thread is already running it for this key, wait for that
        result instead. If the function fails, every waiting thread gets the error.
        """
        with self._lock:
            future = self._running.get(key)
            is_first = future is None
            if is_first:
                future = self._running[key] = Future()

        if not is_first:
            return future.result()

        try:
            result = function()
        except BaseException as error:
            future.set_exception(error)
            raise
        else:
            future.set_result(result)
            return result
        finally:
            with self._lock:
                del self._running[key]
