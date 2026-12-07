"""Kundregistret: nyckelgrind, härledda källor, delvisa sparningar, tenant-gräns.

Fyra fel den här filen finns för att fånga:

1. En kundnyckel som kommer in — registret bär fakturaadresser och
   kontaktpersoner för ALLA kunder.
2. Ett härlett värde som ser manuellt ut. Varje fält bär `kalla`, och ett
   fallback-datum som presenteras som bekräftat är ett faktureringsunderlag
   med en gissning i.
3. En delvis sparning som nollställer fält den inte skulle röra — samma
   klass av fel som agentprofilens röstdokument.
4. Ett kontakt-id ur EN kunds lista som muterar en annan kunds rad.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import DEFAULT_TENANT_ID, get_settings
from app.main import app

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def _master() -> dict[str, str]:
    return {"X-API-Key": get_settings().snajp_master_api_key}


def _kund() -> dict[str, str]:
    return {"X-API-Key": get_settings().snajp_demo_api_key}


VAG = f"/api/admin/tenants/{DEFAULT_TENANT_ID}/kunddata"
KONTAKTVAG = f"/api/admin/tenants/{DEFAULT_TENANT_ID}/kontakter"

VAGAR = [
    ("GET", VAG, None),
    ("PUT", VAG, {"telefon": "070-000 00 00"}),
    ("POST", KONTAKTVAG, {"namn": "Test"}),
]


@pytest.mark.parametrize("metod,vag,kropp", VAGAR)
async def test_utan_nyckel_avvisas(client: TestClient, metod, vag, kropp):
    assert client.request(metod, vag, json=kropp).status_code == 401


@pytest.mark.parametrize("metod,vag,kropp", VAGAR)
async def test_kundnyckel_avvisas(client: TestClient, metod, vag, kropp):
    svar = client.request(metod, vag, headers=_kund(), json=kropp)
    assert svar.status_code == 403, f"{vag} släppte in en kundnyckel"


async def test_farsk_kund_har_harledda_kallor(client: TestClient):
    """Utan registerrad: kund_sedan härleds ur tenanten (kalla=system) och
    resten saknas — inget fält får låtsas vara manuellt bekräftat."""
    data = client.get(VAG, headers=_master()).json()["kunddata"]
    assert data["tenant"]["id"] == DEFAULT_TENANT_ID
    assert data["falt"]["kund_sedan"]["varde"] is not None
    assert data["falt"]["kund_sedan"]["kalla"] == "system"
    assert data["falt"]["faktureringsmejl"] == {"varde": None, "kalla": None}
    assert data["kontakter"] == []


async def test_orgnr_harleds_ur_onboardingens_affarskontext(client: TestClient):
    await app.state.storage.save_context_doc(
        DEFAULT_TENANT_ID,
        kind="product_marketing",
        content="Organisationsnummer: 556677-8899\nWebbplats: https://exempel.se",
        source="test",
    )
    falt = client.get(VAG, headers=_master()).json()["kunddata"]["falt"]
    assert falt["orgnr"] == {"varde": "556677-8899", "kalla": "onboarding"}

    # Ett manuellt värde vinner över det härledda.
    client.put(VAG, headers=_master(), json={"orgnr": "111111-2222"})
    falt = client.get(VAG, headers=_master()).json()["kunddata"]["falt"]
    assert falt["orgnr"] == {"varde": "111111-2222", "kalla": "manuell"}


async def test_delvis_sparning_ror_inte_ovriga_falt(client: TestClient):
    svar = client.put(
        VAG,
        headers=_master(),
        json={"faktureringsmejl": "faktura@exempel.se", "avtal_signerat": "2026-08-01"},
    )
    assert svar.status_code == 200, svar.text
    assert svar.json()["sparat"] == ["avtal_signerat", "faktureringsmejl"]

    # Telefon sparas separat — mejlen och avtalet ska stå kvar.
    client.put(VAG, headers=_master(), json={"telefon": "070-123 45 67"})
    falt = client.get(VAG, headers=_master()).json()["kunddata"]["falt"]
    assert falt["faktureringsmejl"]["varde"] == "faktura@exempel.se"
    assert falt["avtal_signerat"]["varde"] == "2026-08-01"
    assert falt["telefon"]["varde"] == "070-123 45 67"

    # Tom sträng nollställer — avtalet går tillbaka till "finns inte".
    client.put(VAG, headers=_master(), json={"avtal_signerat": ""})
    falt = client.get(VAG, headers=_master()).json()["kunddata"]["falt"]
    assert falt["avtal_signerat"] == {"varde": None, "kalla": None}


async def test_trasigt_datum_ger_422_med_faltnamn(client: TestClient):
    svar = client.put(VAG, headers=_master(), json={"avtal_signerat": "igår"})
    assert svar.status_code == 422
    assert "avtal_signerat" in svar.json()["detail"]


async def test_avtalet_syns_i_tenantlistan(client: TestClient):
    client.put(VAG, headers=_master(), json={"avtal_signerat": "2026-08-15"})
    rader = client.get("/api/admin/tenants", headers=_master()).json()["tenants"]
    rad = next(r for r in rader if str(r["id"]) == DEFAULT_TENANT_ID)
    assert rad["avtal_signerat"] == "2026-08-15"
    assert rad["kund_sedan"] is not None
    # Fel & eskaleringar-sektionen läser fältet; saknas det visar vyn noll
    # eskalerade oavsett verklighet.
    assert "escalated" in rad


async def test_kontakter_skapas_uppdateras_och_tas_bort(client: TestClient):
    svar = client.post(
        KONTAKTVAG,
        headers=_master(),
        json={"namn": "Anna Ek", "roll": "Ekonomichef", "mejl": "anna@exempel.se"},
    )
    assert svar.status_code == 200, svar.text
    kontakt = svar.json()["kontakt"]

    # Namnlös kontakt avvisas — en rad utan namn går inte att ringa.
    assert client.post(KONTAKTVAG, headers=_master(), json={"roll": "VD"}).status_code == 422

    # Delvis uppdatering: telefonen sätts, namnet står kvar; tom sträng nollställer rollen.
    svar = client.put(
        f"{KONTAKTVAG}/{kontakt['id']}",
        headers=_master(),
        json={"telefon": "070-111 22 33", "roll": ""},
    )
    uppdaterad = svar.json()["kontakt"]
    assert uppdaterad["namn"] == "Anna Ek"
    assert uppdaterad["telefon"] == "070-111 22 33"
    assert uppdaterad["roll"] is None

    assert (
        client.delete(f"{KONTAKTVAG}/{kontakt['id']}", headers=_master()).status_code == 200
    )
    data = client.get(VAG, headers=_master()).json()["kunddata"]
    assert data["kontakter"] == []


async def test_kontakt_id_ur_annan_kunds_lista_ger_404(client: TestClient):
    """Tenant-gränsen: ett giltigt kontakt-id under FEL kund ska svara 404,
    aldrig uppdatera eller radera raden."""
    kontakt = client.post(
        KONTAKTVAG, headers=_master(), json={"namn": "Anna Ek"}
    ).json()["kontakt"]

    annan = await app.state.storage.create_tenant(slug="kunddata-annan", name="Annan AB")
    fel_vag = f"/api/admin/tenants/{annan['id']}/kontakter/{kontakt['id']}"
    assert client.put(fel_vag, headers=_master(), json={"namn": "Kapad"}).status_code == 404
    assert client.delete(fel_vag, headers=_master()).status_code == 404

    kvar = client.get(VAG, headers=_master()).json()["kunddata"]["kontakter"]
    assert kvar and kvar[0]["namn"] == "Anna Ek"


async def test_policy_url_sparas(client: TestClient):
    """Regressionsvakt: policy_url föll tyst till 2026-09-20.

    Kolumnen fanns (073), KUNDDATA_FALT bar den, adminvyn hade rutan och
    klienten skickade den — men fältet saknades i `KunddataRequest`, och
    pydantic kastar okända fält UTAN att säga något. Spara svarade 200 med
    fältet utelämnat ur `sparat`, och ingen läste den listan. Följden: send_guard
    regel 2 blockerar varje kallmejl utan policylänk, och länken gick inte att
    fylla i — alltså kunde ingen kund skicka.
    """
    svar = client.put(
        VAG, headers=_master(), json={"policy_url": "https://exempel.se/integritetspolicy"}
    )
    assert svar.status_code == 200, svar.text
    assert "policy_url" in svar.json()["sparat"], "fältet kastades tyst av modellen"

    falt = client.get(VAG, headers=_master()).json()["kunddata"]["falt"]
    assert falt["policy_url"]["varde"] == "https://exempel.se/integritetspolicy"


async def test_avtalsgrinden_syns_och_satts_bredvid_avtalsdatumet(client: TestClient):
    """Flaggan kraver_avtal (070, standard true sedan 118) går att läsa och
    sätta i samma väg som avtalsdatumet, utan SQL. Den hör till tenanten,
    inte kundregistret, och får därför aldrig hamna i upserten mot
    ss_customer_details."""
    from app.avtalsgrind import avtal_saknas, nollstall_cache

    kund = await app.state.storage.create_tenant(slug="kunddata-avtal", name="Avtal AB")
    vag = f"/api/admin/tenants/{kund['id']}/kunddata"

    data = client.get(vag, headers=_master()).json()["kunddata"]
    assert data["tenant"]["kraver_avtal"] is True

    svar = client.put(vag, headers=_master(), json={"kraver_avtal": False})
    assert svar.status_code == 200, svar.text
    assert svar.json()["sparat"] == ["kraver_avtal"]
    assert client.get(vag, headers=_master()).json()["kunddata"]["tenant"]["kraver_avtal"] is False
    assert "kraver_avtal" not in (await app.state.storage.get_customer_details(kund["id"]) or {})
    nollstall_cache()
    assert await avtal_saknas(app.state.storage, kund["id"]) is False

    # På igen, utan avtalsdatum: grinden stänger direkt i den här processen.
    client.put(vag, headers=_master(), json={"kraver_avtal": True})
    assert await avtal_saknas(app.state.storage, kund["id"]) is True


async def test_kundnyckel_kan_inte_satta_avtalsgrinden(client: TestClient):
    svar = client.put(VAG, headers=_kund(), json={"kraver_avtal": False})
    assert svar.status_code == 403


async def test_varje_kunddatafalt_gar_att_skriva(client: TestClient):
    """Modellen och KUNDDATA_FALT får inte glida isär igen.

    Det här testet vaktar KLASSEN av fel, inte bara policy_url: varje fält
    lagringen känner till ska gå att sätta via API:t. Glöms ett i
    `KunddataRequest` faller det här, i stället för att upptäckas av en kund
    vars sparning inte tog.
    """
    from app.storage.base import KUNDDATA_FALT

    varden = {
        falt: ("2026-01-01" if falt in ("kund_sedan", "avtal_signerat") else f"varde-{falt}")
        for falt in KUNDDATA_FALT
    }
    # Policylänken ska vara en webbadress (leads/kunduppgifter.py); ett påhittat
    # ord nekas sedan 2026-12-05 i stället för att stoppas av spärren senare.
    varden["policy_url"] = "https://exempelbolaget.test/integritetspolicy"
    svar = client.put(VAG, headers=_master(), json=varden)
    assert svar.status_code == 200, svar.text
    saknade = sorted(set(KUNDDATA_FALT) - set(svar.json()["sparat"]))
    assert not saknade, f"fält som API-modellen tappar: {saknade}"
