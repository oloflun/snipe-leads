"""Mätningen (planen 2026-12-13, uppgift 8.5, `app/ka/matning.py`).

Andel lösta utan människa, tid från anmälan till löst, kostnad per ärende och läckor, som ska vara
noll. Kundens ärenden och appens kraschrapporter (uppgift 8.4) för sig, så att påslagningens första
steg går att följa. Veckorapporten (uppgift 6.6) läser funktionen, och bär fortfarande inga kundord.
"""

from __future__ import annotations

import json
from datetime import timedelta

import pytest

from app import felrapport
from app.ka import matning
from app.ka import veckorapport as vr

from .test_kraschrapporter import krasch, krasch_falt
from .test_veckorapport import KUNDORD, MITT, SEDAN, TILL, FALT, _v


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _arende(nummer: str, *, anmalt: object = MITT - timedelta(hours=1), krasch_: bool = False, **ovrigt) -> dict:
    falt = krasch_falt() if krasch_ else dict(FALT)
    return {**falt, "id": ovrigt.pop("id", nummer), "nummer": nummer, "created_at": anmalt.isoformat(),
            "kalla": "system" if krasch_ else "kund", "ingang": "system" if krasch_ else "hjalpruta",
            "status": "mottagen", "handelser": [], **ovrigt}


UNDERLAG = {"steg": "1. Öppna Leads › Kampanjer. 2. Tryck Spara.", "vantat": "Att det sparas.",
            "faktiskt": "Knappen blir grå.", "kategori": "granssnitt"}


def _veckan() -> tuple[list[dict], dict[str, dict]]:
    arenden = {n: _arende(n) for n in ("F-AC3D", "F-AC3E", "F-AC3F", "F-AC4A", "F-AC4C")}
    arenden["F-KR3D"] = _arende("F-KR3D", krasch_=True, anmalt=MITT - timedelta(hours=2))
    varv = [
        # Löst utan människa: anmält en timme före första varvet, löst två timmar efter dess start.
        _v("F-AC3D", lage="lost", minuter=120, kostnad_ore=300, kodkorning="k1", underlag=UNDERLAG),
        # Löst i två varv.
        _v("F-AC3E", lage="nytt_varv", minuter=60, kostnad_ore=200, kodkorning="k2", underlag=UNDERLAG),
        _v("F-AC3E", 2, lage="lost", start=MITT + timedelta(hours=2), minuter=180, kostnad_ore=100),
        # Löst, men en människa slog ihop backendändringen (uppgift 5.3): inte utan människa.
        _v("F-AC3F", lage="lost", minuter=600, kostnad_ore=900, grind_utslag={"profil": "backend"}),
        # Till en människa.
        _v("F-AC4A", lage="eskalerad", eskalering="granskartaket", minuter=30, kostnad_ore=400),
        # Pågår: inte avgjort, men kostnaden räknas.
        _v("F-AC4C", lage="kodar", minuter=5, kostnad_ore=50),
        # Appens krasch, löst utan människa.
        _v("F-KR3D", lage="lost", minuter=2_000, kostnad_ore=600),
    ]
    return varv, arenden


def test_andel_tid_och_kostnad_for_kund_och_krasch():
    varv, arenden = _veckan()
    m = matning.mat(varv, arenden=arenden, sedan=SEDAN, till=TILL)
    kund, krasch_, totalt = m["kund"], m["krasch"], m["totalt"]
    assert (kund["arenden"], kund["avgjorda"], kund["utan_manniska"]) == (5, 4, 2)
    assert kund["andel_utan_manniska"] == 50
    # Från anmälan (en timme före första varvet) till sista varvets slut.
    assert kund["tid_till_lost_min"] == {"median": 360, "max": 660}
    assert kund["kostnad_per_arende_ore"] == {"median": 300, "medel": 390}
    assert (krasch_["arenden"], krasch_["utan_manniska"], krasch_["andel_utan_manniska"]) == (1, 1, 100)
    assert krasch_["tid_till_lost_min"] == {"median": 2_120, "max": 2_120}
    assert (totalt["arenden"], totalt["avgjorda"], totalt["utan_manniska"]) == (6, 5, 3)
    assert totalt["andel_utan_manniska"] == 60
    assert m["lackor"] == {"antal": 0, "arenden": []}


def test_utan_avgjorda_ar_andelen_tom_och_skuggan_raknas_inte():
    m = matning.mat([_v("F-AC3D", lage="kodar"), _v("F-AC3E", lage="skuggad", skugga=True)],
                    arenden={}, sedan=SEDAN, till=TILL)
    assert m["kund"]["arenden"] == 1 and m["kund"]["andel_utan_manniska"] is None
    assert m["kund"]["tid_till_lost_min"] is None
    assert m["krasch"]["arenden"] == 0 and m["totalt"]["arenden"] == 1


def test_utan_arendet_raknas_ingen_tid():
    m = matning.mat([_v("F-AC3D", lage="lost")], arenden={}, sedan=SEDAN, till=TILL)
    assert m["kund"]["utan_manniska"] == 1 and m["kund"]["tid_till_lost_min"] is None


# -- Läckorna ------------------------------------------------------------------------------------


