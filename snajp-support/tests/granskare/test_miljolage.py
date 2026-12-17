"""Miljöns läge och klassen (planen 2026-12-13, uppgift 2.5).

Det ett skript på en dator förut läste ur produktionen läses här av koden, genom appens
lagring och tjänstens inställningar. Fyra prov ur planens rad:

- Två kunder med samma läge ger ett systemärende, inte två kundärenden.
- Ett lås som är satt men inte driftsatt läses som av.
- Ett ärende på en sida med en tidigare rättning bär den i `tidigare`.
- En läsning som kommer tom görs om, och sägs annars som "kunde inte läsas", aldrig som ett fynd.

Minneslagringen och påhittade motparter: inget talar med en riktig miljö.
"""

from __future__ import annotations

import json
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.granskare import klass, miljolage, spar
from app.ka import dirigent as d
from app.storage.memory import MemoryStorage

from .test_spar import rapport
from .test_spar_dirigent import NU, Prov

SIDA = "/dashboard/leads/kampanjer"
SHA = "0123456789abcdef0123456789abcdef01234567"
#: Granskaren på, och miljöns lås som tjänsten läste dem: alla av.
PA = SimpleNamespace(ka_pa=True, granskare_pa=True, leads_autopilot=False, inkorg_smtp_sandning=False,
                     supportatkomst_kravs=False, publik_bas_url="")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def utan_paus(monkeypatch):
    monkeypatch.setattr(miljolage, "PAUS_SEKUNDER", 0)


def tenant_id(nr: int) -> str:
    return f"00000000-0000-4000-8000-0000000001{nr:02d}"


def kund(s: MemoryStorage, nr: int, **falt) -> dict:
    """En påhittad kund i lagret, och fälten för ett ärende från den."""
    tid = tenant_id(nr)
    s.tenants[tid] = {"id": tid, "slug": f"provkund-{nr}", "name": f"Provbolag {nr} AB", "active": True, **falt}
    return {
        "rapportor_user_id": f"00000000-0000-4000-8000-0000000002{nr:02d}", "rapportor_namn": "Test Person",
        "kund_workspace_id": f"00000000-0000-4000-8000-0000000003{nr:02d}", "kund_tenant_slug": f"provkund-{nr}",
        "vy": "egen", "roll": "owner", "sida": SIDA,
        "gjorde": "Tryckte på Spara.", "hande": "Knappen blev grå.", "vantade": "Att det sparas.",
    }


async def arende(p: Prov, falt: dict, rad: dict | None = None) -> dict:
    a = await p.s.skapa_plattformsarende(falt)
    if rad is not None:
        await p.s.spara_granskning(
            arende_id=a["id"], varv=None, utfall="rapport", skal=None, rapport=rad, modell="prov",
            bild_bred=None, bild_telefon=None, bilder_gallras_at=NU + timedelta(days=30))
    return a


# -- 1. Två kunder med samma läge ger ett systemärende ---------------------------


@pytest.mark.anyio
async def test_tva_kunder_med_samma_lage_ger_ett_systemarende_inte_tva_kundarenden():
    """Båda kunderna saknar mejlval (samma hinder) och rapporterar ett fel i gränssnittet på
    samma sida. Var för sig hade båda gått till den kodande agenten."""
    p = Prov()
    a = await arende(p, kund(p.s, 1, mejlval=None), rapport("granssnitt"))
    b = await arende(p, kund(p.s, 2, mejlval=None), rapport("granssnitt"))
    logg = await p.kor(settings=PA)
    await p.kor(settings=PA)

    system = [x for x in await p.s.list_plattformsarenden(limit=50, kalla="system")
              if x["rapportor_user_id"] == klass.KLASSRAPPORTOR]
    assert len(system) == 1, logg
    [sys_] = system
    assert sys_["kalla"] == "system" and sys_["sida"] == SIDA
    assert sys_["lage"]["delas_av"] == 2 and "mejlval:inget_val" in sys_["lage"]["hinder"]
    # Systemärendet är internt och bär inget av kundernas namn.
    text = json.dumps(sys_, default=str)
    assert "Provbolag" not in text and "provkund-" not in text
    assert all(not h["synlig_for_kund"] for h in sys_["handelser"])

    for x in (a, b):
        [v] = await p.varv(x["id"])
        assert v["lage"] == "eskalerad" and v["eskalering"] == "samma_lage" and not v.get("underlag")
        kopplingar = [h for h in (await p.s.hamta_plattformsarende(x["id"]))["handelser"] if h["typ"] == klass.HANDELSE]
        assert len(kopplingar) == 1 and sys_["nummer"] in kopplingar[0]["meddelande"]
        assert kopplingar[0]["synlig_for_kund"] is False
    assert p.kodningar() == []


