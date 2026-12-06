"""Vilken adress ett kundutskick går från, och vart svaret går
(app/leads/avsandare.py, planen P2).

Avsändardomänen är påhittad och sätts genom miljövariabeln: namnet står
aldrig i koden.
"""

from __future__ import annotations

import pytest

from app.config import get_settings
from app.leads import avsandare
from app.storage.memory import MemoryStorage

KUND = "00000000-0000-4000-a000-0000000a5b01"
ANNAN = "00000000-0000-4000-a000-0000000a5b02"
DOMAN = "avsandare.test"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _miljo(monkeypatch):
    for namn in ("SNAJP_AVSANDARDOMAN", "SNAJP_SVARSDOMAN", "SNAJP_SVAR_IMAP_HOST", "SNAJP_SVAR_IMAP_USER",
                 "SNAJP_SVAR_IMAP_PASSWORD", "SMTP_FROM", "SMTP_USER"):
        monkeypatch.delenv(namn, raising=False)
    monkeypatch.setenv("SMTP_FROM", "plattformen@plattform.test")
    # Pollern går: mottagningen avgörs av brevlådans uppgifter i testerna.
    monkeypatch.setenv("INBOX_POLL_SECONDS", "60")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _satt(monkeypatch, **varden):
    for namn, varde in varden.items():
        monkeypatch.setenv(namn, varde)
    get_settings.cache_clear()


def _lager(mejlval: str | None = "snajp_adress", slug: str = "exempelbolaget") -> MemoryStorage:
    storage = MemoryStorage()
    storage.tenants[KUND] = {"id": KUND, "slug": slug, "name": "Exempelbolaget AB", "active": True, "mejlval": mejlval}
    storage.tenants[ANNAN] = {"id": ANNAN, "slug": "andra", "name": "Andra AB", "active": True, "mejlval": "snajp_adress"}
    return storage


def _doman(storage, status="verified"):
    storage._sending_domains = {KUND: {
        "tenant_id": KUND, "resend_domain_id": "d1", "sending_domain": "exempel.test", "from_local_part": "hej",
        "from_name": "Exempelbolaget", "reply_to": "svar@exempel.test", "status": status, "dns_records": [],
    }}


async def _inkorg(storage, adress="sara@inkorg.test", syfte="leads"):
    storage.mailboxes[f"mb-{adress}"] = {
        "id": f"mb-{adress}", "tenant_id": KUND, "provider": "imap", "address": adress, "status": "active", "syfte": syfte,
    }


@pytest.mark.anyio
async def test_tomt_mejlval_ar_ett_hinder_och_inget_skapas(monkeypatch):
    _satt(monkeypatch, SNAJP_AVSANDARDOMAN=DOMAN)
    storage = _lager(mejlval=None)
    val = await avsandare.valj(storage, KUND)
    assert val.hinder == "mejlval" and val.fran_adress is None


@pytest.mark.anyio
async def test_utan_avsandardoman_finns_ingen_snajp_adress_och_ingen_reserv():
    storage = _lager()
    val = await avsandare.valj(storage, KUND)
    assert val.hinder == "saknas" and val.fran_adress is None
    assert await avsandare.sakra_snajp_adress(storage, KUND) is None
    assert await storage.list_avsandare(KUND) == []


@pytest.mark.anyio
async def test_snajp_adressen_ur_sluggen_pa_domanen_ur_miljon(monkeypatch):
    _satt(monkeypatch, SNAJP_AVSANDARDOMAN=DOMAN)
    storage = _lager()
    rad = await avsandare.sakra_snajp_adress(storage, KUND)
    assert rad["adress"] == f"exempelbolaget@{DOMAN}" and rad["slag"] == "snajp" and rad["namn"] == "Exempelbolaget AB"
    assert (await avsandare.sakra_snajp_adress(storage, KUND))["id"] == rad["id"]
    # Byter Anton domän skapas en ny adress på den nya.
    _satt(monkeypatch, SNAJP_AVSANDARDOMAN="ny-doman.test")
    assert (await avsandare.sakra_snajp_adress(storage, KUND))["adress"] == "exempelbolaget@ny-doman.test"


