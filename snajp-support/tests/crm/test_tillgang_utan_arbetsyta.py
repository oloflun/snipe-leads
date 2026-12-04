"""En kund utan kopplad arbetsyta når inte CRM:et (Antons handoff 2026-11-30 § 5).

Handoffens varning: `tillgang.py` släppte igenom en kund utan arbetsyta, med
skälet att det där inte finns något tillägg att läsa. Prövat 2026-11-30 gick
det att utnyttja på två sätt:

* **Demonyckeln.** Den står som standardvärde i källkoden
  (`config.py: snajp_demo_api_key`) och hör till demokunden, som saknar
  arbetsyta. Med den gick det att skapa CRM-nycklar, skriva bolag och personer
  och registrera webhooks i demokunden, utan inloggning.
* **En kund som lagts upp utan arbetsyta** (med skript, eller vars arbetsyta
  tagits bort) hade hela CRM:et utan tillägget.

CRM:et är ett tillägg på arbetsytan. Utan arbetsyta finns inget tillägg, och
då är svaret nej. Ett undantag är uttryckligt: `CRM_UTAN_ARBETSYTA` räknar upp
de kunder (id eller slug) som ska nå CRM:et utan arbetsyta.
"""

from __future__ import annotations

from datetime import date

import pytest

from app.config import DEFAULT_TENANT_ID, get_settings
from app.crm import tillgang

V1 = "/api/crm/v1"
pytestmark = pytest.mark.anyio


def test_regeln_utan_arbetsyta_ar_nej_om_inte_kunden_ar_undantagen():
    idag = date(2026, 11, 30)
    assert tillgang.avgor(None, idag) is False
    assert tillgang.avgor(None, idag, oppen=True) is False, "provperioden hör till arbetsytan"
    assert tillgang.avgor(None, idag, undantagen=True) is True
    assert tillgang.avgor({"addons": ["crm"], "trial_slut": None}, idag) is True


async def nycklar_i(storage, tenant_id):
    from app.crm import nycklar

    return await nycklar.lista(storage, tenant_id)


async def test_demonyckeln_nar_aldrig_crm(buddy, storage):
    """Nyckeln står i källkoden. Den får aldrig vara en väg in i CRM:et,
    varken API:t eller nyckelskapandet, inte heller om demokunden undantas."""
    demo = get_settings().snajp_demo_api_key
    async with buddy.klient(demo) as k:
        for metod, vag, kropp in [
            ("get", f"{V1}/me", None),
            ("get", f"{V1}/companies", None),
            ("post", f"{V1}/companies", {"name": "Inlagt Utifrån AB"}),
            ("post", f"{V1}/people", {"email": "vem.somhelst@example.com"}),
            ("post", f"{V1}/sync/companies", {"connection": "x", "items": [{"name": "X AB"}]}),
            ("post", f"{V1}/webhooks", {"url": "https://example.com/krok", "events": ["company.created"]}),
            ("get", "/api/crm/nycklar", None),
            ("post", "/api/crm/nycklar", {"namn": "egen", "omfang": ["crm:admin"]}),
            ("get", "/api/crm/oversikt", None),
        ]:
            svar = await getattr(k, metod)(vag, **({"json": kropp} if kropp is not None else {}))
            assert svar.status_code == 403, f"{metod} {vag}: {svar.status_code} {svar.text[:160]}"
    # Ingenting skrevs i demokunden.
    from app.crm import lagring

    antal = await lagring.rakna_poster(storage, DEFAULT_TENANT_ID, "bolag")
    assert not any(antal.values()), antal
    assert await nycklar_i(storage, DEFAULT_TENANT_ID) == []

    # Inte heller när demokunden står bland undantagen.
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(get_settings(), "crm_utan_arbetsyta", DEFAULT_TENANT_ID)
        tillgang.nollstall()
        async with buddy.klient(demo) as k:
            assert (await k.get(f"{V1}/me")).status_code == 403
            assert (await k.post("/api/crm/nycklar", json={"namn": "egen", "omfang": ["crm:admin"]})).status_code == 403


async def test_kund_utan_arbetsyta_ar_stangd_tills_den_undantas(app, storage):
    """En kund som lagts upp utan arbetsyta, med en giltig egen nyckel."""
    from app.crm import nycklar

    tenant = await storage.create_tenant(slug="utan-yta", name="Utan Yta AB")
    egen = "snajp_live_utan_arbetsyta_egen"
    await storage.create_api_key(tenant["id"], tenant_name="Utan Yta AB", raw_key=egen)
    crm_nyckel = (await nycklar.skapa(storage, tenant["id"], tenant_namn="Utan Yta AB", namn="gammal", omfang=["crm:las", "crm:skriv"]))["api_key"]
    from httpx import ASGITransport, AsyncClient

    def klient(nyckel: str) -> AsyncClient:
        return AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers={"X-API-Key": nyckel})

    async with klient(egen) as k:
        for vag in ("/api/crm/nycklar", "/api/crm/oversikt"):
            svar = await k.get(vag)
            assert svar.status_code == 403 and svar.json()["detail"]["code"] == "addon_missing", vag
        assert (await k.post("/api/crm/nycklar", json={"namn": "ny", "omfang": ["crm:admin"]})).status_code == 403
    # En CRM-nyckel som redan fanns öppnar inte heller.
    async with klient(crm_nyckel) as k:
        svar = await k.get(f"{V1}/companies")
        assert svar.status_code == 403 and svar.json()["detail"]["code"] == "addon_missing"
        assert (await k.post(f"{V1}/companies", json={"name": "X AB"})).status_code == 403

    # Undantaget är uttryckligt, på id eller slug, och gäller bara den kunden.
    annan = await storage.create_tenant(slug="annan-utan-yta", name="Annan Utan Yta AB")
    annans = "snajp_live_annan_utan_arbetsyta"
    await storage.create_api_key(annan["id"], tenant_name="Annan Utan Yta AB", raw_key=annans)
    for undantag in ("utan-yta", str(tenant["id"]), f" annat , UTAN-YTA "):
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(get_settings(), "crm_utan_arbetsyta", undantag)
            tillgang.nollstall()
            async with klient(crm_nyckel) as k:
                assert (await k.get(f"{V1}/companies")).status_code == 200, undantag
            async with klient(annans) as k:
                assert (await k.get("/api/crm/nycklar")).status_code == 403, undantag
    tillgang.nollstall()
    async with klient(crm_nyckel) as k:
        assert (await k.get(f"{V1}/companies")).status_code == 403, "utan undantaget är det stängt igen"


async def test_arbetsytans_tillagg_avgor_som_forut(buddy, storage):
    """Med en arbetsyta gäller tillägget, och undantagslistan ändrar inget."""
    storage._crm_tillgang[buddy.id] = {"addons": [], "trial_slut": None}
    tillgang.nollstall()
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(get_settings(), "crm_utan_arbetsyta", "buddy")
        async with buddy.klient() as k:
            assert (await k.get(f"{V1}/me")).json()["detail"]["code"] == "addon_missing"
    storage._crm_tillgang[buddy.id] = {"addons": ["crm"], "trial_slut": None}
    tillgang.nollstall()
    async with buddy.klient() as k:
        assert (await k.get(f"{V1}/me")).status_code == 200
