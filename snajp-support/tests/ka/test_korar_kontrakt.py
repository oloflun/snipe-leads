"""Kontraktet med körar-repot, prövat från dirigentens sida.

`fixtures/korar_kontrakt.json` är en kopia, byte för byte, av körar-repots `kor/kontrakt.json`: vad
arbetsflödena heter och tar emot, vad deras körningar heter (`run-name`), vad artefakterna heter och
bär, och formen på `resultat.json` och `utslag.json`. Körar-repot prövar sina arbetsflöden mot samma
fil. Arbetsflödenas namn gäller: ändras filen där kopieras den hit, och proven nedan fäller varje
ställe där köraren (`app/ka/korare.py`) eller `GitHubHttp` (`app/ka/motparter.py`) skickar en
indata, letar en körning, en artefakt eller en fil som inte står i filen.

Inget här når nätet: anropen går till en `httpx.MockTransport`.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

import httpx
import pytest

from app.ka import korare as korarmodul
from app.ka import motparter
from app.ka.dirigent import gren_for
from app.ka.korare import ActionsKorare
from app.ka.motparter import GitHubHttp

pytestmark = pytest.mark.anyio

FIL = Path(__file__).resolve().parent / "fixtures" / "korar_kontrakt.json"
K = json.loads(FIL.read_text(encoding="utf-8"))
FLODEN = K["arbetsfloden"]

KORNING = "0123456789abcdef0123456789abcdef"
GRANSKORNING = "fedcba9876543210fedcba9876543210"
BAS = "a" * 40
DIFF = (
    "diff --git a/components/crm/app/KalenderVy.tsx b/components/crm/app/KalenderVy.tsx\n"
    "--- a/components/crm/app/KalenderVy.tsx\n+++ b/components/crm/app/KalenderVy.tsx\n@@ -1 +1 @@\n-a\n+b\n"
)
SUMMA = hashlib.sha256(DIFF.encode("utf-8")).hexdigest()
KORAR = "/repos/exempel/korare"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _namn(monster: str, **varden: object) -> str:
    """Ett namn ur kontraktets mönster, till exempel `kodning-{korning}`."""
    return monster.format(**varden)


def _prova_indata(flode: str, indata: dict) -> None:
    """Indata till arbetsflödet ska stå i kontraktet: inget okänt namn, varje krävt namn med, rätt
    typ och kontraktets mönster. Dokumentationens tak (25 indata, 65 535 tecken) gäller också."""
    spec = FLODEN[flode]["indata"]
    assert not set(indata) - set(spec), f"{flode}: indata som inte står i kontraktet: {set(indata) - set(spec)}"
    kravda = {n for n, s in spec.items() if s["kravs"]}
    assert not kravda - set(indata), f"{flode}: krävda indata saknas: {kravda - set(indata)}"
    for namn, varde in indata.items():
        typ = spec[namn]["typ"]
        assert isinstance(varde, bool) if typ == "boolean" else isinstance(varde, str), f"{flode}.{namn}: fel typ"
        if "monster" in spec[namn]:
            assert re.fullmatch(spec[namn]["monster"], varde), f"{flode}.{namn}: {varde!r} följer inte mönstret"
    assert len(indata) <= 25 and sum(len(k) + len(str(v)) for k, v in indata.items()) <= 65_535


class Natet:
    """Svarar som GitHub på det köraren och `GitHubHttp` frågar, och loggar varje anrop."""

    def __init__(self, *, korningar: list[dict] | None = None, artefakt: bytes | None = None):
        self.korningar = korningar or []
        self.artefakt = artefakt
        self.anrop: list[httpx.Request] = []
        self.starter: list[tuple[str, dict]] = []

    def __call__(self, r: httpx.Request) -> httpx.Response:
        self.anrop.append(r)
        vag = r.url.path
        if r.method == "POST" and vag.endswith("/dispatches"):
            kropp = json.loads(r.content)
            # GitHubs ändringslogg 2026-02-19: id:t bara med `return_run_details`, annars 204 utan kropp.
            med_id = kropp.pop("return_run_details", False) is True
            self.starter.append((vag, kropp))
            return httpx.Response(200, json={"workflow_run_id": 1}) if med_id else httpx.Response(204)
        if r.method == "GET" and vag.endswith("/runs"):
            return httpx.Response(200, json={"total_count": len(self.korningar), "workflow_runs": self.korningar})
        if r.method == "GET" and vag == f"{KORAR}/actions/artifacts":
            if self.artefakt is None:
                return httpx.Response(200, json={"total_count": 0, "artifacts": []})
            return httpx.Response(200, json={"total_count": 1, "artifacts": [{
                "id": 5, "name": r.url.params["name"], "expired": False, "size_in_bytes": len(self.artefakt),
                "workflow_run": {"id": 77, "head_branch": "main"}}]})
        if r.method == "GET" and vag == f"{KORAR}/actions/artifacts/5/zip":
            return httpx.Response(302, headers={"Location": "https://nedladdning.example/a.zip"})
        if r.url.host == "nedladdning.example":
            return httpx.Response(200, content=self.artefakt or b"")
        if r.method == "GET" and re.fullmatch(r"/repos/exempel/snajp/pulls/\d+", vag):
            return httpx.Response(200, json={"number": 12, "state": "open", "head": {"sha": BAS},
                                             "base": {"ref": "development"}})
        raise AssertionError(f"Oväntat anrop: {r.method} {r.url}")

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    def artefaktnamn(self) -> list[str]:
        return [a.url.params["name"] for a in self.anrop if a.url.path == f"{KORAR}/actions/artifacts"]


def _korning(namn: str, *, slutsats: str | None = "success", status: str = "completed") -> dict:
    return {"id": 77, "display_title": namn, "status": status, "conclusion": slutsats, "event": "workflow_dispatch",
            "head_branch": "main"}


def _korare(natet: Natet) -> ActionsKorare:
    return ActionsKorare("exempel/korare", "nyckel", natet.transport)


def _github(natet: Natet) -> GitHubHttp:
    return GitHubHttp(repo="exempel/snajp", nyckel="nyckel", korar_repo="exempel/korare", transport=natet.transport)


def _zip(filer: dict[str, str]) -> bytes:
    ut = io.BytesIO()
    with zipfile.ZipFile(ut, "w") as z:
        for namn, innehall in filer.items():
            z.writestr(namn, innehall)
    return ut.getvalue()


EJ_KORDA = {"npm_test": {"utfall": "ok", "korda": 412}, "typkontroll": {"utfall": "ok"},
            "invarianter": {"utfall": "ok", "korda": 96}}


def _resultat() -> dict:
    return {"korning": KORNING, "utfall": "andring", "kod": None, "rubrik": "F-0046: villkoret", "text": "Text.",
            "commitrad": "fix(crm): villkoret", "andring_sha256": SUMMA, "kunskap_sha256": None, "prov": EJ_KORDA,
            "kostnad_usd": 1.0, "steg": 10}


# -- Filen själv -----------------------------------------------------------------------------


def test_kopian_bar_inget_reponamn_och_ingen_adress():
    text = FIL.read_text(encoding="utf-8")
    assert "oloflun" not in text and "github.com" not in text and "http" not in text

    def nycklar(x):
        if isinstance(x, dict):
            for k, v in x.items():
                yield k
                yield from nycklar(v)
        elif isinstance(x, list):
            for v in x:
                yield from nycklar(v)

    assert not {k for k in nycklar(K) if "repo" in k.lower()}
    assert set(FLODEN) == {"koda", "granska", "publicera", "slaihop"}


# -- Indata till de fyra arbetsflödena -------------------------------------------------------


@pytest.mark.parametrize("profil", ["granssnitt", "backend"])
async def test_kodningen_startas_i_kontraktets_flode_med_kontraktets_indata_och_uppdrag(profil):
    natet = Natet()
    await _korare(natet).starta_kodning(korning=KORNING, arendenummer="F-0046", varv=2, bas=BAS,
                                        underlag={"sidnamn": "Kalender"}, granskarens_skal=("konsolfel",),
                                        profil=profil)
    [(vag, start)] = natet.starter
    assert vag == f"{KORAR}/actions/workflows/{FLODEN['koda']['fil']}/dispatches" and start["ref"] == "main"
    _prova_indata("koda", start["inputs"])
    uppdrag = json.loads(start["inputs"]["uppdrag"])
    # Ett valfritt fält (profilen) skrivs bara när det inte har kontraktets standardvärde.
    valfria = K["uppdrag"]["valfria"]
    assert profil in K["uppdrag"]["profiler"]
    vantade = [f for f in K["uppdrag"]["falt"] if f not in valfria or valfria[f] != profil]
    assert list(uppdrag) == vantade and list(uppdrag["tak"]) == K["uppdrag"]["tak"]
    assert uppdrag.get("profil", valfria["profil"]) == profil


async def test_granskningen_startas_i_kontraktets_flode_med_kontraktets_indata():
    natet = Natet()
    await _korare(natet).starta_granskning(korning=GRANSKORNING, bas=BAS, kodkorning=KORNING, andring_sha256=SUMMA)
    [(vag, start)] = natet.starter
    assert vag == f"{KORAR}/actions/workflows/{FLODEN['granska']['fil']}/dispatches" and start["ref"] == "main"
    _prova_indata("granska", start["inputs"])


@pytest.mark.parametrize("omvand", [False, True])
async def test_publiceringen_startas_i_kontraktets_flode_med_kontraktets_indata(omvand):
    natet = Natet()
    await _github(natet).publicera(arendenummer="F-0046", varv=2, bas=BAS, kodkorning=KORNING, andring_sha256=SUMMA,
                                   rubrik="F-0046: villkoret", text="Teknisk text.", commitrad="fix(crm): villkoret",
                                   omvand=omvand)
    [(vag, start)] = natet.starter
    assert vag == f"{KORAR}/actions/workflows/{FLODEN['publicera']['fil']}/dispatches" and start["ref"] == "main"
    _prova_indata("publicera", start["inputs"])
    assert start["inputs"]["omvand"] is omvand
    # Version 5 kräver inte längre texterna av GitHub (main-läget tar inga): utan main skickas de
    # alltid, och aldrig main-lägets indata.
    assert all(start["inputs"][n] for n in ("rubrik", "text", "commitrad"))
    assert not {"main", "commit", "nummer"} & set(start["inputs"])


async def test_kunskapsfilen_publiceras_i_kontraktets_flode_med_kontraktets_indata_och_namn():
    """Uppgift 5.5: samma arbetsflöde, med `kunskap` och kunskapsfilens kontrollsumma. Körningen heter
    som publiceringens med kontraktets tillägg, och dirigenten skickar inga egna tillägg till
    rubriken eller texten: dem lägger arbetsflödet till (`kunskapens_tillagg`)."""
    natet = Natet()
    summa = "b" * 64
    await _github(natet).publicera(arendenummer="F-0046", varv=2, bas=BAS, kodkorning=KORNING, andring_sha256=SUMMA,
                                   rubrik="F-0046: villkoret", text="Teknisk text.", commitrad="fix(crm): villkoret",
                                   kunskap=True, kunskap_sha256=summa)
    [(vag, start)] = natet.starter
    assert vag == f"{KORAR}/actions/workflows/{FLODEN['publicera']['fil']}/dispatches"
    _prova_indata("publicera", start["inputs"])
    assert (start["inputs"]["kunskap"], start["inputs"]["kunskap_sha256"]) == (True, summa)
    tillagg = FLODEN["publicera"]["kunskapens_tillagg"]
    assert tillagg["indata"] == "kunskap" and tillagg["rubrik"] not in start["inputs"]["rubrik"]
    assert tillagg["text"] not in start["inputs"]["text"]
    namn = _namn(FLODEN["publicera"]["run_name"], arende="F-0046", varv=2) + FLODEN["publicera"]["namntillagg"]["text"]
    assert motparter.kunskapens_namn("F-0046", 2) == namn
    assert FLODEN["publicera"]["namntillagg"]["indata"] == "kunskap"
    assert sorted(motparter.KUNSKAPENS_FILER) == sorted(K["kunskap"]["filer"])
    assert (K["kunskap"]["fil"], K["kunskap"]["summa"]) == ("kunskap.patch", "kunskap_sha256")
    assert K["kunskap"]["fil"] in FLODEN["koda"]["artefakt"]["filer"] and "kunskap.patch" in korarmodul.KODNINGENS_FILER
    # En kunskapsfil läggs aldrig på baklänges, och aldrig utan sin summa.
    for fel in ({"omvand": True, "kunskap_sha256": summa}, {"kunskap_sha256": None}):
        with pytest.raises(ValueError):
            await _github(Natet()).publicera(arendenummer="F-0046", varv=2, bas=BAS, kodkorning=KORNING,
                                             andring_sha256=SUMMA, rubrik="r", text="t", commitrad="c", kunskap=True,
                                             **fel)


async def test_kunskapens_publicering_las_pa_kontraktets_namn():
    namn = motparter.kunskapens_namn("F-0046", 2)
    natet = Natet(korningar=[_korning(namn, slutsats="failure")])
    gh = _github(natet)
    assert await gh.publiceringens_lage(arendenummer="F-0046", varv=2, kunskap=True) == "fel"
    assert await gh.publiceringens_lage(arendenummer="F-0046", varv=2) == "saknas"


async def test_ihopslagningen_startas_i_kontraktets_flode_med_kontraktets_indata():
    natet = Natet()
    assert await _github(natet).sla_ihop(12, version=BAS) is True
    [(vag, start)] = natet.starter
    assert vag == f"{KORAR}/actions/workflows/{FLODEN['slaihop']['fil']}/dispatches" and start["ref"] == "main"
    _prova_indata("slaihop", start["inputs"])


# -- Körningarnas namn -----------------------------------------------------------------------


@pytest.mark.parametrize("flode, korning", [("koda", KORNING), ("granska", GRANSKORNING)])
async def test_koraren_letar_korningen_pa_kontraktets_namn_i_kontraktets_flode(flode, korning):
    namn = _namn(FLODEN[flode]["run_name"], korning=korning)
    natet = Natet(korningar=[_korning(namn, status="in_progress", slutsats=None)])
    korare = _korare(natet)
    if flode == "koda":
        assert (await korare.kodningens_lage(korning=korning)).lage == "pagar"
    else:
        assert (await korare.granskningens_utslag(korning=korning)).beslut == "vantar"
    assert {a.url.path for a in natet.anrop} == {f"{KORAR}/actions/workflows/{FLODEN[flode]['fil']}/runs"}


async def test_publiceringens_och_ihopslagningens_korningar_las_pa_kontraktets_namn():
    publicering = _namn(FLODEN["publicera"]["run_name"], arende="F-0046", varv=2)
    ihopslagning = _namn(FLODEN["slaihop"]["run_name"], nummer=12, version=BAS)
    natet = Natet(korningar=[_korning(publicering, slutsats="failure"), _korning(ihopslagning)])
    gh = _github(natet)
    assert await gh.publiceringens_lage(arendenummer="F-0046", varv=2) == "fel"
    assert await gh.publiceringens_lage(arendenummer="F-0046", varv=3) == "saknas"
    assert await gh.ihopslagningens_lage(12, version=BAS) == "klar"
    assert await gh.ihopslagningens_lage(12, version="b" * 40) == "saknas"
    vagar = {a.url.path for a in natet.anrop}
    assert vagar == {f"{KORAR}/actions/workflows/{FLODEN['publicera']['fil']}/runs",
                     f"{KORAR}/actions/workflows/{FLODEN['slaihop']['fil']}/runs"}


def test_grenen_heter_som_publiceringens_korning():
    """Publiceringen pushar grenen med samma namn som körningen (`ka/<ärende>-v<varv>`), och
    dirigenten letar ändringsbegäran på den grenen."""
    assert gren_for("F-0046", 2) == _namn(FLODEN["publicera"]["run_name"], arende="F-0046", varv=2)


# -- Artefakterna och filerna i dem ----------------------------------------------------------


async def test_kodningens_artefakt_hamtas_pa_kontraktets_namn_och_bara_dess_filer_las():
    filer = {"uppdrag.json": "{}", "resultat.json": json.dumps(_resultat()), "andring.patch": DIFF,
             "bilder/1440.png": "x", "kunskap.patch": "inte i kontraktet"}
    natet = Natet(korningar=[_korning(KORNING)], artefakt=_zip(filer))
    korare = _korare(natet)
    assert (await korare.kodningens_lage(korning=KORNING)).lage == "klar"
    assert natet.artefaktnamn() == [_namn(FLODEN["koda"]["artefakt"]["namn"], korning=KORNING)]
    lasta = set(korare._artefakter[KORNING])
    assert lasta and lasta <= set(FLODEN["koda"]["artefakt"]["filer"])
    assert set(korarmodul.KODNINGENS_FILER) <= set(FLODEN["koda"]["artefakt"]["filer"])


async def test_granskningens_artefakt_hamtas_pa_kontraktets_namn_och_bara_dess_filer_las():
    utslag = {"beslut": "ja", "andring_sha256": SUMMA, "bilder": ["b"], "vyer": ["kalender"], "skal": [],
              "prov_forst": "faller_forst"}
    assert list(utslag) == K["utslag"]["falt"]
    natet = Natet(korningar=[_korning(GRANSKORNING)], artefakt=_zip({"utslag.json": json.dumps(utslag)}))
    korare = _korare(natet)
    g = await korare.granskningens_utslag(korning=GRANSKORNING)
    assert (g.beslut, g.prov_forst) == ("ja", "faller_forst")
    assert natet.artefaktnamn() == [_namn(FLODEN["granska"]["artefakt"]["namn"], korning=GRANSKORNING)]
    assert set(korare._artefakter[GRANSKORNING]) <= set(FLODEN["granska"]["artefakt"]["filer"])
    assert set(korarmodul.GRANSKNINGENS_FILER) <= set(FLODEN["granska"]["artefakt"]["filer"])


def test_artefakternas_namn_och_dagar_i_koraren_ar_kontraktets():
    assert korarmodul.KODNINGENS_ARTEFAKT == FLODEN["koda"]["artefakt"]["namn"]
    assert korarmodul.GRANSKNINGENS_ARTEFAKT == FLODEN["granska"]["artefakt"]["namn"]
    assert korarmodul.ARTEFAKTERNAS_DAGAR == K["artefakternas_dagar"]
    assert (korarmodul.KODA, korarmodul.GRANSKA) == (FLODEN["koda"]["fil"], FLODEN["granska"]["fil"])
    assert (motparter.PUBLICERA, motparter.SLAIHOP) == (FLODEN["publicera"]["fil"], FLODEN["slaihop"]["fil"])


# -- Formerna --------------------------------------------------------------------------------


def test_resultatets_och_utslagets_form_ar_kontraktets():
    r = K["resultat"]
    assert korarmodul.RESULTATETS_FALT == frozenset(r["falt"])
    assert korarmodul.RESULTATETS_UTFALL == tuple(r["utfall"])
    assert set(motparter.KODNINGENS_KODER) == set(r["koder"])
    assert {n: list(f) for n, f in korarmodul.PROVETS_FALT.items()} == r["prov"]
    assert korarmodul.PROVUTFALL == tuple(r["provutfall"])
    u = K["utslag"]
    assert motparter.UTSLAGETS_FALT == frozenset(u["falt"])
    assert motparter.GRANSKARENS_SKAL == frozenset(u["skal"])
    assert motparter.PROV_FORST == tuple(u["prov_forst"])
    assert (r["fil"], u["fil"]) == ("resultat.json", "utslag.json")
    assert {"resultat.json", "andring.patch"} <= set(FLODEN["koda"]["artefakt"]["filer"])


def test_bildkravet_ar_kontraktets():
    """Kontraktets version 3: en ändring i backendens profil som bara rör `bara_under` kräver inga
    bilder. Dirigenten läser samma regel (`motparter.utan_bilder`). Version 4 ändrade bara
    kunskapsfilens filer (facit i snajp-support/tests/sokfragor.py), och version 5 lade till
    publiceringens main-läge (uppgift 8.2, proven under Main-läget). Version 6 gav main-lägets text
    avsnitten om säkerhet och AI som huvudrepots kontroll kräver (tests/ka/test_pr_textens_avsnitt.py)."""
    assert K["version"] == 6
    assert {"profil": motparter.UTAN_BILDER_PROFIL, "bara_under": list(motparter.UTAN_BILDER_UNDER)} \
        == K["bildkrav"]["utan_bilder"]
    assert motparter.UTAN_BILDER_PROFIL in K["uppdrag"]["profiler"]


def test_arendenumren_passar_kontraktets_monster():
    from app.storage.base import nytt_arendenummer

    monster = FLODEN["publicera"]["indata"]["arende"]["monster"]
    assert all(re.fullmatch(monster, nytt_arendenummer()) for _ in range(50))


# -- Main-läget (uppgift 8.2, kontraktets version 5) -------------------------------------------

MAIN = FLODEN["publicera"]["main_lage"]
COMMIT = "c" * 40


def _main_indata(**andra) -> dict:
    return {"arendenummer": "F-0046", "varv": 2, "bas": BAS, "kodkorning": KORNING, "andring_sha256": SUMMA,
            "commit": COMMIT, "nummer": 41, **andra}


async def test_main_laget_startas_i_kontraktets_flode_med_kontraktets_indata_och_namn():
    """Main-läget: `main` sant, kontraktets krävda fält (`kraver`), inga av dess tomma fält (rubrik,
    text, commitrad) och inga av de uteslutna (omvand, kunskap). Körningen heter som grenen, med
    kontraktets tillägg."""
    natet = Natet()
    await _github(natet).publicera_main(**_main_indata())
    [(vag, start)] = natet.starter
    assert vag == f"{KORAR}/actions/workflows/{FLODEN['publicera']['fil']}/dispatches" and start["ref"] == "main"
    indata = start["inputs"]
    _prova_indata("publicera", indata)
    assert indata[MAIN["indata"]] is True
    assert all(indata.get(n) for n in MAIN["kraver"])
    assert not set(MAIN["tomma"]) & set(indata) and not set(MAIN["uteslutar"]) & set(indata)
    assert (indata["commit"], indata["nummer"], indata["bas"]) == (COMMIT, "41", BAS)
    namn = _namn(FLODEN["publicera"]["run_name"], arende="F-0046", varv=2) + MAIN["namntillagg"]
    assert motparter.mains_namn("F-0046", 2) == namn == _namn(MAIN["gren"], arende="F-0046", varv=2)
    assert MAIN["bas"] == "main"


@pytest.mark.parametrize("fel", [
    {"commit": "C" * 40}, {"commit": BAS}, {"bas": "a" * 39}, {"nummer": 0}, {"nummer": True}, {"nummer": 10_000_000},
    {"varv": 0}, {"varv": "2"}, {"arendenummer": "F-0046\nmain"}, {"arendenummer": "main"},
    {"kodkorning": "a b"}, {"andring_sha256": "a" * 63},
])
async def test_main_laget_vagrar_indata_utanfor_kontraktet(fel):
    natet = Natet()
    with pytest.raises(ValueError):
        await _github(natet).publicera_main(**_main_indata(**fel))
    assert natet.starter == []


async def test_main_lagets_korning_las_pa_kontraktets_namn():
    namn = motparter.mains_namn("F-0046", 2)
    natet = Natet(korningar=[_korning(namn, slutsats="failure")])
    gh = _github(natet)
    assert await gh.publiceringens_lage(arendenummer="F-0046", varv=2, main=True) == "fel"
    assert await gh.publiceringens_lage(arendenummer="F-0046", varv=2) == "saknas"
    with pytest.raises(ValueError):
        await gh.publiceringens_lage(arendenummer="F-0046", varv=2, main=True, kunskap=True)


async def test_andringsbegaran_mot_main_las_bara_ur_det_publika_repot_mot_main():
    """Bara en ändringsbegäran mot main, från main-lägets gren och ur det publika repot självt."""
    gren = motparter.mains_namn("F-0046", 2)

    def pr(nummer, *, bas="main", huvud=gren, repo="exempel/snajp"):
        return {"number": nummer, "base": {"ref": bas}, "head": {"ref": huvud, "repo": {"full_name": repo}}}

    fragor: list[httpx.Request] = []

    def svar(r: httpx.Request) -> httpx.Response:
        fragor.append(r)
        return httpx.Response(200, json=[pr(7, bas="development"), pr(8, repo="annan/snajp"),
                                         pr(9, huvud="ka/F-0046-v2"), pr(5), pr(6)])

    gh = GitHubHttp(repo="exempel/snajp", nyckel="nyckel", korar_repo="exempel/korare",
                    transport=httpx.MockTransport(svar))
    assert await gh.andring_mot_main(gren) == 6
    [fraga] = fragor
    assert fraga.method == "GET" and fraga.url.path == "/repos/exempel/snajp/pulls"
    assert (fraga.url.params["head"], fraga.url.params["base"], fraga.url.params["state"]) == (
        f"exempel:{gren}", "main", "all")
    for fel in ("ka/F-0046-v2", "main", "ka/F-0046-v2-main/x", "ka/F-0046-v2-mainx"):
        with pytest.raises(ValueError):
            await gh.andring_mot_main(fel)
    assert len(fragor) == 1