@pytest.mark.parametrize(
    "slug,vantat",
    [
        ("Exempel Bolaget AB!", "exempel-bolaget-ab"),
        ("åäö", "kund-000000004000a000"[:13]),
        ("a" * 80, "a" * 40),
        (None, "kund-00000000"),
        ("--x--", "x"),
    ],
)
def test_lokaldelen_tvattas(slug, vantat):
    assert avsandare.lokaldel(slug, KUND) == vantat


@pytest.mark.parametrize(
    "foretag,vantat",
    [
        ("Företaget AB", "foretaget"),
        ("Åkeri & Söner Handelsbolag", "akeri-soner"),
        ("Café Ängel i Göteborg AB (publ)", "cafe-angel-i-goteborg"),
        ("Bygg-Nisse HB", "bygg-nisse"),
        ("AB Volvo", "ab-volvo"),
        ("  ", None),
        ("AB", None),
        ("Postmaster AB", None),
    ],
)
def test_lokaldelen_ur_foretagsnamnet(foretag, vantat):
    """Snajp-adressen bär företagets namn (Antons beställning 2026-12-07:
    foretag@viasnajp.se), inte slugen: självbetjäningens slug är
    kund-<8 tecken> och sade inget om vem som skrev."""
    assert avsandare.lokaldel_ur_namn(foretag) == vantat


@pytest.mark.anyio
async def test_snajp_adressen_ur_foretagsnamnet_och_slugen_som_reserv(monkeypatch):
    _satt(monkeypatch, SNAJP_AVSANDARDOMAN=DOMAN)
    storage = _lager(slug="kund-ea08b974")
    storage.tenants[KUND]["company_name"] = "Företaget i Åre AB"
    rad = await avsandare.sakra_snajp_adress(storage, KUND)
    assert rad["adress"] == f"foretaget-i-are@{DOMAN}" and rad["namn"] == "Företaget i Åre AB"
    # Utan något namn: slugen som förut.
    storage2 = _lager(slug="kund-ea08b974")
    storage2.tenants[KUND]["name"] = ""
    assert (await avsandare.sakra_snajp_adress(storage2, KUND))["adress"] == f"kund-ea08b974@{DOMAN}"


@pytest.mark.anyio
async def test_tva_kunder_med_samma_foretagsnamn_far_var_sin_adress(monkeypatch):
    _satt(monkeypatch, SNAJP_AVSANDARDOMAN=DOMAN)
    storage = _lager(slug="andra")
    storage.tenants[KUND]["name"] = "Andra AB"
    forsta = await avsandare.sakra_snajp_adress(storage, ANNAN)
    andra = await avsandare.sakra_snajp_adress(storage, KUND)
    assert forsta["adress"] == f"andra@{DOMAN}"
    assert andra["adress"] != forsta["adress"] and andra["adress"].startswith("andra-") and andra["adress"].endswith(DOMAN)


@pytest.mark.anyio
async def test_snajp_adress_utan_svarsvag_stoppas(monkeypatch):
    """Adressen har ingen brevlåda: utan inkorg, mottagning eller vidare-adress
    hade svaret försvunnit."""
    _satt(monkeypatch, SNAJP_AVSANDARDOMAN=DOMAN)
    storage = _lager()
    val = await avsandare.valj(storage, KUND)
    assert val.hinder == "svarsvag" and val.fran_adress == f"exempelbolaget@{DOMAN}"


