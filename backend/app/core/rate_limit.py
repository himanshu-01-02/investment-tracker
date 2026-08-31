"""Shared slowapi rate limiter.

Keyed by client IP. Globally toggled via ``RATE_LIMIT_ENABLED`` so tests and
trusted internal deployments can disable it.
"""

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import get_settings

_settings = get_settings()

limiter = Limiter(key_func=get_remote_address, enabled=_settings.rate_limit_enabled)
