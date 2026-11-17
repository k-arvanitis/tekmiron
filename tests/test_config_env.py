import os
import subprocess
import sys

CODE = "from tekmiron import config as c; print(c.KEYCLOAK_JWKS_URL, c.QDRANT_HOST, c.QDRANT_PORT)"


def read_config(**env):
    base = {k: v for k, v in os.environ.items() if not k.startswith(("KEYCLOAK_", "QDRANT_"))}
    base["DATABASE_URL"] = "postgresql://x:x@localhost/x"
    result = subprocess.run(
        [sys.executable, "-c", CODE], env={**base, **env}, capture_output=True, text=True, check=True
    )
    return result.stdout.split()


def test_defaults_keep_the_local_setup():
    assert read_config() == [
        "http://localhost:8086/realms/tekmiron/protocol/openid-connect/certs",
        "localhost",
        "6336",
    ]


def test_env_overrides_for_docker():
    jwks = "http://keycloak:8080/realms/tekmiron/protocol/openid-connect/certs"
    assert read_config(KEYCLOAK_JWKS_URL=jwks, QDRANT_HOST="qdrant", QDRANT_PORT="6333") == [
        jwks,
        "qdrant",
        "6333",
    ]
