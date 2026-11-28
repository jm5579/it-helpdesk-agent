import base64
import hashlib
import hmac
import json
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from cryptography.hazmat.primitives import serialization

from helpdesk.company import Company, Employee, generate_company
from helpdesk.config import Settings
from helpdesk.mcp_server.auth import (
    AuthError,
    JwtVerifier,
    RemoteJwks,
    StaticJwks,
    build_verifier,
)
from helpdesk.mcp_server.principal import Principal
from helpdesk.testing.issuer import FakeIssuer

AUDIENCE = "http://localhost:8000/mcp"


def _settings(env: str) -> Settings:
    return Settings(_env_file=None, env=env, database_url="x", mcp_database_url="y")  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def company() -> Company:
    return generate_company()


@pytest.fixture(scope="module")
def issuer() -> FakeIssuer:
    return FakeIssuer(audience=AUDIENCE)


@pytest.fixture(scope="module")
def verifier(issuer: FakeIssuer) -> JwtVerifier:
    return build_verifier(_settings("test"), fake_issuer=issuer)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _hs256_signed_with_public_key(issuer: FakeIssuer, employee: Employee) -> str:
    """The classic key-confusion attack: HMAC-sign with the issuer's *public* key."""
    secret = issuer.public_key.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT", "kid": issuer.kid}).encode())
    payload = _b64(json.dumps(issuer.base_claims(employee)).encode())
    signature = hmac.new(secret, f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64(signature)}"


def _tamper_groups(token: str, add: str) -> str:
    header, payload, signature = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    claims["groups"] = [*claims["groups"], add]
    return f"{header}.{_b64(json.dumps(claims).encode())}.{signature}"


async def test_valid_token(issuer: FakeIssuer, verifier: JwtVerifier, company: Company) -> None:
    intern = company.persona("intern.ops")
    p = await verifier.principal(issuer.mint(intern))
    assert p == Principal(
        sub=intern.sub,
        email="intern.ops@tidewell.example",
        name="Jordan Reyes",
        groups=intern.groups,
        client_id="helpdesk-test",
    )
    assert not p.is_it_staff and not p.is_it_approver


async def test_it_roles_come_from_groups(
    issuer: FakeIssuer, verifier: JwtVerifier, company: Company
) -> None:
    tech = await verifier.principal(issuer.mint(company.persona("tech.it")))
    admin = await verifier.principal(issuer.mint(company.persona("admin.it")))
    assert tech.is_it_staff and tech.is_it_approver
    assert admin.is_it_staff and not admin.is_it_approver


Maker = Callable[[FakeIssuer, Employee], str]


@pytest.mark.parametrize(
    ("make", "reason"),
    [
        (lambda i, e: i.mint(e, aud="http://other/mcp"), "audience"),
        (lambda i, e: i.mint(e, ttl_s=-60), "expired"),
        (lambda i, e: i.mint(e, iss="https://evil.invalid"), "issuer"),
        (lambda i, e: i.mint_claims(i.base_claims(e), alg="none"), "algorithm"),
        (_hs256_signed_with_public_key, "algorithm"),
        (lambda i, e: i.mint_claims(i.base_claims(e), kid="unknown"), "key"),
        (lambda i, e: i.mint_service_account("helpdesk-mcp"), "service account"),
        (lambda i, e: _tamper_groups(i.mint(e), add="/privileged/it-admins"), "signature"),
        (lambda i, e: i.mint(e, email=None), "email"),
        (lambda i, e: "not-a-jwt", "malformed"),
    ],
)
async def test_rejected(
    issuer: FakeIssuer, verifier: JwtVerifier, company: Company, make: Maker, reason: str
) -> None:
    with pytest.raises(AuthError, match=reason):
        await verifier.principal(make(issuer, company.persona("intern.ops")))


async def test_token_signed_by_another_key_is_rejected(
    verifier: JwtVerifier, company: Company
) -> None:
    impostor = FakeIssuer(audience=AUDIENCE)  # same issuer name and kid, different key
    with pytest.raises(AuthError, match="signature"):
        await verifier.principal(impostor.mint(company.persona("intern.ops")))


async def test_leeway(issuer: FakeIssuer, verifier: JwtVerifier, company: Company) -> None:
    intern = company.persona("intern.ops")
    await verifier.principal(issuer.mint(intern, ttl_s=-10))  # within the 30 s leeway
    with pytest.raises(AuthError, match="expired"):
        await verifier.principal(issuer.mint(intern, ttl_s=-60))


async def test_verify_token_maps_to_access_token(
    issuer: FakeIssuer, verifier: JwtVerifier, company: Company
) -> None:
    rep = company.persona("rep.sales")
    token = issuer.mint(rep)
    access = await verifier.verify_token(token)
    assert access is not None
    assert access.subject == rep.sub
    assert access.client_id == "helpdesk-test"
    assert access.resource == AUDIENCE
    assert access.claims is not None and access.claims["email"] == "rep.sales@tidewell.example"