@pytest.mark.anyio
async def test_snajp_adress_med_vidare_adress(monkeypatch):
    _satt(monkeypatch, SNAJP_AVSANDARDOMAN=DOMAN)
    storage = _lager()
    rad = await avsandare.sakra_snajp_adress(storage, KUND)
    await storage.andra_avsandare(KUND, rad["id"], {"vidare_till": "vd@exempel.test"})
    val = await avsandare.valj(storage, KUND)
    assert val.hinder is None and val.fran_adress == f"exempelbolaget@{DOMAN}" and val.fran_namn == "Exempelbolaget AB"
    assert val.svar_till == "vd@exempel.test" and val.svarsvag == "vidare" and val.svar_syns is False
    assert val.fran_snajpdoman is True and val.slag == "snajp"
    assert val.identitet() == {
        "from_email": f"exempelbolaget@{DOMAN}", "from_name": "Exempelbolaget AB", "reply_to": "vd@exempel.test",
    }


@pytest.mark.anyio
async def test_mottagningen_ger_svarsadress_med_tradens_kod(monkeypatch):
    _satt(monkeypatch, SNAJP_AVSANDARDOMAN=DOMAN, SNAJP_SVAR_IMAP_HOST="imap.test", SNAJP_SVAR_IMAP_USER="svar",
          SNAJP_SVAR_IMAP_PASSWORD="x")
    storage = _lager()
    p = await storage.create_prospect(KUND, company_name="Kundbolaget AB", contact_email="vd@kund.test")
    trad = await storage.ensure_outreach_thread(KUND, prospect_id=p["id"])
    val = await avsandare.valj(storage, KUND, trad_id=trad["id"])
    kod = await storage.sakra_svarskod(KUND, trad["id"])
    assert val.hinder is None and val.svar_till == f"{kod}@svar.{DOMAN}" and val.svarsvag == "via_snajp" and val.svar_syns
    # En uttalad svarsdomän går före den härledda.
    _satt(monkeypatch, SNAJP_SVARSDOMAN="in.svarsdoman.test")
    assert (await avsandare.valj(storage, KUND, trad_id=trad["id"])).svar_till == f"{kod}@in.svarsdoman.test"


@pytest.mark.anyio
async def test_egen_doman_verifierad_gar_fran_den(monkeypatch):
    _satt(monkeypatch, SNAJP_AVSANDARDOMAN=DOMAN)
    storage = _lager(mejlval="egen_doman")
    _doman(storage)
    val = await avsandare.valj(storage, KUND)
    assert val.fran_adress == "hej@exempel.test" and val.fran_namn == "Exempelbolaget" and val.slag == "egen"
    assert val.svar_till == "svar@exempel.test" and val.fran_snajpdoman is False
    rader = await storage.list_avsandare(KUND)
    assert [(r["slag"], r["standard"]) for r in rader] == [("egen", True), ("snajp", False)]


@pytest.mark.anyio
async def test_egen_doman_som_inte_ar_klar_gar_fran_snajp_adressen_tills_den_ar_det(monkeypatch):
    """Tillägg A punkt 4."""
    _satt(monkeypatch, SNAJP_AVSANDARDOMAN=DOMAN)
    storage = _lager(mejlval="egen_doman")
    _doman(storage, status="pending")
    await _inkorg(storage, "vd@exempel.test")
    val = await avsandare.valj(storage, KUND)
    assert val.fran_adress == f"exempelbolaget@{DOMAN}" and val.svar_till == "vd@exempel.test"
    _doman(storage, status="verified")
    val = await avsandare.valj(storage, KUND)
    assert val.fran_adress == "hej@exempel.test", "Standarden följer valet när domänen blir verifierad."
    # Och utan avsändardomän och utan verifierad domän finns ingen avsändare alls.
    _doman(storage, status="pending")
    monkeypatch.delenv("SNAJP_AVSANDARDOMAN")
    get_settings.cache_clear()
    assert (await avsandare.valj(storage, KUND)).hinder == "saknas"


