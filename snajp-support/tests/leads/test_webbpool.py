"""Webbpoolen (plan 2026-10-08): in, bedöm, fördela efter län, bara bolagsnivå."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app.leads import korning, webbpool
from app.storage.memory import MemoryStorage

MIGRATION = Path(__file__).resolve().parents[3] / "db/migrations/20261008150000_108_webbpool.sql"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def pool_pa(monkeypatch):
    monkeypatch.setenv("WEBBPOOL", "1")
    monkeypatch.setenv("WEBBPOOL_FORDELNING", "1")
    monkeypatch.setenv("WEBBPOOL_MOTTAGARE", json.dumps({
        "alunix": ["vastra-gotalands-lan", "hallands-lan"],
        "umea-webbdesign": ["vasterbottens-lan", "norrbottens-lan"],
    }))
    monkeypatch.setenv("WEBBPOOL_INSPIRATION", "alunix")


def test_lanet_ur_merinfo_orten_och_postnumret():
    assert webbpool.lan_for({"lan": "Västra Götalands län"}) == "vastra-gotalands-lan"
    assert webbpool.lan_for({"ort": "Umeå"}) == "vasterbottens-lan"
    assert webbpool.lan_for({"postnr": "434 91"}) == "hallands-lan"
    assert webbpool.lan_for({"postnr": "111 22"}) is None


def test_inv_sec_008_inga_personuppgifter_i_poolen():
    """Kandidatens kontaktfält når aldrig poolraden, och tabellen har inga
    kolumner för dem eller för vilken kund som hittade bolaget."""
    kandidat = {"company_name": "X AB", "website": "https://x.se", "contact_name": "Anna", "contact_email": "a@x.se",
                "contact_phone": "070", "vd_namn": "Anna", "tenant_id": "t1",
                "kontakt_profil_url": "https://www.linkedin.com/in/anna"}
    # Profiladressen (migration 203) är en personuppgift (granskningen 2026-12-06).
    assert "kontakt_profil_url" in webbpool.PERSONFALT
    rad = webbpool.bolagsrad(kandidat, "korning")
    assert set(rad) <= {"doman", *webbpool.POOLFALT}
    sql = MIGRATION.read_text(encoding="utf-8")
    tabell = re.search(r"create table if not exists public\.webbpool \((.*?)\n\);", sql, re.S).group(1)
    kolumner = {rad.split()[0] for rad in tabell.strip().splitlines()}
    assert kolumner == {"doman", "created_at", "sedd_at", *webbpool.POOLFALT}
    assert not kolumner & {*webbpool.PERSONFALT, "tenant_id"}


def test_webbyraer_och_mottagare_ar_aldrig_kalla(pool_pa):
    assert webbpool.utesluten_kalla({"id": "1", "slug": "alunix"})
    assert webbpool.utesluten_kalla({"id": "2", "slug": "annan", "segment": "webbyra"})
    assert not webbpool.utesluten_kalla({"id": "3", "slug": "redovisning"})


@pytest.mark.anyio
async def test_hela_kedjan_fordelar_efter_lan_en_gang(pool_pa, monkeypatch):
    storage = MemoryStorage()
    kalla = await storage.create_tenant(slug="redovisning", name="Källa")
    alunix = await storage.create_tenant(slug="alunix", name="Alunix")
    umea = await storage.create_tenant(slug="umea-webbdesign", name="Umeå Webbdesign")

    k: dict = {}
    for kand in (
        {"company_name": "Gbg Bygg AB", "website": "https://www.gbgbygg.se/om", "ort": "Göteborg", "contact_email": "vd@gbgbygg.se"},
        {"company_name": "Umeå Golv AB", "website": "https://umeagolv.se", "postnr": "903 25"},
        {"company_name": "Snygg AB", "website": "https://snygg.se", "ort": "Göteborg"},
        {"company_name": "Proffs AB", "website": "https://proffs.se", "ort": "Mölndal"},
        {"company_name": "Malmö AB", "website": "https://malmo.se", "postnr": "211 20"},
    ):
        korning.pool_in(k, kand)

    nivaer = {"gbgbygg.se": "akut", "umeagolv.se": "dalig", "snygg.se": "mycket_bra", "proffs.se": "bra",
              "malmo.se": "dalig"}

    async def bedom_en(rad, befintlig=None):
        return {"webbniva": nivaer[rad["doman"]], "modernitet": 3, "brister": ["Liten text"]}

    monkeypatch.setattr(webbpool, "bedom_en", bedom_en)
    await webbpool.efter_korning(storage, k, kalla["id"])

    def rader(tenant):
        return [i for i in storage.lead_list_items if i["tenant_id"] == tenant["id"]]

    assert {r["company_name"] for r in rader(alunix)} == {"Gbg Bygg AB", "Snygg AB"}
    assert {r["company_name"] for r in rader(umea)} == {"Umeå Golv AB"}
    assert all(not r.get("contact_email") and r["source_name"] == "webbpool" for r in rader(alunix))
    gbg = next(r for r in rader(alunix) if r["company_name"] == "Gbg Bygg AB")
    assert gbg["webbniva"] == "akut" and gbg["lan"] == "vastra-gotalands-lan" and gbg["website"] == "https://www.gbgbygg.se/"
    titlar = {lista["titel"] for lista in await storage.list_lead_lists(alunix["id"])}
    assert any(t.startswith("Webbleads vecka") for t in titlar) and any(t.startswith("Inspiration") for t in titlar)

    # En andra körning med samma bolag fördelar ingenting nytt.
    await webbpool.efter_korning(storage, k, kalla["id"])
    assert len(rader(alunix)) == 2 and len(rader(umea)) == 1


@pytest.mark.anyio
async def test_okand_bedomning_provas_igen(pool_pa):
    """En bedömning utan skärmbild (okand) räknas inte som färsk: domänen
    bedöms om när nästa körning passerar den, inte först efter 30 dagar."""
    from datetime import UTC, datetime

    storage = MemoryStorage()
    kalla = await storage.create_tenant(slug="redovisning", name="Redovisning")
    k: dict = {}
    korning.pool_in(k, {"company_name": "Gbg Bygg AB", "website": "https://gbgbygg.se", "ort": "Göteborg"})
    assert await webbpool.mata_in(storage, k, kalla["id"]) == ["gbgbygg.se"]
    await storage.webbpool_spara({"doman": "gbgbygg.se", "webbniva": "okand", "webbrevision": {"pagespeed": {}},
                                  "bedomd_at": datetime.now(UTC)})
    assert await webbpool.mata_in(storage, k, kalla["id"]) == ["gbgbygg.se"]
    await storage.webbpool_spara({"doman": "gbgbygg.se", "webbniva": "akut", "webbrevision": {"platshallare": "x"},
                                  "bedomd_at": datetime.now(UTC)})
    assert await webbpool.mata_in(storage, k, kalla["id"]) == []


@pytest.mark.anyio
async def test_mottagarens_egen_korning_matas_inte_in(pool_pa):
    storage = MemoryStorage()
    alunix = await storage.create_tenant(slug="alunix", name="Alunix")
    k: dict = {}
    korning.pool_in(k, {"company_name": "Gbg Bygg AB", "website": "https://gbgbygg.se", "ort": "Göteborg"})
    assert await webbpool.mata_in(storage, k, alunix["id"]) == []
    assert storage.webbpool == {}


@pytest.mark.anyio
async def test_fordelningen_ar_av_utan_flaggan(pool_pa, monkeypatch):
    monkeypatch.setenv("WEBBPOOL_FORDELNING", "")
    assert await webbpool.fordela(MemoryStorage()) == {}


@pytest.mark.anyio
async def test_farsk_bedomning_ateranvands_gammal_gors_om():
    """Processa om på en webbpoollista: listans sidkritik blir researchens
    underlag i stället för en ny, betald bedömning (plan 2026-10-08)."""
    from datetime import UTC, datetime, timedelta

    storage = MemoryStorage()
    farsk = {"webbniva": "akut", "platshallare": "parkerad domän", "bedomd": datetime.now(UTC).isoformat()}
    assert await webbpool.farsk_revision(storage, {"website": None, "webbrevision": farsk}) == farsk
    gammal = {**farsk, "bedomd": (datetime.now(UTC) - timedelta(days=40)).isoformat()}
    assert await webbpool.farsk_revision(storage, {"website": None, "webbrevision": gammal}) is None
    await storage.webbpool_spara({"doman": "x.se", "website": "https://x.se/", "webbniva": "dalig",
                                  "webbrevision": {"modernitet": 4}, "bedomd_at": datetime.now(UTC)})
    rev = await webbpool.farsk_revision(storage, {"website": "https://www.x.se/kontakt"})
    assert rev == {"modernitet": 4, "webbniva": "dalig"}


@pytest.mark.anyio
async def test_bedomningen_ar_hemlig_utom_for_webbyraerna(monkeypatch):
    """Antons regel 2026-10-08: bara Admin, Alunix och Umeå Webbdesign ser
    webbplatsbedömningen."""
    monkeypatch.delenv("WEBBBEDOMNING_SYNLIG", raising=False)
    monkeypatch.delenv("WEBBPOOL_MOTTAGARE", raising=False)
    monkeypatch.delenv("WEBBPOOL_INSPIRATION", raising=False)
    storage = MemoryStorage()
    alunix = await storage.create_tenant(slug="kund-ea08b974", name="Alunix workspace")
    annan = await storage.create_tenant(slug="redovisning", name="Annan")
    assert await webbpool.far_se(storage, alunix["id"])
    assert not await webbpool.far_se(storage, annan["id"])
    assert not await webbpool.far_se(storage, None)
    rad = {"company_name": "X", "webbrevision": {"modernitet": 3}, "webbniva": "dalig"}
    assert webbpool.dolj(rad) == {"company_name": "X"}


@pytest.mark.anyio
async def test_postgres_sparar_bedomningen_med_update_inte_upsert():
    """Livetestet 2026-10-08: en upsert utan website föll på NOT NULL innan
    konflikten avgjordes. En bedömning på en befintlig rad är en UPDATE."""
    from app.storage.postgres import PostgresStorage

    sql: list[str] = []

    class Conn:
        async def execute(self, q, *args):
            sql.append(q)

    class Acquire:
        async def __aenter__(self):
            return Conn()

        async def __aexit__(self, *a):
            return False

    class Pool:
        def acquire(self):
            return Acquire()

    storage = PostgresStorage.__new__(PostgresStorage)
    storage.pool = Pool()
    await storage.webbpool_spara({"doman": "x.se", "webbniva": "dalig", "webbrevision": {"modernitet": 4}})
    await storage.webbpool_spara({"doman": "x.se", "website": "https://x.se/"})
    assert sql[0].startswith("update webbpool") and "insert" in sql[1]


@pytest.mark.anyio
async def test_korningens_slut_startar_webbpoolen_en_gang(monkeypatch):
    """Kroken i api/leads._fyll_pa_last: när körningen är slutgiltig startas
    webbpoolen med körningens bolag, och en väckning till startar den inte igen."""
    import asyncio

    from app.api import leads as leads_api
    from app.main import app

    anrop: list[dict] = []

    async def efter(storage, k, tenant_id):
        anrop.append(k)

    monkeypatch.setattr(webbpool, "efter_korning", efter)
    async with app.router.lifespan_context(app):
        state = app.state
        tenant = await state.storage.create_tenant(slug="kalla-ab", name="Källa AB")
        kund = {"tenant_id": tenant["id"], "tenant_name": "Källa AB"}
        batch = await state.jobs.create(tenant_id=tenant["id"], status="processing")
        k = korning.ny_korning(mal=1, scope="research", overrides=None, is_test=True)
        k["rundor"] = korning.MAX_RUNDOR  # slut på kandidater: körningen avslutas direkt
        korning.pool_in(k, {"company_name": "Gbg Bygg AB", "website": "https://gbgbygg.se", "ort": "Göteborg"})
        await state.jobs.complete(batch, {"fase": "research", "jobs": [], "count": 0, "korning": k})
        await leads_api._spara_korning(state, tenant["id"], batch, k)
        await leads_api._fyll_pa_last(state, kund, batch)
        await leads_api._fyll_pa_last(state, kund, batch)
        await asyncio.sleep(0)
    assert len(anrop) == 1
    assert list(anrop[0]["webbpool"]) == ["gbgbygg.se"]


@pytest.mark.anyio
async def test_bakatfyllnaden_startar_bara_for_hand_och_med_kredit(pool_pa, monkeypatch):
    """Antons beställning 2026-11-22: gamla leads bedöms och fördelas bara när
    bakåtfyllnaden startas för hand, och inte när ScrapeGraphs saldo är för
    lågt. En okänd bedömning tas med, en riktig gör det inte."""
    import asyncio
    from datetime import UTC, datetime

    storage = MemoryStorage()
    kalla = await storage.create_tenant(slug="redovisning", name="Källa")
    alunix = await storage.create_tenant(slug="alunix", name="Alunix")
    await storage.create_tenant(slug="umea-webbdesign", name="Umeå Webbdesign")
    for namn, webb in (("Gbg Bygg AB", "https://gbgbygg.se"), ("Klar AB", "https://klar.se"),
                       ("Okand AB", "https://okand.se")):
        p = await storage.create_prospect(kalla["id"], company_name=namn, origin="iris")
        rad = next(x for x in storage.prospects[kalla["id"]] if x["id"] == p["id"])
        rad.update(website=webb, ort="Göteborg")
    await storage.webbpool_spara({"doman": "klar.se", "website": "https://klar.se/", "webbniva": "bra",
                                  "bedomd_at": datetime.now(UTC)})
    await storage.webbpool_spara({"doman": "okand.se", "website": "https://okand.se/", "webbniva": "okand",
                                  "bedomd_at": datetime.now(UTC)})

    anrop: list[str] = []

    async def bedom_en(rad, befintlig=None):
        anrop.append(rad["doman"])
        return {"webbniva": "akut", "platshallare": "parkerad"}

    monkeypatch.setattr(webbpool, "bedom_en", bedom_en)

    torr = await webbpool.bakatfyll(storage, apply=False)
    assert torr["kvar_att_bedoma"] == 2 and not torr["startad"] and anrop == []

    monkeypatch.setattr(webbpool, "scrapegraph_krediter", lambda: 1)
    for_lite = await webbpool.bakatfyll(storage, apply=True)
    assert not for_lite["startad"] and "krediter" in for_lite["fel"] and anrop == []

    monkeypatch.setattr(webbpool, "scrapegraph_krediter", lambda: 100)
    start = await webbpool.bakatfyll(storage, apply=True)
    assert start["startad"]
    for _ in range(50):
        if not webbpool._bakatfyll.get("pagar"):
            break
        await asyncio.sleep(0.01)
    assert sorted(anrop) == ["gbgbygg.se", "okand.se"]
    assert (await webbpool.bakatfyll_lage(storage))["kvar_att_bedoma"] == 0
    assert {i["company_name"] for i in storage.lead_list_items if i["tenant_id"] == alunix["id"]} == {
        "Gbg Bygg AB", "Okand AB"}


@pytest.mark.anyio
async def test_pagespeed_dator_ar_gratisreserven_for_skarmbilden(monkeypatch):
    """Utan ScrapeGraph-bild tas PageSpeeds datorbild (med nyckel), och
    bildkällan sparas. Antons beställning 2026-11-22."""
    from app.leads import webbrevision

    strategier: list[str] = []

    async def pagespeed(url, strategi):
        strategier.append(strategi)
        return {"prestanda": 40, "skarmbild": f"data:image/png;base64,{strategi}"}

    async def ingen_bild(url, bara_stealth=False):
        return None

    sedda: list[str] = []

    async def visuell(url, bild, fakta):
        sedda.append(bild)
        return {"modernitet": 4, "top_3_brister": ["Liten text"]}

    monkeypatch.setenv("LEADS_WEBBREVISION", "1")
    monkeypatch.setattr(webbrevision, "pagespeed", pagespeed)
    monkeypatch.setattr(webbrevision, "skarmbild_via_scrapegraph", ingen_bild)
    monkeypatch.setattr(webbrevision, "visuell", visuell)
    monkeypatch.setattr(webbrevision, "_psi_nyckel", lambda: True)
    rev = await webbrevision.revidera("https://exempel.se", {})
    assert strategier == ["mobile", "desktop"] and sedda == ["data:image/png;base64,desktop"]
    assert rev["bildkalla"] == "pagespeed_dator" and rev["webbniva"] == "dalig"

    strategier.clear()
    monkeypatch.setattr(webbrevision, "_psi_nyckel", lambda: False)
    rev = await webbrevision.revidera("https://exempel.se", {})
    assert strategier == ["mobile"] and rev["bildkalla"] == "pagespeed_mobil"


def test_dolj_lista_gommer_bara_webbpoolens_kalla():
    """INV-SEC-008: en kund utan bedömningen ser aldrig att en lista kom ur
    webbpoolen. Andra listor är orörda."""
    pool = {"id": "1", "titel": "T", "kalla": "webbpool"}
    assert webbpool.dolj_lista(pool) == {"id": "1", "titel": "T", "kalla": webbpool.NEUTRAL_KALLA}
    assert pool["kalla"] == "webbpool", "originalet ändras inte"
    for kalla in ("sok", "kombinerad", "import", "crm", "saljlista"):
        assert webbpool.dolj_lista({"kalla": kalla}) == {"kalla": kalla}
    rad = {"company_name": "X", "lan": "hallands-lan", "webbniva": "akut", "webbrevision": {},
           "source_name": "webbpool", "signal_detalj": "Akut"}
    assert webbpool.dolj_listrad(rad) == {"company_name": "X", "source_name": None, "signal_detalj": None}


def test_varje_kundvag_med_listhuvuden_gar_genom_grinden():
    """INV-SEC-008, vakten: en kundväg (inte admin_*) som läser listhuvuden
    ur lagringen ska gömma webbpoolens källa med webbpool.dolj_lista, och en
    som läser listrader ska gömma bedömningen med dolj_listrad. En ny väg som
    glömmer grinden fäller testet. Undantag står här med skälet."""
    api = Path(__file__).resolve().parents[2] / "app" / "api"
    #: Läser listrader utan att svara med dem: importens dubblettkontroll
    #: (leads_suite) och kampanjens mottagare, som går genom den grindade
    #: _befordra_listrad (leads_kampanjer).
    bara_internt = {"leads_suite.py", "leads_kampanjer.py"}
    fel = []
    for fil in sorted(api.glob("*.py")):
        if fil.name.startswith("admin_"):
            continue
        kod = fil.read_text(encoding="utf-8")
        if "list_lead_lists(" in kod and "dolj_lista(" not in kod:
            fel.append(f"{fil.name}: list_lead_lists utan webbpool.dolj_lista")
        # listrad_for_kund går genom dolj_listrad (och spårets grind, granskningen 2026-12-06).
        grindad = "dolj_listrad(" in kod or "listrad_for_kund(" in kod
        if "list_lead_list_items(" in kod and fil.name not in bara_internt and not grindad:
            fel.append(f"{fil.name}: list_lead_list_items utan webbpool.dolj_listrad eller listrad_for_kund")
    assert not fel, "; ".join(fel)


# -- Mottagarens kundlista (P10, 2026-12-05) ----------------------------------


@pytest.mark.anyio
async def test_mottagarens_kundlista_haller_bolaget_utanfor_veckolistan(pool_pa, monkeypatch):
    """Webbyråns egna kunder ska inte komma tillbaka som webbleads. Kunden kan
    stå i webbyråns lista under ett annat namn än registrets: då avgör domänen."""
    storage = MemoryStorage()
    kalla = await storage.create_tenant(slug="redovisning", name="Källa")
    alunix = await storage.create_tenant(slug="alunix", name="Alunix")
    kunder = await storage.create_lead_list(alunix["id"], titel="Befintliga kunder", icp={}, antal=3, kalla="crm")
    await storage.add_lead_list_item(alunix["id"], list_id=kunder["id"], company_name="Namnkunden AB")
    await storage.add_lead_list_item(alunix["id"], list_id=kunder["id"], company_name="Varumärket",
                                     website="https://www.domankunden.se/start")
    await storage.add_lead_list_item(alunix["id"], list_id=kunder["id"], company_name="Nummerkunden",
                                     orgnr="556036-0793")

    k: dict = {}
    for kand in (
        {"company_name": "Namnkunden AB", "website": "https://namnkunden.se", "ort": "Göteborg"},
        {"company_name": "Domänkunden Registernamn AB", "website": "https://domankunden.se", "ort": "Göteborg"},
        {"company_name": "Helt Annat Namn AB", "orgnr": "5560360793", "website": "https://nummerkunden.se",
         "ort": "Göteborg"},
        {"company_name": "Fria Bolaget AB", "website": "https://fria.se", "ort": "Göteborg"},
    ):
        korning.pool_in(k, kand)

    async def bedom_en(rad, befintlig=None):
        return {"webbniva": "akut", "modernitet": 2, "brister": ["Liten text"]}

    monkeypatch.setattr(webbpool, "bedom_en", bedom_en)
    await webbpool.efter_korning(storage, k, kalla["id"])

    fatt = {i["company_name"] for i in storage.lead_list_items
            if i["tenant_id"] == alunix["id"] and i["list_id"] != kunder["id"]}
    assert fatt == {"Fria Bolaget AB"}
    # Bolagen prövas inte igen i nästa fördelning: de är märkta som fördelade.
    await webbpool.fordela(storage)
    assert {i["company_name"] for i in storage.lead_list_items
            if i["tenant_id"] == alunix["id"] and i["list_id"] != kunder["id"]} == {"Fria Bolaget AB"}


@pytest.mark.anyio
async def test_bakatfyllnaden_tar_aldrig_kallkundens_kundlista(pool_pa, monkeypatch):
    """Granskningen av P10 2026-12-06, fynd 1c: bakåtfyllnaden läste varje lista
    hos källkunden, också kundlistan (`kalla='crm'`), och kundens egna kunder hamnade
    i poolen och i en webbyrås veckolista. Kundlistan och en skyddad lista är kundens
    spärr, aldrig källa; en vanlig leadslista är det."""
    storage = MemoryStorage()
    kalla = await storage.create_tenant(slug="redovisning", name="Källa")
    alunix = await storage.create_tenant(slug="alunix", name="Alunix")
    kunder = await storage.create_lead_list(kalla["id"], titel="Befintliga kunder", icp={}, antal=1, kalla="crm")
    await storage.add_lead_list_item(kalla["id"], list_id=kunder["id"], company_name="Källans Kund AB",
                                     website="https://kallanskund.se", ort="Göteborg")
    skyddad = await storage.skapa_skyddad_lista(kalla["id"], titel="Skyddad")
    # En skyddad lista bär inga rader; skulle en ändå hamna där får den inte bli källa.
    await storage.add_lead_list_item(kalla["id"], list_id=skyddad["id"], company_name="Skyddad Kund AB",
                                     website="https://skyddadkund.se", ort="Göteborg")
    leads = await storage.create_lead_list(kalla["id"], titel="Bygg i Göteborg", icp={}, antal=1)
    await storage.add_lead_list_item(kalla["id"], list_id=leads["id"], company_name="Listans Lead AB",
                                     website="https://listanslead.se", ort="Göteborg")

    per_kund = await webbpool._kandidater_per_kund(storage)
    namn = {r["company_name"] for r in per_kund.get(str(kalla["id"]), [])}
    assert namn == {"Listans Lead AB"}

    async def bedom_en(rad, befintlig=None):
        return {"webbniva": "akut", "modernitet": 2, "brister": ["Liten text"]}

    monkeypatch.setattr(webbpool, "bedom_en", bedom_en)
    for rad in per_kund[str(kalla["id"])]:
        await storage.webbpool_spara(rad)
    await webbpool.bedom(storage, [r["doman"] for r in per_kund[str(kalla["id"])]], str(kalla["id"]),
                         utan_dygnstak=True)
    await webbpool.fordela(storage)
    fatt = {i["company_name"] for i in storage.lead_list_items if i["tenant_id"] == alunix["id"]}
    assert "Källans Kund AB" not in fatt and "Skyddad Kund AB" not in fatt
    assert "Listans Lead AB" in fatt
