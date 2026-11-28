"""Strict JWT verification for every request to the MCP server and the approvals endpoint.

Accepts only RS256 tokens from the configured issuer, for this server's audience, signed by a key
from the issuer's JWKS, with the claims an employee token must carry. Service-account tokens are
refused: tools always act as a person. Failures raise `AuthError` with a short reason that is
safe to log (it never contains the token).
"""

import time
from collections.abc import Callable, Mapping
from typing import Any, Protocol

import httpx2
import jwt
from mcp.server.auth.provider import AccessToken

from helpdesk.config import Settings
from helpdesk.mcp_server.principal import Principal
from helpdesk.testing.issuer import FakeIssuer

ALGORITHM = "RS256"
REQUIRED_CLAIMS = ["exp", "iat", "iss", "aud", "sub"]


class AuthError(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class JwksSource(Protocol):
    async def key_for(self, kid: str) -> Any: ...


def _keys(jwks: Mapping[str, Any]) -> dict[str, Any]:
    keys: dict[str, Any] = {}
    for jwk in jwks.get("keys", []):
        if jwk.get("kty") == "RSA" and jwk.get("kid") and jwk.get("use", "sig") == "sig":
            keys[jwk["kid"]] = jwt.PyJWK(jwk, algorithm=ALGORITHM).key
    return keys


class StaticJwks:
    def __init__(self, jwks: Mapping[str, Any]) -> None:
        self._keys = _keys(jwks)

    async def key_for(self, kid: str) -> Any:
        try:
            return self._keys[kid]
        except KeyError:
            raise AuthError("unknown signing key") from None


class RemoteJwks:
    """The issuer's published keys, cached for `ttl_s` and re-fetched for an unknown key id."""

    def __init__(
        self,
        url: str,
        *,
        ttl_s: int = 300,
        client_factory: Callable[[], httpx2.AsyncClient] | None = None,
    ) -> None:
        self._url = url
        self._ttl_s = ttl_s
        self._client_factory = client_factory or (lambda: httpx2.AsyncClient(timeout=5.0))
        self._keys: dict[str, Any] = {}
        self._fetched_at = 0.0

    async def _refresh(self) -> None:
        async with self._client_factory() as client:
            response = await client.get(self._url)
            response.raise_for_status()
            self._keys = _keys(response.json())
        self._fetched_at = time.monotonic()

    async def key_for(self, kid: str) -> Any:
        stale = time.monotonic() - self._fetched_at > self._ttl_s
        if kid not in self._keys or stale:
            try:
                await self._refresh()
            except httpx2.HTTPError:
                raise AuthError("signing keys unavailable") from None
        try:
            return self._keys[kid]
        except KeyError:
            raise AuthError("unknown signing key") from None


class JwtVerifier:
    """Verifies employee tokens. Implements the MCP SDK's TokenVerifier protocol."""

    def __init__(self, issuer: str, audience: str, jwks: JwksSource, *, leeway_s: int = 30):
        self.issuer = issuer
        self.audience = audience
        self._jwks = jwks
        self._leeway_s = leeway_s

    async def claims(self, token: str) -> dict[str, Any]:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError:
            raise AuthError("malformed token") from None
        if header.get("alg") != ALGORITHM:
            raise AuthError("algorithm not allowed")
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise AuthError("signing key id missing")
        key = await self._jwks.key_for(kid)
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=[ALGORITHM],
                audience=self.audience,
                issuer=self.issuer,
                leeway=self._leeway_s,
                options={"require": REQUIRED_CLAIMS},
            )
        except jwt.ExpiredSignatureError:
            raise AuthError("token expired") from None
        except jwt.InvalidAudienceError:
            raise AuthError("wrong audience") from None
        except jwt.InvalidIssuerError:
            raise AuthError("wrong issuer") from None
        except jwt.InvalidSignatureError:
            raise AuthError("bad signature") from None
        except jwt.MissingRequiredClaimError as exc:
            raise AuthError(f"missing claim {exc.claim}") from None
        except jwt.PyJWTError:
            raise AuthError("invalid token") from None
        if str(claims.get("preferred_username", "")).startswith("service-account-"):
            raise AuthError("service account tokens can't act as an employee")
        if not claims.get("email"):
            raise AuthError("missing claim email")
        return claims

    async def principal(self, token: str) -> Principal:
        claims = await self.claims(token)
        return Principal.from_claims(claims, client_id=_client_id(claims))

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            claims = await self.claims(token)
        except AuthError:
            return None
        return AccessToken(
            token=token,
            client_id=_client_id(claims),
            scopes=str(claims.get("scope", "")).split(),
            expires_at=int(claims["exp"]),
            resource=self.audience,
            subject=str(claims["sub"]),
            claims=claims,
        )


def _client_id(claims: Mapping[str, Any]) -> str:
    return str(claims.get("azp") or claims.get("client_id") or "")


def build_verifier(settings: Settings, *, fake_issuer: FakeIssuer | None = None) -> JwtVerifier:
    """The server's verifier. A fake issuer is accepted only outside production."""
    if fake_issuer is not None:
        if settings.env == "prod":
            raise RuntimeError("fake issuer is not allowed in prod")
        return JwtVerifier(
            fake_issuer.issuer, settings.auth_audience, StaticJwks(fake_issuer.jwks())
        )
    jwks_url = settings.auth_jwks_url or f"{settings.auth_issuer}/protocol/openid-connect/certs"
    return JwtVerifier(settings.auth_issuer, settings.auth_audience, RemoteJwks(jwks_url))