@pytest.mark.anyio
async def test_en_kund_med_samma_lage_tas_som_forut():
    p = Prov()
    a = await arende(p, kund(p.s, 1, mejlval=None), rapport("granssnitt"))
    # Samma kund två gånger är fortfarande en kund.
    await arende(p, {**kund(p.s, 1, mejlval=None), "gjorde": "Tryckte på Spara igen."})
    await p.kor(settings=PA)
    await p.kor(settings=PA)
    [v] = await p.varv(a["id"])
    assert v["lage"] == "kodar" and len(p.kodningar()) == 1
    assert [x for x in await p.s.list_plattformsarenden(limit=50, kalla="system")] == []


@pytest.mark.anyio
async def test_ett_lage_utan_hinder_har_ingen_klass():
    """Två kunder på samma sida utan något hinder i läget är två olika fel."""
    p = Prov()
    a = await arende(p, kund(p.s, 1, mejlval="egen_inkorg"), rapport("granssnitt"))
    b = await arende(p, kund(p.s, 2, mejlval="egen_inkorg"), rapport("granssnitt"))
    await p.kor(settings=PA)
    await p.kor(settings=PA)
    for x in (a, b):
        [v] = await p.varv(x["id"])
        assert v["lage"] == "kodar"
    assert klass.nyckel(SIDA, {"mejlval": "egen_inkorg", "las": {}}) is None


@pytest.mark.anyio
async def test_systemarendet_skapas_en_gang_per_klass():
    s = MemoryStorage()
    lage = {"mejlval": "inget_val"}
    forsta = await klass.systemarende(s, {"sida": SIDA}, lage, 2)
    andra = await klass.systemarende(s, {"sida": SIDA}, lage, 3)
    assert forsta and andra and forsta["id"] == andra["id"]
    annan_sida = await klass.systemarende(s, {"sida": "/dashboard/leads/utkast"}, lage, 2)
    assert annan_sida and annan_sida["id"] != forsta["id"]


# -- 2. Ett lås som är satt men inte driftsatt läses som av ----------------------


@pytest.mark.anyio
async def test_ett_las_som_ar_satt_men_inte_driftsatt_lases_som_av(monkeypatch):
    """Tjänsten startade utan låsen. Därefter sätts de i miljön, men tjänsten driftsätts inte
    om: låset läses som tjänsten läste det, alltså av."""
    from app.config import Settings

    for namn in ("LEADS_AUTOPILOT", "INKORG_SMTP_SANDNING"):
        monkeypatch.delenv(namn, raising=False)
    startad = Settings(_env_file=None)
    monkeypatch.setenv("LEADS_AUTOPILOT", "1")
    monkeypatch.setenv("INKORG_SMTP_SANDNING", "1")

    s = MemoryStorage()
    falt = kund(s, 1, mejlval="egen_inkorg")
    tid = tenant_id(1)
    s.agent_settings[(tid, "leads")] = {"automation": {"autopilot": {"pa": True}}}
    monkeypatch.setattr(s, "list_mailboxes", _inkorgar([{"provider": "imap", "status": "active",
                                                        "imap_host": "imap.example.org", "last_error": None}]))

    lage = await miljolage.las(s, falt, settings=startad, nu=NU)
    assert lage["las"] == {"LEADS_AUTOPILOT": "av", "INKORG_SMTP_SANDNING": "av"}
    assert lage["autopilot"] == "vald" and lage["inkorg_koppling"] == "app_losenord"
    assert "miljo" in spar.sortera(rapport("granssnitt"), lage).spar

    # Driftsatt (tjänsten startad med låsen satta): på.
    driftsatt = Settings(_env_file=None)
    lage = await miljolage.las(s, falt, settings=driftsatt, nu=NU)
    assert lage["las"] == {"LEADS_AUTOPILOT": "pa", "INKORG_SMTP_SANDNING": "pa"}


