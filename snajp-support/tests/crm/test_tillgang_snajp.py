"""Snajps egen arbetsyta når alltid CRM:et (Anton 2026-12-04)."""

import pytest

from app.config import SNAJP_TENANT_ID
from app.crm import tillgang
from app.storage.memory import MemoryStorage


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_snajps_egen_arbetsyta_har_alltid_crm():
    storage = MemoryStorage()
    storage._crm_tillgang = {SNAJP_TENANT_ID: {"addons": [], "trial_slut": None}}
    tillgang.nollstall()
    assert await tillgang.har_tillgang(storage, SNAJP_TENANT_ID) is True


@pytest.mark.anyio
async def test_en_kund_utan_tillagg_och_provperiod_har_inte_crm():
    storage = MemoryStorage()
    annan = "00000000-0000-4000-a000-0000000000aa"
    storage._crm_tillgang = {annan: {"addons": [], "trial_slut": None}}
    tillgang.nollstall()
    assert await tillgang.har_tillgang(storage, annan) is False
