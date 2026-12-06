"""INV-AVS-001: ett utskick för en kund går aldrig från plattformens adress.

Bestämt i planen 2026-12-04 (docs/plan-buddy/00-INSTRUKTION.md § Bestämt):
"Ett utskick för en kund går aldrig från plattformens adress (SMTP_FROM)."
Serventus leadsmejl gick 2026-12-04 från Snajps adress, och svaren gick inte
att knyta till kunden.

Invarianten har fyra delar:

1. Sändaren (`scheduler._process_due_item`) lämnar alltid `from_email` till
   `provider.send`, och adressen är kundens egen avsändare ur
   app/leads/avsandare.py.
2. Finns ingen avsändare skickas ingenting. Det gäller också när
   plattformens adress är satt: den är aldrig en reserv.
3. Varje riktig sändare tar `from_email`, `from_name` och `reply_to`, och en
   sändare som levererar men inte tar avsändare får aldrig ett kundutskick.
4. Sändarens och provmejlets källa nämner varken `smtp_from` eller sändarens
   egen standardadress, och avsändardomänens namn står inte i koden.
"""

from __future__ import annotations

import inspect
import re
from pathlib import Path

import pytest

from app.config import get_settings
from app.leads import scheduler
from app.leads.send_provider import DryRunMailer, LoggingSendProvider, ResendMailer, SmtpMailer
from app.storage.memory import MemoryStorage
from tests.leads.test_scheduler import TENANT, WITHIN_WINDOW_UTC, _seed

APP = Path(__file__).resolve().parents[2] / "app"
PLATTFORMEN = "plattformen@plattform.test"


@pytest.fixture
def anyio_backend():
    return "asyncio"


class _Sandare:
    """Tar allt en riktig sändare tar och minns vad den fick."""

    levererar = False
    avsandare = PLATTFORMEN

    def __init__(self) -> None:
        self.skickat: list[dict] = []

    async def send(self, *, to, subject, body, html=None, from_email=None, from_name=None, reply_to=None, **mer):
        self.skickat.append({"to": to, "from_email": from_email, "from_name": from_name, "reply_to": reply_to})
        return "lev_1"


def _kund(storage: MemoryStorage, *, mejlval):
    item_id, thread_id, message_id = _seed(storage, scheduled_at=WITHIN_WINDOW_UTC)
    storage.tenants[TENANT].update({"slug": "kund-ab12cd34", "mejlval": mejlval})
    return {"id": item_id, "thread_id": thread_id}, message_id


@pytest.mark.anyio
async def test_utskicket_bar_kundens_avsandare_och_aldrig_plattformens(monkeypatch):
    monkeypatch.setenv("SMTP_FROM", PLATTFORMEN)
    get_settings.cache_clear()
    storage, sandare = MemoryStorage(), _Sandare()
    post, message_id = _kund(storage, mejlval="snajp_adress")
    from app.leads import avsandare

    rad = await avsandare.sakra_snajp_adress(storage, TENANT)
    await storage.andra_avsandare(TENANT, rad["id"], {"vidare_till": "vd@testbolaget.test"})
    assert await scheduler.process_due_item(storage, TENANT, post, sandare, now=WITHIN_WINDOW_UTC) == "sent"
    (mejl,) = sandare.skickat
    assert mejl["from_email"] == "kund-ab12cd34@utskick.test" and mejl["from_email"] != PLATTFORMEN
    assert mejl["from_name"] == "Testbolaget AB" and mejl["reply_to"] == "vd@testbolaget.test"
    # Avsändaren och leverantörens id sparas på meddelandet (spårbarheten, planens rad 9).
    sparat = next(m for m in storage.outreach_messages[TENANT] if m["id"] == message_id)
    assert sparat["fran_adress"] == "kund-ab12cd34@utskick.test" and sparat["fran_namn"] == "Testbolaget AB"
    assert sparat["svar_till"] == "vd@testbolaget.test" and sparat["leverantor_id"] == "lev_1"


@pytest.mark.anyio
@pytest.mark.parametrize("mejlval,doman", [(None, "utskick.test"), ("snajp_adress", ""), ("egen_doman", ""), ("inkorg", "")])
async def test_utan_avsandare_gar_ingenting_ut_fast_plattformens_adress_finns(monkeypatch, mejlval, doman):
    monkeypatch.setenv("SMTP_FROM", PLATTFORMEN)
    monkeypatch.setenv("SNAJP_AVSANDARDOMAN", doman)
    get_settings.cache_clear()
    storage, sandare = MemoryStorage(), _Sandare()
    post, _ = _kund(storage, mejlval=mejlval)
    if mejlval == "inkorg":
        # En inkorg på en domän leverantören inte får skicka från.
        await storage.upsert_mailbox(TENANT, provider="imap", address="salj@kund.test", syfte="leads")
    utfall = await scheduler.process_due_item(storage, TENANT, post, sandare, now=WITHIN_WINDOW_UTC)
    assert utfall != "sent" and sandare.skickat == []
    regel = storage.send_queue[TENANT][-1]["gate_checks"]["send_guard_regel"]
    assert regel == ("mejlval" if mejlval is None else "avsandare")