def test_autopilotens_las_ar_bara_pa_med_en_etta(monkeypatch):
    from app.config import Settings

    for varde, vantat in (("1", True), (" 1 ", True), ("true", False), ("0", False), ("", False)):
        monkeypatch.setenv("LEADS_AUTOPILOT", varde)
        assert Settings(_env_file=None).leads_autopilot is vantat, varde
    monkeypatch.delenv("LEADS_AUTOPILOT")
    assert Settings(_env_file=None).leads_autopilot is False


@pytest.mark.anyio
async def test_i_en_spegel_lases_inte_lasen():
    """Spegelns variabler är inte kundens: låsen står som "kunde inte läsas"."""
    s = MemoryStorage()
    falt = kund(s, 1)

    async def spegel():
        return {"environment": "development"}

    s.spegel_info = spegel  # type: ignore[method-assign]
    lage = await miljolage.las(s, falt, settings=PA, nu=NU)
    assert lage["miljo"] == "spegel"
    assert "las" not in lage and "inloggning" not in lage
    assert {"las", "inloggning", "nycklar"} <= set(lage["kunde_inte_lasas"])


def test_inloggningen_kraver_publik_adress_och_klient():
    s = SimpleNamespace(publik_bas_url="https://app.example.org", inkorg_google_klient_id="id",
                        inkorg_google_klienthemlighet="h", kalender_microsoft_klient_id="id",
                        kalender_microsoft_klienthemlighet="")
    assert miljolage.inloggning_i_miljon(s) == {"google": "mojlig", "microsoft": "inte_mojlig"}
    assert miljolage.inloggning_i_miljon(SimpleNamespace(inkorg_google_klient_id="id",
                                                         inkorg_google_klienthemlighet="h")) == {
        "google": "inte_mojlig", "microsoft": "inte_mojlig"}


# -- 3. Ett ärende på en sida med en tidigare rättning bär den i `tidigare` -------


@pytest.mark.anyio
async def test_ett_arende_pa_en_sida_med_en_tidigare_rattning_bar_den_i_tidigare():
    p = Prov()
    gammalt = await arende(p, kund(p.s, 1, mejlval="egen_inkorg"))
    v = await p.s.skapa_ka_varv(gammalt["id"], varv=1, lage="lost")
    await p.s.andra_ka_varv(v["id"], falt={"version": SHA, "andringsbegaran": 7})
    await p.s.andra_plattformsarende(
        gammalt["id"], status="i_main",
        handelse={"typ": "status", "meddelande": None, "synlig_for_kund": True, "aktor": "admin"})
    annan_sida = await arende(p, {**kund(p.s, 1, mejlval="egen_inkorg"), "sida": "/dashboard/crm"})

    nytt = await arende(p, kund(p.s, 2, mejlval="egen_inkorg"), rapport("granssnitt"))
    tidigare = await miljolage.tidigare(p.s, await p.s.hamta_plattformsarende(nytt["id"]))
    assert tidigare == [{"arende": gammalt["nummer"], "commit": SHA, "i_main": True}]
    assert annan_sida["nummer"] not in json.dumps(tidigare)

    # Genom dirigenten: underlaget till den kodande agenten bär den.
    await p.kor(settings=PA)
    await p.kor(settings=PA)
    [varv] = await p.varv(nytt["id"])
    assert varv["lage"] == "kodar"
    assert varv["underlag"]["tidigare"] == tidigare
    assert varv["underlag"]["lage"]["konto"] == "kund"
    # Kontraktets `delas_av` följer med i underlaget: här bara ärendets egen kund.
    assert varv["underlag"]["lage"]["delas_av"] == 1
    [kodning] = p.kodningar()
    assert kodning["underlag"]["tidigare"] == tidigare


