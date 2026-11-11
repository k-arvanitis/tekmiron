"""Test signed Keycloak tokens offline, without models or external services."""
import json
import time
from unittest.mock import Mock

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from fastapi.testclient import TestClient
from jwt.exceptions import PyJWKClientConnectionError
from redis.exceptions import ConnectionError as RedisConnectionError

from ai_learning_project.api import auth
from ai_learning_project.api.routes.authentication import router


@pytest.fixture(scope="module")
def private_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def claims():
    return {
        "sub": "bob-id", "iss": auth.KEYCLOAK_ISSUER,
        "aud": auth.KEYCLOAK_AUDIENCE, "iat": int(time.time()),
        "exp": int(time.time()) + 300, "typ": "Bearer",
        "groups": ["/Employees"], "realm_access": {"roles": ["employee"]},
        "preferred_username": "bob",
    }


@pytest.fixture
def client(monkeypatch, private_key):
    jwks = jwt.PyJWKClient("https://identity.invalid/certs")
    public_jwk = jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key(), as_dict=True)
    public_jwk.update(kid="test-key", use="sig", alg="RS256")
    monkeypatch.setattr(jwks, "fetch_data", lambda: {"keys": [public_jwk]})
    monkeypatch.setattr(auth, "jwks_client", jwks)
    monkeypatch.setattr(auth, "RATE_LIMIT_PER_MINUTE", 2)
    monkeypatch.setattr(auth, "redis", Mock())
    auth.redis.pipeline.return_value.execute.return_value = [1, True]
    app = FastAPI(swagger_ui_init_oauth=auth.SWAGGER_OAUTH_CONFIG)
    app.include_router(router)
    return TestClient(app)


def headers(private_key, claims):
    token = jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": "test-key"})
    return {"Authorization": f"Bearer {token}"}


def test_me_returns_verified_identity(client, private_key, claims):
    response = client.get("/me", headers=headers(private_key, claims))
    assert response.status_code == 200
    assert response.json() == {
        "user_id": "bob-id", "groups": ["/Employees"], "roles": ["employee"], "username": "bob"
    }
    assert auth.redis.pipeline.return_value.incr.call_args.args[0].startswith("rate:bob-id:")


@pytest.mark.parametrize("authorization", [None, "Bearer old-api-key", "Basic anything", "Bearer "])
def test_missing_or_invalid_token(client, authorization):
    response = client.get("/me", headers={"Authorization": authorization} if authorization else {})
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    auth.redis.pipeline.assert_not_called()


@pytest.mark.parametrize("field,value", [
    ("iss", "https://attacker.invalid/realm"), ("aud", "another-api"),
    ("exp", 1), ("iat", 9999999999), ("nbf", 9999999999),
    ("sub", ""), ("sub", 12), ("typ", "ID"),
    ("groups", "/HR"), ("groups", [12]),
    ("realm_access", []), ("realm_access", {"roles": "admin"}),
])
def test_invalid_claims_rejected(client, private_key, claims, field, value):
    claims[field] = value
    assert client.get("/me", headers=headers(private_key, claims)).status_code == 401
    auth.redis.pipeline.assert_not_called()


@pytest.mark.parametrize("field", ["sub", "iss", "aud", "exp", "iat", "typ"])
def test_required_claims(client, private_key, claims, field):
    del claims[field]
    assert client.get("/me", headers=headers(private_key, claims)).status_code == 401


def test_missing_memberships_grants_no_groups_or_roles(client, private_key, claims):
    del claims["groups"]
    del claims["realm_access"], claims["preferred_username"]
    response = client.get("/me", headers=headers(private_key, claims))
    assert response.json() == {"user_id": "bob-id", "groups": [], "roles": [], "username": ""}


def test_signature_from_another_key_rejected(client, claims):
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert client.get("/me", headers=headers(other_key, claims)).status_code == 401
    auth.redis.pipeline.assert_not_called()


def test_tampering_groups_invalidates_signature(client, private_key, claims):
    token = headers(private_key, claims)["Authorization"].split()[1]
    parts = token.split(".")
    claims["groups"] = ["/HR"]
    parts[1] = jwt.utils.base64url_encode(json.dumps(claims).encode()).decode()
    response = client.get("/me", headers={"Authorization": "Bearer " + ".".join(parts)})
    assert response.status_code == 401


def test_algorithm_confusion_rejected(client, claims):
    token = jwt.encode(claims, "attacker-secret-that-is-long-enough", algorithm="HS256")
    assert client.get("/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_unknown_signing_key_rejected(client, private_key, claims):
    token = jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": "unknown"})
    assert client.get("/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_identity_service_failure_is_503(client, private_key, claims, monkeypatch):
    monkeypatch.setattr(auth.jwks_client, "fetch_data", Mock(side_effect=PyJWKClientConnectionError("offline")))
    assert client.get("/me", headers=headers(private_key, claims)).status_code == 503
    auth.redis.pipeline.assert_not_called()


def test_rate_limit_and_redis_failure(client, private_key, claims):
    auth.redis.pipeline.return_value.execute.return_value = [3, True]
    assert client.get("/me", headers=headers(private_key, claims)).status_code == 429
    auth.redis.pipeline.side_effect = RedisConnectionError("offline")
    assert client.get("/me", headers=headers(private_key, claims)).status_code == 503


def test_swagger_uses_authorization_code_and_pkce(client):
    scheme = client.app.openapi()["components"]["securitySchemes"]["OAuth2AuthorizationCodeBearer"]
    flow = scheme["flows"]["authorizationCode"]
    assert flow["authorizationUrl"] == f"{auth.KEYCLOAK_ISSUER}/protocol/openid-connect/auth"
    assert flow["tokenUrl"] == f"{auth.KEYCLOAK_ISSUER}/protocol/openid-connect/token"
    docs = client.get("/docs").text
    assert '"usePkceWithAuthorizationCodeGrant": true' in docs
    assert auth.KEYCLOAK_SWAGGER_CLIENT_ID in docs
    assert client.get("/docs/oauth2-redirect").status_code == 200
