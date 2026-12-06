"""Snajps svarsbrevlåda blir inget andra arkiv (orkestratörens beslut efter
granskningen av P2 2026-12-05).

Ett svar raderas ur brevlådan när det är sparat i databasen och kopian är
skickad; ett mejl som skickats vidare till kunden, eller som redan var sparat
(dublett), likaså. Det som inte kunde knytas eller inte kunde skickas vidare
står kvar, och gallras när det är äldre än 30 dagar. Databasen har sin egen
gallring.

Ingen brevlåda rörs: hämtningen, markeringen, raderingen och gallringen byts
ut, och IMAP-klienten är påhittad.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.email_pipeline import svarsmottagning
from app.email_pipeline.connectors import imap
from app.storage.memory import MemoryStorage
from tests.test_svarsmottagning import (  # noqa: F401 — fixturerna används
    SVARSDOMAN, _mejl, _mottagningen_pa, _Sandare, _tva_kunder, hanterade,
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_det_som_ar_sparat_och_skickat_raderas_resten_gallras_efter_30_dagar(hanterade, monkeypatch):
    storage, sandare = MemoryStorage(), _Sandare()
    a, _b = await _tva_kunder(storage)
    svar = _mejl([f"{a['kod']}@{SVARSDOMAN}"])
    svar.imap_uid = "21"
    igen = _mejl([f"{a['kod']}@{SVARSDOMAN}"], mid=svar.provider_message_id)
    igen.imap_uid = "22"
    okant = _mejl(["vem@annan.test"])
    okant.imap_uid = "23"
    raderade: list[list[str]] = []
    gallrade: list[int] = []

    async def hamta_nya(*_a, **_k):
        return [svar, igen, okant], None

    async def markera(*_a, uids=None, **_k):
        return None

    async def radera(host, user, password="", folder="INBOX", uids=None, **_):
        raderade.append(list(uids or []))
        return None

    async def gallra(host, user, password="", folder="INBOX", *, dagar, **_):
        gallrade.append(dagar)
        return 0, None

    monkeypatch.setattr(imap, "fetch_new", hamta_nya)
    monkeypatch.setattr(imap, "mark_seen", markera)
    monkeypatch.setattr(imap, "radera", radera)
    monkeypatch.setattr(imap, "gallra", gallra)

    utfall = await svarsmottagning.hamta(storage, provider=sandare)

    assert raderade == [["21", "22"]], "Svaret med kopia och dubletten raderas; det okända står kvar."
    assert gallrade == [svarsmottagning.GALLRING_DAGAR] and svarsmottagning.GALLRING_DAGAR == 30
    assert utfall["raderade"] == 2


@pytest.mark.anyio
async def test_ett_svar_vars_kopia_inte_gick_ut_star_kvar(hanterade, monkeypatch):
    storage = MemoryStorage()
    a, _b = await _tva_kunder(storage)
    svar = _mejl([f"{a['kod']}@{SVARSDOMAN}"])
    svar.imap_uid = "31"
    raderade: list[list[str]] = []

    class _Trasig:
        async def send(self, **_k):
            raise RuntimeError("sändaren svarar inte")

    async def hamta_nya(*_a, **_k):
        return [svar], None

    async def ingenting(*_a, **_k):
        return None

    async def radera(*_a, uids=None, **_k):
        raderade.append(list(uids or []))
        return None

    async def gallra(*_a, **_k):
        return 0, None

    monkeypatch.setattr(imap, "fetch_new", hamta_nya)
    monkeypatch.setattr(imap, "mark_seen", ingenting)
    monkeypatch.setattr(imap, "radera", radera)
    monkeypatch.setattr(imap, "gallra", gallra)

    await svarsmottagning.hamta(storage, provider=_Trasig())
    assert raderade == [] or raderade == [[]]


class _Klient:
    """IMAP4_SSL utan nät: minns anropen."""

    anrop: list = []

    def __init__(self, *_a, **_k):
        type(self).anrop = []

    def login(self, *_a):
        type(self).anrop.append(("login",))

    def select(self, folder):
        type(self).anrop.append(("select", folder))
        return "OK", [b"3"]

    def uid(self, kommando, *argument):
        type(self).anrop.append(("uid", kommando, *argument))
        if kommando == "search":
            return "OK", [b"4 5"]
        return "OK", [b""]

    def expunge(self):
        type(self).anrop.append(("expunge",))
        return "OK", [b""]

    def logout(self):
        pass


def test_raderingen_flaggar_och_rensar(monkeypatch):
    monkeypatch.setattr(imap.imaplib, "IMAP4_SSL", _Klient)
    imap._radera_sync("imap.svar.test", "svar", "x", "INBOX", ["21", "22"])
    assert ("uid", "store", "21,22", "+FLAGS", "\Deleted") in _Klient.anrop
    assert _Klient.anrop[-1] == ("expunge",)


def test_gallringen_tar_det_som_ar_aldre_an_gransen(monkeypatch):
    monkeypatch.setattr(imap.imaplib, "IMAP4_SSL", _Klient)
    antal = imap._gallra_sync("imap.svar.test", "svar", "x", "INBOX", dagar=30)
    grans = (date.today() - timedelta(days=30)).strftime("%d-%b-%Y")
    # Bara lästa mejl (andra rättningsrundan 2026-12-06): ett oläst har Snajp
    # aldrig prövat, och det raderas aldrig.
    assert ("uid", "search", None, "SEEN", "BEFORE", grans) in _Klient.anrop
    assert ("uid", "store", "4,5", "+FLAGS", "\Deleted") in _Klient.anrop
    assert antal == 2


# -- Andra rättningsrundan (2026-12-06): gallringen tar aldrig ett oprövat mejl ------------------------
#
# Gallringen sökte BEFORE, inte SEEN BEFORE, och kördes efter varje varv. Ett
# varv hämtar högst MAX_MESSAGES_PER_SYNC olästa: hade mottagningen varit av i
# mer än 30 dagar, eller låg fler olästa än ett varvs tak, raderades riktiga
# svar innan de prövats (granskarens prov2 test_03). Nu gallras bara lästa
# mejl, och bara efter ett varv som tömt brevlådan på olästa. Ett mejl som
# skickats vidare men aldrig sparats, och Snajps egen kopia som kommit
# tillbaka, raderas inte direkt: de står lästa och gallras efter 30 dagar.


def _byt_ut(monkeypatch, mejlen, *, aterstar=0):
    anrop = {"radera": [], "gallra": []}

    async def hamta_nya(*_a, tillstand=None, **_k):
        if tillstand is not None:
            tillstand["aterstar"] = aterstar
        return list(mejlen), None

    async def markera(*_a, **_k):
        return None

    async def radera(host, user, password="", folder="INBOX", uids=None, **_):
        anrop["radera"].append(list(uids or []))
        return None

    async def gallra(host, user, password="", folder="INBOX", *, dagar, **_):
        anrop["gallra"].append(dagar)
        return 0, None

    monkeypatch.setattr(imap, "fetch_new", hamta_nya)
    monkeypatch.setattr(imap, "mark_seen", markera)
    monkeypatch.setattr(imap, "radera", radera)
    monkeypatch.setattr(imap, "gallra", gallra)
    return anrop


@pytest.mark.anyio
async def test_gallringen_vantar_tills_inga_olasta_aterstar(_mottagningen_pa, monkeypatch):
    anrop = _byt_ut(monkeypatch, [], aterstar=3)
    utfall = await svarsmottagning.hamta(MemoryStorage())
    assert anrop["gallra"] == [] and utfall["gallrade"] == 0
    anrop = _byt_ut(monkeypatch, [], aterstar=0)
    await svarsmottagning.hamta(MemoryStorage())
    assert anrop["gallra"] == [svarsmottagning.GALLRING_DAGAR]


@pytest.mark.anyio
async def test_bara_sparat_och_kopierat_eller_dublett_raderas_direkt(_mottagningen_pa, monkeypatch):
    utfall_per_uid = {
        "41": {"slag": "vidare", "tenant_id": "a", "thread_id": None, "vidare": True},
        "42": {"slag": "slinga", "tenant_id": None, "thread_id": None, "vidare": False},
        "43": {"slag": "svar", "tenant_id": "a", "thread_id": "t", "vidare": True},
        "44": {"slag": "dublett", "tenant_id": "a", "thread_id": "t", "vidare": False},
        "45": {"slag": "svar", "tenant_id": "a", "thread_id": "t", "vidare": False},
    }
    mejlen = []
    for uid in utfall_per_uid:
        m = _mejl(["vem@annan.test"])
        m.imap_uid = uid
        mejlen.append(m)

    async def ta_emot(_storage, mejl, **_k):
        return utfall_per_uid[mejl.imap_uid]

    monkeypatch.setattr(svarsmottagning, "ta_emot", ta_emot)
    anrop = _byt_ut(monkeypatch, mejlen)
    await svarsmottagning.hamta(MemoryStorage())
    assert anrop["radera"] == [["43", "44"]]
