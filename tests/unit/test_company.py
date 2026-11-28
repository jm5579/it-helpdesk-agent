from collections import Counter

import pytest

from helpdesk.company import Company, generate_company


@pytest.fixture(scope="module")
def company() -> Company:
    return generate_company()


def test_deterministic(company: Company) -> None:
    generate_company.cache_clear()  # force a real second generation, not the cached object
    fresh = generate_company(seed=42)
    assert fresh is not company
    assert fresh == company


def test_different_seed_changes_people(company: Company) -> None:
    other = generate_company(seed=7)
    generated = {e.email for e in company.employees if e.persona is None}
    assert generated != {e.email for e in other.employees if e.persona is None}


def test_shape(company: Company) -> None:
    assert len(company.employees) == 300
    assert all(e.email.endswith("@tidewell.example") for e in company.employees)
    assert len({e.email for e in company.employees}) == 300
    assert all("/all-staff" in e.groups for e in company.employees)
    assert all(f"/departments/{e.department}" in e.groups for e in company.employees)
    no_manager = [e for e in company.employees if e.manager_sub is None]
    assert [e.title for e in no_manager] == ["Chief Executive Officer"]
    assert all(company.by_sub(e.manager_sub) for e in company.employees if e.manager_sub)
    assert 380 <= len(company.devices) <= 420
    assert any(not d.compliant for d in company.devices)
    assert all(company.by_sub(d.owner_sub) for d in company.devices)


def test_department_headcounts(company: Company) -> None:
    assert Counter(e.department for e in company.employees) == {
        "operations": 80,
        "warehouse": 70,
        "sales": 40,
        "executive": 40,
        "finance": 25,
        "it": 18,
        "hr": 15,
        "legal": 12,
    }


def test_every_membership_is_a_known_group(company: Company) -> None:
    known = company.group_paths()
    assert all(e.groups <= known for e in company.employees)


def test_personas(company: Company) -> None:
    rep = company.persona("rep.sales")
    assert rep.email == "rep.sales@tidewell.example"
    assert company.by_sub(rep.manager_sub) == company.persona("manager.sales")
    assert "/requestable/standard/crm-users" not in rep.groups  # the approval demo needs this
    assert "/requestable/standard/crm-users" in company.persona("manager.sales").groups
    assert "/roles/it-approvers" in company.persona("tech.it").groups
    assert "/privileged/it-admins" in company.persona("admin.it").groups
    assert "/roles/it-approvers" not in company.persona("admin.it").groups
    analyst = company.persona("analyst.finance")
    assert "/requestable/sensitive/finance-confidential" in analyst.groups
    intern = company.persona("intern.ops")
    assert not any(g.startswith(("/requestable/sensitive", "/privileged")) for g in intern.groups)
    ceo = company.by_sub(company.persona("exec.cfo").manager_sub)
    assert ceo is not None and ceo.manager_sub is None


def test_two_it_approvers_exist(company: Company) -> None:
    approvers = [e for e in company.employees if "/roles/it-approvers" in e.groups]
    assert len(approvers) == 2
    assert company.persona("tech.it") in approvers


def test_by_email_is_case_insensitive(company: Company) -> None:
    assert company.by_email("Intern.Ops@Tidewell.Example") == company.persona("intern.ops")
    assert company.by_email("nobody@tidewell.example") is None


def test_unknown_persona_raises(company: Company) -> None:
    with pytest.raises(KeyError):
        company.persona("ceo")
