"""Granskningen av P8 (2026-12-05): de bevisade felen som tester.

Varje fall återskapar ett fel som granskaren visade med en körning (fall A–I
i granskningens prov). Facitfallen med samma mönster står också i
fixtures/efterkontroll_facit_2026-12-05.json, så att grinden håller dem.
"""

from __future__ import annotations

import pytest

from app.leads import efterkontroll
from tests.leads.test_efterkontroll_facit import PahittatNat, fall

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _pa(monkeypatch):
    monkeypatch.setenv("LEADS_EFTERKONTROLL", "1")
    monkeypatch.delenv("EFTERKONTROLL_BETALT", raising=False)


def _sida(*delar: str) -> str:
    return "<html><body>" + "".join(delar) + "</body></html>"


async def _kontrollera(f: dict, **k) -> tuple[efterkontroll.Utfall, PahittatNat]:
    nat = PahittatNat(f)
    return await efterkontroll.kontrollera(f["kandidat"], nat=nat, budget=efterkontroll.Budget(), **k), nat


# -- Fynd 3: katalogsidan som sajt -------------------------------------------------


async def test_a_katalogsidan_ur_sokningen_godtas_aldrig():
    """Fall A: sökningen gav en katalogsida med sökväg som inte stod i
    discoverys lista; den godtogs och katalogens kundtjänstadress blev
    kontakten."""
    utfall, _nat = await _kontrollera(fall("katalog_via_sokningen"))
    assert utfall.webbplats is None and utfall.kontakt is None
    [sok] = [s for s in utfall.spar["steg"] if s["steg"] == "sokning"]
    assert sok["provat"][0]["utfall"] == "inte_bolagets"


async def test_a2_katalogsidan_gor_aldrig_bolaget_till_iris_kandidat(monkeypatch):
    """Fall A2: samma genom körningens väg (_komplettera_iris)."""
    from app.leads import discovery, katalog
    from app.leads.sources import merinfo as m

    async def _webbplats(k, *, betald=True, utom=frozenset()):
        return None

    async def _kontakt(webb, vd=None, **_k):
        return None

    async def _berika(k):
        return k

    monkeypatch.setattr(m, "_webbplats", _webbplats)
    monkeypatch.setattr(discovery, "hamta_person_kontakt", _kontakt)
    monkeypatch.setattr(katalog, "berika", _berika)
    f = fall("katalog_via_sokningen")
    monkeypatch.setattr(efterkontroll, "standardnat", PahittatNat(f))
    k = {**f["kandidat"], "vd_namn": "Test Testsson", "_epost": None, "website": None, "source_name": "allabolag"}
    listspar: list[dict] = []
    ut = await m._komplettera([k], 1, lage="iris", puls=None, listspar=listspar)
    assert ut == []
    assert [r["spar"] for r in listspar] == ["ring"]
    assert listspar[0]["contact_email"] is None


async def test_sokningens_traff_kraver_namnet_i_domanen():
    """Som merinfo._webbplats: ett varumärke utan namnet i domänen fälls,
    även när namnet och org.nr står på sidan."""
    utfall, _nat = await _kontrollera(fall("sokningen_ger_annat_varumarke"))
    assert utfall.webbplats is None
    [sok] = [s for s in utfall.spar["steg"] if s["steg"] == "sokning"]
    assert sok["provat"] == [{"url": "https://lasexperten.se", "utfall": "doman_utan_namn"}]


async def test_en_adress_med_sokvag_godtas_aldrig_som_sajtens_rot():
    f = {
        "kandidat": {"company_name": "Nordbygg AB", "orgnr": "559900-3131", "ort": "Umeå"},
        "register": {"hemsidor": ["https://www.byggfirman.se/kunder/nordbygg"]},
        "sidor": {"https://www.byggfirman.se/kunder/nordbygg": _sida(
            "<h1>Nordbygg AB</h1><p>Org.nr 559900-3131, Umeå. info@byggfirman.se</p>")},
    }
    utfall, nat = await _kontrollera(f)
    assert utfall.webbplats is None
    assert utfall.spar["steg"][0]["provat"] == [
        {"url": "https://www.byggfirman.se/kunder/nordbygg", "utfall": "inte_startsida"}
    ]
    assert nat.anrop["las"] == []


