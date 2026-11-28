import pytest

from helpdesk.adapters.identity.base import IdentityProvider, UnknownGroupError
from helpdesk.company import Company


async def test_get_user_returns_directory_record(
    identity: IdentityProvider, company: Company
) -> None:
    rep = company.persona("rep.sales")
    user = await identity.get_user(rep.sub)
    assert user is not None
    assert user.email == "rep.sales@tidewell.example"
    assert user.name == "Elena Kowalski"
    assert user.department == "sales"
    assert user.groups == rep.groups


async def test_unknown_user_is_none(identity: IdentityProvider) -> None:
    assert await identity.get_user("no-such-sub") is None
    assert await identity.find_by_email("nobody@tidewell.example") is None


async def test_find_by_email_case_insensitive(identity: IdentityProvider, company: Company) -> None:
    user = await identity.find_by_email("Rep.Sales@Tidewell.Example")
    assert user is not None and user.sub == company.persona("rep.sales").sub


async def test_manager_comes_from_the_directory(
    identity: IdentityProvider, company: Company
) -> None:
    user = await identity.get_user(company.persona("rep.sales").sub)
    assert user is not None and user.manager_sub == company.persona("manager.sales").sub


async def test_group_exists(identity: IdentityProvider) -> None:
    assert await identity.group_exists("/requestable/standard/crm-users")
    assert not await identity.group_exists("/requestable/standard/nope")


async def test_add_to_group_is_idempotent(identity: IdentityProvider, company: Company) -> None:
    rep = company.persona("rep.sales")
    await identity.add_to_group(rep.sub, "/requestable/standard/crm-users")
    await identity.add_to_group(rep.sub, "/requestable/standard/crm-users")
    user = await identity.get_user(rep.sub)
    assert user is not None and "/requestable/standard/crm-users" in user.groups


async def test_add_to_unknown_group_fails(identity: IdentityProvider, company: Company) -> None:
    with pytest.raises(UnknownGroupError):
        await identity.add_to_group(company.persona("rep.sales").sub, "/requestable/standard/nope")


async def test_send_password_reset_for_unknown_user_fails(identity: IdentityProvider) -> None:
    with pytest.raises(LookupError):
        await identity.send_password_reset("no-such-sub")
