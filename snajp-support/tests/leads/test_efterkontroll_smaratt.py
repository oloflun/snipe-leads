"""Smårättningarna i P8 (planen 2026-12-04, avsnitt 4 rad 1 och 2).

Svea Elresurser AB hamnade i ringlistan utan sajt och utan adress, och adressen
blev `sveahus.se` i Outlook. Tre fel låg bakom:

1. sajtens `mailto:sveahus.se` (utan @) lästes som adressen i stället för
   länktexten `info@sveahus.se`,
2. ringraden kastade registrets e-post,
3. när e-postdomänens sajt fälldes på bolagsnamnet gav sökningen upp.

Inga nätanrop: sökvägarna mockas, lagringen är minnet.
"""

from __future__ import annotations

import logging

import pytest

from app.leads import discovery, platshallare
from app.leads.sources import merinfo as m

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


SVEA_KONTAKT = """<html><body><h1>Kontakt</h1>
<p>Svea Elresurser AB, Storgatan 1, 852 30 Sundsvall</p>
<p>E-post: <a href="mailto:sveahus.se">info@sveahus.se</a></p>
<p>Telefon: <a href="tel:060123456">060-12 34 56</a></p>
</body></html>"""


def _svea(**andring) -> dict:
    k = {
        "company_name": "Svea Elresurser AB",
        "orgnr": "556677-8899",
        "website": None,
        "ort": "Sundsvall",
        "postnr": "85230",
        "vd_namn": "Test Testsson",
        "anstallda": 4,
        "_epost": "info@sveahus.se",
        "_telefon": "060-12 34 56",
        "_bolagsform": "Aktiebolag",
        "source_name": "allabolag",
        "source_url": "https://www.allabolag.se/5566778899",
    }
    return {**k, **andring}


# -- 1a: mailto utan @ läses ur länktexten --------------------------------------


def test_mailto_utan_snabel_a_laser_lanktexten():
    rader = platshallare.kontaktrader_ur_html(SVEA_KONTAKT)
    assert "E-post: info@sveahus.se" in rader
    assert "E-post: sveahus.se" not in rader


def test_mailto_utan_snabel_a_och_utan_adress_i_texten_hoppas_over():
    rader = platshallare.kontaktrader_ur_html('<a href="mailto:sveahus.se">Mejla oss</a>')
    assert not any(r.startswith("E-post:") for r in rader)


def test_vanlig_mailto_ar_oforandrad():
    rader = platshallare.kontaktrader_ur_html('<a href="mailto:eva@bolaget.se">Eva Ek</a>')
    assert rader == ["E-post: eva@bolaget.se"]


def test_synliggoringen_skriver_inte_ut_en_adress_utan_snabel_a():
    text = discovery._synliggor_adresser(SVEA_KONTAKT)
    assert " sveahus.se " not in text
    assert "info@sveahus.se" in text


def test_kontaktsokningen_ger_hela_adressen():
    sida = platshallare.html_till_text(SVEA_KONTAKT)
    kontakt = discovery.kontakt_ur_sidor([sida], "https://elresurser.se", bolagsadress_racker=True)
    assert kontakt["contact_email"] == "info@sveahus.se"


# -- 1b: ringraden behåller registrets e-post -----------------------------------


def test_ringraden_behaller_registrets_epost():
    rad = m.ringrad(_svea(), None)
    assert rad["contact_email"] == "info@sveahus.se"
    assert rad["kontakt_kalla"] == "register"
    assert rad["spar"] == "ring"


def test_ringraden_utan_registrets_epost_har_ingen_adress():
    rad = m.ringrad(_svea(_epost=None), None)
    assert rad["contact_email"] is None
    # En HR-adress ur registret är ingen kontakt (regel 13).
    assert m.ringrad(_svea(_epost="jobb@sveahus.se"), None)["contact_email"] is None


async def test_ringprospektet_bar_adressen_men_syns_inte_i_leadslistan():
    from app.api.leads import _spara_listspar
    from app.leads import listvy
    from app.storage.memory import MemoryStorage

    tenant = "00000000-0000-4000-a000-0000000f0e01"
    lager = MemoryStorage()
    k = {"listspar": [m.ringrad(_svea(), None)], "is_test": False}
    await _spara_listspar(lager, tenant, k)
    [p] = await lager.list_prospects(tenant)
    assert (p["origin"], p["contact_email"]) == ("ring", "info@sveahus.se")
    assert listvy.synliga([p], tenant_id=tenant, kopplade=set()) == []


def test_provkorningens_ringlisterad_bar_adressen():
    from app.api.leads import _ringlistrad

    assert _ringlistrad(m.ringrad(_svea(), None))["contact_email"] == "info@sveahus.se"


# -- 1c: namnfällningen loggas och sökningen fortsätter ------------------------


async def test_namnfallningen_loggas_och_sokningen_fortsatter(monkeypatch, caplog):
    anrop: list[frozenset] = []

    async def _webbplats(k, *, betald=True, utom=frozenset()):
        anrop.append(frozenset(utom))
        if "https://sveahus.se" not in utom:
            return "https://sveahus.se"
        return "https://elresurser.se"

    async def _mat(url):
        # sveahus.se svarar men bär inte bolagsnamnet.
        return {"matt": True, "sidtext": "Sveahus bygger trygga hus i hela landet"}

    async def _kontakt(webb, vd=None, **_k):
        assert webb == "https://elresurser.se"
        return {"contact_email": "info@sveahus.se", "contact_level": "role_address"}

    from app.leads import webbsignal

    monkeypatch.setattr(m, "_webbplats", _webbplats)
    monkeypatch.setattr(webbsignal, "mat_webbplats", _mat)
    monkeypatch.setattr(discovery, "hamta_person_kontakt", _kontakt)
    caplog.set_level(logging.INFO, logger=m.logger.name)

    listspar: list[dict] = []
    ut = await m._komplettera([_svea()], 1, lage="iris", puls=None, listspar=listspar)

    assert [(k["website"], k["contact_email"]) for k in ut] == [("https://elresurser.se", "info@sveahus.se")]
    assert listspar == []
    assert anrop == [frozenset(), frozenset({"https://sveahus.se"})]
    assert "fälldes på bolagsnamnet" in caplog.text