async def test_sajten_ur_sokningen_ger_aldrig_en_annan_domans_adress():
    """En sajt som kom ur sökningen: kontaktadressen måste ligga på sajtens
    egen domän (webbyråns eller hotellets adress i sidfoten är någon annans)."""
    f = {
        "kandidat": {"company_name": "Hammarby Låsservice AB", "orgnr": "559900-0707", "ort": "Stockholm"},
        "sok": "https://hammarbylas.se",
        "sidor": {"https://hammarbylas.se": _sida(
            "<h1>Hammarby Låsservice AB</h1><p>Låsöppning i Stockholm. Telefon 08-55 55 55</p>",
            "<p>Sajten byggd av Webbyrån, hej@webbyran.se</p>")},
    }
    utfall, _nat = await _kontrollera(f)
    assert utfall.webbplats == "https://hammarbylas.se"
    assert not (utfall.kontakt or {}).get("contact_email")
    assert utfall.spar["utfall"] != "mejl"


# -- Fynd 4: avvecklat bara på bolagets egen sida -----------------------------------


async def test_b_ett_annat_bolags_konkurssida_kastar_inte_vart_bolag():
    """Fall B: delnamnets domän var ett annat bolags konkurssida."""
    utfall, _nat = await _kontrollera(fall("tredje_parts_konkurs"))
    assert not utfall.avvecklat and utfall.spar["utfall"] != "avvecklat"
    rader = [r for s in utfall.spar["steg"] for r in s.get("provat") or []]
    assert {"url": "https://elresurser.se", "utfall": "fel_bolag"} in rader


async def test_b2_epostdomanens_nedlagda_sida_kastar_inte_vart_bolag():
    """Fall B2: e-postens domän (redovisningsbyrån) har lagt ner."""
    f = {
        "kandidat": {"company_name": "Hagens Åkeri AB", "orgnr": "559900-1919", "ort": "Sundsvall",
                     "_epost": "hagen@gamlabyran.se"},
        "sidor": {"https://gamlabyran.se": _sida(
            "<h1>Gamla Byrån</h1><p>Vi har lagt ner verksamheten. Tack för allt.</p>")},
    }
    utfall, _nat = await _kontrollera(f)
    assert not utfall.avvecklat


async def test_bolagets_egen_avvecklingssida_kastar_bolaget():
    utfall, _nat = await _kontrollera(fall("avvecklat"))
    assert utfall.avvecklat and utfall.spar["utfall"] == "avvecklat"


# -- Fynd 6: gissade domäner ----------------------------------------------------------


async def test_d_en_namne_pa_com_godtas_inte_pa_domannamnet():
    """Fall D: hela namnet på .com, utan org.nr och utan orten."""
    utfall, _nat = await _kontrollera(fall("namne_com"))
    assert utfall.webbplats is None


async def test_com_och_nu_godtas_med_namnet_och_orten():
    for fall_id, sajt in (("com", "https://fjallvindkonsult.com"), ("nu", "https://ekdalenstradgard.nu")):
        utfall, _nat = await _kontrollera(fall(fall_id))
        assert utfall.webbplats == sajt, fall_id


async def test_bindestrecket_kraver_namnet_och_orten():
    f = {
        "kandidat": {"company_name": "Nordkust Måleri AB", "orgnr": "559900-0404", "ort": "Umeå"},
        "sidor": {"https://nordkust-maleri.se": _sida("<h1>Nordkust Måleri</h1><p>Målare i Göteborg.</p>")},
    }
    utfall, _nat = await _kontrollera(f)
    assert utfall.webbplats is None


async def test_e_en_omdirigerad_gissning_far_ingen_betald_sida():
    """Fall E: gissningen svarade på HEAD med en omdirigering bort; den lästes
    med betald JavaScript och koncernens adress blev kontakten."""
    utfall, nat = await _kontrollera(fall("omdirigerad_gissning"))
    assert utfall.webbplats is None and utfall.kontakt is None
    assert nat.anrop["las_js"] == []
    assert utfall.spar["kostnad"]["js_sidor"] == 0


