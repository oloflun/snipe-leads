"""Kontrollera på en verifierad domän byter inte avsändare (granskningen av P2
2026-12-05, fynd 8, prov test_05 fall d).

`verify_domain` satte alltid status `pending`. `avsandare.synka` tog då bort
kundens rad av slaget egen, och utskicken bytte From till Snajp-adressen tills
leverantören hörde av sig. Nu läses domänen hos leverantören efter
kontrollen: en verifierad domän behåller sin avsändare tills leverantören säger
att den inte längre gäller (`failed`, `temporary_failure`), och `pending` gäller
bara en domän som aldrig varit verifierad. DNS-posterna uppdateras ur svaret.
Leverantören är påhittad: inget nät.
"""

from __future__ import annotations

import pytest

from app import sending_domains
from app.config import get_settings
from app.leads import avsandare
from app.storage.memory import MemoryStorage

KUND = "00000000-0000-4000-a000-0000000d0a01"
POSTER = [{"record": "SPF", "name": "send", "type": "TXT", "value": "v=spf1 include:amazonses.com ~all", "status": "verified"}]


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _miljo(monkeypatch):
    monkeypatch.setenv("SNAJP_AVSANDARDOMAN", "utskick.test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _leverantor(monkeypatch, svar: dict | Exception):
    anrop: list[tuple[str, str]] = []

    async def _request(method, path, **kw):
        anrop.append((method, path))
        if method == "GET":
            if isinstance(svar, Exception):
                raise svar
            return svar
        return {"object": "domain", "id": "d1"}

    monkeypatch.setattr(sending_domains, "_request", _request)
    return anrop


async def _kund(status: str) -> MemoryStorage:
    storage = MemoryStorage()
    storage.tenants[KUND] = {"id": KUND, "slug": "exempelbolaget", "name": "Exempelbolaget AB", "active": True, "mejlval": "egen_doman"}
    storage.__dict__.setdefault("_sending_domains", {})[KUND] = {
        "tenant_id": KUND, "resend_domain_id": "d1", "sending_domain": "exempelbolaget.test", "from_local_part": "hej",
        "from_name": "Exempelbolaget", "reply_to": "svar@exempelbolaget.test", "status": status, "dns_records": [],
    }
    return storage


@pytest.mark.anyio
@pytest.mark.parametrize("hos_leverantoren", ["pending", "verified", "not_started"])
async def test_en_verifierad_doman_behaller_avsandaren(monkeypatch, hos_leverantoren):
    anrop = _leverantor(monkeypatch, {"id": "d1", "status": hos_leverantoren, "records": POSTER})
    storage = await _kund("verified")
    fore = await avsandare.valj(storage, KUND)
    assert fore.fran_adress == "hej@exempelbolaget.test"

    cfg = await sending_domains.verify_domain(storage, KUND)

    assert anrop == [("POST", "/domains/d1/verify"), ("GET", "/domains/d1")]
    assert cfg["status"] == "verified"
    assert cfg["dns_records"] == POSTER
    assert (await avsandare.valj(storage, KUND)).fran_adress == fore.fran_adress


@pytest.mark.anyio
@pytest.mark.parametrize("hos_leverantoren", ["failed", "temporary_failure"])
async def test_leverantoren_sager_att_domanen_inte_galler(monkeypatch, hos_leverantoren):
    _leverantor(monkeypatch, {"id": "d1", "status": hos_leverantoren, "records": POSTER})
    storage = await _kund("verified")
    cfg = await sending_domains.verify_domain(storage, KUND)
    assert cfg["status"] == hos_leverantoren


@pytest.mark.anyio
async def test_en_doman_som_aldrig_varit_verifierad_blir_pending_med_nya_poster(monkeypatch):
    _leverantor(monkeypatch, {"id": "d1", "status": "pending", "records": POSTER})
    storage = await _kund("not_started")
    cfg = await sending_domains.verify_domain(storage, KUND)
    assert cfg["status"] == "pending" and cfg["dns_records"] == POSTER


@pytest.mark.anyio
async def test_en_doman_som_blir_verifierad_vid_kontrollen(monkeypatch):
    _leverantor(monkeypatch, {"id": "d1", "status": "verified", "records": POSTER})
    storage = await _kund("pending")
    cfg = await sending_domains.verify_domain(storage, KUND)
    assert cfg["status"] == "verified"


@pytest.mark.anyio
async def test_utan_svar_fran_leverantoren_ror_kontrollen_inte_en_verifierad_doman(monkeypatch):
    _leverantor(monkeypatch, RuntimeError("Resend svarar inte"))
    storage = await _kund("verified")
    cfg = await sending_domains.verify_domain(storage, KUND)
    assert cfg["status"] == "verified"
    ny = await _kund("not_started")
    assert (await sending_domains.verify_domain(ny, KUND))["status"] == "pending"