@pytest.mark.anyio
async def test_inkorg_pa_overifierad_doman_gar_fran_snajp_adressen_med_svar_till_inkorgen(monkeypatch):
    _satt(monkeypatch, SNAJP_AVSANDARDOMAN=DOMAN)
    storage = _lager(mejlval="inkorg")
    await _inkorg(storage, "support@inkorg.test", syfte="support")
    await _inkorg(storage, "Sara@Inkorg.test", syfte="leads")
    val = await avsandare.valj(storage, KUND)
    assert val.fran_adress == f"exempelbolaget@{DOMAN}" and val.slag == "inkorg"
    assert val.svar_till == "sara@inkorg.test" and val.svarsvag == "inkorg" and val.svar_syns is True
    # Utan avsändardomän kan en inkorg på en overifierad domän inte skicka: inget faller på plattformens adress.
    monkeypatch.delenv("SNAJP_AVSANDARDOMAN")
    get_settings.cache_clear()
    val = await avsandare.valj(storage, KUND)
    assert val.hinder == "saknas" and val.fran_adress is None


@pytest.mark.anyio
async def test_inkorg_pa_verifierad_doman_gar_fran_inkorgens_adress(monkeypatch):
    storage = _lager(mejlval="inkorg")
    _doman(storage)
    await _inkorg(storage, "sara@exempel.test")
    val = await avsandare.valj(storage, KUND)
    assert val.fran_adress == "sara@exempel.test" and val.svar_till == "sara@exempel.test"
    # Plattformens egen domän är aldrig en kunds (granskningen av P2 2026-12-05, ersätter Agentens
    # val 8): också en inkorg där skickar från kundens Snajp-adress, med inkorgen som svarsväg.
    _satt(monkeypatch, SNAJP_AVSANDARDOMAN=DOMAN)
    storage = _lager(mejlval="inkorg")
    await _inkorg(storage, "iris@plattform.test")
    val = await avsandare.valj(storage, KUND)
    assert val.fran_adress == f"exempelbolaget@{DOMAN}" and val.slag == "inkorg"
    # Inte heller svarsadress (andra rättningsrundan 2026-12-06): svaren hade gått
    # till plattformens brevlåda. Utan annan svarsväg stoppas utskicket med kravet.
    assert val.svar_till is None and val.hinder == avsandare.HINDER_SVARSVAG


@pytest.mark.anyio
async def test_borttagen_inkorg_och_doman_stadas_ur_avsandarna(monkeypatch):
    _satt(monkeypatch, SNAJP_AVSANDARDOMAN=DOMAN)
    storage = _lager(mejlval="inkorg")
    _doman(storage)
    await _inkorg(storage, "sara@exempel.test")
    await avsandare.synka(storage, KUND)
    assert {r["slag"] for r in await storage.list_avsandare(KUND)} == {"egen", "inkorg", "snajp"}
    storage.mailboxes.clear()
    storage._sending_domains = {}
    rader = await avsandare.synka(storage, KUND)
    assert [r["slag"] for r in rader] == ["snajp"]


@pytest.mark.anyio
async def test_produktens_avsandare_gar_fore_standarden(monkeypatch):
    _satt(monkeypatch, SNAJP_AVSANDARDOMAN=DOMAN)
    storage = _lager(mejlval="egen_doman")
    _doman(storage)
    await avsandare.synka(storage, KUND)
    snajp = next(r for r in await storage.list_avsandare(KUND) if r["slag"] == "snajp")
    await storage.andra_avsandare(KUND, snajp["id"], {"vidare_till": "vd@exempel.test"})
    assert (await avsandare.valj(storage, KUND)).fran_adress == "hej@exempel.test"
    assert (await avsandare.valj(storage, KUND, avsandare_id=snajp["id"])).fran_adress == f"exempelbolaget@{DOMAN}"
    # Ett id som inte är kundens: standarden gäller.
    assert (await avsandare.valj(storage, KUND, avsandare_id="okant")).fran_adress == "hej@exempel.test"