async def test_e2_en_gissning_last_med_javascript_kraver_namnet_och_orten():
    """Samma omdirigering som nätet inte ser: sidan läst med JavaScript bär
    orten men inte namnet, och godtas inte."""
    f = {**fall("omdirigerad_gissning"), "omdirigerade": {}, "levande": ["https://sveabygg.se"]}
    utfall, nat = await _kontrollera(f)
    assert nat.anrop["las_js"] == ["https://sveabygg.se"]
    assert utfall.webbplats is None


async def test_en_gissning_last_med_javascript_godtas_med_namnet_och_orten():
    utfall, nat = await _kontrollera(fall("javascript"))
    assert utfall.webbplats == "https://ljusgardenelektriska.se"
    assert len(nat.anrop["las_js"]) == 1


# -- Standardlägen: sökningen kostar bara när anropet gick iväg ----------------------


async def test_sokningen_kostar_bara_nar_anropet_gick_ivag():
    f = fall("ingenting")
    budget = efterkontroll.Budget(sokningar=5)
    nat = PahittatNat(f, sok_fel=efterkontroll.EJ_ANROPAD + "Ingen Gemini-nyckel")
    utfall = await efterkontroll.kontrollera(f["kandidat"], nat=nat, budget=budget)
    assert nat.anrop["sok"] == [f["kandidat"]["company_name"]]
    assert utfall.spar["kostnad"]["sokningar"] == 0 and budget.anvant["sokningar"] == 0
    assert {"steg": "sokning", "skal": "nyckel_saknas"} in utfall.spar["stangt"]


async def test_riktiga_natet_skiljer_ett_anrop_som_aldrig_gick_ivag(monkeypatch):
    from app.leads import discovery

    async def utan_nyckel(prompt: str) -> str:
        raise discovery.DiscoveryError("Ingen Gemini-nyckel, sokningen kan inte kora.")

    monkeypatch.setattr(discovery, "_gemini_med_sokning", utan_nyckel)
    url, fel = await efterkontroll.RiktigtNat().sok("Svea Elresurser AB", "Sundsvall")
    assert url is None and fel.startswith(efterkontroll.EJ_ANROPAD)

    async def kvot_slut(prompt: str) -> str:
        discovery._SOKNING_ANROPAD.set(True)
        raise discovery.DiscoveryError("Sokningen avvisades (429).")

    monkeypatch.setattr(discovery, "_gemini_med_sokning", kvot_slut)
    url, fel = await efterkontroll.RiktigtNat().sok("Svea Elresurser AB", "Sundsvall")
    assert url is None and "429" in fel and not fel.startswith(efterkontroll.EJ_ANROPAD)


# -- Fynd 5: enskilda firmor ------------------------------------------------------------

ANNAS_NAT = {"kandidat": {}, "sidor": {"https://annasmaleri.se": _sida(
    "<h1>Annas Måleri</h1><p>Målare i Sundsvall.</p>",
    "<p>Telefon: 070-111 22 33 E-post: anna@annasmaleri.se</p>",
)}}
ENSKILD = {"company_name": "Annas Måleri", "orgnr": "800312-1234", "ort": "Sundsvall", "vd_namn": None,
           "_telefon": "070-111 22 33", "_epost": None, "website": None}


async def test_c_svepet_efter_korningen_ror_aldrig_en_enskild_firma(monkeypatch):
    """Fall C: en enskild firmas rad bland ej kvalificerade fick telefon och
    mejl i svepet. Enskilda firmor är personuppgifter (NIX, regel 15)."""
    from types import SimpleNamespace

    from app.api.leads import _spara_korning, _spara_listspar
    from app.jobs.store import MemoryJobStore
    from app.leads.sources import merinfo as m
    from app.storage.memory import MemoryStorage

    storage, jobs = MemoryStorage(), MemoryJobStore()
    tid = (await storage.create_tenant(slug="ek-enskild", name="Enskild"))["id"]
    assert m.ar_enskild(ENSKILD)
    spar, skal = m.fordela(ENSKILD, None)
    assert spar == "ej_kvalificerad"
    k = {"listspar": [m._listrad({**ENSKILD, "_ensam_vd_telefon": None}, skal)], "is_test": False,
         "jobs": [], "klar": True}
    state = SimpleNamespace(storage=storage, jobs=jobs)
    batch = await jobs.create(tenant_id=tid, status="processing")
    await _spara_listspar(storage, tid, k)
    await jobs.complete(batch, {"fase": "research", "jobs": [], "count": 0, "korning": k})
    await _spara_korning(state, tid, batch, k)
    nat = PahittatNat(ANNAS_NAT)
    monkeypatch.setattr(efterkontroll, "standardnat", nat)
    forlopp = await efterkontroll.svep_efter_korning(state, tid, batch)
    [item] = await storage.list_lead_list_items(tid, k["listspar_lista"])
    assert forlopp["totalt"] == 0
    assert item["contact_phone"] is None and item["contact_email"] is None and item.get("kontaktspar") is None
    assert nat.anrop == {"head": [], "las": [], "las_js": [], "sok": [], "stannar": []}


