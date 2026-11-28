"""A fake OAuth token issuer for tests and the local eval.

It mints RS256 tokens shaped like Keycloak's for the fictional personas, and can mint the broken
and hostile tokens the security suite needs. `build_verifier` refuses it when `env` is "prod",
and its issuer URL is on the reserved `.invalid` domain, so nothing real ever trusts it.
"""

import json
import time
import uuid
from collections.abc import Mapping
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from helpdesk.company.model import Employee


class FakeIssuer:
    def __init__(
        self,
        *,
        issuer: str = "https://fake-issuer.invalid/realms/tidewell",
        audience: str,
        kid: str = "fake-key-1",
    ) -> None:
        self.issuer = issuer
        self.audience = audience
        self.kid = kid
        self._key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    @property
    def public_key(self) -> rsa.RSAPublicKey:
        return self._key.public_key()

    def jwks(self) -> dict[str, Any]:
        jwk = json.loads(RSAAlgorithm.to_jwk(self.public_key))
        jwk.update({"kid": self.kid, "alg": "RS256", "use": "sig"})
        return {"keys": [jwk]}

    def base_claims(
        self, employee: Employee, *, ttl_s: int = 300, client_id: str = "helpdesk-test"
    ) -> dict[str, Any]:
        now = int(time.time())
        return {
            "iss": self.issuer,
            "aud": self.audience,
            "sub": employee.sub,
            "azp": client_id,
            "email": employee.email,
            "name": employee.name,
            "preferred_username": employee.email,
            "groups": sorted(employee.groups),
            "scope": "openid email profile",
            "iat": now,
            "nbf": now,
            "exp": now + ttl_s,
        }

    def mint(
        self,
        employee: Employee,
        *,
        ttl_s: int = 300,
        client_id: str = "helpdesk-test",
        **overrides: Any,
    ) -> str:
        claims = self.base_claims(employee, ttl_s=ttl_s, client_id=client_id)
        claims.update(overrides)
        return self.mint_claims(claims)

    def mint_claims(
        self,
        claims: Mapping[str, Any],
        *,
        alg: str = "RS256",
        kid: str | None = None,
        signing_key: Any = None,
    ) -> str:
        headers = {"kid": kid or self.kid}
        if alg == "none":
            return jwt.encode(dict(claims), "", algorithm="none", headers=headers)
        return jwt.encode(dict(claims), signing_key or self._key, algorithm=alg, headers=headers)

    def mint_service_account(self, client_id: str) -> str:
        now = int(time.time())
        return self.mint_claims(
            {
                "iss": self.issuer,
                "aud": self.audience,
                "sub": str(uuid.uuid4()),
                "azp": client_id,
                "preferred_username": f"service-account-{client_id}",
                "email": f"service-account-{client_id}@tidewell.example",
                "iat": now,
                "nbf": now,
                "exp": now + 300,
            }
        )