@pytest.mark.anyio
async def test_produktens_avsandare_tas_ur_traden_och_nollas_med_avsandaren(monkeypatch):
    """Produktens avsandare_id sparades men användes aldrig (granskningen av
    samlat, S5). Nu tar valet den ur tråden: tråd → lead → produkt. Sändaren
    och Godkänn och skicka går genom avsandarens_sparr, som skickar tråden."""
    from app.leads.scheduler import avsandarens_sparr

    _satt(monkeypatch, SNAJP_AVSANDARDOMAN=DOMAN)
    storage = _lager(mejlval="egen_doman")
    _doman(storage)
    await avsandare.synka(storage, KUND)
    snajp = next(r for r in await storage.list_avsandare(KUND) if r["slag"] == "snajp")
    await storage.andra_avsandare(KUND, snajp["id"], {"vidare_till": "vd@exempel.test"})
    produkt = await storage.skapa_produkt(KUND, namn="Webbdesign")
    await storage.uppdatera_produkt(KUND, produkt["id"], avsandare_id=snajp["id"])
    med = await storage.create_prospect(KUND, company_name="Med Produkt AB", contact_email="vd@med.test")
    await storage.satt_prospekt_produkt(KUND, med["id"], produkt["id"])
    utan = await storage.create_prospect(KUND, company_name="Utan Produkt AB", contact_email="vd@utan.test")
    trad_med = await storage.ensure_outreach_thread(KUND, prospect_id=med["id"])
    trad_utan = await storage.ensure_outreach_thread(KUND, prospect_id=utan["id"])

    assert (await avsandare.valj(storage, KUND, trad_id=trad_med["id"])).fran_adress == f"exempelbolaget@{DOMAN}"
    assert (await avsandare.valj(storage, KUND, trad_id=trad_utan["id"])).fran_adress == "hej@exempel.test"
    sparr, val = await avsandarens_sparr(storage, KUND, trad_med["id"])
    assert sparr is None and val.fran_adress == f"exempelbolaget@{DOMAN}"
    # En uttalad avsändare går före produktens.
    egen = next(r for r in await storage.list_avsandare(KUND) if r["slag"] == "egen")
    assert (await avsandare.valj(storage, KUND, trad_id=trad_med["id"], avsandare_id=egen["id"])).fran_adress == "hej@exempel.test"

    # Avsändaren tas bort: produkten pekar inte längre på den (on delete set null,
    # migration 205), och valet faller tillbaka på kundens standard.
    assert await storage.ta_bort_avsandare(KUND, snajp["id"])
    assert (await storage.hamta_produkt(KUND, produkt["id"]))["avsandare_id"] is None
    assert await avsandare.produktens_avsandare(storage, KUND, trad_med["id"]) is None


@pytest.mark.anyio
async def test_en_kund_far_aldrig_en_annan_kunds_avsandare(monkeypatch):
    _satt(monkeypatch, SNAJP_AVSANDARDOMAN=DOMAN)
    storage = _lager()
    _doman(storage)  # KUND:s domän
    val = await avsandare.valj(storage, ANNAN)
    assert val.fran_adress == f"andra@{DOMAN}" and "exempel" not in (val.fran_adress or "")


def test_mottagningen_ar_pa_bara_nar_pollern_laser_brevladan(monkeypatch):
    """Svarsbrevlådan läses bara av inkorgspollern, som bara startar med
    INBOX_POLL_SECONDS > 0 (main.py). Med brevlådans uppgifter satta och pollern
    av sattes förut svarsadresser med kod, och ingen läste svaren
    (granskningen av P2 2026-12-05, fynd 7, prov test_05 fall f)."""
    _satt(monkeypatch, SNAJP_AVSANDARDOMAN=DOMAN, SNAJP_SVAR_IMAP_HOST="imap.test", SNAJP_SVAR_IMAP_USER="svar",
          SNAJP_SVAR_IMAP_PASSWORD="x", INBOX_POLL_SECONDS="0")
    assert avsandare.mottagning_pa() is False
    _satt(monkeypatch, INBOX_POLL_SECONDS="60")
    assert avsandare.mottagning_pa() is True
