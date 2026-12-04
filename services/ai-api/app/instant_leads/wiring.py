from __future__ import annotations

from dataclasses import dataclass

from app.config import Settings
from app.instant_leads.repository import InstantLeadsRepository, PostgrestInstantLeads
from app.instant_leads.service import CallingMode
from app.outreach.wiring import build_dialer


@dataclass(frozen=True)
class InstantLeads:
    repo: InstantLeadsRepository
    # "off": new leads are not called here (calls wait). "test": the staging test double answers;
    # nobody is dialled. There is no live dialer for speed to lead yet.
    calling: CallingMode = "off"


def build_instant_leads(settings: Settings, rest_url: str, anon_key: str) -> InstantLeads:
    mode: CallingMode = "off" if build_dialer(settings) is None else "test"
    return InstantLeads(PostgrestInstantLeads(rest_url, anon_key), mode)
