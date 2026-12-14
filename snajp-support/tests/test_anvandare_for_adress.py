"""Från adress till användare (planen, uppgift 4.2): `anvandare_for_adress`.

Mejlingången (4.3) ska kunna fråga vem en avsändare är innan något annat
händer. Svaret är användaren, arbetsytan och kunden, eller None:

* bara en registrerad adress ger svar, och jämförelsen gör ingen skillnad på
  stora och små bokstäver eller på mellanslag runt adressen;
* en adress som liknar en registrerad (en bokstav fel, ett tillägg, en annan
  domän, jokertecken) ger inget;
* en adress som finns hos två kunder ger inget: hellre inget än fel kund;
* Postgres gör samma sak, med en exakt jämförelse och samma krav på en enda
  träff (frågan provas här mot en påhittad anslutning, och mot en riktig
  databas i tests/db/test_anvandare_for_adress_db.py).

Alla adresser och namn är påhittade.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import pytest

from app.storage.base import Storage
from app.storage.memory import MemoryStorage
from app.storage.postgres import PostgresStorage

KUND_A = "00000000-0000-0000-0000-0000000000a1"
KUND_B = "00000000-0000-0000-0000-0000000000b2"
YTA_A = "00000000-0000-0000-0000-00000000aa01"
YTA_B = "00000000-0000-0000-0000-00000000bb02"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _anv(nr: int, adress: str, yta: str, *, roll: str = "member") -> dict:
    return {
        "user_id": f"00000000-0000-0000-0000-00000000000{nr}", "email": adress, "roll": roll,
        "workspace_id": yta, "locale": "sv-SE", "email_enabled": None, "events": None,
    }


def _lagring() -> MemoryStorage:
    s = MemoryStorage()
    s.notismottagare[KUND_A] = [
        _anv(1, "kim@exempelbolaget.test", YTA_A, roll="owner"),
        _anv(2, "Alex.Exempel@Exempelbolaget.test", YTA_A),
        _anv(3, "", YTA_A),  # en rad utan adress räknas aldrig
    ]
    s.notismottagare[KUND_B] = [_anv(4, "robin@andrabolaget.test", YTA_B, roll="owner")]
    return s


def test_anvandare_for_adress_finns_i_varje_lager():
    for klass in (Storage, MemoryStorage, PostgresStorage):
        assert callable(getattr(klass, "anvandare_for_adress", None)), klass


@pytest.mark.anyio
async def test_anvandare_for_adress_ger_anvandare_arbetsyta_och_kund():
    svar = await _lagring().anvandare_for_adress("kim@exempelbolaget.test")
    assert svar == {
        "user_id": "00000000-0000-0000-0000-000000000001", "workspace_id": YTA_A, "tenant_id": KUND_A,
        "email": "kim@exempelbolaget.test", "roll": "owner", "locale": "sv-SE",
    }


@pytest.mark.anyio
async def test_anvandare_for_adress_skiljer_inte_pa_stora_och_sma_bokstaver():
    s = _lagring()
    for adress in ("KIM@EXEMPELBOLAGET.TEST", "Kim@ExempelBolaget.test", "  kim@exempelbolaget.test \n"):
        svar = await s.anvandare_for_adress(adress)
        assert svar is not None and svar["tenant_id"] == KUND_A and svar["user_id"].endswith("1"), adress
    # Den registrerade adressen kommer tillbaka som den står i registret, inte som mejlet skrev den.
    svar = await s.anvandare_for_adress("alex.exempel@exempelbolaget.test")
    assert svar is not None and svar["email"] == "Alex.Exempel@Exempelbolaget.test"


@pytest.mark.anyio
async def test_anvandare_for_adress_som_liknar_en_registrerad_ger_inget():
    s = _lagring()
    for adress in (
        "kim@exempelbolaget.tes",          # en bokstav kort
        "kim@exempelbolaget.test.example",  # en domän till efter
        "kim@exempelbolagett.test",        # en bokstav för mycket
        "kim+support@exempelbolaget.test",  # tillägg i lokaldelen
        "k1m@exempelbolaget.test",
        "kim@andrabolaget.test",           # rätt namn, fel domän
        "%@exempelbolaget.test",           # jokertecken matchar ingenting
        "_im@exempelbolaget.test",
        "Kim Exempel <kim@exempelbolaget.test>",  # adressen ska vara utläst av den som frågar
        "kim@exempelbolaget.test, robin@andrabolaget.test",
        "exempelbolaget.test",
        "kim",
        "",
        "   ",
    ):
        assert await s.anvandare_for_adress(adress) is None, adress


@pytest.mark.anyio
async def test_anvandare_for_adress_hos_tva_kunder_ger_inget():
    s = _lagring()
    s.notismottagare[KUND_B].append(_anv(5, "Kim@Exempelbolaget.test", YTA_B))
    assert await s.anvandare_for_adress("kim@exempelbolaget.test") is None
    # De andra adresserna hos kund A svarar som förut.
    svar = await s.anvandare_for_adress("alex.exempel@exempelbolaget.test")
    assert svar is not None and svar["tenant_id"] == KUND_A


@pytest.mark.anyio
async def test_anvandare_for_adress_hos_tva_anvandare_hos_samma_kund_ger_inget():
    s = _lagring()
    s.notismottagare[KUND_A].append(_anv(6, "kim@exempelbolaget.test", YTA_A))
    assert await s.anvandare_for_adress("kim@exempelbolaget.test") is None


@pytest.mark.anyio
async def test_anvandare_for_adress_ger_en_kopia():
    s = _lagring()
    svar = await s.anvandare_for_adress("kim@exempelbolaget.test")
    assert svar is not None
    svar["tenant_id"] = KUND_B
    assert s.notismottagare[KUND_A][0]["email"] == "kim@exempelbolaget.test"
    assert (await s.anvandare_for_adress("kim@exempelbolaget.test"))["tenant_id"] == KUND_A


# -- Postgres, mot en påhittad anslutning ------------------------------------


class _Anslutning:
    def __init__(self, rader: list[dict]) -> None:
        self.rader = rader
        self.anrop: list[tuple[str, tuple]] = []

    async def fetch(self, sql: str, *args):
        self.anrop.append((sql, args))
        return [dict(r) for r in self.rader]


class _Pool:
    def __init__(self, anslutning: _Anslutning) -> None:
        self.anslutning = anslutning

    @asynccontextmanager
    async def acquire(self):
        yield self.anslutning


def _pg(rader: list[dict]) -> tuple[PostgresStorage, _Anslutning]:
    anslutning = _Anslutning(rader)
    return PostgresStorage(_Pool(anslutning)), anslutning  # type: ignore[arg-type]


def _pgrad(nr: int, kund: str | None, yta: str) -> dict:
    return {
        "user_id": f"00000000-0000-0000-0000-00000000000{nr}", "workspace_id": yta, "tenant_id": kund,
        "email": "Kim@Exempelbolaget.test", "roll": "owner", "locale": "sv-SE",
    }


@pytest.mark.anyio
async def test_anvandare_for_adress_i_postgres_jamfor_exakt_och_utan_skiftlage():
    lager, anslutning = _pg([_pgrad(1, KUND_A, YTA_A)])
    svar = await lager.anvandare_for_adress("  KIM@exempelbolaget.TEST ")
    assert svar == _pgrad(1, KUND_A, YTA_A)
    sql, args = anslutning.anrop[0]
    assert args == ("kim@exempelbolaget.test",)
    normal = " ".join(sql.lower().split())
    assert "lower(btrim(u.email)) = $1" in normal
    assert " like " not in normal and "similar to" not in normal and "~" not in normal


@pytest.mark.anyio
async def test_anvandare_for_adress_i_postgres_hos_tva_kunder_ger_inget():
    lager, _ = _pg([_pgrad(1, KUND_A, YTA_A), _pgrad(2, KUND_B, YTA_B)])
    assert await lager.anvandare_for_adress("kim@exempelbolaget.test") is None


@pytest.mark.anyio
async def test_anvandare_for_adress_i_postgres_utan_kund_eller_traff_ger_inget():
    lager, _ = _pg([_pgrad(1, None, YTA_A)])  # arbetsytan pekar inte på någon kund
    assert await lager.anvandare_for_adress("kim@exempelbolaget.test") is None
    lager, _ = _pg([])
    assert await lager.anvandare_for_adress("kim@exempelbolaget.test") is None
    # En tom eller uppenbart felaktig adress når aldrig databasen.
    lager, anslutning = _pg([_pgrad(1, KUND_A, YTA_A)])
    for adress in (
        "", "   ", "kim", "Kim Exempel <kim@exempelbolaget.test>",
        # Utan mellanslag fångas hakar och listor av teckenkontrollen i anvandaradress.
        "<kim@exempelbolaget.test>", "kim@exempelbolaget.test;",
        "kim@exempel\tbolaget.test",
    ):
        assert await lager.anvandare_for_adress(adress) is None, adress
    assert anslutning.anrop == []