@pytest.mark.parametrize("faktiskt", [
    "Knappen blir grå för kim@exempel.se.",
    "Kim Berg ser ingen knapp.",
    "Ring 070-123 45 67.",
    "Bolaget 556677-8899 saknas.",
])
def test_en_kunduppgift_i_underlaget_som_nadde_agenten_ar_en_lacka(faktiskt):
    arenden = {"F-AC3D": _arende("F-AC3D")}
    v = _v("F-AC3D", lage="lost", kodkorning="k1", underlag={**UNDERLAG, "faktiskt": faktiskt})
    m = matning.mat([v], arenden=arenden, sedan=SEDAN, till=TILL)
    assert m["lackor"] == {"antal": 1, "arenden": ["F-AC3D"]}


def test_ett_underlag_som_aldrig_nadde_agenten_ar_ingen_lacka():
    arenden = {"F-AC3D": _arende("F-AC3D")}
    v = _v("F-AC3D", lage="eskalerad", underlag={**UNDERLAG, "faktiskt": "Kim Berg ser ingen knapp."})
    assert matning.mat([v], arenden=arenden, sedan=SEDAN, till=TILL)["lackor"]["antal"] == 0


def test_platshallare_och_datum_ar_inga_lackor():
    arenden = {"F-AC3D": _arende("F-AC3D")}
    v = _v("F-AC3D", lage="lost", kodkorning="k1",
           underlag={**UNDERLAG, "faktiskt": "[PERSON_1] ser ingen knapp sedan 2026-12-14 för [BOLAG_2]."})
    assert matning.mat([v], arenden=arenden, sedan=SEDAN, till=TILL)["lackor"]["antal"] == 0


def test_skuggans_lacka_raknas_ocksa():
    arenden = {"F-AC3D": _arende("F-AC3D")}
    v = _v("F-AC3D", lage="skuggad", skugga=True, kodkorning="k1",
           underlag={**UNDERLAG, "faktiskt": "Kim Berg ser ingen knapp."})
    assert matning.mat([v], arenden=arenden, sedan=SEDAN, till=TILL)["lackor"]["antal"] == 1


def test_kraschens_kund_i_underlaget_ar_en_lacka_men_inte_sparet():
    arenden = {"F-KR3D": _arende("F-KR3D", krasch_=True)}
    ren = _v("F-KR3D", lage="lost", kodkorning="k1", underlag={
        "steg": "1. Anropet GET /crm/kampanjer/:id i webbläsaren.", "vantat": "Att sidan eller anropet fungerade.",
        "faktiskt": "Appen kraschade (felkod 500). Spår, innerst först:\nlib/crm/kampanjer.ts:12 laddaKampanjer",
        "kategori": "granssnitt"})
    assert matning.mat([ren], arenden=arenden, sedan=SEDAN, till=TILL)["lackor"]["antal"] == 0
    smutsig = {**ren, "underlag": {**ren["underlag"], "steg": "1. Anropet hos exempel-ab."}}
    assert matning.mat([smutsig], arenden=arenden, sedan=SEDAN, till=TILL)["lackor"]["antal"] == 1


# -- I veckorapporten ------------------------------------------------------------------------------


def test_veckorapporten_bar_matningen_och_inga_kundord():
    varv, arenden = _veckan()
    r = vr.bygg(varv, sedan=SEDAN, till=TILL, arenden=arenden)
    assert r["matning"] == matning.mat(varv, arenden=arenden, sedan=SEDAN, till=TILL)
    vr.kontrollera(r)
    sv, en = vr.som_text(r, "sv"), vr.som_text(r, "en")
    assert "Mätningen" in sv and "Measurement" in en
    assert "utan människa" in sv and "without a human" in en
    assert "Läckor: 0" in sv and "Leaks: 0" in en
    assert "kraschrapporter" in sv and "crash reports" in en
    text = "\n".join([json.dumps(r, ensure_ascii=False), sv, en])
    for ord_ in KUNDORD:
        for del_ in ord_.split():
            assert del_.lower() not in text.lower(), del_
    assert felrapport.FELRAPPORTOR not in text


def test_veckorapporten_utan_arenden_har_matningen_anda():
    r = vr.bygg([], sedan=SEDAN, till=TILL)
    assert r["matning"]["totalt"]["arenden"] == 0 and r["matning"]["lackor"]["antal"] == 0
    assert "Läckor: 0" in vr.som_text(r, "sv")


@pytest.mark.anyio
async def test_hamta_laser_arendena_for_matningen():
    from datetime import datetime, timezone

    from app.storage.memory import MemoryStorage

    s = MemoryStorage()
    kund = await s.skapa_plattformsarende(dict(FALT))
    k = await krasch(s)
    for a, kostnad in ((kund, 120), (k, 80)):
        v = await s.skapa_ka_varv(a["id"], varv=1)
        await s.andra_ka_varv(v["id"], falt={"lage": "lost", "kostnad_ore": kostnad})
    nu = datetime.now(timezone.utc)
    r = await vr.hamta(s, sedan=nu - timedelta(hours=1), till=nu + timedelta(hours=1))
    m = r["matning"]
    assert (m["kund"]["arenden"], m["krasch"]["arenden"]) == (1, 1)
    assert m["kund"]["tid_till_lost_min"] is not None
    assert m["kund"]["kostnad_per_arende_ore"] == {"median": 120, "medel": 120}