@pytest.mark.anyio
async def test_en_rattning_som_inte_natt_main_star_som_inte_i_main():
    p = Prov()
    gammalt = await arende(p, kund(p.s, 1))
    v = await p.s.skapa_ka_varv(gammalt["id"], varv=1, lage="lost")
    await p.s.andra_ka_varv(v["id"], falt={"version": SHA})
    nytt = await arende(p, kund(p.s, 2))
    tidigare = await miljolage.tidigare(p.s, await p.s.hamta_plattformsarende(nytt["id"]))
    assert tidigare == [{"arende": gammalt["nummer"], "commit": SHA, "i_main": False}]


# -- 4. En tom läsning görs om, och sägs annars som "kunde inte läsas" ------------


def _inkorgar(svar: list[dict]):
    async def list_mailboxes(_tid):
        return [dict(r) for r in svar]

    return list_mailboxes


class Fladdrar(MemoryStorage):
    """Inställningarna faller varje gång. Inkorgarna kommer tomma (None) första gången."""

    def __init__(self):
        super().__init__()
        self.installningsforsok = 0
        self.inkorgsforsok = 0

    async def get_agent_settings(self, tenant_id, *, agent_type):
        self.installningsforsok += 1
        raise ConnectionError("läsningen föll")

    async def list_mailboxes(self, tenant_id):
        self.inkorgsforsok += 1
        if self.inkorgsforsok == 1:
            return None
        return [{"provider": "gmail", "status": "active", "imap_host": None, "last_error": "x"}]


@pytest.mark.anyio
async def test_en_tom_lasning_gors_om_och_sags_annars_som_kunde_inte_lasas():
    s = Fladdrar()
    falt = kund(s, 1)
    lage = await miljolage.las(s, falt, settings=PA, nu=NU)

    # Inkorgarna kom tomma en gång och lästes om.
    assert s.inkorgsforsok == 2
    assert len(lage["inkorgar"]) == 1 and lage["inkorgar"][0]["fel"] is True

    # Inställningarna föll varje gång: de gjordes om, och sägs som "kunde inte läsas".
    assert s.installningsforsok == miljolage.FORSOK
    assert "leadsinstallningar" in lage["kunde_inte_lasas"]
    for falt_ in ("autopilot", "utskicksniva", "fot_form", "signatur"):
        assert falt_ not in lage
    # Aldrig som ett fynd: autopilotens lås är av, men utan inställningarna vet ingen om
    # kunden valt autopiloten, så låset tas inte med och ärendet blir inget miljöärende.
    assert "LEADS_AUTOPILOT" not in lage["las"]
    s_ = spar.sortera(rapport("granssnitt"), lage)
    assert "miljo" not in s_.spar and s_.kodande_agent


@pytest.mark.anyio
async def test_en_kund_som_inte_gar_att_lasa_ar_inget_fynd():
    s = MemoryStorage()
    lage = await miljolage.las(s, {"kund_tenant_slug": "finns-inte", "sida": SIDA}, settings=PA, nu=NU)
    assert {"kunden", "konto", "inkorgar", "utskickskon"} <= set(lage["kunde_inte_lasas"])
    assert "mejlval" not in lage and "konto" not in lage
    assert klass.hinder(lage, sida=SIDA) == ()


@pytest.mark.anyio
async def test_ett_testlage_som_inte_gar_att_lasa_ar_ingen_kontosort():
    """Testläget faller stängt när det inte går att läsa. Det är spärrens val, inte ett
    fynd: kontots sort står då som "kunde inte läsas", inte som testkund."""
    s = MemoryStorage()
    tid = tenant_id(1)
    s.tenants[tid] = {"id": tid, "slug": "testkund-prov", "name": "Prov", "active": True}

    async def faller(*_a, **_k):
        raise ConnectionError("läsningen föll")

    s.las_agent_installning = faller  # type: ignore[method-assign]
    lage = await miljolage.las(s, {"kund_tenant_slug": "testkund-prov", "sida": SIDA}, settings=PA, nu=NU)
    assert "konto" not in lage and "konto" in lage["kunde_inte_lasas"]


