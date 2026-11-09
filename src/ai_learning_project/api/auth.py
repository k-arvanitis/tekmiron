"""API key check and per-key rate limit, applied to every router except /health."""

import hmac
import time
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis import Redis

from ai_learning_project.config import API_KEYS, RATE_LIMIT_PER_MINUTE, REDIS_URL

redis = Redis.from_url(REDIS_URL)
# auto_error off: a missing header is a 401 like a wrong key, not the default 403
bearer = HTTPBearer(auto_error=False)


def require_api_key(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)] = None,
) -> str:
    """Return the name that owns the key, or refuse the request."""
    token = credentials.credentials if credentials else ""
    for key, name in API_KEYS.items():
        if hmac.compare_digest(token, key):
            break
    else:
        raise HTTPException(status_code=401, detail="Invalid or missing API key.")

    # Fixed window: one counter per name per minute, expiring on its own.
    window = f"rate:{name}:{int(time.time() // 60)}"
    pipe = redis.pipeline()
    pipe.incr(window)
    pipe.expire(window, 60, nx=True)
    count = pipe.execute()[0]
    if count > RATE_LIMIT_PER_MINUTE:
        raise HTTPException(status_code=429, detail="Rate limit exceeded.")
    return name
