"""Thread-safe in-memory login rate limiter with temporary account/IP lockout."""

import threading
import time
from collections import defaultdict, deque
from typing import Dict, Tuple

from fastapi import HTTPException, Request, status

from app.config.settings import get_settings

_lock = threading.Lock()
_attempts: Dict[str, deque] = defaultdict(deque)
_lockouts: Dict[str, float] = {}


def get_client_ip(request: Request) -> str:
    """Extract client IP safely (respecting X-Forwarded-For first hop if present)."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _rate_keys(ip: str, identifier: str) -> Tuple[str, str]:
    clean_id = (identifier or "").strip().lower()
    return (f"acct:{ip}:{clean_id}", f"ip:{ip}")


def check_login_rate_limit(request: Request, identifier: str) -> None:
    """Reject login attempts with 429 Too Many Requests when locked out."""
    ip = get_client_ip(request)
    acct_key, ip_key = _rate_keys(ip, identifier)
    now = time.monotonic()

    with _lock:
        for key in (acct_key, ip_key):
            unlock_at = _lockouts.get(key)
            if unlock_at is not None:
                if now < unlock_at:
                    retry_after = max(1, int(unlock_at - now))
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail=(
                            f"Too many failed login attempts. Please try again in {retry_after} seconds."
                        ),
                        headers={"Retry-After": str(retry_after)},
                    )
                del _lockouts[key]


def record_failed_login(request: Request, identifier: str) -> None:
    """Record a failed login attempt and trigger temporary lockout if threshold exceeded."""
    settings = get_settings()
    max_attempts = max(1, settings.login_rate_limit_attempts)
    window_sec = max(10, settings.login_rate_limit_window_seconds)
    lockout_sec = max(10, settings.login_lockout_seconds)

    ip = get_client_ip(request)
    acct_key, ip_key = _rate_keys(ip, identifier)
    now = time.monotonic()
    cutoff = now - window_sec

    with _lock:
        for key, limit in ((acct_key, max_attempts), (ip_key, max_attempts * 3)):
            dq = _attempts[key]
            while dq and dq[0] < cutoff:
                dq.popleft()
            dq.append(now)
            if len(dq) >= limit:
                _lockouts[key] = now + lockout_sec
                dq.clear()


def clear_login_failures(request: Request, identifier: str) -> None:
    """Clear failed login counters for this IP+identifier after a successful login."""
    ip = get_client_ip(request)
    acct_key, _ = _rate_keys(ip, identifier)
    with _lock:
        _attempts.pop(acct_key, None)
        _lockouts.pop(acct_key, None)


def reset_all_rate_limits() -> None:
    """Clear all rate-limit state (used in automated tests)."""
    with _lock:
        _attempts.clear()
        _lockouts.clear()
