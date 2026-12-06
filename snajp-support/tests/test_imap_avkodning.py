"""Ett mejl som brevläsaren inte kan avkoda stoppar inte mottagningen
(granskningen av P2 2026-12-05, fynd 4, prov test_03).

Svarsdomänen är en samlingsbrevlåda: vem som helst kan skicka dit. Före
rättningen kastade en okänd teckenkod i ämnet, avsändarnamnet eller texten
LookupError, hela hämtningen föll (`fetch_new` svarade `([], fel)`), ingenting
markerades läst och nästa varv började på samma mejl. Nu avkodas allt med
ersättning (okänd teckenkod faller tillbaka på utf-8 och sist latin-1), och ett
mejl som ändå inte går att läsa hoppas över, märks läst och räknas, medan resten
tas emot. Ingen brevlåda rörs: imaplib byts mot en påhittad.
"""

from __future__ import annotations

import pytest

from app.config import get_settings
from app.email_pipeline import svarsmottagning
from app.email_pipeline.connectors import imap
from app.storage.memory import MemoryStorage

A = "00000000-0000-4000-a000-00000005a001"
DOMAN = "utskick.test"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _mottagningen_pa(monkeypatch):
    for namn, varde in (
        ("SNAJP_AVSANDARDOMAN", DOMAN), ("SNAJP_SVAR_IMAP_HOST", "imap.svar.test"),
        ("SNAJP_SVAR_IMAP_USER", "svar"), ("SNAJP_SVAR_IMAP_PASSWORD", "x"), ("INBOX_POLL_SECONDS", "60"),
    ):
        monkeypatch.setenv(namn, varde)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class _Brevlada:
    """Det lilla av imaplib.IMAP4_SSL som `_fetch_sync` och `_mark_seen_sync` rör."""

    mejl: dict[int, bytes] = {}
    lasta: set[int] = set()

    def __init__(self, host, timeout=30):
        pass

    def login(self, user, password):
        return "OK", [b""]

    def select(self, folder):
        return "OK", [b"3"]

    def response(self, kod):
        return kod, [b"1"]

    def uid(self, kommando, *arg):
        if kommando == "search":
            olasta = sorted(u for u in self.mejl if u not in self.lasta)
            return "OK", [" ".join(str(u) for u in olasta).encode()]
        if kommando == "fetch":
            uid = int(arg[0])
            return "OK", [(b"%d (FLAGS () BODY[] {%d}" % (uid, len(self.mejl[uid])), self.mejl[uid]), b")"]
        if kommando == "store":
            type(self).lasta |= {int(u) for u in arg[0].split(",")}
            return "OK", [b""]
        raise AssertionError(kommando)

    def logout(self):
        return "BYE", [b""]


def test_okand_teckenkod_avkodas_med_ersattning():
    assert imap._decode_header("=?x-okand-teckenkod?Q?Hej?=") == "Hej"
    assert imap._decode_header("=?utf-8?B?w6RwcGxl?=") == "äpple"
    # Latin-1 som påstås vara utf-8 ger ersättningstecken, aldrig ett fel.
    assert "�" in imap._avkoda("blåbär".encode("latin-1"), "utf-8")
    assert imap._avkoda("blåbär".encode("utf-8"), "x-okand") == "blåbär"
    assert imap._avkoda("blåbär".encode("latin-1"), "x-okand") == "blåbär"
    import email as stdmejl

    text = stdmejl.message_from_bytes(
        b"Content-Type: text/plain; charset=x-okand-teckenkod\r\n\r\nHej d\xc3\xa5\r\n"
    )
    assert imap._extract_body_text(text).strip() == "Hej då"


async def _kund(storage: MemoryStorage) -> str:
    storage.tenants[A] = {"id": A, "slug": "exempelbolaget", "name": "Exempelbolaget AB", "active": True, "mejlval": "snajp_adress"}
    rad = await storage.spara_avsandare(A, {"adress": f"exempelbolaget@{DOMAN}", "slag": "snajp", "svarslage": "via_snajp"})
    await storage.satt_standardavsandare(A, rad["id"])
    prospekt = await storage.create_prospect(A, company_name="Verkstaden AB", contact_email="vd@verkstaden.test")
    trad = await storage.ensure_outreach_thread(A, prospect_id=prospekt["id"])
    return await storage.sakra_svarskod(A, trad["id"])


def _svar(kod: str) -> bytes:
    return (
        b"From: Vera <vd@verkstaden.test>\r\nTo: " + kod.encode() + b"@svar.utskick.test\r\n"
        b"Subject: Sv: En ide\r\nMessage-ID: <svar-1@verkstaden.test>\r\n\r\nHej, det later bra.\r\n"
    )


@pytest.mark.anyio
async def test_skrapmejl_med_okand_teckenkod_stoppar_inte_svaret(monkeypatch):
    storage = MemoryStorage()
    kod = await _kund(storage)
    _Brevlada.mejl = {
        1: (b"From: =?x-okand?Q?Skr=E4p?= <skrap@annan.test>\r\nTo: vemsomhelst@svar.utskick.test\r\n"
            b"Subject: =?x-okand-teckenkod?Q?Hej?=\r\nMessage-ID: <skrap@annan.test>\r\n"
            b"Content-Type: text/plain; charset=x-okand\r\n\r\nskr\xe4p\r\n"),
        2: _svar(kod),
    }
    _Brevlada.lasta = set()
    monkeypatch.setattr(imap.imaplib, "IMAP4_SSL", _Brevlada)

    utfall = await svarsmottagning.hamta(storage)

    assert utfall["error"] is None, utfall
    assert utfall["hamtade"] == 2 and utfall["svar"] == 1, utfall
    assert [e for e in storage.emails.values() if e["tenant_id"] == A], "svaret togs inte emot"
    assert _Brevlada.lasta == {1, 2}


@pytest.mark.anyio
async def test_ett_mejl_som_inte_gar_att_lasa_hoppas_over_marks_och_raknas(monkeypatch):
    storage = MemoryStorage()
    kod = await _kund(storage)
    _Brevlada.mejl = {1: b"From: a@annan.test\r\nSubject: trasigt\r\n\r\nx\r\n", 2: _svar(kod)}
    _Brevlada.lasta = set()
    monkeypatch.setattr(imap.imaplib, "IMAP4_SSL", _Brevlada)
    riktig = imap._extract_body_text

    def text(meddelande):
        if meddelande.get("Subject") == "trasigt":
            raise ValueError("går inte att läsa")
        return riktig(meddelande)

    monkeypatch.setattr(imap, "_extract_body_text", text)

    utfall = await svarsmottagning.hamta(storage)

    assert utfall["error"] is None and utfall["svar"] == 1, utfall
    assert utfall["olasbara"] == 1, utfall
    # Märkt läst, så att nästa varv inte börjar på samma mejl.
    assert _Brevlada.lasta == {1, 2}
    andra = await svarsmottagning.hamta(storage)
    assert andra["hamtade"] == 0 and andra["olasbara"] == 0
