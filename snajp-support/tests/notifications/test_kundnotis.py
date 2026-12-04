"""Notisvägen till kundens användare (planen 2026-12-04, del B).

Frågorna testerna svarar på:

  1. Får rätt användare mejlet? (alla medlemmar, var och en efter sin rad;
     saknad rad ger standarden; en med notisen av får inget)
  2. Kan den spamma? (ett mejl per användare, händelse och objekt; taket per
     timme samlar resten i ett mejl)
  3. Kan den läcka? (mejlet bär aldrig ärendets text)
  4. Blir notisen ett ärende om den hamnar i en kopplad inkorg?
  5. Säger Python och webben samma sak om standarden?

Ingen rad här når nätet: sändvägen är en ersättare som sparar mejlen.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.email_pipeline.processor import ar_snajp_notis
from app.notifications import kundnotis
from app.notifications.kundnotis import (
    AMNESMARKOR,
    NOTISHEADER,
    STANDARD_EPOST,
    STANDARD_HANDELSER,
    TAK_PER_TIMME,
    bygg_notis,
    skicka_kundnotis,
)
from app.storage.memory import MemoryStorage

ROT = Path(__file__).resolve().parents[3]
T = "00000000-0000-0000-0000-0000000000b1"


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Fangare:
    """Sändväg som sparar mejlen. Tar emot headers som Resend och SMTP."""

    levererar = False

    def __init__(self, fel: bool = False) -> None:
        self.mejl: list[dict] = []
        self.fel = fel

    async def send(self, *, to: str, subject: str, body: str, html: str | None = None, headers: dict | None = None, **_):
        if self.fel:
            raise RuntimeError("sändvägen är nere")
        self.mejl.append({"to": to, "subject": subject, "body": body, "headers": headers or {}})


def _lagring(*mottagare: dict) -> MemoryStorage:
    s = MemoryStorage()
    s.notismottagare[T] = list(mottagare)
    return s


def _anv(nr: int, *, pa: bool | None = None, events: list[str] | None = None, locale: str = "sv-SE") -> dict:
    return {"user_id": f"00000000-0000-0000-0000-00000000000{nr}", "email": f"anv{nr}@kund.test",
            "locale": locale, "email_enabled": pa, "events": events}


@pytest.mark.anyio
async def test_varje_anvandare_efter_sin_rad_och_saknad_rad_ger_standarden():
    s = _lagring(
        _anv(1),                                     # aldrig svarat: standarden, på
        _anv(2, pa=True, events=["lead"]),           # eskalering av
        _anv(3, pa=False, events=["escalation"]),    # huvudströmbrytaren av
        _anv(4, pa=True, events=["escalation"]),     # eskalering på
    )
    sand = Fangare()
    antal = await skicka_kundnotis(s, T, handelse="escalation", objekt="mejl-1", vag="/dashboard/support/arenden?arende=mejl-1", provider=sand)
    assert antal == 2
    assert sorted(m["to"] for m in sand.mejl) == ["anv1@kund.test", "anv4@kund.test"]


@pytest.mark.anyio
async def test_samma_objekt_ger_ett_mejl_ocksa_efter_en_omstart():
    s = _lagring(_anv(1))
    sand = Fangare()
    assert await skicka_kundnotis(s, T, handelse="escalation", objekt="mejl-1", provider=sand) == 1
    # Spärren ligger i lagret, inte i processen: en ny sändväg (en omstart) mejlar inte igen.
    assert await skicka_kundnotis(s, T, handelse="escalation", objekt="mejl-1", provider=Fangare()) == 0
    # En annan händelse om samma objekt är ett eget mejl.
    assert await skicka_kundnotis(s, T, handelse="account_mail", objekt="mejl-1", provider=sand) == 1
    assert len(sand.mejl) == 2


@pytest.mark.anyio
async def test_taket_samlar_resten_i_ett_mejl_och_sedan_ar_det_tyst():
    s = _lagring(_anv(1))
    sand = Fangare()
    for nr in range(TAK_PER_TIMME + 3):
        await skicka_kundnotis(s, T, handelse="escalation", objekt=f"mejl-{nr}", provider=sand)
    assert len(sand.mejl) == TAK_PER_TIMME + 1
    samlat = sand.mejl[-1]
    assert "Fler saker väntar" in samlat["subject"]
    assert [r["utfall"] for r in s.notis_utskick][-2:] == ["tyst", "tyst"]


@pytest.mark.anyio
async def test_ett_fallet_utskick_slapper_bokningen_sa_att_nasta_forsok_gar_fram():
    s = _lagring(_anv(1))
    assert await skicka_kundnotis(s, T, handelse="escalation", objekt="mejl-1", provider=Fangare(fel=True)) == 0
    assert s.notis_utskick == []
    assert await skicka_kundnotis(s, T, handelse="escalation", objekt="mejl-1", provider=Fangare()) == 1


@pytest.mark.anyio
async def test_spegeln_mejlar_inte_produktionens_anvandare():
    s = _lagring(_anv(1))

    async def spegel():
        return {"environment": "development", "lage": "envags"}

    s.spegel_info = spegel  # type: ignore[method-assign]
    sand = Fangare()
    assert await skicka_kundnotis(s, T, handelse="escalation", objekt="mejl-1", provider=sand) == 0
    assert sand.mejl == []


@pytest.mark.anyio
async def test_okand_handelse_och_trasig_lagring_fäller_ingenting():
    s = _lagring(_anv(1))
    assert await skicka_kundnotis(s, T, handelse="okand", objekt="x", provider=Fangare()) == 0

    async def trasig(_tenant):
        raise RuntimeError("databasen svarar inte")

    s.list_notismottagare = trasig  # type: ignore[method-assign]
    assert await skicka_kundnotis(s, T, handelse="escalation", objekt="x", provider=Fangare()) == 0


@pytest.mark.anyio
async def test_mejlet_bar_markningen_och_aldrig_arendets_text():
    s = _lagring(_anv(1), _anv(2, locale="en-GB"))
    sand = Fangare()
    await skicka_kundnotis(s, T, handelse="account_mail", objekt="mejl-9", vag="/dashboard/support/arenden?arende=mejl-9", provider=sand)
    sv, en = sorted(sand.mejl, key=lambda m: m["to"])
    for m in (sv, en):
        assert m["subject"].startswith(AMNESMARKOR)
        assert m["headers"]["Auto-Submitted"] == "auto-generated"
        assert m["headers"][NOTISHEADER] == "account_mail"
        assert ar_snajp_notis(m["subject"], m["body"])
    assert "Det här mejlet kommer från Snajp." in sv["body"] and "Att hantera" in sv["body"]
    assert "This email comes from Snajp." in en["body"] and "To handle" in en["body"]
    # Mejlet byggs utan uppgifter om ärendet: signaturen har ingen plats för kundens text.
    import inspect

    assert set(inspect.signature(bygg_notis).parameters) == {"handelse", "sprak", "lank", "installningar", "samlat"}


@pytest.mark.anyio
async def test_torrkorningen_utan_headers_fungerar():
    """DryRunMailer och LoggingSendProvider tar inga headers: notisen går ändå."""

    class UtanHeaders:
        levererar = False

        def __init__(self):
            self.mejl = []

        async def send(self, *, to: str, subject: str, body: str, html: str | None = None):
            self.mejl.append(to)

    s = _lagring(_anv(1))
    sand = UtanHeaders()
    assert await skicka_kundnotis(s, T, handelse="lead", objekt="trad-1", provider=sand) == 1


def test_ar_snajp_notis_kanner_igen_headern_texten_och_inte_en_kund():
    assert ar_snajp_notis("Hej", "vanlig text", {NOTISHEADER: "escalation"})
    assert ar_snajp_notis("Hej", "vanlig text", {NOTISHEADER.lower(): "1"})
    notis = bygg_notis("escalation", "sv")
    assert ar_snajp_notis(notis.amne, notis.text)
    # En kund som skriver [Snajp] i ämnet utan vår avsändarrad får ett svar.
    assert not ar_snajp_notis("[Snajp] fråga om min order", "Hej, var är mitt paket?")
    assert not ar_snajp_notis("Fråga", "Det här mejlet kommer från Snajp.")


def _ts_lista(text: str, monster: str) -> list[str]:
    traff = re.search(monster, text, re.S)
    assert traff, monster
    return re.findall(r'"(\w+)"', traff.group(1))


def test_standarden_ar_densamma_i_python_och_lib_notiser_ts():
    """Webben ritar standarden för den som aldrig svarat, backenden skickar
    efter den. Glider de isär lovar sidan något annat än det som händer."""
    ts = (ROT / "lib" / "notiser.ts").read_text(encoding="utf-8")
    assert _ts_lista(ts, r"export const NOTISHANDELSER[^=]*=\s*\[(.*?)\]") == list(kundnotis.HANDELSER)
    standard = re.search(r"export const STANDARD[^=]*=\s*\{(.*?)\};", ts, re.S)
    assert standard
    assert re.search(r"epost:\s*(true|false)", standard.group(1)).group(1) == str(STANDARD_EPOST).lower()
    assert _ts_lista(standard.group(1), r"handelser:\s*\[(.*?)\]") == list(STANDARD_HANDELSER)
    # Och kolumnens standard i den senaste migrationen som sätter den.
    migrationer = sorted((ROT / "db" / "migrations").glob("*.sql"))
    satter = [m for m in migrationer if "alter column events set default" in m.read_text(encoding="utf-8")]
    assert satter, "ingen migration sätter events-standarden"
    sql = satter[-1].read_text(encoding="utf-8")
    assert re.findall(r"'(\w+)'", re.search(r"alter column events set default array\[(.*?)\]", sql).group(1)) == list(STANDARD_HANDELSER)
