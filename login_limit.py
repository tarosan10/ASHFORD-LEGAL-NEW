"""Failed-login limit: 5 wrong tries lock that email (from that address) for 15 minutes.

Kept in memory, so no schema change; restarting the app clears it.
"""
import time

MAX_FAILURES = 5
LOCK_SECONDS = 15 * 60

_failures = {}  # (email, ip) -> [times of recent failures]


def _recent(key):
    cutoff = time.monotonic() - LOCK_SECONDS
    times = [t for t in _failures.get(key, []) if t > cutoff]
    if times:
        _failures[key] = times
    else:
        _failures.pop(key, None)
    return times


def is_locked(email, ip):
    return len(_recent((email.casefold(), ip))) >= MAX_FAILURES


def record_failure(email, ip):
    key = (email.casefold(), ip)
    _failures[key] = _recent(key) + [time.monotonic()]


def clear(email, ip=None):
    """Forget failures for this email (from one address, or from all)."""
    for key in list(_failures):
        if key[0] == email.casefold() and ip in (None, key[1]):
            del _failures[key]
