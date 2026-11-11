"""Verify Keycloak access tokens and rate-limit authenticated users."""

import time
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2AuthorizationCodeBearer
from jwt.exceptions import PyJWKClientConnectionError
from pydantic import BaseModel, ConfigDict, ValidationError
from redis import Redis
from redis.exceptions import RedisError

from ai_learning_project.config import (
    ADMIN_ROLE,
    KEYCLOAK_AUDIENCE,
    KEYCLOAK_ISSUER,
    KEYCLOAK_SWAGGER_CLIENT_ID,
    RATE_LIMIT_PER_MINUTE,
    REDIS_URL,
)

redis = Redis.from_url(REDIS_URL, socket_connect_timeout=5, socket_timeout=5)
oauth2 = OAuth2AuthorizationCodeBearer(
    authorizationUrl=f"{KEYCLOAK_ISSUER}/protocol/openid-connect/auth",
    tokenUrl=f"{KEYCLOAK_ISSUER}/protocol/openid-connect/token",
    scopes={"openid": "Sign in", "profile": "User profile", "email": "Email address"},
    auto_error=False,
)
SWAGGER_OAUTH_CONFIG = {
    "clientId": KEYCLOAK_SWAGGER_CLIENT_ID,
    "usePkceWithAuthorizationCodeGrant": True,
    "scopes": "openid profile email",
}
jwks_client = jwt.PyJWKClient(
    f"{KEYCLOAK_ISSUER}/protocol/openid-connect/certs", timeout=5, lifespan=300
)


class AuthenticatedUser(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True)

    user_id: str
    groups: list[str]
    roles: list[str]
    username: str = ""


def require_user(
    token: Annotated[str | None, Depends(oauth2)] = None,
) -> AuthenticatedUser:
    """Trust identity claims only after signature and token validation."""
    unauthorized = HTTPException(
        status_code=401,
        detail="Invalid or missing access token.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not token:
        raise unauthorized
    try:
        # Reject other algorithms before looking up keys; never follow token URLs.
        if jwt.get_unverified_header(token).get("alg") != "RS256":
            raise unauthorized
        signing_key = jwks_client.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=KEYCLOAK_ISSUER,
            audience=KEYCLOAK_AUDIENCE,
            options={"require": ["sub", "iss", "aud", "exp", "iat"]},
        )
        # ID tokens must not be accepted as API access tokens.
        if claims.get("typ") != "Bearer" or not claims["sub"]:
            raise unauthorized
        realm_access = claims.get("realm_access", {})
        if not isinstance(realm_access, dict):
            raise unauthorized
        user = AuthenticatedUser(
            user_id=claims["sub"],
            groups=claims.get("groups", []),
            roles=realm_access.get("roles", []),
            username=claims.get("preferred_username", ""),
        )
    except PyJWKClientConnectionError as error:
        raise HTTPException(status_code=503, detail="Identity service unavailable.") from error
    except (jwt.PyJWTError, ValidationError, TypeError, ValueError) as error:
        raise unauthorized from error

    # One counter per stable subject, rather than a mutable username or email.
    window = f"rate:{user.user_id}:{int(time.time() // 60)}"
    try:
        pipe = redis.pipeline()
        pipe.incr(window)
        pipe.expire(window, 60, nx=True)
        count = pipe.execute()[0]
    except RedisError as error:
        raise HTTPException(status_code=503, detail="Rate limit service unavailable.") from error
    if count > RATE_LIMIT_PER_MINUTE:
        raise HTTPException(status_code=429, detail="Rate limit exceeded.")
    return user


def require_admin(
    user: Annotated[AuthenticatedUser, Depends(require_user)],
) -> AuthenticatedUser:
    if ADMIN_ROLE not in user.roles:
        raise HTTPException(status_code=403, detail="Admin only.")
    return user
