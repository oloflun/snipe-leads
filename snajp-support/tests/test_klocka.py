"""Appens tidsstämplar: en klocka, aldrig samma stämpel två gånger (app/klocka.py).

Windows klocka tickar med 0,5 till 15,6 ms. Minneslagret stämplade med
`datetime.now()` och CRM:et med en egen klocka som flyttar fram en mikrosekund
när tiden står still. Två fel följde, båda slumpvisa i CI på Windows:

- Ett svarsutkast fick samma stämpel som svaret det besvarade, och sändvägen
  höll det som "skrivet före svaret" (scheduler.skrivet_fore_svaret kräver
  skapat > svarat). tests/leads/test_motesautomatik.py föll ungefär var sjätte
  körning.
- CRM:ets stämplar låg mikrosekunder före minneslagrets, så ett svar som kom
  efter att ett bolag skapats kunde se äldre ut än bolaget
  (tests/crm/test_bolagets_tradar.py::test_senast_hos_kunderna_pa_oversikten).

Testet fryser klockan, så att det prövar det som hände på Windows varje gång.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app import klocka
from app.crm import lagring
from app.storage import memory


class _StillaKlocka(datetime):
    """datetime vars now() aldrig rör sig, som Windows klocka inom ett tick."""

    @classmethod
    def now(cls, tz=None):  # noqa: D401
        return datetime(2026, 12, 6, 12, 0, 0, tzinfo=tz or timezone.utc)


@pytest.fixture
def stilla(monkeypatch):
    monkeypatch.setattr(klocka, "datetime", _StillaKlocka)


def test_stamplarna_okar_aven_nar_klockan_star_still(stilla):
    stamplar = [klocka.nu() for _ in range(50)]
    assert len(set(stamplar)) == 50
    assert [datetime.fromisoformat(s) for s in stamplar] == sorted(datetime.fromisoformat(s) for s in stamplar)


def test_minneslagret_och_crm_delar_klockan(stilla):
    """Varannan stämpel från vardera: ordningen är den de skrevs i, aldrig lika."""
    stamplar = []
    for _ in range(20):
        stamplar.append(memory._now())
        stamplar.append(lagring.nu())
    tider = [datetime.fromisoformat(s) for s in stamplar]
    assert all(a < b for a, b in zip(tider, tider[1:]))


def test_klockan_ar_aldrig_fore_senaste_stampeln(stilla):
    senast = datetime.fromisoformat(klocka.nu())
    assert klocka.klockan() >= senast
    assert lagring.klockan() >= senast


@pytest.mark.anyio
async def test_ett_svarsutkast_ar_alltid_skrivet_efter_svaret(stilla):
    """Svaret och utkastet som skrivs i samma tick: utkastet är nyare (skrivet_fore_svaret)."""
    from app.leads.scheduler import skrivet_fore_svaret

    svarat = memory._now()
    utkast = memory._now()
    assert not skrivet_fore_svaret({"last_inbound_at": svarat}, {"created_at": utkast}, None)


@pytest.fixture
def anyio_backend():
    return "asyncio"
