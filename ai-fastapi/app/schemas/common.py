"""Shared enums and base schemas used across multiple domains."""

from enum import Enum


class UsageCategory(str, Enum):
    GAMING = "Gaming"
    DESIGN_EDITING = "Design&Editing"
    PROGRAMMING = "Programming"
    OFFICE_WORK = "OfficeWork"
