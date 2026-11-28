"""The fictional company (Tidewell Logistics): people, groups and devices."""

from helpdesk.company.generate import generate_company
from helpdesk.company.model import Company, Device, Employee, Group

__all__ = ["Company", "Device", "Employee", "Group", "generate_company"]