async def test_kontrollen_av_en_sparad_enskild_firma_skriver_ingenting():
    from app.storage.memory import MemoryStorage

    storage = MemoryStorage()
    tid = (await storage.create_tenant(slug="ek-enskild2", name="Enskild"))["id"]
    p = await storage.create_prospect(tid, company_name="Annas Måleri", origin="ring",
                                      profil={"orgnr": "800312-1234", "ort": "Sundsvall"})
    nat = PahittatNat(ANNAS_NAT)
    utfall = await efterkontroll.kontrollera_rad(
        storage, tid, await storage.get_prospect(tid, p["id"]), typ="prospekt", nar="dagligt",
        budget=efterkontroll.Budget(), nat=nat,
    )
    assert utfall is None
    rad = await storage.get_prospect(tid, p["id"])
    assert rad.get("kontaktspar") is None and rad.get("contact_email") is None
    assert nat.anrop["las"] == [] and nat.anrop["sok"] == []


async def test_dagliga_urvalet_tar_aldrig_en_enskild_firma():
    from datetime import datetime, timedelta, timezone

    from app.storage.memory import MemoryStorage

    storage = MemoryStorage()
    tid = (await storage.create_tenant(slug="ek-enskild3", name="Enskild"))["id"]
    await storage.create_prospect(tid, company_name="Annas Måleri", origin="ring", profil={"orgnr": "800312-1234"})
    bolag = await storage.create_prospect(tid, company_name="Alfa AB", origin="ring", profil={"orgnr": "556000-0001"})
    lista = await storage.create_lead_list(tid, titel="Ej kvalificerade, Iris", icp={}, antal=2)
    await storage.add_lead_list_item(tid, list_id=lista["id"], company_name="Annas Måleri", orgnr="800312-1234",
                                     signal="listspar", signal_detalj="Enskild firma")
    nu = datetime.now(timezone.utc)
    urval = await storage.efterkontroll_urval(
        tid, aldre_an=nu + timedelta(minutes=1), skapad_efter=nu - timedelta(days=90), limit=10
    )
    assert [r["id"] for r in urval] == [bolag["id"]]


# -- Fynd 2: INV-DATA-005, det dagliga svepet håller inte gamla rader vid liv ----------


async def _ringkund(slug: str, *namn: str):
    from app.storage.memory import MemoryStorage

    storage = MemoryStorage()
    tid = (await storage.create_tenant(slug=slug, name=slug))["id"]
    ider = []
    for i, n in enumerate(namn):
        p = await storage.create_prospect(
            tid, company_name=n, origin="ring", profil={"orgnr": f"559900-40{i:02d}", "ort": "Sundsvall"}
        )
        ider.append(p["id"])
    return storage, tid, ider


async def test_en_rad_aldre_an_fonstret_ror_det_dagliga_svepet_aldrig():
    from datetime import datetime, timedelta, timezone

    storage, tid, (gammal, ny) = await _ringkund("ek-fonster", "Gammal AB", "Ny AB")
    nu = datetime.now(timezone.utc)
    for p in storage.prospects[tid]:
        if p["id"] == gammal:
            p["created_at"] = (nu - timedelta(days=efterkontroll.FONSTER_DAGAR + 1)).isoformat()
    nat = PahittatNat(fall("ingenting"))
    ut = await efterkontroll.svep_kund(storage, tid, nu=nu, nat=nat)
    assert ut["klara"] == 1
    rader = {p["id"]: p for p in storage.prospects[tid]}
    assert rader[gammal].get("kontaktspar") is None and rader[gammal].get("efterkontroll_at") is None
    assert rader[ny]["kontaktspar"]["nar"] == "dagligt"


