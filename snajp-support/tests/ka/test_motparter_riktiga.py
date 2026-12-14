"""De riktiga motparterna (planen 2026-12-04, del L steg L6, L7 och L9), prövade med ersatta
http-anrop. Inget här når nätet: varje anrop går till en `httpx.MockTransport` som svarar
som tjänsten enligt dokumentationen, och ett anrop till en okänd värd fäller testet.

Skrivna mot dokumentationen, inte prövade mot GitHub, Claude eller Railway.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import httpx
import pytest

from app.ka import motparter
from app.ka.motparter import (
    GRANSKNINGSMARKOR,
    ClaudeRutiner,
    GitHubHttp,
    RailwayHttp,
    las_granskning,
    miljonamn,
    riktiga_motparter,
    vyer_for_filer,
)

pytestmark = pytest.mark.anyio
SHA = "a" * 40
ANNAN_SHA = "b" * 40


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Natet:
    """Ersätter nätet: svarar per (metod, värd, väg), och loggar varje anrop."""

    def __init__(self, svar):
        self.svar = svar
        self.anrop: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.anrop.append(request)
        nyckel = (request.method, request.url.host, request.url.path)
        if nyckel not in self.svar:
            raise AssertionError(f"Oväntat anrop: {nyckel}")
        svar = self.svar[nyckel]
        return svar(request) if callable(svar) else svar

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


def _github(natet: Natet) -> GitHubHttp:
    return GitHubHttp(repo="exempel/snajp", nyckel="test-nyckel", korar_repo="exempel/korare", transport=natet.transport)


# -- Claude: rutinerna startas med ett anrop och bara ärendets tekniska underlag ----------------


async def test_kodningen_startas_med_rutinens_anrop_och_aldrig_med_kundens_text():
    natet = Natet({("POST", "rutin.example", "/fire/kodare"): httpx.Response(200, json={"claude_code_session_id": "s1"})})
    claude = ClaudeRutiner(
        kodare_url="https://rutin.example/fire/kodare", kodare_nyckel="k-nyckel",
        granskare_url="https://rutin.example/fire/granskare", granskare_nyckel="g-nyckel",
        github=_github(natet), granskare_login="snajp-granskare", transport=natet.transport,
    )
    await claude.starta_kodning(arendenummer="F-0046", varv=1, gren="ka/f-0046-v1", slag="rattning",
                                underlag={"sida": "/dashboard/synk", "steg": ["Kör synken"]})
    [anrop] = natet.anrop
    assert anrop.headers["authorization"] == "Bearer k-nyckel"
    assert anrop.headers["anthropic-beta"] == motparter.CLAUDE_BETA
    uppdrag = json.loads(json.loads(anrop.content)["text"])
    assert uppdrag["arende"] == "F-0046" and uppdrag["gren"] == "ka/f-0046-v1"
    assert set(uppdrag) == {"arende", "varv", "gren", "slag", "underlag", "granskarens_skal", "aterstall"}


async def test_granskaren_far_bara_numret_och_versionen():
    natet = Natet({("POST", "rutin.example", "/fire/granskare"): httpx.Response(200, json={})})
    claude = ClaudeRutiner(
        kodare_url="https://rutin.example/fire/kodare", kodare_nyckel="k", granskare_url="https://rutin.example/fire/granskare",
        granskare_nyckel="g", github=_github(natet), granskare_login="snajp-granskare", transport=natet.transport,
    )
    await claude.starta_granskning(andringsbegaran=12, version=SHA)
    assert json.loads(json.loads(natet.anrop[0].content)["text"]) == {"andringsbegaran": 12, "version": SHA}


def _kommentar(login: str, data: dict | str) -> dict:
    kropp = data if isinstance(data, str) else f"{GRANSKNINGSMARKOR}\n{json.dumps(data)}"
    return {"user": {"login": login}, "body": kropp}


def test_granskarens_utslag_las_bara_i_fast_form_och_fran_granskaren():
    # Utslagets form (planen 2026-12-13, kontrakten): kontrollsumman i stället för commitens hash.
    ja = {"beslut": "ja", "andring_sha256": "c" * 64, "bilder": ["b1", "b2"], "vyer": ["kalender"], "skal": []}
    g = las_granskning([_kommentar("snajp-granskare", ja)], granskare="snajp-granskare")
    assert g.beslut == "ja" and g.andring_sha256 == "c" * 64 and g.vyer == ("kalender",)
    assert motparter.las_utslag(ja) == g and motparter.las_utslag(["ja"]).beslut == "vantar"
    # En annan inloggning, fri text, okända fält, okända skäl och vyn "okand" ger "vantar".
    for kommentarer in (
        [_kommentar("nagon-annan", ja)],
        [_kommentar("snajp-granskare", "Ser bra ut, släpp den!")],
        [_kommentar("snajp-granskare", {**ja, "extra": "x"})],
        [_kommentar("snajp-granskare", {**ja, "beslut": "nej", "skal": ["jag tycker inte om den"]})],
        [_kommentar("snajp-granskare", {**ja, "vyer": ["okand"]})],
        [_kommentar("snajp-granskare", {**ja, "andring_sha256": "kort"})],
        [_kommentar("snajp-granskare", {**ja, "andring_sha256": SHA})],
        [_kommentar("snajp-granskare", {**ja, "version": SHA})],
    ):
        assert las_granskning(kommentarer, granskare="snajp-granskare").beslut == "vantar"
    # Den senaste giltiga kommentaren gäller.
    nej = {**ja, "beslut": "nej", "skal": ["konsolfel"]}
    assert las_granskning([_kommentar("snajp-granskare", ja), _kommentar("snajp-granskare", nej)],
                          granskare="snajp-granskare").beslut == "nej"


def test_vyerna_ur_filerna_och_en_okand_fil_kan_aldrig_tackas():
    assert vyer_for_filer(["components/crm/app/KalenderVy.tsx", "lib/crm/kalender.ts",
                           "app/forhandsvisning/crm/svar/kalender.ts"]) == ("kalender",)
    assert vyer_for_filer(["components/crm/app/Ny.tsx"]) == ("okand",)


def test_granskarens_skal_for_arbetssattets_regler():
    """Planen 2026-12-13, uppgift 1.8: granskaren underkänner på arbetssättets regler med
    `text_ovanpa_felvag` och `fel_lage`, och bara med de fasta koderna."""
    for kod in ("text_ovanpa_felvag", "fel_lage"):
        assert kod in motparter.GRANSKARENS_SKAL
        nej = {"beslut": "nej", "andring_sha256": "c" * 64, "bilder": [], "vyer": [], "skal": [kod]}
        assert motparter.las_utslag(nej).skal == (kod,)


def test_filerna_i_en_andringsfil_och_deras_vyer():
    """Dirigenten räknar vyerna själv ur ändringsfilens filer; en flytt räknar båda sökvägarna."""
    diff = (
        "diff --git a/components/crm/app/KalenderVy.tsx b/components/crm/app/KalenderVy.tsx\n"
        "--- a/components/crm/app/KalenderVy.tsx\n+++ b/components/crm/app/KalenderVy.tsx\n@@ -1 +1 @@\n-a\n+b\n"
        "diff --git a/components/crm/app/BolagVy.tsx b/components/crm/app/Ny.tsx\nrename from components/crm/app/BolagVy.tsx\n"
        "rename to components/crm/app/Ny.tsx\n"
    )
    filer = motparter.filer_i_diff(diff)
    assert filer == ["components/crm/app/KalenderVy.tsx", "components/crm/app/Ny.tsx", "components/crm/app/BolagVy.tsx"]
    assert vyer_for_filer(filer) == ("kalender", "okand", "bolag")
    assert motparter.filer_i_diff("") == []


def test_kontrollsumman_ar_sha256_over_filens_byte():
    import hashlib

    assert motparter.kontrollsumma("å\n") == hashlib.sha256("å\n".encode("utf-8")).hexdigest()


# -- GitHub ----------------------------------------------------------------------------------


def _pr(**extra) -> dict:
    return {"number": 12, "node_id": "PR_n12", "state": "open", "merged": False, "title": "F-0046: rättning",
            "body": "Teknisk sammanfattning.", "head": {"sha": SHA}, "base": {"ref": "development"}, **extra}


async def test_andringens_lage_kontrollerna_och_vyerna():
    natet = Natet({
        ("GET", "api.github.com", "/repos/exempel/snajp/pulls/12"): httpx.Response(200, json=_pr()),
        ("GET", "api.github.com", f"/repos/exempel/snajp/commits/{SHA}/check-runs"): httpx.Response(200, json={
            "check_runs": [{"status": "completed", "conclusion": "success"}, {"status": "completed", "conclusion": "failure"}]}),
        ("GET", "api.github.com", "/repos/exempel/snajp/pulls/12/files"): httpx.Response(200, json=[
            {"filename": "components/crm/app/OversiktVy.tsx"}]),
    })
    andring = await _github(natet).andring(12)
    assert andring.version == SHA and andring.kontroller == "roda" and andring.oppen and andring.vyer == ("oversikt",)
    assert all(a.headers["authorization"] == "Bearer test-nyckel" for a in natet.anrop)
    # GitHub räknar `mergeable` i efterhand: null är okänt och ingen konflikt ännu, falskt är en konflikt.
    assert andring.konflikt is False
    for mergeable, konflikt in ((None, False), (True, False), (False, True)):
        natet.svar[("GET", "api.github.com", "/repos/exempel/snajp/pulls/12")] = httpx.Response(
            200, json=_pr(mergeable=mergeable))
        assert (await _github(natet).andring(12)).konflikt is konflikt


def _startat(satt: list[dict]):
    """Svarar som "Create a workflow dispatch event" enligt dokumentationen (läst 2026-12-14)."""

    def svar(request: httpx.Request) -> httpx.Response:
        satt.append({"vag": request.url.path, **json.loads(request.content)})
        return httpx.Response(200, json={"workflow_run_id": 1, "run_url": "https://api.github.com/x",
                                         "html_url": "https://github.com/x"})

    return svar


async def test_publiceringen_startar_arbetsflodet_i_korar_repot_och_ror_aldrig_det_publika_repot():
    """Planen 2026-12-13, uppgift 1.4: nyckeln med skrivrätt i det publika repot ligger aldrig
    hos Railway. Dirigenten startar bara `publicera.yml` i körar-repot."""
    satt: list[dict] = []
    natet = Natet({("POST", "api.github.com", "/repos/exempel/korare/actions/workflows/publicera.yml/dispatches"):
                   _startat(satt)})
    await _github(natet).publicera(
        arendenummer="F-0046", varv=2, bas=SHA, kodkorning="k" * 32, andring_sha256="c" * 64,
        rubrik="F-0046: villkoret", text="Teknisk sammanfattning.", commitrad="fix(crm): villkoret", omvand=True)
    assert satt == [{"vag": "/repos/exempel/korare/actions/workflows/publicera.yml/dispatches", "ref": "main",
                     "inputs": {"arendenummer": "F-0046", "varv": "2", "bas": SHA, "kodkorning": "k" * 32,
                                "andring_sha256": "c" * 64, "rubrik": "F-0046: villkoret",
                                "text": "Teknisk sammanfattning.", "commitrad": "fix(crm): villkoret",
                                "omvand": "true"}}]
    assert len(satt[0]["inputs"]) <= 25, "dokumentationens tak för indata"
    assert all(a.method == "POST" and "/repos/exempel/snajp" not in a.url.path for a in natet.anrop)
    with pytest.raises(ValueError):
        await GitHubHttp(repo="exempel/snajp", nyckel="n", transport=natet.transport).publicera(
            arendenummer="F-0046", varv=1, bas=SHA, kodkorning="k", andring_sha256="c" * 64, rubrik="r", text="t",
            commitrad="c")


async def test_ihopslagningen_bara_for_den_publicerade_versionen_mot_development():
    satt: list[dict] = []
    natet = Natet({
        ("GET", "api.github.com", "/repos/exempel/snajp/pulls/12"): httpx.Response(200, json=_pr()),
        ("POST", "api.github.com", "/repos/exempel/korare/actions/workflows/slaihop.yml/dispatches"): _startat(satt),
    })
    gh = _github(natet)
    assert await gh.sla_ihop(12, version=ANNAN_SHA) is False, "en ny commit gör granskningen ogiltig"
    assert satt == []
    assert await gh.sla_ihop(12, version=SHA) is True
    assert satt == [{"vag": "/repos/exempel/korare/actions/workflows/slaihop.yml/dispatches", "ref": "main",
                     "inputs": {"nummer": "12", "version": SHA}}]

    for pr in (_pr(base={"ref": "main"}), _pr(state="closed")):
        annan = Natet({("GET", "api.github.com", "/repos/exempel/snajp/pulls/12"): httpx.Response(200, json=pr)})
        assert await _github(annan).sla_ihop(12, version=SHA) is False, "aldrig mot main, aldrig en stängd"


async def test_kodningen_ar_klar_nar_grenen_har_en_oppen_andring():
    natet = Natet({("GET", "api.github.com", "/repos/exempel/snajp/pulls"): lambda r: httpx.Response(
        200, json=[{"number": 7}] if r.url.params["head"] == "exempel:ka/f-0046-v1" else [])})
    claude = ClaudeRutiner(kodare_url="https://x.example", kodare_nyckel="k", granskare_url="https://x.example",
                           granskare_nyckel="g", github=_github(natet), granskare_login="g")
    assert (await claude.kodningens_lage(gren="ka/f-0046-v1")).lage == "klar"
    assert (await claude.kodningens_lage(gren="ka/f-0046-v2")).lage == "pagar"
    assert await _github(natet).oppen_andring_for_gren("ka/f-0046-v1") == 7


async def test_grenens_topp_ar_commitens_hash_och_inget_annat():
    """Basen som kodningen utgår från (planen 2026-12-13, uppgift 1.3)."""
    natet = Natet({
        ("GET", "api.github.com", "/repos/exempel/snajp/branches/main"): httpx.Response(
            200, json={"name": "main", "commit": {"sha": SHA}}),
        ("GET", "api.github.com", "/repos/exempel/snajp/branches/development"): httpx.Response(
            200, json={"name": "development", "commit": {"sha": "inte-en-hash"}}),
    })
    assert await _github(natet).grenens_topp("main") == SHA
    with pytest.raises(ValueError):
        await _github(natet).grenens_topp("development")


# -- Railway ---------------------------------------------------------------------------------

ARENDE = "00000000-0000-4000-8000-000000000046"


def _railway(svar) -> tuple[RailwayHttp, list[dict]]:
    fragor: list[dict] = []

    def gql(request: httpx.Request) -> httpx.Response:
        kropp = json.loads(request.content)
        fragor.append(kropp)
        assert request.headers["project-access-token"] == "proj-nyckel"
        return httpx.Response(200, json={"data": svar(kropp["query"], kropp["variables"])})

    natet = Natet({("POST", "backboard.railway.com", "/graphql/v2"): gql})
    return RailwayHttp(projekt="p1", nyckel="proj-nyckel", repo="exempel/snajp", appens_ursprung="https://app.snajp.example",
                       transport=natet.transport), fragor


def _projekt(med_miljo: bool) -> dict:
    namn = miljonamn(ARENDE)
    return {"project": {
        "environments": {"edges": [{"node": {"id": "e1", "name": namn}}] if med_miljo else []},
        "services": {"edges": [{"node": {"id": "s1", "name": f"{namn}-web"}}] if med_miljo else []},
    }}


async def test_forhandsmiljon_byggs_tom_med_bara_vitlistans_variabler():
    def svar(query, variables):
        if "project(id" in query:
            return _projekt(False)
        if "environmentCreate" in query:
            assert "sourceEnvironmentId" not in json.dumps(variables), "aldrig en kopia av en annan miljö"
            return {"environmentCreate": {"id": "e1"}}
        if "serviceCreate" in query:
            return {"serviceCreate": {"id": "s1"}}
        if "variableCollectionUpsert" in query:
            assert set(variables["in"]["variables"]) == set(motparter.FORHANDSMILJONS_VARIABLER)
            return {"variableCollectionUpsert": True}
        if "serviceDomainCreate" in query:
            return {"serviceDomainCreate": {"domain": "ka-x.up.railway.app"}}
        if "serviceConnect" in query:
            assert variables["in"]["branch"] == "ka/f-0046-v1"
            return {"serviceConnect": {"id": "s1"}}
        raise AssertionError(query)

    railway, fragor = _railway(svar)
    await railway.bygg_forhandsmiljo(arende_id=ARENDE, gren="ka/f-0046-v1", version=SHA)
    assert len(fragor) == 6
    with pytest.raises(ValueError):
        await railway.bygg_forhandsmiljo(arende_id=ARENDE, gren="development", version=SHA)


async def test_adressen_forst_nar_bygget_lyckats_och_aldrig_med_en_okand_variabel():
    lage = {"status": "BUILDING", "variabler": {"NODE_ENV": "production", "PORT": "8080", "RAILWAY_ENVIRONMENT": "x"}}

    def svar(query, variables):
        if "project(id" in query:
            return _projekt(True)
        return {"serviceInstance": {"latestDeployment": {"status": lage["status"]}},
                "domains": {"serviceDomains": [{"domain": "ka-x.up.railway.app"}]}, "variables": lage["variabler"]}

    railway, _ = _railway(svar)
    assert await railway.forhandsmiljons_adress(arende_id=ARENDE) is None
    lage["status"] = "SUCCESS"
    assert await railway.forhandsmiljons_adress(arende_id=ARENDE) == "https://ka-x.up.railway.app/forhandsvisning/crm/oversikt"
    lage["variabler"] = {**lage["variabler"], "DATABASE_URL": "x"}
    assert await railway.forhandsmiljons_adress(arende_id=ARENDE) == "fel"


async def test_forhandsmiljon_rivs():
    def svar(query, variables):
        if "project(id" in query:
            return _projekt(True)
        assert "environmentDelete" in query and variables == {"id": "e1"}
        return {"environmentDelete": True}

    railway, fragor = _railway(svar)
    await railway.riv_forhandsmiljo(arende_id=ARENDE)
    assert len(fragor) == 2


# -- Byggandet -------------------------------------------------------------------------------


def test_inga_motparter_utan_brytaren_eller_med_en_installning_som_saknas():
    alla = dict(
        ka_pa=True, ka_claude_kodare_url="https://x", ka_claude_kodare_nyckel="k", ka_claude_granskare_url="https://y",
        ka_claude_granskare_nyckel="g", ka_claude_beta="", ka_github_repo="exempel/snajp", ka_github_nyckel="n",
        ka_granskare_github_login="snajp-granskare", ka_railway_projekt="p", ka_railway_nyckel="r",
        ka_appens_ursprung="https://app.snajp.example", ka_korar_repo="exempel/korare",
    )
    byggda = riktiga_motparter(SimpleNamespace(**alla))
    assert byggda is not None and byggda.github.korar_repo == "exempel/korare"
    assert riktiga_motparter(SimpleNamespace(**{**alla, "ka_pa": False})) is None
    assert riktiga_motparter(SimpleNamespace(**{**alla, "ka_railway_nyckel": ""})) is None
    assert riktiga_motparter(SimpleNamespace(**{**alla, "ka_korar_repo": ""})) is None


def test_standardinstallningarna_ger_inga_motparter_och_uppstarten_kopplar_inte_in_dem():
    from pathlib import Path

    from app.config import Settings

    assert riktiga_motparter(Settings()) is None
    main = (Path(__file__).resolve().parents[2] / "app" / "main.py").read_text(encoding="utf-8")
    assert "riktiga_motparter" not in main and "ka.dirigent" not in main