@pytest.mark.parametrize("sandare", [ResendMailer, SmtpMailer, DryRunMailer, LoggingSendProvider])
def test_varje_riktig_sandare_tar_avsandaren(sandare):
    parametrar = inspect.signature(sandare.send).parameters
    assert {"from_email", "from_name", "reply_to"} <= set(parametrar), sandare.__name__


@pytest.mark.anyio
async def test_en_levererande_sandare_utan_avsandare_far_inget_kundutskick():
    class Smal:
        levererar = True

        def __init__(self) -> None:
            self.skickat: list = []

        async def send(self, *, to, subject, body):
            self.skickat.append(to)

    storage, sandare = MemoryStorage(), Smal()
    post, _ = _kund(storage, mejlval="snajp_adress")
    from app.leads import avsandare

    rad = await avsandare.sakra_snajp_adress(storage, TENANT)
    await storage.andra_avsandare(TENANT, rad["id"], {"vidare_till": "vd@testbolaget.test"})
    with pytest.raises(RuntimeError, match="aldrig från plattformens adress"):
        await scheduler._process_due_item(storage, TENANT, post, sandare, now=WITHIN_WINDOW_UTC)
    assert sandare.skickat == []


def test_sandarens_kalla_har_ingen_reserv_och_domanen_star_inte_i_koden():
    for fil in ("leads/scheduler.py", "leads/provmejl.py"):
        kalla = (APP / fil).read_text(encoding="utf-8")
        assert "smtp_from" not in kalla, f"{fil} läser plattformens adress"
        assert not re.search(r'getattr\(provider,\s*"avsandare', kalla), f"{fil} faller tillbaka på sändarens standard"
    # Avsändardomänens namn läses ur miljön. Förslagen i planen får aldrig stå i koden.
    for fil in APP.rglob("*.py"):
        kalla = fil.read_text(encoding="utf-8").lower()
        for namn in ("snajpmail.se", "viasnajp.se"):
            assert namn not in kalla, f"{fil.relative_to(APP)} hårdkodar avsändardomänen {namn}"


# -- Del 5: avsandare.py godkänner aldrig plattformens domän (granskningen av P2 2026-12-05) --------
#
# En kopplad inkorg går att koppla med vilken adress som helst som en IMAP-server släpper in. Före
# rättningen godkände `skickar_fran` plattformens domän och avsändardomänen för varje kund, så en
# inkorg på dem blev From. Plattformens adress får bara läsas i `reserverade_domaner`, som utesluter
# den. En ny funktion i avsandare.py som läser `smtp_from` eller `smtp_user` fäller testet.

TILLATNA_LASARE = {"reserverade_domaner"}


def _funktioner_som_laser_plattformens_adress(kalla: str) -> set[str]:
    import ast

    def laser(nod) -> bool:
        for under in ast.walk(nod):
            namn = under.attr if isinstance(under, ast.Attribute) else under.value if isinstance(under, ast.Constant) else None
            if isinstance(namn, str) and namn.lower() in ("smtp_from", "smtp_user"):
                return True
        return False

    ut: set[str] = set()
    for nod in ast.walk(ast.parse(kalla)):
        if isinstance(nod, (ast.FunctionDef, ast.AsyncFunctionDef)) and laser(nod):
            ut.add(nod.name)
    # Läsning på modulnivå räknas som en egen väg (en docstring är ingen läsning).
    for nod in ast.parse(kalla).body:
        if isinstance(nod, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(nod, ast.Expr) and isinstance(nod.value, ast.Constant):
            continue
        if laser(nod):
            ut.add("<modulnivå>")
    return ut


def test_avsandare_laser_plattformens_adress_bara_for_att_utesluta_den():
    kalla = (APP / "leads" / "avsandare.py").read_text(encoding="utf-8")
    assert _funktioner_som_laser_plattformens_adress(kalla) == TILLATNA_LASARE


@pytest.mark.parametrize(
    "planterad",
    [
        'def godkanda():\n    return {get_settings().smtp_from.split("@")[1]}\n',
        'async def fran(rad):\n    s = get_settings()\n    return s.smtp_user\n',
        'PLATTFORMEN = get_settings().smtp_from\n',
        'def f():\n    return getattr(get_settings(), "smtp_from")\n',
    ],
)
def test_en_planterad_vag_som_laser_plattformens_adress_fangas(planterad):
    kalla = (APP / "leads" / "avsandare.py").read_text(encoding="utf-8") + "\n\n" + planterad
    assert _funktioner_som_laser_plattformens_adress(kalla) != TILLATNA_LASARE


@pytest.mark.anyio
@pytest.mark.parametrize("slag", ["inkorg", "egen"])
async def test_en_rad_pa_plattformens_doman_skickar_aldrig_fran_den(monkeypatch, slag):
    monkeypatch.setenv("SMTP_FROM", f"Snajp <{PLATTFORMEN}>")
    get_settings.cache_clear()
    from app.leads import avsandare

    rad = {"slag": slag, "adress": PLATTFORMEN}
    # Också när någon lagt plattformens domän bland kundens: den räknas aldrig.
    assert avsandare.skickar_fran(rad, {"plattform.test"}, None) is None
    assert "plattform.test" in avsandare.reserverade_domaner()
    assert avsandare.ar_reserverad(PLATTFORMEN) and avsandare.ar_reserverad("x@svar.utskick.test")