async def test_det_dagliga_svepet_skriver_en_rad_hogst_tva_ganger(monkeypatch):
    """Första passet och ett enda nytt försök när kvoten stängde sökningen;
    aldrig en tredje skrivning, och aldrig en periodisk omkontroll."""
    from datetime import datetime, timedelta, timezone

    monkeypatch.setenv("EFTERKONTROLL_BETALT_DAGLIGT", "1")
    storage, tid, (rad_id,) = await _ringkund("ek-tva", "Kvot AB")
    nu = datetime.now(timezone.utc)
    skrivningar = []
    for dag in range(4):
        nat = PahittatNat(fall("ingenting"), sok_fel="429 RESOURCE_EXHAUSTED")
        efterkontroll._SOK_STANGD_TILL[0] = 0.0
        ut = await efterkontroll.svep_kund(storage, tid, nu=nu + timedelta(days=2 * dag), nat=nat)
        skrivningar.append(ut["klara"])
    rad = await storage.get_prospect(tid, rad_id)
    assert skrivningar == [1, 1, 0, 0]
    assert rad["kontaktspar"]["dagliga"] == 2 and rad["kontaktspar"]["omprova"] is True


async def test_en_hel_kontroll_tas_aldrig_om_av_det_dagliga_svepet():
    from datetime import datetime, timedelta, timezone

    storage, tid, (rad_id,) = await _ringkund("ek-hel", "Hel AB")
    nu = datetime.now(timezone.utc)
    forsta = await efterkontroll.svep_kund(storage, tid, nu=nu, nat=PahittatNat(fall("ingenting")))
    senare = await efterkontroll.svep_kund(
        storage, tid, nu=nu + timedelta(days=30), nat=PahittatNat(fall("ingenting"))
    )
    assert (forsta["klara"], senare["klara"]) == (1, 0)


# -- Standardlägen ------------------------------------------------------------------------


async def test_det_dagliga_svepet_kor_inga_betalda_steg_som_standard(monkeypatch):
    """EFTERKONTROLL_BETALT_DAGLIGT är av tills Anton sagt ja: ingen sökning,
    ingen sida med JavaScript. En rad som bara blev ofullständig av det tas
    inte om."""
    from datetime import datetime, timezone

    monkeypatch.delenv("EFTERKONTROLL_BETALT_DAGLIGT", raising=False)
    storage, tid, (rad_id,) = await _ringkund("ek-gratis", "Gratis AB")
    nat = PahittatNat(fall("ingenting"))
    await efterkontroll.svep_kund(storage, tid, nu=datetime.now(timezone.utc), nat=nat)
    spar = (await storage.get_prospect(tid, rad_id))["kontaktspar"]
    assert nat.anrop["sok"] == [] and nat.anrop["las_js"] == []
    assert {"steg": "sokning", "skal": "avstangt"} in spar["stangt"]
    assert spar["omprova"] is False


