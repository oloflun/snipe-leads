"""Ett långt avsändarnamn fäller varken sidan eller kön (granskningen av P2
2026-12-05, fynd 9, prov test_05 fall e).

`DomainCreate.from_name` hade inget tak. `avsandare.synka` skrev namnet i
`ss_avsandare.namn` (högst 120 tecken): ValueError som ingen fångade, GET
/api/mejl svarade 500, och sändaren köade om varje utskick med "Avsändaren
gick inte att läsa just nu" utan slut. Migration 186 fyllde samma kolumn ur
samma fält och hade fallit på en sådan rad.

Nu: taket i API:t (422), namnet klipps i synken och i migrationens
ifyllnad, migrationen för bara in en giltig svarsadress som vidare-adress, och
en köpost vars avsändare inte går att läsa stoppas efter ett tak med ett skäl
som syns, på båda språken.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.api.sending_domains_api import DomainCreate
from app.leads import avsandare, scheduler
from app.leads.send_provider import DryRunMailer
from app.storage.memory import MemoryStorage
from tests.leads.test_scheduler import TENANT, WITHIN_WINDOW_UTC, _seed

MIGRATION = Path(__file__).resolve().parents[3] / "db" / "migrations" / "20261205140000_186_avsandare.sql"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_domanens_avsandarnamn_har_ett_tak():
    DomainCreate(domain="bolaget.test", reply_to="svar@bolaget.test", from_name="x" * 120)
    with pytest.raises(ValidationError):
        DomainCreate(domain="bolaget.test", reply_to="svar@bolaget.test", from_name="x" * 121)


@pytest.mark.anyio
async def test_ett_for_langt_namn_pa_domanen_klipps_i_synken():
    storage = MemoryStorage()
    item_id, _, _ = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    storage.tenants[TENANT].update({"slug": "kund-ab12cd34", "mejlval": "egen_doman"})
    storage.__dict__["_sending_domains"] = {TENANT: {
        "status": "verified", "from_local_part": "hej", "sending_domain": "testbolaget.test",
        "from_name": "Testbolaget\n" * 20, "reply_to": "svar@testbolaget.test",
    }}
    val = await avsandare.valj(storage, TENANT)
    assert val.hinder is None and val.fran_adress == "hej@testbolaget.test"
    assert len(val.fran_namn) <= 120 and "\n" not in val.fran_namn


def test_migrationen_klipper_namnet_och_provar_svarsadressen():
    sql = MIGRATION.read_text(encoding="utf-8")
    ifyllnad = sql[sql.index("insert into public.ss_avsandare"):]
    ifyllnad = ifyllnad[: ifyllnad.index(";")]
    assert "left(" in ifyllnad and "120" in ifyllnad, "namnet klipps till kolumnens tak"
    assert "regexp_replace" in ifyllnad, "blanktecken viks ihop"
    # reply_to förs bara in som vidare_till när den är en adress; annars null.
    assert "case when" in ifyllnad and "~*" in ifyllnad and "320" in ifyllnad


@pytest.mark.anyio
async def test_en_avsandare_som_aldrig_gar_att_lasa_stoppar_posten_efter_ett_dygn(monkeypatch, tmp_path):
    """Taket räknas i tid, inte i varv (andra rättningsrundan 2026-12-06): förut
    stoppade 30 varv, ungefär en halvtimmes databasavbrott, en post för gott."""
    from datetime import timedelta

    storage = MemoryStorage()
    _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    storage.tenants[TENANT].update({"slug": "kund-ab12cd34", "mejlval": "snajp_adress"})
    await avsandare.sakra_snajp_adress(storage, TENANT)

    async def _trasig(*_a, **_k):
        raise RuntimeError("databasen svarar inte")

    monkeypatch.setattr(avsandare, "valj", _trasig)

    async def varv(nu):
        post = storage.send_queue[TENANT][-1]
        return await scheduler.process_due_item(storage, TENANT, post, DryRunMailer(tmp_path), now=nu)

    # Hundra varv inom en timme: posten står kvar och prövas igen.
    for minut in range(100):
        assert await varv(WITHIN_WINDOW_UTC + timedelta(seconds=36 * minut)) == "requeued"
    forsta = storage.send_queue[TENANT][-1]["gate_checks"]["avsandare_okand_sedan"]
    assert forsta == WITHIN_WINDOW_UTC.isoformat()
    # Strax före ett dygn: fortfarande kvar.
    nastan = WITHIN_WINDOW_UTC + timedelta(hours=scheduler.AVSANDARE_OKAND_TIMMAR) - timedelta(minutes=1)
    assert await varv(nastan) == "requeued"
    # Ett dygn efter det första misslyckade försöket: stoppad, med ett skäl som syns.
    assert await varv(WITHIN_WINDOW_UTC + timedelta(hours=scheduler.AVSANDARE_OKAND_TIMMAR)) == "blocked"
    post = storage.send_queue[TENANT][-1]
    assert post["status"] == "blocked"
    kontroll = post["gate_checks"]
    assert kontroll["send_guard_regel"] == "avsandare_okand"
    assert "stoppat" in kontroll["send_guard_skal"] and "stopped" in kontroll["send_guard_skal_en"]
    assert list(tmp_path.glob("*.eml")) == []
