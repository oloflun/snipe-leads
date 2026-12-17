"""De riktiga motparterna (planen 2026-12-04, del L steg L6, L7 och L9), prövade med ersatta
http-anrop. Inget här når nätet: varje anrop går till en `httpx.MockTransport` som svarar
som tjänsten enligt dokumentationen, och ett anrop till en okänd värd fäller testet.

Skrivna mot dokumentationen, inte prövade mot GitHub eller Railway. Köraren mot GitHub
Actions prövas i test_korare.py.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import httpx
import pytest

from app.ka import motparter
from app.ka.motparter import (
    GitHubHttp,
    RailwayHttp,
    las_utslag,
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


# -- Granskarens utslag och ändringsfilen -----------------------------------------------------


def test_granskarens_utslag_las_bara_i_fast_form():
    # Utslagets form (planen 2026-12-13, kontrakten): kontrollsumman i stället för commitens hash.
    ja = {"beslut": "ja", "andring_sha256": "c" * 64, "bilder": ["b1", "b2"], "vyer": ["kalender"], "skal": []}
    g = las_utslag(ja)
    assert g.beslut == "ja" and g.andring_sha256 == "c" * 64 and g.vyer == ("kalender",)
    assert las_utslag(["ja"]).beslut == "vantar"
    # Fri text, okända fält, okända skäl, ett okänt utfall för provet och en summa i fel form ger
    # "vantar". Vyn "okand" läses (uppgift 5.2): dirigenten räknar bildkravet själv.
    assert las_utslag({**ja, "vyer": ["okand"]}).vyer == ("okand",)
    for utslag in (
        "Ser bra ut, släpp den!",
        {**ja, "extra": "x"},
        {**ja, "beslut": "nej", "skal": ["jag tycker inte om den"]},
        {**ja, "prov_forst": "fallde"},
        {**ja, "andring_sha256": "kort"},
        {**ja, "andring_sha256": SHA},
        {**ja, "version": SHA},
    ):
        assert las_utslag(utslag).beslut == "vantar"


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
            "check_runs": [{"id": 1, "name": "verify", "status": "completed", "conclusion": "success"},
                           {"id": 2, "name": "invariants", "status": "completed", "conclusion": "failure"}]}),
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


@pytest.mark.parametrize(("korningar", "kontroller"), [
    # Kontrollen kördes om när texten redigerades: den senare körningen är grön, och den avgör.
    ([{"id": 10, "name": "säkerhets- och AI-frågan besvarad", "app": {"id": 15368}, "status": "completed",
       "conclusion": "failure", "started_at": "2026-12-14T09:00:00Z"},
      {"id": 11, "name": "säkerhets- och AI-frågan besvarad", "app": {"id": 15368}, "status": "completed",
       "conclusion": "success", "started_at": "2026-12-14T09:05:00Z"}], "grona"),
    # Omvänt: grön först och röd sist är röd.
    ([{"id": 10, "name": "a", "app": {"id": 1}, "status": "completed", "conclusion": "success"},
      {"id": 11, "name": "a", "app": {"id": 1}, "status": "completed", "conclusion": "failure"}], "roda"),
    # En omkörning som köar gör kontrollen väntande.
    ([{"id": 10, "name": "a", "app": {"id": 1}, "status": "completed", "conclusion": "failure"},
      {"id": 11, "name": "a", "app": {"id": 1}, "status": "queued", "conclusion": None}], "vantar"),
    # Samma namn från en annan app är en annan kontroll.
    ([{"id": 10, "name": "a", "app": {"id": 1}, "status": "completed", "conclusion": "failure"},
      {"id": 11, "name": "a", "app": {"id": 2}, "status": "completed", "conclusion": "success"}], "roda"),
])
async def test_bara_den_senaste_korningen_av_en_kontroll_avgor(korningar, kontroller):
    natet = Natet({
        ("GET", "api.github.com", "/repos/exempel/snajp/pulls/12"): httpx.Response(200, json=_pr()),
        ("GET", "api.github.com", f"/repos/exempel/snajp/commits/{SHA}/check-runs"): httpx.Response(
            200, json={"check_runs": korningar}),
        ("GET", "api.github.com", "/repos/exempel/snajp/pulls/12/files"): httpx.Response(200, json=[]),
    })
    assert (await _github(natet).andring(12)).kontroller == kontroller


@pytest.mark.parametrize("status", [401, 403, 404, 422])
async def test_en_avvisad_publicering_kastar_starten_avvisad_och_saknas_direkt(status):
    natet = Natet({
        ("POST", "api.github.com", "/repos/exempel/korare/actions/workflows/publicera.yml/dispatches"):
            httpx.Response(status, json={}),
        ("GET", "api.github.com", "/repos/exempel/korare/actions/workflows/publicera.yml/runs"):
            httpx.Response(200, json={"total_count": 0, "workflow_runs": []}),
    })
    gh = _github(natet)
    with pytest.raises(motparter.StartenAvvisad) as fel:
        await gh.publicera(arendenummer="F-0046", varv=1, bas=SHA, kodkorning="k" * 32, andring_sha256="c" * 64,
                           rubrik="r", text="t", commitrad="c")
    assert fel.value.status == status
    assert await gh.publiceringens_lage(arendenummer="F-0046", varv=1) == "saknas"


async def test_ett_tillfalligt_avslag_av_publiceringen_ar_ett_natfel():
    natet = Natet({
        ("POST", "api.github.com", "/repos/exempel/korare/actions/workflows/publicera.yml/dispatches"):
            httpx.Response(503, json={}),
        ("GET", "api.github.com", "/repos/exempel/korare/actions/workflows/publicera.yml/runs"):
            httpx.Response(200, json={"total_count": 0, "workflow_runs": []}),
    })
    gh = _github(natet)
    with pytest.raises(httpx.HTTPStatusError):
        await gh.publicera(arendenummer="F-0046", varv=1, bas=SHA, kodkorning="k" * 32, andring_sha256="c" * 64,
                           rubrik="r", text="t", commitrad="c")
    assert await gh.publiceringens_lage(arendenummer="F-0046", varv=1) == "pagar"


def _startat(satt: list[dict]):
    """Svarar som "Create a workflow dispatch event" (dokumentationen läst 2026-12-14, och GitHubs
    ändringslogg 2026-02-19): 200 med körningens id bara när `return_run_details` är sant, annars 204
    utan kropp. Starten loggas utan parametern, som provet själv kräver."""

    def svar(request: httpx.Request) -> httpx.Response:
        kropp = json.loads(request.content)
        assert kropp.pop("return_run_details") is True, "starten ber om körningens id"
        satt.append({"vag": request.url.path, **kropp})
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
    # Indata som i kontraktet (tests/ka/fixtures/korar_kontrakt.json): `arende`, och `omvand` som sant
    # eller falskt, inte som text.
    assert satt == [{"vag": "/repos/exempel/korare/actions/workflows/publicera.yml/dispatches", "ref": "main",
                     "inputs": {"arende": "F-0046", "varv": "2", "bas": SHA, "kodkorning": "k" * 32,
                                "andring_sha256": "c" * 64, "rubrik": "F-0046: villkoret",
                                "text": "Teknisk sammanfattning.", "commitrad": "fix(crm): villkoret",
                                "omvand": True}}]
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


def _flodeskorning(namn: str, *, status: str = "completed", slutsats: str | None = "success", id_: int = 9,
                   gren: str = "main", handelse: str = "workflow_dispatch") -> dict:
    return {"id": id_, "display_title": namn, "status": status, "conclusion": slutsats, "event": handelse,
            "head_branch": gren}


PUBLICERINGAR = "/repos/exempel/korare/actions/workflows/publicera.yml/runs"
IHOPSLAGNINGAR = "/repos/exempel/korare/actions/workflows/slaihop.yml/runs"


@pytest.mark.parametrize("korningar, lage", [
    ([], "saknas"),
    ([_flodeskorning("ka/F-0046-v1", status="in_progress", slutsats=None)], "pagar"),
    ([_flodeskorning("ka/F-0046-v1", status="queued", slutsats=None), _flodeskorning("ka/F-0046-v1", id_=8)], "pagar"),
    ([_flodeskorning("ka/F-0046-v1")], "klar"),
    ([_flodeskorning("ka/F-0046-v1", slutsats="cancelled", id_=8), _flodeskorning("ka/F-0046-v1")], "klar"),
    ([_flodeskorning("ka/F-0046-v1", slutsats="failure")], "fel"),
    ([_flodeskorning("ka/F-0046-v1", slutsats="cancelled")], "fel"),
    # Bara körningar startade genom API:t från körar-repots huvudgren, med varvets namn, räknas.
    ([_flodeskorning("ka/F-0046-v1", gren="ka/annan", slutsats="failure"),
      _flodeskorning("ka/F-0046-v1", handelse="push", slutsats="failure"),
      _flodeskorning("ka/F-0046-v2", slutsats="failure")], "saknas"),
])
async def test_publiceringens_lage_las_ur_arbetsflodets_korningar(korningar, lage):
    natet = Natet({("GET", "api.github.com", PUBLICERINGAR): httpx.Response(
        200, json={"total_count": len(korningar), "workflow_runs": korningar})})
    assert await _github(natet).publiceringens_lage(arendenummer="F-0046", varv=1) == lage
    assert all("/repos/exempel/snajp" not in a.url.path for a in natet.anrop)


async def test_en_startad_publicering_som_annu_inte_syns_ar_pagande_i_tre_minuter():
    """Så att dirigenten inte startar publiceringen igen varje runda medan GitHub ännu inte visar
    körningen (samma frist som köraren)."""
    from datetime import datetime, timedelta, timezone

    tid = [datetime(2026, 12, 14, 9, 0, tzinfo=timezone.utc)]
    natet = Natet({
        ("GET", "api.github.com", PUBLICERINGAR): httpx.Response(200, json={"total_count": 0, "workflow_runs": []}),
        ("POST", "api.github.com", "/repos/exempel/korare/actions/workflows/publicera.yml/dispatches"): _startat([]),
    })
    gh = GitHubHttp(repo="exempel/snajp", nyckel="n", korar_repo="exempel/korare", transport=natet.transport,
                    nu=lambda: tid[0])
    await gh.publicera(arendenummer="F-0046", varv=1, bas=SHA, kodkorning="k" * 32, andring_sha256="c" * 64,
                       rubrik="r", text="t", commitrad="c")
    assert await gh.publiceringens_lage(arendenummer="F-0046", varv=1) == "pagar"
    tid[0] += timedelta(minutes=2, seconds=59)
    assert await gh.publiceringens_lage(arendenummer="F-0046", varv=1) == "pagar"
    tid[0] += timedelta(seconds=2)
    assert await gh.publiceringens_lage(arendenummer="F-0046", varv=1) == "saknas"


async def test_ihopslagningens_lage_las_pa_numret_och_versionen():
    korningar = [_flodeskorning(f"slaihop-12-{SHA}", slutsats="failure"),
                 _flodeskorning(f"slaihop-12-{ANNAN_SHA}")]
    natet = Natet({("GET", "api.github.com", IHOPSLAGNINGAR): httpx.Response(
        200, json={"total_count": 2, "workflow_runs": korningar})})
    gh = _github(natet)
    assert await gh.ihopslagningens_lage(12, version=SHA) == "fel"
    assert await gh.ihopslagningens_lage(12, version=ANNAN_SHA) == "klar"
    assert await gh.ihopslagningens_lage(13, version=SHA) == "saknas"


async def test_den_oppna_andringen_for_en_gren():
    natet = Natet({("GET", "api.github.com", "/repos/exempel/snajp/pulls"): lambda r: httpx.Response(
        200, json=[{"number": 7}] if r.url.params["head"] == "exempel:ka/f-0046-v1" else [])})
    assert await _github(natet).oppen_andring_for_gren("ka/f-0046-v1") == 7
    assert await _github(natet).oppen_andring_for_gren("ka/f-0046-v2") is None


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


def _railway(svar, sort: str = "konto", sonder: list | None = None) -> tuple[RailwayHttp, list[dict]]:
    """En påhittad Railway. `sort` är nyckelns sort: en nyckel för arbetsytan (`konto`) svarar
    Not Authorized på projektnyckelns fråga, en projektnyckel svarar med sin miljö. Frågan som
    avgör sorten räknas i `sonder`, inte i `fragor`."""
    fragor: list[dict] = []

    def gql(request: httpx.Request) -> httpx.Response:
        kropp = json.loads(request.content)
        # Cloudflare framför Railway nekar en klients förvalda User-Agent (scripts/railway.py).
        assert request.headers["user-agent"] == motparter.RAILWAYS_USER_AGENT
        if "projectToken" in kropp["query"]:
            if sonder is not None:
                sonder.append(kropp)
            assert request.headers["project-access-token"] == "r-nyckel" and "authorization" not in request.headers
            if sort == "projekt":
                return httpx.Response(200, json={"data": {"projectToken": {"projectId": "p1", "environmentId": "e0"}}})
            return httpx.Response(200, json={"errors": [{"message": "Not Authorized"}], "data": None})
        fragor.append(kropp)
        if sort == "projekt":
            assert request.headers["project-access-token"] == "r-nyckel" and "authorization" not in request.headers
        else:
            assert request.headers["authorization"] == "Bearer r-nyckel" and "project-access-token" not in request.headers
        return httpx.Response(200, json={"data": svar(kropp["query"], kropp["variables"])})

    natet = Natet({("POST", "backboard.railway.com", "/graphql/v2"): gql})
    return RailwayHttp(projekt="p1", nyckel="r-nyckel", repo="exempel/snajp", appens_ursprung="https://app.snajp.example",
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


@pytest.mark.parametrize("sort", ["konto", "projekt"])
async def test_railways_nyckel_gar_i_rubriken_for_sin_sort_och_sorten_avgors_en_gang(sort):
    """En nyckel för arbetsytan går som Authorization: Bearer, en projektnyckel i
    Project-Access-Token (scripts/railway.py:auktorisering). Rubrikerna prövas i `_railway`."""
    sonder: list = []
    railway, fragor = _railway(lambda q, v: _projekt(True) if "project(id" in q else {"environmentDelete": True},
                               sort=sort, sonder=sonder)
    await railway.riv_forhandsmiljo(arende_id=ARENDE)
    await railway.riv_forhandsmiljo(arende_id=ARENDE)
    assert len(fragor) == 4 and len(sonder) == 1


async def test_ett_tillfalligt_fel_nar_sorten_avgors_kastas_och_sparas_inte():
    svar = {"kod": 503}

    def gql(request: httpx.Request) -> httpx.Response:
        kropp = json.loads(request.content)
        if "projectToken" in kropp["query"] and svar["kod"] != 200:
            return httpx.Response(svar["kod"], text="tillfälligt")
        if "projectToken" in kropp["query"]:
            return httpx.Response(401, json={"errors": [{"message": "Not Authorized"}]})
        assert request.headers["authorization"] == "Bearer r-nyckel"
        return httpx.Response(200, json={"data": _projekt(False)})

    natet = Natet({("POST", "backboard.railway.com", "/graphql/v2"): gql})
    railway = RailwayHttp(projekt="p1", nyckel="r-nyckel", repo="exempel/snajp",
                          appens_ursprung="https://app.snajp.example", transport=natet.transport)
    for kod in (503, 429):
        svar["kod"] = kod
        with pytest.raises(httpx.HTTPStatusError):
            await railway.forhandsmiljons_adress(arende_id=ARENDE)
    svar["kod"] = 200
    assert await railway.forhandsmiljons_adress(arende_id=ARENDE) is None


def test_nyckeln_star_inte_i_motpartens_repr():
    railway = RailwayHttp(projekt="p1", nyckel="r-nyckel", repo="exempel/snajp", appens_ursprung="https://a.example")
    railway._rubriker = {"Authorization": "Bearer r-nyckel"}
    assert "Bearer" not in repr(railway)


# -- Byggandet -------------------------------------------------------------------------------


def test_inga_motparter_utan_brytaren_eller_med_en_installning_som_saknas():
    alla = dict(
        ka_pa=True, ka_korar_repo="exempel/korare", ka_korar_nyckel="k", ka_github_repo="exempel/snajp",
        ka_railway_projekt="p", ka_railway_nyckel="r", ka_appens_ursprung="https://app.snajp.example",
    )
    byggda = riktiga_motparter(SimpleNamespace(**alla))
    assert byggda is not None and byggda.github.korar_repo == "exempel/korare"
    assert byggda.github.nyckel == "k", "en enda dirigentnyckel (KA_KORAR_NYCKEL)"
    assert riktiga_motparter(SimpleNamespace(**{**alla, "ka_github_repo": ""})) is None
    assert riktiga_motparter(SimpleNamespace(**{**alla, "ka_pa": False})) is None
    assert riktiga_motparter(SimpleNamespace(**{**alla, "ka_railway_nyckel": ""})) is None
    assert riktiga_motparter(SimpleNamespace(**{**alla, "ka_korar_repo": ""})) is None


def test_standardinstallningarna_ger_inga_motparter_och_uppstarten_kopplar_in_dem_bara_genom_grinden():
    from pathlib import Path

    from app.config import Settings
    from app.jobs.ka_dirigent import starta_ka_dirigent

    assert riktiga_motparter(Settings()) is None
    assert starta_ka_dirigent(SimpleNamespace(), Settings()) is None
    # Uppstarten bygger inga motparter själv och kör aldrig dirigenten direkt: bara jobbets
    # grind (uppgift 1.9) gör det, bakom KA_PA, KA_POLL_SEKUNDER och motparternas inställningar.
    main = (Path(__file__).resolve().parents[2] / "app" / "main.py").read_text(encoding="utf-8")
    assert "riktiga_motparter" not in main and "ka.dirigent" not in main
    assert "starta_ka_dirigent(app.state, settings)" in main


async def test_filens_innehall_ar_filen_pa_bas_i_ra_form_och_bara_en_pythonfil_i_backenden():
    """Grindens backendprofil läser den ändrade filen hel på bas (planen 2026-12-13, uppgift 5.1)."""
    sokvag = "snajp-support/app/leads/rakna.py"
    natet = Natet({
        ("GET", "api.github.com", f"/repos/exempel/snajp/contents/{sokvag}"): lambda r: httpx.Response(
            200, content="def antal(rader):\n    return len(rader)\n".encode("utf-8"))
        if r.url.params["ref"] == SHA else httpx.Response(404, json={"message": "Not Found"}),
    })
    assert await _github(natet).filens_innehall(sokvag, ref=SHA) == "def antal(rader):\n    return len(rader)\n"
    assert await _github(natet).filens_innehall(sokvag, ref=ANNAN_SHA) is None
    assert natet.anrop[0].headers["accept"] == "application/vnd.github.raw+json"
    for fel_sokvag, ref in ((sokvag, "main"), ("snajp-support/app/../app/config.py", SHA), ("lib/auth.ts", SHA),
                            (".env", SHA), ("snajp-support/app/x.txt", SHA)):
        with pytest.raises(ValueError):
            await _github(natet).filens_innehall(fel_sokvag, ref=ref)
    assert len(natet.anrop) == 2  # de felaktiga frågades aldrig


async def test_filens_innehall_laser_kunskapsfilens_filer_men_inget_annat_utanfor_backenden():
    """Kunskapsfilens prövning (uppgift 5.5) läser artiklarna och facit hela på bas."""
    facit = "scripts/hjalp_sokprov.py"
    natet = Natet({("GET", "api.github.com", f"/repos/exempel/snajp/contents/{facit}"):
                   lambda r: httpx.Response(200, content=b"X = 1\n")})
    assert await _github(natet).filens_innehall(facit, ref=SHA) == "X = 1\n"
    # Facits frågor (kontraktets version 4) läses också.
    fragor = "snajp-support/tests/sokfragor.py"
    natet.svar[("GET", "api.github.com", f"/repos/exempel/snajp/contents/{fragor}")] = \
        lambda r: httpx.Response(200, content=b"HJALPFRAGOR = []\n")
    assert await _github(natet).filens_innehall(fragor, ref=SHA) == "HJALPFRAGOR = []\n"
    for fel_sokvag in ("scripts/ka_grind.py", "scripts/hjalp_sokprov.py/../x.py", "scripts/hjalp_sokprov.pyc",
                       "snajp-support/tests/sokfragor.pyc", "snajp-support/tests/sokfragor.py/../x.py"):
        with pytest.raises(ValueError):
            await _github(natet).filens_innehall(fel_sokvag, ref=SHA)
    assert len(natet.anrop) == 2


# -- Kontrollen i main (uppgift 8.2b) -------------------------------------------------------------


async def test_innehaller_jamfor_versionen_med_toppen_och_tar_bara_hashar():
    status = {"s": "ahead"}
    natet = Natet({("GET", "api.github.com", f"/repos/exempel/snajp/compare/{SHA}...{ANNAN_SHA}"):
                   lambda _r: httpx.Response(200, json={"status": status["s"]})})
    gh = _github(natet)
    for s, ut in (("ahead", True), ("identical", True), ("behind", False), ("diverged", False)):
        status["s"] = s
        assert await gh.innehaller(topp=ANNAN_SHA, version=SHA) is ut, s
    assert all(r.method == "GET" for r in natet.anrop)
    for topp, version in (("main", SHA), (ANNAN_SHA, "../x"), ("", SHA)):
        with pytest.raises(ValueError):
            await gh.innehaller(topp=topp, version=version)


async def test_andringen_bar_ihopslagningens_commit_bara_nar_den_ar_ihopslagen():
    def natet_for(pr: dict) -> Natet:
        return Natet({
            ("GET", "api.github.com", "/repos/exempel/snajp/pulls/9"): httpx.Response(200, json=pr),
            ("GET", "api.github.com", f"/repos/exempel/snajp/commits/{SHA}/check-runs"):
                httpx.Response(200, json={"check_runs": [{"status": "completed", "conclusion": "success"}]}),
            ("GET", "api.github.com", "/repos/exempel/snajp/pulls/9/files"): httpx.Response(200, json=[]),
        })

    bas = {"head": {"sha": SHA}, "state": "closed", "mergeable": None}
    ihop = await _github(natet_for({**bas, "merged": True, "merge_commit_sha": ANNAN_SHA})).andring(9)
    assert ihop.ihopslagen and ihop.ihopslagen_som == ANNAN_SHA
    oppen = await _github(natet_for({**bas, "state": "open", "merged": False, "merge_commit_sha": ANNAN_SHA})).andring(9)
    assert not oppen.ihopslagen and oppen.ihopslagen_som is None
    fel = await _github(natet_for({**bas, "merged": True, "merge_commit_sha": "inte-en-hash"})).andring(9)
    assert fel.ihopslagen_som is None