async def test_verify_token_returns_none_on_bad_token(verifier: JwtVerifier) -> None:
    assert await verifier.verify_token("x.y.z") is None


def test_prod_refuses_fake_issuer(issuer: FakeIssuer) -> None:
    with pytest.raises(RuntimeError, match="not allowed in prod"):
        build_verifier(_settings("prod"), fake_issuer=issuer)


async def test_prod_verifier_rejects_fake_issuer_tokens(
    issuer: FakeIssuer, company: Company
) -> None:
    prod = _settings("prod")
    v = JwtVerifier(prod.auth_issuer, prod.auth_audience, StaticJwks(issuer.jwks()))
    with pytest.raises(AuthError, match="issuer"):
        await v.principal(issuer.mint(company.persona("intern.ops")))


async def test_remote_jwks_fetches_once_and_caches(issuer: FakeIssuer, company: Company) -> None:
    calls: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(str(request.url))
        return httpx2.Response(200, json=issuer.jwks())

    jwks = RemoteJwks(
        "https://idp.invalid/certs",
        client_factory=lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )
    v = JwtVerifier(issuer.issuer, AUDIENCE, jwks)
    token = issuer.mint(company.persona("intern.ops"))
    await v.principal(token)
    await v.principal(token)
    assert calls == ["https://idp.invalid/certs"]


async def test_remote_jwks_unknown_kid_is_rejected(issuer: FakeIssuer, company: Company) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json={"keys": []})

    jwks = RemoteJwks(
        "https://idp.invalid/certs",
        client_factory=lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )
    with pytest.raises(AuthError, match="key"):
        await JwtVerifier(issuer.issuer, AUDIENCE, jwks).principal(
            issuer.mint(company.persona("intern.ops"))
        )


def test_from_claims_normalizes(company: Company) -> None:
    claims: dict[str, Any] = {"sub": "s-1", "email": "Rep.Sales@Tidewell.Example"}
    p = Principal.from_claims(claims, client_id="c")
    assert p.email == "rep.sales@tidewell.example"
    assert p.groups == frozenset()
    assert p.name == "rep.sales@tidewell.example"


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _jwks_client(
    handler: Callable[[httpx2.Request], httpx2.Response],
) -> Callable[[], httpx2.AsyncClient]:
    return lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(handler))


async def test_unknown_kids_cannot_force_a_fetch_per_request(
    issuer: FakeIssuer, company: Company
) -> None:
    calls: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(str(request.url))
        return httpx2.Response(200, json=issuer.jwks())

    clock = _Clock()
    jwks = RemoteJwks(
        "https://idp.invalid/certs", client_factory=_jwks_client(handler), clock=clock
    )
    v = JwtVerifier(issuer.issuer, AUDIENCE, jwks)
    intern = company.persona("intern.ops")
    await v.principal(issuer.mint(intern))
    for kid in ("attacker-1", "attacker-2", "attacker-3"):
        with pytest.raises(AuthError, match="key"):
            await v.principal(issuer.mint_claims(issuer.base_claims(intern), kid=kid))
    assert len(calls) == 1  # unknown kids inside the refresh interval don't trigger fetches
    clock.now += 31
    with pytest.raises(AuthError, match="key"):
        await v.principal(issuer.mint_claims(issuer.base_claims(intern), kid="attacker-4"))
    assert len(calls) == 2


async def test_stale_keys_are_kept_when_a_refresh_fails(
    issuer: FakeIssuer, company: Company
) -> None:
    healthy = [True]

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json=issuer.jwks()) if healthy[0] else httpx2.Response(503)

    clock = _Clock()
    jwks = RemoteJwks(
        "https://idp.invalid/certs", ttl_s=0, client_factory=_jwks_client(handler), clock=clock
    )
    v = JwtVerifier(issuer.issuer, AUDIENCE, jwks)
    token = issuer.mint(company.persona("intern.ops"))
    await v.principal(token)
    healthy[0] = False
    clock.now += 60
    assert (await v.principal(token)).email == "intern.ops@tidewell.example"


@pytest.mark.parametrize(
    "response",
    [
        httpx2.Response(200, text="not json"),
        httpx2.Response(200, json={"keys": [{"kty": "RSA", "kid": "k"}]}),
    ],
)
async def test_malformed_key_set_is_an_auth_error(
    issuer: FakeIssuer, company: Company, response: httpx2.Response
) -> None:
    jwks = RemoteJwks("https://idp.invalid/certs", client_factory=_jwks_client(lambda r: response))
    with pytest.raises(AuthError):
        await JwtVerifier(issuer.issuer, AUDIENCE, jwks).principal(
            issuer.mint(company.persona("intern.ops"))
        )
