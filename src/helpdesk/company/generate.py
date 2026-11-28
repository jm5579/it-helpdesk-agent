"""Generate the fictional company deterministically from seed/company.yaml."""

import random
import re
import string
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from uuid import NAMESPACE_URL, uuid5

import yaml
from faker import Faker

from helpdesk.company.model import Company, Device, Employee, Group

LAPTOPS = (
    ("Dell Latitude 7450", "Windows 11 24H2"),
    ("Lenovo ThinkPad T14 Gen 5", "Windows 11 24H2"),
    ("Apple MacBook Air 13-inch", "macOS 15"),
)
PHONES = (("Apple iPhone 16", "iOS 18"), ("Samsung Galaxy S25", "Android 15"))
PEOPLE_PER_LEAD = 12


@dataclass
class _Draft:
    email: str
    name: str
    title: str
    department: str
    manager_email: str | None
    groups: set[str] = field(default_factory=set)
    persona: str | None = None


def _sub(email: str) -> str:
    return str(uuid5(NAMESPACE_URL, email))


def _slug(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


@lru_cache(maxsize=4)
def generate_company(config: Path = Path("seed/company.yaml"), *, seed: int = 42) -> Company:
    spec: dict[str, Any] = yaml.safe_load(config.read_text(encoding="utf-8"))
    domain: str = spec["domain"]
    reference = datetime.fromisoformat(spec["reference_date"]).replace(tzinfo=UTC)
    departments: dict[str, dict[str, Any]] = spec["departments"]
    personas: dict[str, dict[str, Any]] = spec["personas"]

    rng = random.Random(seed)  # noqa: S311 - demo data, not security
    fake = Faker("en_US")
    fake.seed_instance(seed)
    used = {f"{key}@{domain}" for key in personas}

    def new_email(name: str) -> str:
        first, _, last = name.partition(" ")
        base = f"{_slug(first)}.{_slug(last)}"
        email, n = f"{base}@{domain}", 2
        while email in used:
            email, n = f"{base}{n}@{domain}", n + 1
        used.add(email)
        return email

    def generated(department: str, title: str, manager: str | None) -> _Draft:
        name = f"{fake.first_name()} {fake.last_name()}"
        return _Draft(new_email(name), name, title, department, manager)

    ceo = generated("executive", departments["executive"]["head_title"], None)
    heads: dict[str, _Draft] = {"executive": ceo}
    for dept, d in departments.items():
        if dept != "executive":
            heads[dept] = generated(dept, d["head_title"], ceo.email)

    persona_drafts = {
        key: _Draft(f"{key}@{domain}", p["name"], p["title"], p["department"], None, persona=key)
        for key, p in personas.items()
    }
    for key, p in personas.items():
        manager = p["manager"]
        if manager == "head":
            persona_drafts[key].manager_email = heads[p["department"]].email
        elif manager == "ceo":
            persona_drafts[key].manager_email = ceo.email
        else:
            persona_drafts[key].manager_email = persona_drafts[manager].email
        persona_drafts[key].groups.update(p["groups"])

    staff: list[_Draft] = []
    for dept, d in departments.items():
        fixed = 1 + sum(1 for p in personas.values() if p["department"] == dept)
        lead_count = (d["headcount"] - 1) // PEOPLE_PER_LEAD if "lead_title" in d else 0
        leads = [generated(dept, d["lead_title"], heads[dept].email) for _ in range(lead_count)]
        bosses = leads or [heads[dept]]
        for i in range(d["headcount"] - fixed - lead_count):
            boss = bosses[i % len(bosses)]
            staff.append(generated(dept, rng.choice(d["titles"]), boss.email))
        staff.extend(leads)

    generated_people = [ceo, *(heads[d] for d in departments if d != "executive"), *staff]
    for person in [*generated_people, *persona_drafts.values()]:
        person.groups.update({"/all-staff", f"/departments/{person.department}"})
    for path, rule in spec["memberships"].items():
        depts = rule.get("departments")
        for person in generated_people:
            if (depts is None or person.department in depts) and rng.random() < rule.get(
                "share", 0.0
            ):
                person.groups.add(path)
        for dept in rule.get("heads", []):
            heads[dept].groups.add(path)

    drafts = [*generated_people, *persona_drafts.values()]
    employees = tuple(
        Employee(
            sub=_sub(p.email),
            email=p.email,
            name=p.name,
            title=p.title,
            department=p.department,
            manager_sub=_sub(p.manager_email) if p.manager_email else None,
            groups=frozenset(p.groups),
            persona=p.persona,
        )
        for p in drafts
    )
    return Company(
        employees=employees,
        groups=tuple(Group(g["path"], g["description"]) for g in spec["groups"]),
        devices=_devices(employees, rng, reference),
    )


def _devices(
    employees: tuple[Employee, ...], rng: random.Random, reference: datetime
) -> tuple[Device, ...]:
    devices: list[Device] = []

    def add(owner: Employee, kind: Literal["laptop", "phone"], model: str, os: str) -> None:
        devices.append(
            Device(
                id=f"DEV-{len(devices) + 1:05d}",
                owner_sub=owner.sub,
                kind=kind,
                model=model,
                serial="".join(rng.choices(string.ascii_uppercase + string.digits, k=10)),
                os=os,
                compliant=rng.random() > 0.1,
                last_check_in=reference - timedelta(hours=rng.randint(1, 24 * 21)),
            )
        )

    for e in employees:
        add(e, "laptop", *rng.choice(LAPTOPS))
        if rng.random() < 1 / 3:
            add(e, "phone", *rng.choice(PHONES))
    return tuple(devices)