async def test_demokunderna_far_inget_dagligt_svep(monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace

    from app.config import DEFAULT_TENANT_ID
    from app.storage.memory import MemoryStorage

    storage = MemoryStorage()
    riktig = (await storage.create_tenant(slug="ek-riktig", name="Riktig"))["id"]
    await storage.create_prospect(DEFAULT_TENANT_ID, company_name="Demo AB", origin="ring",
                                  profil={"orgnr": "559900-4100"})
    sedda: list[str] = []

    async def svep_kund(_storage, tid, **_k):
        sedda.append(tid)
        return {"klara": 0}

    monkeypatch.setattr(efterkontroll, "svep_kund", svep_kund)
    await efterkontroll.dagligt_svep(SimpleNamespace(storage=storage), nu=datetime.now(timezone.utc))
    assert riktig in sedda and DEFAULT_TENANT_ID not in sedda


# -- Fynd 8: ett fel när listspåret sparas hörs ----------------------------------------


async def test_ett_fel_nar_listsparet_sparas_loggas_och_star_i_rapporten(monkeypatch, caplog):
    """Deployordningen (koden före migration 190) eller ett annat fel i
    add_lead_list_item fick inte försvinna tyst: det loggas som fel och står
    i körningens rapport, på svenska och engelska. Beteendet i övrigt är
    som förut (körningen fälls inte)."""
    import logging

    from app.api.leads import _spara_listspar
    from app.leads import korning
    from app.storage.memory import MemoryStorage

    storage = MemoryStorage()
    tid = (await storage.create_tenant(slug="ek-listfel", name="Listfel"))["id"]

    async def faller(*_a, **_k):
        raise RuntimeError('column "kontaktspar" does not exist')

    monkeypatch.setattr(storage, "add_lead_list_item", faller)
    k = {"listspar": [{"company_name": "Ett AB", "spar": "ej_kvalificerad", "signal_detalj": "Utan webbplats"}],
         "is_test": False}
    with caplog.at_level(logging.ERROR):
        await _spara_listspar(storage, tid, k)
    assert k["listspar_fel"] == "RuntimeError"
    assert any(r.levelno >= logging.ERROR and "Listspåret" in r.getMessage() for r in caplog.records)
    tillstand = {"undersokta": 1, "tratt": [], "levererade": 0, "mal": 1, **k}
    assert "gick inte att spara" in korning.sammanfatta(tillstand)
    assert "could not be saved" in korning.sammanfatta_en(tillstand)


# -- Övrigt ------------------------------------------------------------------------------

SPAR_FORE = {"v": 1, "nar": "fore_placering", "utfall": "mejl", "steg": [], "stangt": [],
             "kostnad": {"sokningar": 1, "js_sidor": 2}, "ofullstandig": False, "omprova": False}


async def test_kontrollen_fore_placeringen_raknas_nar_rundan_slas_in():
    """_forlopp_fore läste k["kandidater"], som motorn redan tömt när svepet
    startar: till_iris blev 0. Nu räknas det när rundan slås in i körningen."""
    from types import SimpleNamespace

    from app.api.leads import _sla_in_sokrunda, _spara_korning
    from app.jobs.store import MemoryJobStore
    from app.storage.memory import MemoryStorage

    storage, jobs = MemoryStorage(), MemoryJobStore()
    tid = (await storage.create_tenant(slug="ek-fore", name="Fore"))["id"]
    state = SimpleNamespace(storage=storage, jobs=jobs)
    batch = await jobs.create(tenant_id=tid, status="processing")
    k = {"listspar": [], "is_test": False, "jobs": [], "kandidater": [], "tratt": [], "rundor": 0,
         "mal": 1, "levererade": 0}
    await jobs.complete(batch, {"fase": "research", "jobs": [], "count": 0, "korning": k})
    await _spara_korning(state, tid, batch, k)
    tmp = {
        "kandidater": [{"company_name": "Svea Elresurser AB", "kontaktspar": SPAR_FORE}],
        "listspar": [{"company_name": "Hagens Åkeri AB", "spar": "ring",
                      "kontaktspar": {**SPAR_FORE, "utfall": "ingen_sajt", "kostnad": {"sokningar": 1, "js_sidor": 0}}}],
        "tratt": [], "webbpool": {}, "utslag": [], "rundor": 1,
    }
    await _sla_in_sokrunda(state, {"tenant_id": tid}, batch, {"tmp": tmp, "skrap": {}, "slut": False, "fel": None})
    _resultat, k = await __import__("app.api.leads", fromlist=["_las_korning"])._las_korning(state, tid, batch)
    k["kandidater"] = []  # motorn tar kandidaterna till researchen
    assert efterkontroll._forlopp_fore(k) == {"provade": 2, "till_iris": 1, "sokningar": 2, "js_sidor": 2}


async def test_gissningen_provar_ocksa_www_varianten():
    f = {
        "kandidat": {"company_name": "Kustens Golv AB", "orgnr": "559900-0202", "ort": "Varberg"},
        "sidor": {"https://www.kustensgolv.se": _sida(
            "<h1>Kustens Golv AB</h1><p>Golvläggning i Varberg. info@kustensgolv.se</p>")},
    }
    utfall, _nat = await _kontrollera(f)
    assert utfall.webbplats == "https://www.kustensgolv.se"


async def test_huvudanropen_gors_samtidigt_med_tak(monkeypatch):
    import asyncio

    pagar = [0]
    hogst = [0]

    class TrogtNat(PahittatNat):
        async def head(self, url: str) -> bool:
            pagar[0] += 1
            hogst[0] = max(hogst[0], pagar[0])
            await asyncio.sleep(0.01)
            pagar[0] -= 1
            return await super().head(url)

    f = fall("ingenting")
    await efterkontroll.kontrollera(f["kandidat"], nat=TrogtNat(f), budget=efterkontroll.Budget())
    assert 1 < hogst[0] <= efterkontroll.HEAD_SAMTIDIGA


async def test_tidsgransen_per_bolag_lamnar_resten_till_svepet(monkeypatch):
    import asyncio

    monkeypatch.setattr(efterkontroll, "MAX_S_BOLAG", 0.05)

    class SegtNat(PahittatNat):
        async def register(self, k):
            await asyncio.sleep(1)
            return await super().register(k)

    f = fall("svea_elresurser")
    utfall = await efterkontroll.kontrollera(f["kandidat"], nat=SegtNat(f), budget=efterkontroll.Budget())
    assert utfall.webbplats is None
    assert {"steg": "kontroll", "skal": "tid"} in utfall.spar["stangt"]
    assert utfall.spar["ofullstandig"] and utfall.spar["omprova"]


async def test_tidsgransen_per_runda_lamnar_resten_till_svepet(monkeypatch):
    import contextvars

    from app.leads import sidhamtning

    monkeypatch.setattr(efterkontroll, "MAX_S_RUNDA", 0)
    monkeypatch.setattr(efterkontroll, "standardnat", PahittatNat(fall("svea_elresurser")))

    async def i_rundan():
        sidhamtning.starta(None, "t")
        return await efterkontroll.fore_placering(fall("svea_elresurser")["kandidat"], None)

    k, kontakt, avvecklat = await asyncio_run_i_kontext(contextvars, i_rundan)
    assert kontakt is None and not avvecklat
    assert k["kontaktspar"]["stangt"] == [{"steg": "kontroll", "skal": "tid"}]
    assert k["kontaktspar"]["omprova"] is True


async def asyncio_run_i_kontext(contextvars, fn):
    import asyncio

    return await asyncio.get_running_loop().create_task(fn(), context=contextvars.copy_context())


def test_sparet_ar_kompakt():
    """Granskaren mätte 1 576 tecken per bolag i körningens tillstånd för ett
    spår med femton tysta gissningar. Gissningar som inte svarar räknas, de
    listas inte."""
    import asyncio
    import json

    f = {"kandidat": {"company_name": "Stora Norrlands Byggservice AB", "orgnr": "559900-5151",
                      "ort": "Sundsvall"}}
    utfall = asyncio.run(efterkontroll.kontrollera(f["kandidat"], nat=PahittatNat(f), budget=efterkontroll.Budget()))
    [gissning] = [s for s in utfall.spar["steg"] if s["steg"] == "gissning"]
    assert gissning["provat"] == [] and gissning["tysta"] >= 10
    assert len(json.dumps(utfall.spar, ensure_ascii=False)) < 700


async def test_korningens_sokning_gors_inte_om():
    """Har körningen redan sökt bolaget (merinfo._webbplats via
    sla_upp_webbplats) söker efterkontrollen inte igen."""
    f = fall("ingenting")
    nat = PahittatNat(f)
    utfall = await efterkontroll.kontrollera({**f["kandidat"], "_sokt": True}, nat=nat, budget=efterkontroll.Budget())
    assert nat.anrop["sok"] == [] and utfall.spar["kostnad"]["sokningar"] == 0
    [sok] = [s for s in utfall.spar["steg"] if s["steg"] == "sokning"]
    assert sok.get("redan_sokt") is True and not utfall.spar["ofullstandig"]


async def test_merinfo_markerar_att_korningen_sokt(monkeypatch):
    from app.leads import discovery, sidhamtning
    from app.leads.sources import merinfo as m

    async def uppslag(namn, *, geografi=None):
        return None

    monkeypatch.setattr(discovery, "sla_upp_webbplats", uppslag)
    monkeypatch.setattr(sidhamtning, "_direkt_forst", lambda: False)
    k = {"company_name": "Svea Elresurser AB", "website": None}
    assert await m._webbplats(k) is None
    assert k.get("_sokt") is True
    k2 = {"company_name": "Svea Elresurser AB", "website": None}
    await m._webbplats(k2, betald=False)
    assert "_sokt" not in k2
