"""Single-owner loopback protection. No application secret in source or SQLite."""

import base64
import collections
import hashlib
import secure_config
import secrets
import threading
import time


class Access:
    def __init__(self):
        self.recent = collections.defaultdict(collections.deque)
        self.lock = threading.Lock()
        self.expected = None
        if secure_config.configured("STUDIO_PASSWORD_FILE"):
            try:
                key = secure_config.read("STUDIO_PASSWORD_FILE").rstrip(b"\r\n")
            except (OSError, KeyError, ValueError):
                raise RuntimeError("Owner-only password file required") from None
            if not (16 <= len(key) <= 512 and all(33 <= c <= 126 for c in key)):
                raise RuntimeError(
                    "Use 16–512 printable ASCII characters without spaces"
                )
            self.expected = hashlib.sha256(
                b"Basic " + base64.b64encode(b"studio:" + key)
            ).digest()

    def allowed(self, auth):
        if self.expected is None:
            return True
        return secrets.compare_digest(
            self.expected, hashlib.sha256(auth.encode()).digest()
        )

    def throttle(self, group, limit, window=60):
        now = time.monotonic()
        with self.lock:
            times = self.recent[group]
            while times and times[0] <= now - window:
                times.popleft()
            if len(times) >= limit:
                return True
            times.append(now)
            return False
