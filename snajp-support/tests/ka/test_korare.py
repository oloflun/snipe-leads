"""Köraren mot GitHub Actions (planen 2026-12-13, uppgift 1.5), prövad med ersatta http-anrop.

Inget här når nätet: varje anrop går till en `httpx.MockTransport` som svarar som GitHub enligt
dokumentationen (läst 2026-12-14, adresserna står överst i `app/ka/korare.py`), och ett anrop
till en okänd värd eller väg fäller provet. Skrivet mot dokumentationen, inte prövat mot GitHub.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest

from app.ka import tillstand
from app.ka.korare import ActionsKorare
from app.ka.motparter import (
    ArtefaktenHarLoptUt,
    Granskning,
    Kodning,
    KorningSaknas,
    StartenAvvisad,
    riktiga_motparter,
)

pytestmark = pytest.mark.anyio

KORNING = "0123456789abcdef0123456789abcdef"
GRANSKORNING = "fedcba9876543210fedcba9876543210"
BAS = "a" * 40
DIFF = (
    "diff --git a/components/crm/app/KalenderVy.tsx b/components/crm/app/KalenderVy.tsx\n"
    "--- a/components/crm/app/KalenderVy.tsx\n+++ b/components/crm/app/KalenderVy.tsx\n@@ -1 +1 @@\n-a\n+b\n"
)
SUMMA = hashlib.sha256(DIFF.encode("utf-8")).hexdigest()
START = datetime(2026, 12, 14, 9, 0, tzinfo=timezone.utc)
KODA = "/repos/exempel/korare/actions/workflows/koda.yml"
GRANSKA = "/repos/exempel/korare/actions/workflows/granska.yml"
ARTEFAKTER = "/repos/exempel/korare/actions/artifacts"
#: Ingen artefakt med körningens namn: körningen finns inte heller bortom listans sidor.
INGA_ARTEFAKTER = {("GET", "api.github.com", ARTEFAKTER): httpx.Response(200, json={"total_count": 0, "artifacts": []})}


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


class Klocka:
    def __init__(self):
        self.tid = START

    def __call__(self) -> datetime:
        return self.tid


def _som_github(id_: int = 77, satt: list[dict] | None = None):
    """Svarar som "Create a workflow dispatch event" (GitHubs ändringslogg 2026-02-19): 200 med
    körningens id bara när anropet ber om det med `return_run_details`, annars 204 utan kropp.
    Starten loggas i `satt` utan parametern."""

    def svar(request: httpx.Request) -> httpx.Response:
        kropp = json.loads(request.content)
        med_id = kropp.pop("return_run_details", False) is True
        if satt is not None:
            satt.append(kropp)
        if not med_id:
            return httpx.Response(204)
        return httpx.Response(200, json={"workflow_run_id": id_, "run_url": "https://api.github.com/x",
                                         "html_url": "https://github.com/x"})

    return svar


def _korare(natet: Natet, klocka: Klocka | None = None) -> ActionsKorare:
    return ActionsKorare("exempel/korare", "test-nyckel", natet.transport, nu=klocka or Klocka())


def _korningar(*korningar: dict) -> httpx.Response:
    return httpx.Response(200, json={"total_count": len(korningar), "workflow_runs": list(korningar)})


def _korning(id_: int = 77, *, namn: str = KORNING, status: str = "completed", slutsats: str | None = "success",
             gren: str = "main", handelse: str = "workflow_dispatch") -> dict:
    return {"id": id_, "name": "Koda", "display_title": namn, "status": status, "conclusion": slutsats,
            "event": handelse, "head_branch": gren, "path": ".github/workflows/koda.yml",
            "created_at": "2026-12-14T09:00:00Z"}


PROV_OK = {"npm_test": {"utfall": "ok", "korda": 412}, "typkontroll": {"utfall": "ok"},
           "invarianter": {"utfall": "ok", "korda": 96}}
#: Som körprogrammet skriver proven när agenten avstod (kontraktets `ej_kort`).
PROV_EJ_KORDA = {"npm_test": {"utfall": "ej_kort", "korda": 0}, "typkontroll": {"utfall": "ej_kort"},
                 "invarianter": {"utfall": "ej_kort", "korda": 0}}


def _resultat(**andrat) -> dict:
    return {
        "korning": KORNING, "utfall": "andring", "kod": None, "rubrik": "F-0046: villkoret i kalendern",
        "text": "Teknisk sammanfattning.", "commitrad": "fix(crm): villkoret i kalendern", "andring_sha256": SUMMA,
        "kunskap_sha256": None, "prov": PROV_OK, "kostnad_usd": 3.4, "steg": 87, **andrat,
    }


def _zip(filer: dict[str, bytes | str]) -> bytes:
    ut = io.BytesIO()
    with zipfile.ZipFile(ut, "w") as z:
        for namn, innehall in filer.items():
            z.writestr(namn, innehall)
    return ut.getvalue()


def _natet_med_artefakt(filer: dict[str, bytes | str], *, korningar: list[dict] | None = None,
                        vag: str = KODA, namn: str = KORNING, storlek: int | None = None) -> Natet:
    innehall = _zip(filer)
    korningar = korningar if korningar is not None else [_korning(namn=namn)]
    # Kontraktets artefaktnamn (tests/ka/fixtures/korar_kontrakt.json): kodning-<id>, granskning-<id>.
    artefakt = f"{'kodning' if vag == KODA else 'granskning'}-{namn}"

    def artefakter(r: httpx.Request) -> httpx.Response:
        assert r.url.params["name"] == artefakt, "artefakten heter som i kontraktet"
        return httpx.Response(200, json={"total_count": 1, "artifacts": [{
            "id": 5, "name": artefakt, "expired": False,
            "size_in_bytes": len(innehall) if storlek is None else storlek,
            "archive_download_url": "https://api.github.com/repos/exempel/korare/actions/artifacts/5/zip",
            "workflow_run": {"id": 77, "head_branch": "main"}}]})

    return Natet({
        ("GET", "api.github.com", f"{vag}/runs"): _korningar(*korningar),
        ("GET", "api.github.com", ARTEFAKTER): artefakter,
        ("GET", "api.github.com", f"{ARTEFAKTER}/5/zip"): httpx.Response(
            302, headers={"Location": "https://nedladdning.example/artefakt.zip?sig=x"}),
        ("GET", "nedladdning.example", "/artefakt.zip"): httpx.Response(200, content=innehall),
    })


def _kodning_filer(resultat: dict | str, diff: str | None = DIFF) -> dict[str, bytes | str]:
    filer: dict[str, bytes | str] = {"resultat.json": resultat if isinstance(resultat, str) else json.dumps(resultat)}
    if diff is not None:
        filer["andring.patch"] = diff
    return filer


# -- Starten ---------------------------------------------------------------------------------


async def test_kodningen_startas_med_bara_id_och_uppdraget():
    satt: list[dict] = []
    natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(),
                   ("POST", "api.github.com", f"{KODA}/dispatches"): _som_github(77, satt)})
    await _korare(natet).starta_kodning(korning=KORNING, arendenummer="F-0046", varv=2, bas=BAS,
                                        underlag={"sidnamn": "Kalender", "steg": "..."},
                                        granskarens_skal=("konsolfel",))
    [start] = satt
    assert start["ref"] == "main" and set(start["inputs"]) == {"korning", "uppdrag"}
    assert start["inputs"]["korning"] == KORNING
    uppdrag = json.loads(start["inputs"]["uppdrag"])
    assert uppdrag == {"korning": KORNING, "arende": "F-0046", "varv": 2, "bas": BAS,
                       "underlag": {"sidnamn": "Kalender", "steg": "..."}, "svarspaket": None,
                       "granskarens_skal": ["konsolfel"], "tak": {"steg": 150, "kostnad_usd": 14}}
    assert all(a.headers["authorization"] == "Bearer test-nyckel" for a in natet.anrop)
    assert all("/repos/exempel/korare/" in a.url.path for a in natet.anrop)


async def test_ett_id_som_redan_har_en_korning_startas_aldrig_igen():
    """Samma start två gånger ger en körning: finns körningen redan hos GitHub skickas inget nytt."""
    natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(_korning(status="in_progress",
                                                                                   slutsats=None))})
    await _korare(natet).starta_kodning(korning=KORNING, arendenummer="F-0046", varv=1, bas=BAS, underlag={})
    assert [a.method for a in natet.anrop] == ["GET"]


async def test_starten_vagrar_ett_falaktigt_id_en_falaktig_bas_och_for_stora_indata():
    natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar()})
    korare = _korare(natet)
    for korning, bas in (("../koda", BAS), (KORNING, "main"), (KORNING.upper(), BAS)):
        with pytest.raises(ValueError):
            await korare.starta_kodning(korning=korning, arendenummer="F-0046", varv=1, bas=bas, underlag={})
    with pytest.raises(ValueError):
        await korare.starta_kodning(korning=KORNING, arendenummer="F-0046", varv=1, bas=BAS,
                                    underlag={"steg": "x" * 70_000})
    assert natet.anrop == [], "allt prövas före första anropet"


async def test_granskningen_startas_med_bara_id_basen_och_kontrollsumman():
    satt: list[dict] = []
    natet = Natet({("GET", "api.github.com", f"{GRANSKA}/runs"): _korningar(),
                   ("POST", "api.github.com", f"{GRANSKA}/dispatches"): _som_github(78, satt)})
    await _korare(natet).starta_granskning(korning=GRANSKORNING, bas=BAS, kodkorning=KORNING, andring_sha256=SUMMA)
    assert satt == [{"ref": "main", "inputs": {"korning": GRANSKORNING, "bas": BAS, "kodkorning": KORNING,
                                               "andring_sha256": SUMMA}}]
    with pytest.raises(ValueError):
        await _korare(natet).starta_granskning(korning=GRANSKORNING, bas=BAS, kodkorning=KORNING, andring_sha256="kort")


async def test_starten_ber_om_korningens_id_och_klarar_ett_svar_utan_kropp():
    """GitHubs ändringslogg 2026-02-19: utan `return_run_details` svarar API:t 204 utan kropp. Starten
    ber om id:t, och ett svar utan kropp går också: körningen hittas då på sitt namn."""
    for svar in (_som_github(77), lambda r: httpx.Response(204)):
        natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(),
                       ("POST", "api.github.com", f"{KODA}/dispatches"): svar})
        korare = _korare(natet)
        await korare.starta_kodning(korning=KORNING, arendenummer="F-0046", varv=1, bas=BAS, underlag={})
        [start] = [a for a in natet.anrop if a.method == "POST"]
        assert json.loads(start.content)["return_run_details"] is True
    assert korare._korningsid == {}
    natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(),
                   ("POST", "api.github.com", f"{KODA}/dispatches"): _som_github(77)})
    korare = _korare(natet)
    await korare.starta_kodning(korning=KORNING, arendenummer="F-0046", varv=1, bas=BAS, underlag={})
    assert korare._korningsid == {KORNING: 77}


async def test_ett_api_som_inte_tar_parametern_far_samma_start_utan_den():
    kroppar: list[dict] = []

    def svar(request: httpx.Request) -> httpx.Response:
        kroppar.append(json.loads(request.content))
        return httpx.Response(422, json={}) if "return_run_details" in kroppar[-1] else httpx.Response(204)

    natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(),
                   ("POST", "api.github.com", f"{KODA}/dispatches"): svar, **INGA_ARTEFAKTER})
    korare = _korare(natet)
    await korare.starta_kodning(korning=KORNING, arendenummer="F-0046", varv=1, bas=BAS, underlag={})
    assert [set(k) for k in kroppar] == [{"ref", "inputs", "return_run_details"}, {"ref", "inputs"}]
    assert await korare.kodningens_lage(korning=KORNING) == Kodning("pagar")


@pytest.mark.parametrize("status, huvud", [(401, {}), (403, {}), (404, {}), (422, {})])
async def test_ett_bestandigt_avslag_kastar_starten_avvisad_och_vantar_inte(status, huvud):
    """Fel nyckel, ingen rätt, ett arbetsflöde som saknas eller indata som avvisas: ingen körning
    startades. Ingen synlighetsfrist: körningen saknas direkt."""
    natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(),
                   ("POST", "api.github.com", f"{KODA}/dispatches"): httpx.Response(status, headers=huvud, json={}),
                   **INGA_ARTEFAKTER})
    korare = _korare(natet)
    with pytest.raises(StartenAvvisad) as fel:
        await korare.starta_kodning(korning=KORNING, arendenummer="F-0046", varv=1, bas=BAS, underlag={})
    assert fel.value.status == status
    with pytest.raises(KorningSaknas):
        await korare.kodningens_lage(korning=KORNING)


@pytest.mark.parametrize("status, huvud", [(500, {}), (502, {}), (429, {}), (403, {"x-ratelimit-remaining": "0"}),
                                           (403, {"retry-after": "60"})])
async def test_ett_tillfalligt_avslag_kastas_som_ett_natfel(status, huvud):
    """Hastighetsgränsen och GitHubs egna fel går över: rundan försöker igen, och starten räknas som
    pågående i synlighetsfristen (svaret kan ha gått förlorat efter att körningen startat)."""
    natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(),
                   ("POST", "api.github.com", f"{KODA}/dispatches"): httpx.Response(status, headers=huvud, json={}),
                   **INGA_ARTEFAKTER})
    korare = _korare(natet)
    with pytest.raises(httpx.HTTPStatusError):
        await korare.starta_kodning(korning=KORNING, arendenummer="F-0046", varv=1, bas=BAS, underlag={})
    assert await korare.kodningens_lage(korning=KORNING) == Kodning("pagar")


# -- Kodningens läge -------------------------------------------------------------------------


async def test_en_startad_korning_som_annu_inte_syns_ar_pagande_i_tre_minuter():
    natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(),
                   ("POST", "api.github.com", f"{KODA}/dispatches"): _som_github(77),
                   ("GET", "api.github.com", "/repos/exempel/korare/actions/runs/77"): httpx.Response(404, json={}),
                   **INGA_ARTEFAKTER})
    klocka = Klocka()
    korare = _korare(natet, klocka)
    await korare.starta_kodning(korning=KORNING, arendenummer="F-0046", varv=1, bas=BAS, underlag={})
    assert await korare.kodningens_lage(korning=KORNING) == Kodning("pagar")
    klocka.tid = START + timedelta(minutes=2, seconds=59)
    assert await korare.kodningens_lage(korning=KORNING) == Kodning("pagar")
    klocka.tid = START + timedelta(minutes=3, seconds=1)
    with pytest.raises(KorningSaknas):
        await korare.kodningens_lage(korning=KORNING)


async def test_en_omstart_efter_fristen_far_en_egen_frist():
    """Dirigenten gör om starten med samma id när fristen gått ut. Den nya starten ska räknas
    som pågående i tre minuter från omstarten, inte från den första starten: annars skickas
    en ny start varje runda så länge GitHub inte visar körningen."""
    starter: list[datetime] = []
    klocka = Klocka()

    def starta(request: httpx.Request) -> httpx.Response:
        starter.append(klocka.tid)
        return _som_github(77)(request)

    natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(),
                   ("POST", "api.github.com", f"{KODA}/dispatches"): starta,
                   ("GET", "api.github.com", "/repos/exempel/korare/actions/runs/77"): httpx.Response(404, json={}),
                   **INGA_ARTEFAKTER})
    korare = _korare(natet, klocka)
    await korare.starta_kodning(korning=KORNING, arendenummer="F-0046", varv=1, bas=BAS, underlag={})
    klocka.tid = START + timedelta(minutes=3, seconds=1)
    with pytest.raises(KorningSaknas):
        await korare.kodningens_lage(korning=KORNING)
    await korare.starta_kodning(korning=KORNING, arendenummer="F-0046", varv=1, bas=BAS, underlag={})
    klocka.tid = START + timedelta(minutes=4)
    assert await korare.kodningens_lage(korning=KORNING) == Kodning("pagar")
    assert len(starter) == 2


async def test_en_korning_som_aldrig_startats_harifran_och_inte_syns_saknas():
    natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(
        _korning(namn="annat-id"), _korning(gren="ka/annan"), _korning(handelse="push")), **INGA_ARTEFAKTER})
    with pytest.raises(KorningSaknas):
        await _korare(natet).kodningens_lage(korning=KORNING)


async def test_en_korning_som_kor_ar_pagande():
    natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(_korning(status="in_progress", slutsats=None))})
    assert await _korare(natet).kodningens_lage(korning=KORNING) == Kodning("pagar")


async def test_success_med_ett_giltigt_resultat_ger_klar_och_andringen():
    natet = _natet_med_artefakt(_kodning_filer(_resultat()))
    korare = _korare(natet)
    kodning = await korare.kodningens_lage(korning=KORNING)
    assert kodning == Kodning("klar", andring_sha256=SUMMA, kostnad_ore=3740)
    paket = await korare.andringen(korning=KORNING)
    assert (paket.diff, paket.sha256, paket.commitrad, paket.rubrik) == (
        DIFF, SUMMA, "fix(crm): villkoret i kalendern", "F-0046: villkoret i kalendern")
    assert paket.vyer == ("kalender",), "vyerna räknas ur diffens filer, aldrig ur agentens uppgift"
    # Nedladdningsadressen hos lagringen får aldrig dirigentens nyckel.
    [nedladdning] = [a for a in natet.anrop if a.url.host == "nedladdning.example"]
    assert "authorization" not in nedladdning.headers


async def test_flera_korningar_med_samma_namn_en_som_lyckades_racker():
    """En dubblerad start som avbröts av samtidighetsgruppen fäller inte den som lyckades."""
    natet = _natet_med_artefakt(_kodning_filer(_resultat()),
                                korningar=[_korning(78, slutsats="cancelled"), _korning(77)])
    assert (await _korare(natet).kodningens_lage(korning=KORNING)).lage == "klar"


@pytest.mark.parametrize("slutsats", ["failure", "cancelled", "timed_out", "startup_failure", None])
async def test_en_korning_som_inte_lyckades_ger_fel(slutsats):
    natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(_korning(slutsats=slutsats))})
    assert await _korare(natet).kodningens_lage(korning=KORNING) == Kodning("fel")


@pytest.mark.parametrize("filer", [
    _kodning_filer({**_resultat(), "extra": "x"}),                          # okänt fält
    _kodning_filer({k: v for k, v in _resultat().items() if k != "steg"}),   # saknat fält
    _kodning_filer(_resultat(kod="jag_vill_inte")),                         # okänd kod
    _kodning_filer(_resultat(utfall="ingen_andring", kod="okand_kod", andring_sha256=None), diff=None),
    _kodning_filer(_resultat(andring_sha256="c" * 64)),                     # summan stämmer inte
    _kodning_filer(_resultat(), diff=DIFF + "+mer\n"),                      # filen byttes
    _kodning_filer(_resultat(), diff=None),                                 # ingen ändringsfil
    _kodning_filer(_resultat(korning=GRANSKORNING)),                        # en annan körnings resultat
    _kodning_filer(_resultat(kod="tak_steg")),                              # ändring med kod
    _kodning_filer(_resultat(kostnad_usd=-1)),
    _kodning_filer(_resultat(kostnad_usd=True)),
    _kodning_filer(_resultat(steg="87")),
    _kodning_filer(_resultat(prov={"npm_test": {"utfall": "ok", "korda": -1}})),
    _kodning_filer(_resultat(kunskap_sha256="d" * 64)),                     # kunskap.patch saknas
    _kodning_filer("inte json"),
    _kodning_filer(json.dumps(["andring"])),
    {"andring.patch": DIFF},                                                # inget resultat
])
async def test_ett_resultat_utanfor_kontraktet_ger_fel(filer):
    natet = _natet_med_artefakt(filer)
    korare = _korare(natet)
    assert await korare.kodningens_lage(korning=KORNING) == Kodning("fel")
    with pytest.raises(KorningSaknas):
        await korare.andringen(korning=KORNING)


async def test_en_artefakt_som_saknas_eller_ar_for_stor_ger_fel():
    natet = _natet_med_artefakt(_kodning_filer(_resultat()), storlek=2 * 1024 * 1024 * 1024)
    assert await _korare(natet).kodningens_lage(korning=KORNING) == Kodning("fel")
    natet = _natet_med_artefakt(_kodning_filer(_resultat()))
    natet.svar[("GET", "api.github.com", ARTEFAKTER)] = httpx.Response(200, json={"total_count": 0, "artifacts": []})
    assert await _korare(natet).kodningens_lage(korning=KORNING) == Kodning("fel")


async def test_bilderna_raknas_inte_mot_taket_for_filerna_som_lases(tmp_path, monkeypatch):
    """Kodningens artefakt bär också bilderna (koda.yml laddar upp ka/bilder/). Den packade storleken
    får vara långt över taket för filerna som läses, och hämtningen skrivs till en tillfällig fil."""
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    filer = {**_kodning_filer(_resultat()), "bilder/kalender--full.png": bytes(21 * 1024 * 1024)}
    natet = _natet_med_artefakt(filer, storlek=300 * 1024 * 1024)
    korare = _korare(natet)
    assert (await korare.kodningens_lage(korning=KORNING)).lage == "klar"
    assert (await korare.andringen(korning=KORNING)).diff == DIFF


@pytest.mark.parametrize("status", [500, 502, 403, 404])
async def test_ett_annat_svar_an_adressen_till_artefakten_ar_tillfalligt(status):
    """GitHub ger artefaktens adress som 302. Allt annat är ett fel som nästa runda försöker igen:
    en färdig kodning räknas aldrig som en körning som dog."""
    natet = _natet_med_artefakt(_kodning_filer(_resultat()))
    natet.svar[("GET", "api.github.com", f"{ARTEFAKTER}/5/zip")] = httpx.Response(status, json={})
    korare = _korare(natet)
    with pytest.raises(httpx.HTTPStatusError):
        await korare.kodningens_lage(korning=KORNING)
    with pytest.raises(httpx.HTTPStatusError):
        await korare.andringen(korning=KORNING)
    # Nästa runda svarar GitHub som vanligt, och kodningen är klar.
    natet.svar[("GET", "api.github.com", f"{ARTEFAKTER}/5/zip")] = httpx.Response(
        302, headers={"Location": "https://nedladdning.example/artefakt.zip?sig=x"})
    assert (await korare.kodningens_lage(korning=KORNING)).lage == "klar"


@pytest.mark.parametrize("status", [500, 503, 403])
async def test_en_hamtning_som_faller_ar_tillfallig(status):
    """Lagringsadressen gäller en minut. En hämtning som föll, eller en adress som hunnit gå ut, görs om
    nästa runda med en ny adress."""
    natet = _natet_med_artefakt(_kodning_filer(_resultat()))
    natet.svar[("GET", "nedladdning.example", "/artefakt.zip")] = httpx.Response(status)
    with pytest.raises(httpx.HTTPStatusError):
        await _korare(natet).kodningens_lage(korning=KORNING)


async def test_en_artefakt_som_github_sager_har_gatt_ut_sags_som_det():
    natet = _natet_med_artefakt(_kodning_filer(_resultat()))
    natet.svar[("GET", "api.github.com", f"{ARTEFAKTER}/5/zip")] = httpx.Response(410, json={})
    with pytest.raises(ArtefaktenHarLoptUt):
        await _korare(natet).andringen(korning=KORNING)


@pytest.mark.parametrize("kod", ["kraver_backenden", "utanfor_uppdraget", "tak_kostnad", "styrforsok"])
async def test_agentens_kod_foljer_med_utan_andring(kod):
    natet = _natet_med_artefakt(_kodning_filer(
        _resultat(utfall="ingen_andring", kod=kod, andring_sha256=None, prov=PROV_EJ_KORDA), diff=None))
    assert await _korare(natet).kodningens_lage(korning=KORNING) == Kodning("fel", kostnad_ore=3740, kod=kod)


KUNSKAP = ("diff --git a/snajp-support/app/tenants/snajp_hjalp_crm.py b/snajp-support/app/tenants/snajp_hjalp_crm.py\n"
           "--- a/snajp-support/app/tenants/snajp_hjalp_crm.py\n+++ b/snajp-support/app/tenants/snajp_hjalp_crm.py\n"
           "@@ -1 +1 @@\n-a\n+b\n")
KUNSKAPENS_SUMMA = hashlib.sha256(KUNSKAP.encode("utf-8")).hexdigest()


async def test_kunskapsfilen_las_med_sin_kontrollsumma_bredvid_andringen():
    """Kontraktets version 3 (uppgift 5.5): `kunskap.patch` med `kunskap_sha256` i resultatet. Filen
    följer med ändringen till dirigenten, som prövar och publicerar den för sig."""
    natet = _natet_med_artefakt({**_kodning_filer(_resultat(kunskap_sha256=KUNSKAPENS_SUMMA)), "kunskap.patch": KUNSKAP})
    korare = _korare(natet)
    assert (await korare.kodningens_lage(korning=KORNING)).lage == "klar"
    paket = await korare.andringen(korning=KORNING)
    assert (paket.kunskap, paket.kunskap_sha256) == (KUNSKAP, KUNSKAPENS_SUMMA)
    assert paket.diff == DIFF and paket.sha256 == SUMMA
    # Utan summa i resultatet läses ingen kunskapsfil, också när en fil ligger i artefakten.
    natet = _natet_med_artefakt({**_kodning_filer(_resultat()), "kunskap.patch": KUNSKAP})
    paket = await _korare(natet).andringen(korning=KORNING)
    assert (paket.kunskap, paket.kunskap_sha256) == (None, None)


@pytest.mark.parametrize("filer", [
    _kodning_filer(_resultat(kunskap_sha256=KUNSKAPENS_SUMMA)),                                   # filen saknas
    {**_kodning_filer(_resultat(kunskap_sha256="e" * 64)), "kunskap.patch": KUNSKAP},             # summan stämmer inte
    {**_kodning_filer(_resultat(kunskap_sha256=KUNSKAPENS_SUMMA)), "kunskap.patch": KUNSKAP + "+mer\n"},
    {**_kodning_filer(_resultat(kunskap_sha256=hashlib.sha256(b"\xff").hexdigest())), "kunskap.patch": b"\xff"},
    {**_kodning_filer(_resultat(kunskap_sha256=hashlib.sha256(b"").hexdigest())), "kunskap.patch": b""},
    # En kunskapsfil utan ändring: den följer alltid en rättning.
    {**_kodning_filer(_resultat(utfall="ingen_andring", kod="avbojde", andring_sha256=None,
                                kunskap_sha256=KUNSKAPENS_SUMMA, prov=PROV_EJ_KORDA), diff=None),
     "kunskap.patch": KUNSKAP},
])
async def test_en_kunskapsfil_utanfor_kontraktet_ger_fel(filer):
    korare = _korare(_natet_med_artefakt(filer))
    assert (await korare.kodningens_lage(korning=KORNING)).lage == "fel"
    with pytest.raises(KorningSaknas):
        await korare.andringen(korning=KORNING)


# -- Proven i resultatet (planens kontrakt: noll körda räknas som fallet) ---------------------


@pytest.mark.parametrize("prov", [
    {**PROV_OK, "npm_test": {"utfall": "fel", "korda": 412}},
    {**PROV_OK, "typkontroll": {"utfall": "fel"}},
    {**PROV_OK, "invarianter": {"utfall": "ej_kort", "korda": 0}},
    {**PROV_OK, "npm_test": {"utfall": "ok", "korda": 0}},                  # en testkörning som aldrig startade
    {**PROV_OK, "invarianter": {"utfall": "ok", "korda": 0}},
    PROV_EJ_KORDA,
])
async def test_en_andring_med_ett_prov_som_inte_gick_eller_noll_korda_ar_en_fallen_kodning(prov):
    """Ett resultat med utfallet `andring` där något prov har ett annat utfall än ok, eller noll
    körda, ger `Kodning("fel")` utan kod: varvet får ett nytt försök och sedan `kodningen_foll`.
    Kostnaden är känd ur resultatet och följer med."""
    natet = _natet_med_artefakt(_kodning_filer(_resultat(prov=prov)))
    korare = _korare(natet)
    kodning = await korare.kodningens_lage(korning=KORNING)
    assert kodning == Kodning("fel", kostnad_ore=3740)
    assert tillstand.skal_for_fallen_kodning({"forsok": 0}, kodning.kod) is None, "ett försök till"
    assert tillstand.skal_for_fallen_kodning({"forsok": 1}, kodning.kod) == "kodningen_foll"
    with pytest.raises(KorningSaknas):
        await korare.andringen(korning=KORNING)


@pytest.mark.parametrize("prov", [
    None, {}, {k: v for k, v in PROV_OK.items() if k != "invarianter"}, {**PROV_OK, "extra": {"utfall": "ok"}},
    {**PROV_OK, "typkontroll": {"utfall": "ok", "korda": 3}}, {**PROV_OK, "npm_test": {"utfall": "gron", "korda": 1}},
    {**PROV_OK, "npm_test": {"utfall": "ok", "korda": True}},
])
async def test_prov_utanfor_kontraktets_form_ger_fel_utan_kostnad(prov):
    natet = _natet_med_artefakt(_kodning_filer(_resultat(prov=prov)))
    assert await _korare(natet).kodningens_lage(korning=KORNING) == Kodning("fel")


# -- En äldre körning (återställningen) och en artefakt som löpt ut ---------------------------


async def test_korningen_hittas_aven_bortom_forsta_sidan():
    andra = [_korning(1000 + i, namn=f"annan-{i}") for i in range(100)]
    natet = _natet_med_artefakt(_kodning_filer(_resultat()))
    natet.svar[("GET", "api.github.com", f"{KODA}/runs")] = lambda r: (
        _korningar(*andra) if r.url.params.get("page", "1") == "1" else _korningar(_korning()))
    assert (await _korare(natet).kodningens_lage(korning=KORNING)).lage == "klar"
    assert {a.url.params.get("page") for a in natet.anrop if a.url.path == f"{KODA}/runs"} >= {"1", "2"}


async def test_efter_sidan_med_en_traff_lases_en_sida_till_for_en_dubblerad_start():
    """En dubblerad start kan hamna på sidan efter den första träffen. Den sidan läses också, så
    att en avbruten dubblett inte fäller körningen som gick. Sidan därefter läses inte."""
    andra = [_korning(1000 + i, namn=f"annan-{i}") for i in range(200)]
    sidor = {
        "1": [*andra[:99], _korning(76, slutsats="cancelled")],
        "2": [_korning(77), *andra[99:198]],
        "3": andra[:100],
    }
    natet = _natet_med_artefakt(_kodning_filer(_resultat()))
    natet.svar[("GET", "api.github.com", f"{KODA}/runs")] = lambda r: _korningar(*sidor[r.url.params["page"]])
    assert (await _korare(natet).kodningens_lage(korning=KORNING)).lage == "klar"
    assert [a.url.params["page"] for a in natet.anrop if a.url.path == f"{KODA}/runs"] == ["1", "2", "3"]


async def test_sokningen_bladdrar_ett_begransat_antal_sidor():
    andra = [_korning(1000 + i, namn=f"annan-{i}") for i in range(100)]
    natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(*andra),
                   ("GET", "api.github.com", ARTEFAKTER): httpx.Response(200, json={"total_count": 0, "artifacts": []})})
    with pytest.raises(KorningSaknas):
        await _korare(natet).kodningens_lage(korning=KORNING)
    sidor = [a for a in natet.anrop if a.url.path == f"{KODA}/runs"]
    assert len(sidor) == 10


async def test_en_aldre_korning_bortom_sidorna_hittas_pa_sin_artefakt():
    """Återställningen läser en kodning som kan vara veckor gammal. Körningen ligger då bortom
    listans sidor, och hittas på sin artefakts namn och körningen artefakten pekar på."""
    natet = _natet_med_artefakt(_kodning_filer(_resultat()), korningar=[])
    natet.svar[("GET", "api.github.com", "/repos/exempel/korare/actions/runs/77")] = httpx.Response(
        200, json=_korning())
    paket = await _korare(natet).andringen(korning=KORNING)
    assert (paket.sha256, paket.diff) == (SUMMA, DIFF)


async def test_en_aldre_artefakt_vars_korning_inte_ar_var_godtas_inte():
    natet = _natet_med_artefakt(_kodning_filer(_resultat()), korningar=[])
    natet.svar[("GET", "api.github.com", "/repos/exempel/korare/actions/runs/77")] = httpx.Response(
        200, json=_korning(gren="ka/annan"))
    with pytest.raises(KorningSaknas):
        await _korare(natet).andringen(korning=KORNING)


@pytest.mark.parametrize("korningar", [[], [_korning()]])
async def test_en_artefakt_som_lopt_ut_sags_som_det(korningar):
    """Artefakterna sparas i 90 dagar (kontraktets `artefakternas_dagar`). En återställning efter
    det kan inte göras av flödet: köraren säger att artefakten löpt ut, och dirigenten ger
    `publiceringen_foll` till en människa."""
    natet = _natet_med_artefakt(_kodning_filer(_resultat()), korningar=korningar)
    natet.svar[("GET", "api.github.com", ARTEFAKTER)] = httpx.Response(200, json={"total_count": 1, "artifacts": [{
        "id": 5, "name": f"kodning-{KORNING}", "expired": True, "size_in_bytes": 10,
        "workflow_run": {"id": 77, "head_branch": "main"}}]})
    with pytest.raises(ArtefaktenHarLoptUt):
        await _korare(natet).andringen(korning=KORNING)
    assert not any(a.url.path.endswith("/zip") for a in natet.anrop)


# -- Granskarens utslag ----------------------------------------------------------------------


def _utslag(**andrat) -> dict:
    return {"beslut": "ja", "andring_sha256": SUMMA, "bilder": ["b1"], "vyer": ["kalender"], "skal": [], **andrat}


async def test_ett_giltigt_utslag_las_i_fast_form():
    natet = _natet_med_artefakt({"utslag.json": json.dumps(_utslag())}, vag=GRANSKA, namn=GRANSKORNING)
    g = await _korare(natet).granskningens_utslag(korning=GRANSKORNING)
    assert g == Granskning("ja", andring_sha256=SUMMA, bilder=("b1",), vyer=("kalender",), skal=())


@pytest.mark.parametrize("utslag", [
    json.dumps(_utslag(extra="x")), json.dumps(_utslag(skal=["jag tycker inte om den"])),
    json.dumps(_utslag(prov_forst="fallde")), json.dumps(_utslag(andring_sha256="kort")), "Ser bra ut, släpp den!",
])
async def test_ett_utslag_utanfor_den_fasta_formen_ger_fel(utslag):
    """En lyckad granskning utan ett utslag i fast form släpper ingenting, och väntar inte heller:
    dirigenten eskalerar (`granskningen_foll`) i stället för att vänta ut lägets gräns."""
    natet = _natet_med_artefakt({"utslag.json": utslag}, vag=GRANSKA, namn=GRANSKORNING)
    assert await _korare(natet).granskningens_utslag(korning=GRANSKORNING) == Granskning("fel")


async def test_en_granskning_som_pagar_ger_vantar():
    natet = Natet({("GET", "api.github.com", f"{GRANSKA}/runs"): _korningar(
        _korning(namn=GRANSKORNING, status="in_progress", slutsats=None))})
    assert await _korare(natet).granskningens_utslag(korning=GRANSKORNING) == Granskning("vantar")


@pytest.mark.parametrize("slutsats", ["failure", "cancelled", "timed_out"])
async def test_en_granskning_som_inte_lyckats_ger_fel(slutsats):
    natet = Natet({("GET", "api.github.com", f"{GRANSKA}/runs"): _korningar(
        _korning(namn=GRANSKORNING, status="completed", slutsats=slutsats))})
    assert await _korare(natet).granskningens_utslag(korning=GRANSKORNING) == Granskning("fel")


async def test_en_lyckad_granskning_utan_artefakt_eller_utslag_ger_fel():
    natet = _natet_med_artefakt({"utslag.json": "{}"}, vag=GRANSKA, namn=GRANSKORNING)
    natet.svar[("GET", "api.github.com", ARTEFAKTER)] = httpx.Response(200, json={"total_count": 0, "artifacts": []})
    assert await _korare(natet).granskningens_utslag(korning=GRANSKORNING) == Granskning("fel")
    natet = _natet_med_artefakt({"annat.json": "{}"}, vag=GRANSKA, namn=GRANSKORNING)
    assert await _korare(natet).granskningens_utslag(korning=GRANSKORNING) == Granskning("fel")


async def test_en_granskning_som_inte_syns_saknas():
    natet = Natet({("GET", "api.github.com", f"{GRANSKA}/runs"): _korningar(), **INGA_ARTEFAKTER})
    with pytest.raises(KorningSaknas):
        await _korare(natet).granskningens_utslag(korning=GRANSKORNING)


# -- Inkopplingen ----------------------------------------------------------------------------


def test_riktiga_motparter_bygger_koraren_ur_korar_installningarna():
    alla = dict(
        ka_pa=True, ka_korar_repo="exempel/korare", ka_korar_nyckel="k", ka_github_repo="exempel/snajp",
        ka_railway_projekt="p", ka_railway_nyckel="r", ka_appens_ursprung="https://app.snajp.example",
    )
    byggda = riktiga_motparter(SimpleNamespace(**alla))
    assert isinstance(byggda.claude, ActionsKorare)
    assert (byggda.claude.repo, byggda.claude.nyckel) == ("exempel/korare", "k")
    # En enda dirigentnyckel: samma nyckel läser det publika repot och startar publiceringen.
    assert (byggda.github.repo, byggda.github.nyckel, byggda.github.korar_repo) == ("exempel/snajp", "k", "exempel/korare")
    for falt in ("ka_korar_repo", "ka_korar_nyckel"):
        assert riktiga_motparter(SimpleNamespace(**{**alla, falt: ""})) is None


def test_molnrutinernas_installningar_ar_borta():
    from app.config import Settings
    from app.ka import motparter

    s = Settings()
    assert (s.ka_korar_repo, s.ka_korar_nyckel) == ("", "")
    assert not [f for f in Settings.model_fields if f.startswith("ka_claude_")]
    assert not hasattr(motparter, "ClaudeRutiner")
    # Planens enda dirigentnyckel är KA_KORAR_NYCKEL: den andra GitHub-nyckeln är borta.
    assert "ka_github_nyckel" not in Settings.model_fields


async def test_backendens_profil_star_i_uppdraget_bara_nar_den_ar_backend():
    """Kontraktets version 3 (uppgift 5.1): ett uppdrag utan profil är gränssnitt hos köraren."""
    satt: list[dict] = []
    natet = Natet({("GET", "api.github.com", f"{KODA}/runs"): _korningar(),
                   ("POST", "api.github.com", f"{KODA}/dispatches"): _som_github(77, satt)})
    for profil in ("granssnitt", "backend"):
        await _korare(natet).starta_kodning(korning=f"{KORNING[:-1]}{len(satt)}", arendenummer="F-0046", varv=1,
                                            bas=BAS, underlag={"kategori": "backend"}, profil=profil)
    granssnitt, backend = (json.loads(s["inputs"]["uppdrag"]) for s in satt)
    assert "profil" not in granssnitt and backend["profil"] == "backend"
    assert list(backend)[-1] == "profil"
    with pytest.raises(ValueError):
        await _korare(natet).starta_kodning(korning=KORNING, arendenummer="F-0046", varv=1, bas=BAS, underlag={},
                                            profil="allt")