@pytest.mark.anyio
async def test_las_om_gor_om_tills_svaret_kommer():
    svar = iter([None, RuntimeError("nätfel"), {"rader": 1}])

    async def hamta():
        nasta = next(svar)
        if isinstance(nasta, Exception):
            raise nasta
        return nasta

    assert await miljolage.las_om(hamta) == (True, {"rader": 1})

    async def alltid_tom():
        return None

    assert await miljolage.las_om(alltid_tom) == (False, None)


# -- Läget bär bara koder ----------------------------------------------------------


@pytest.mark.anyio
async def test_laget_bar_koder_och_antal_aldrig_kundens_varden():
    s = MemoryStorage()
    falt = kund(s, 1, mejlval="egen_inkorg", policy_url="http://provbolag.example/policy",
                company_name="Provbolag 1 AB")
    tid = tenant_id(1)
    s.agent_settings[(tid, "leads")] = {"autonomy": "granska_alla", "signatur": "Hälsningar, Test Person",
                                        "fot_egen": "Provbolag 1 AB, Storgatan 1"}
    s.send_queue[tid] = [
        {"id": "q1", "status": "queued", "scheduled_at": NU - timedelta(hours=3),
         "gate_checks": {"send_guard_regel": "2_avregistrering", "send_guard_orsak": "policylank",
                         "send_guard_skal": "Policylänken saknas för kontakt@provbolag.example"}},
        {"id": "q2", "status": "sent", "scheduled_at": NU - timedelta(days=4), "gate_checks": {}},
    ]
    s.list_mailboxes = _inkorgar([{"provider": "gmail", "status": "active", "address": "kontakt@provbolag.example",
                                   "imap_host": "imap.gmail.com", "last_error": "Inloggningen nekades för kontakt@provbolag.example"}])  # type: ignore[method-assign]

    lage = await miljolage.las(s, falt, settings=PA, nu=NU)
    text = json.dumps(lage, default=str)
    for kundens in ("Provbolag", "provbolag", "kontakt@", "Storgatan", "Hälsningar", "Test Person", "http://"):
        assert kundens not in text, kundens
    assert lage["konto"] == "kund" and lage["policylank"] == "inte_https" and lage["mejlval"] == "egen_inkorg"
    assert lage["ko"] == {"queued": 1, "sent": 1} and lage["forsenade"] == 1
    assert lage["ko_sparrar"] == ["policylank"] and lage["senast_skickad_dagar"] == 4
    assert lage["signatur"] == "finns" and lage["egen_fot"] == "finns" and lage["utskicksniva"] == "granska_alla"
    # Sidan rör inte inkorgen: inloggningen hos leverantören tas inte med.
    assert lage["inloggning"] == {} and "nycklar" in lage
    mejlsidan = await miljolage.las(s, {**falt, "sida": "/dashboard/installningar/mejl"}, settings=PA, nu=NU)
    assert mejlsidan["inloggning"] == {"google": "inte_mojlig", "microsoft": "inte_mojlig"}


def test_databasen_mot_appen():
    assert miljolage.jamfor_vy(3, 0) == "skiljer"
    assert miljolage.jamfor_vy(3, 3) == "lika" and miljolage.jamfor_vy(0, 0) == "lika"
    assert miljolage.jamfor_vy(None, 0) is None and miljolage.jamfor_vy(3, None) is None
    assert spar.sortera(rapport("granssnitt"), {"behorighet": "skiljer"}).skal == "spar_sakerhet"


def test_tillstandets_kod_finns():
    from app.ka.tillstand import ESKALERINGSSKAL

    assert "samma_lage" in ESKALERINGSSKAL
    assert d.Dirigent  # dirigenten laddar klassen och miljöns läge
