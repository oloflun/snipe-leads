#!/usr/bin/env python3
"""Tidsmaskinsprovet för den kodande agenten (planen 2026-12-13, uppgift 1.10).

FÖRBERETT, INTE KÖRT. Riktiga körningar kräver API-nyckeln i körar-repots miljö (Antons steg S1).

För var och en av veckans kodrättningar ställs `bas` på commiten före den riktiga rättningen,
agenten får ett maskat underlag, och den riktiga rättningens egna prov körs mot agentens
ändringsfil. Antalet lösta av antalet försökta skrivs sedan för hand i `docs/BESLUT.md`: det är
måttet som avgör när flödet slås på.

Listan är en lokal JSON-fil UTANFÖR git (sökvägen som argument; skriptet vägrar en fil i
repot), eftersom den bär veckans riktiga ärenden. Varje rad:

    {"arende": ärendenumret, "bas": commiten före rättningen (40 tecken),
     "rattning": den riktiga rättningens commit (40 tecken),
     "prov": [rättningens provfiler, sökvägar i repot],
     "underlag": det maskade underlaget (valfritt i torrkörningen, krävs med --kor)}

Underlaget prövas med samma kontroll som dirigentens underlag (`app/ka/underlag.py:kontrollera`):
en mejladress, ett nummer, en adress, ett namnliknande ordpar eller ett styrförsök gör att
raden vägras. Skriptet självt bär inga kundord och inga exempel ur riktiga ärenden.

Utan `--kor` skriver skriptet för varje rad uppdraget som skulle startas och kommandona som
hämtar agentens ändringsfil och kör den riktiga rättningens prov mot den. Uppdraget tas fram
genom samma köraren (`app/ka/korare.py:ActionsKorare`) som `--kor` använder, med anropen
besvarade här, så att det som skrivs är exakt det som skulle skickas till `koda.yml`.

Med `--kor` startas körningarna genom köraren. Körar-repot läses ur `--korar-repo` eller
`KA_KORAR_REPO` och nyckeln ur `KA_KORAR_NYCKEL` i miljön; nyckeln skrivs aldrig ut. Körningens
id räknas ur raden (ärendet, basen och rättningen), så att en omstart av skriptet hittar samma
körning hos köraren i stället för att starta en till.

    python scripts/ka_tidsmaskin.py C:/någonstans/utanför/git/tidsmaskin.json
    python scripts/ka_tidsmaskin.py C:/någonstans/utanför/git/tidsmaskin.json --indata C:/någonstans/utanför/git/indata
    python scripts/ka_tidsmaskin.py C:/någonstans/utanför/git/tidsmaskin.json --kor

Med `--indata <katalog>` (utanför git) skrivs `<körning>.json` per rad, exakt den indata köraren
skulle skicka, och skriptet ger kommandot som startar körningen för hand med ägarens egen
inloggning i gh: `gh workflow run koda.yml --repo <körar-repot> --ref main --json < <fil>`. Id:t
är tidsmaskinens, och uppdraget bär samma, så koda.yml:s kontroll håller. Ingen nyckel i skalet.

Kommandona är skrivna för Git Bash. De körs för hand efter körningen, i repots rot: `gh run download` hämtar kodningens
artefakt, ett eget arbetsträd utcheckat på basen får agentens ändringsfil, rättningens provfiler
hämtas ur rättningens commit, och proven körs. Gröna prov är ett löst ärende.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import re
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROT = Path(__file__).resolve().parents[1]
STODET = ROT / "snajp-support"

#: Körningens tak i öre, som `KA_TAK_ORE_KORNING` (config.py, uppgift 1.9).
TAK_ORE_KORNING = 15000
ARBETSKATALOG = "tidsmaskin"
#: Visas i kommandona när körar-repot inte är givet. Dess namn skrivs aldrig i det publika repot.
OKANT_REPO = "<korar-repot>"

_FALT = frozenset({"arende", "bas", "rattning", "prov"})
_VALFRIA = frozenset({"underlag"})
_ARENDE = re.compile(r"F-[0-9A-Z]{4}")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_SOKVAG = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]*")
_NODEPROV = (".test.ts", ".test.tsx", ".test.mts", ".test.mjs", ".test.js")
_PYPROV = re.compile(r"(?:^|/)(?:test_[\w]+|[\w]+_test)\.py$")


class OgiltigLista(ValueError):
    """Listan eller en rad i den går inte att använda. Ingenting startas."""


@dataclass(frozen=True)
class Plan:
    """Det som görs för en rad: körningen, uppdraget, arbetsflödets indata och kommandona."""

    rad: dict[str, Any]
    korning: str
    uppdrag: dict[str, Any]
    indata: dict[str, str]
    kommandon: list[str]
    #: Varför `--kor` vägrar raden. Tom lista: raden kan startas.
    hinder: list[str]


def _app() -> tuple[Any, Any]:
    """Köraren och underlagets kontroll ur backenden, samma kod som dirigenten kör."""
    if str(STODET) not in sys.path:
        sys.path.insert(0, str(STODET))
    from app.ka import korare, underlag

    return korare, underlag


def _ar_prov(sokvag: str) -> bool:
    return sokvag.endswith(_NODEPROV) or bool(_PYPROV.search(sokvag))


def _kontrollera_rad(nr: int, rad: Any) -> dict[str, Any]:
    if not isinstance(rad, dict):
        raise OgiltigLista(f"rad {nr} är inte ett objekt")
    saknas, okanda = _FALT - set(rad), set(rad) - _FALT - _VALFRIA
    if saknas or okanda:
        raise OgiltigLista(f"rad {nr}: saknar {sorted(saknas)}, okända fält {sorted(okanda)}")
    if not isinstance(rad["arende"], str) or not _ARENDE.fullmatch(rad["arende"]):
        raise OgiltigLista(f"rad {nr}: arende ska vara ett ärendenummer")
    for falt in ("bas", "rattning"):
        if not isinstance(rad[falt], str) or not _COMMIT.fullmatch(rad[falt]):
            raise OgiltigLista(f"rad {nr}: {falt} ska vara en commits hash, 40 tecken")
    if rad["bas"] == rad["rattning"]:
        raise OgiltigLista(f"rad {nr}: basen ska vara commiten före rättningen, inte rättningen")
    prov = rad["prov"]
    if not isinstance(prov, list) or not prov:
        raise OgiltigLista(f"rad {nr}: prov ska vara en lista med minst en provfil")
    for p in prov:
        if not isinstance(p, str) or not _SOKVAG.fullmatch(p) or ".." in p.split("/") or not _ar_prov(p):
            raise OgiltigLista(f"rad {nr}: {p!r} är ingen provfil i repot")
    if "underlag" in rad and not isinstance(rad["underlag"], dict):
        raise OgiltigLista(f"rad {nr}: underlag ska vara ett objekt")
    return rad


def las_lista(sokvag: Path) -> list[dict[str, Any]]:
    """Listans rader, kontrollerade. Kastar `OgiltigLista` för en fil i repot eller en rad
    utanför formen."""
    fil = Path(sokvag).resolve()
    if fil.is_relative_to(ROT):
        raise OgiltigLista("listan ska ligga utanför repot, den bär riktiga ärenden")
    try:
        data = json.loads(fil.read_text(encoding="utf-8"))
    except (OSError, ValueError) as fel:
        raise OgiltigLista(f"listan går inte att läsa ({type(fel).__name__})") from None
    if not isinstance(data, list) or not data:
        raise OgiltigLista("listan ska vara en JSON-lista med minst en rad")
    return [_kontrollera_rad(nr, rad) for nr, rad in enumerate(data, start=1)]


def korning_for(rad: dict[str, Any]) -> str:
    """Körningens id, räknat ur raden: samma rad ger alltid samma körning."""
    nyckel = f"tidsmaskin:{rad['arende']}:{rad['bas']}:{rad['rattning']}"
    return hashlib.sha256(nyckel.encode("utf-8")).hexdigest()[:32]


def _korare(repo: str, nyckel: str, transport: Any, tak_ore: int) -> Any:
    korare, _ = _app()
    k = korare.ActionsKorare(repo, nyckel, transport)
    # Som `motparter.riktiga_motparter`: agentens tak i dollar följer körningens tak i öre.
    k.tak_kostnad_usd = math.floor(tak_ore * 100 / k.ore_per_usd) / 100
    return k


def _starta(k: Any, rad: dict[str, Any], korning: str) -> Any:
    return k.starta_kodning(korning=korning, arendenummer=rad["arende"], varv=1, bas=rad["bas"],
                            underlag=rad.get("underlag") or {}, granskarens_skal=())


def _indata_for(rad: dict[str, Any], korning: str, tak_ore: int) -> dict[str, str]:
    """Indatan köraren skulle skicka till `koda.yml`, framtagen genom köraren själv med
    anropen besvarade här: ingen körning finns, och starten tas emot utan att något startas."""
    import httpx

    skickat: list[dict[str, str]] = []

    def svara(req: httpx.Request) -> httpx.Response:
        if req.method == "POST":
            skickat.append(json.loads(req.content)["inputs"])
            return httpx.Response(200, json={})
        return httpx.Response(200, json={"total_count": 0, "workflow_runs": []})

    k = _korare("torrkorning/korare", "torrkorning", httpx.MockTransport(svara), tak_ore)
    asyncio.run(_starta(k, rad, korning))
    [indata] = skickat
    return indata


def _q(*delar: str) -> str:
    return " ".join(shlex.quote(d) for d in delar)


def kommandon_for(rad: dict[str, Any], korning: str, *, korar_repo: str | None,
                  arbetskatalog: str = ARBETSKATALOG) -> list[str]:
    """Kommandona som, efter körningen, hämtar agentens ändringsfil och kör den riktiga
    rättningens prov mot den. Körs i repots rot."""
    korare, _ = _app()
    katalog = f"{arbetskatalog}/{korning}"
    artefakt, trad = f"{katalog}/artefakt", f"{katalog}/trad"
    prov: list[str] = rad["prov"]
    nod = [p for p in prov if p.endswith(_NODEPROV)]
    stod = [p.removeprefix("snajp-support/") for p in prov if p.startswith("snajp-support/") and p.endswith(".py")]
    rot = [p for p in prov if p.endswith(".py") and not p.startswith("snajp-support/")]
    ut = [
        _q("gh", "run", "download", "--repo", korar_repo or OKANT_REPO,
           "--name", korare.KODNINGENS_ARTEFAKT.format(korning=korning), "--dir", artefakt),
        _q("git", "worktree", "add", "--detach", trad, rad["bas"]),
        _q("git", "-C", trad, "apply", "--index", "../artefakt/andring.patch"),
        _q("git", "-C", trad, "checkout", rad["rattning"], "--", *prov),
    ]
    if nod:
        ut.append(f"(cd {shlex.quote(trad)} && npm ci --ignore-scripts --no-audit --no-fund)")
        ut.append(f"(cd {shlex.quote(trad)} && {_q('node', '--test', *nod)})")
    if stod:
        ut.append(f"(cd {shlex.quote(trad + '/snajp-support')} && "
                  f"{_q('python', '-m', 'pytest', '-q', '-p', 'no:cacheprovider', *stod)})")
    if rot:
        ut.append(f"(cd {shlex.quote(trad)} && {_q('python', '-m', 'pytest', '-q', '-p', 'no:cacheprovider', *rot)})")
    ut.append(_q("git", "worktree", "remove", "--force", trad))
    return ut


def hinder_for(rad: dict[str, Any]) -> list[str]:
    """Varför raden inte får startas: inget underlag, eller ett underlag som bär kunddata."""
    if not rad.get("underlag"):
        return ["underlaget saknas"]
    _, underlag = _app()
    traffar = underlag.kontrollera(rad["underlag"], kundnamn=[])
    return [f"underlaget bär {', '.join(traffar)}"] if traffar else []


def planera(rader: list[dict[str, Any]], *, korar_repo: str | None, tak_ore: int = TAK_ORE_KORNING,
            arbetskatalog: str = ARBETSKATALOG) -> list[Plan]:
    planer: list[Plan] = []
    for rad in rader:
        korning = korning_for(rad)
        indata = _indata_for(rad, korning, tak_ore)
        planer.append(Plan(
            rad=rad, korning=korning, uppdrag=json.loads(indata["uppdrag"]), indata=indata,
            kommandon=kommandon_for(rad, korning, korar_repo=korar_repo, arbetskatalog=arbetskatalog),
            hinder=hinder_for(rad),
        ))
    return planer


def skriv_indata(plan: list[Plan], katalog: Path) -> dict[str, Path]:
    """En fil per körning, `<katalog>/<körning>.json`, med exakt den indata köraren skulle skicka
    till koda.yml (`korning` och `uppdrag` som den sträng köraren byggt). Katalogen ska ligga
    utanför repot: underlaget kommer ur veckans riktiga ärenden. Körning -> fil."""
    katalog = Path(katalog).resolve()
    if katalog.is_relative_to(ROT):
        raise OgiltigLista("indatans katalog ska ligga utanför repot, underlagen kommer ur riktiga ärenden")
    katalog.mkdir(parents=True, exist_ok=True)
    filer: dict[str, Path] = {}
    for p in plan:
        fil = katalog / f"{p.korning}.json"
        fil.write_bytes(json.dumps(p.indata, ensure_ascii=False).encode("utf-8"))
        filer[p.korning] = fil
    return filer


def startkommando(korning: str, fil: Path, korar_repo: str | None) -> str:
    """Kommandot som startar körningen för hand med ägarens egen inloggning i gh. Indatan går på
    stdin (`gh workflow run --json`), så att uppdragets citattecken aldrig passerar ett skal."""
    return (f"gh workflow run koda.yml --repo {korar_repo or OKANT_REPO} --ref main --json < "
            f"{Path(fil).as_posix()}")


def _skriv(plan: list[Plan], filer: dict[str, Path] | None = None, korar_repo: str | None = None) -> None:
    print("Kommandona nedan är skrivna för Git Bash (inte Windows PowerShell 5.1) och körs i repots rot.\n")
    for p in plan:
        print(f"== {p.rad['arende']}: körningen {p.korning}")
        print("Uppdraget som skulle startas (koda.yml):")
        print(json.dumps(p.uppdrag, ensure_ascii=False, indent=2))
        if filer and p.korning in filer:
            print("Starta körningen för hand (id:t är tidsmaskinens, och uppdraget bär samma):")
            print(f"  {startkommando(p.korning, filer[p.korning], korar_repo)}")
        print("Kommandona som kör den riktiga rättningens prov mot agentens ändringsfil, efter körningen:")
        for k in p.kommandon:
            print(f"  {k}")
        if p.hinder:
            print(f"Startas inte med --kor: {'; '.join(p.hinder)}")
        print()


async def _starta_alla(plan: list[Plan], repo: str, nyckel: str, transport: Any, tak_ore: int) -> int:
    fel = 0
    for p in plan:
        try:
            await _starta(_korare(repo, nyckel, transport, tak_ore), p.rad, p.korning)
        except Exception as e:  # noqa: BLE001 - en rad får inte stoppa de andra
            fel += 1
            # Bara felets sort: meddelandet kan bära en adress, aldrig nyckeln, men skrivs inte.
            print(f"{p.rad['arende']}: starten föll ({type(e).__name__})", file=sys.stderr)
            continue
        print(f"{p.rad['arende']}: startad, körningen {p.korning}")
    return 1 if fel else 0


def main(argv: list[str] | None = None, *, transport: Any = None) -> int:
    for strom in (sys.stdout, sys.stderr):
        try:
            strom.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    tolk = argparse.ArgumentParser(description="Tidsmaskinsprovet för den kodande agenten (uppgift 1.10).")
    tolk.add_argument("lista", help="JSON-listan, utanför git")
    tolk.add_argument("--kor", action="store_true", help="starta körningarna genom köraren")
    tolk.add_argument("--korar-repo", default=None, help="körar-repot, ägare/namn (annars KA_KORAR_REPO)")
    tolk.add_argument("--tak-ore", type=int, default=TAK_ORE_KORNING, help="körningens tak i öre")
    tolk.add_argument("--arbetskatalog", default=ARBETSKATALOG, help="där artefakter och arbetsträd läggs")
    tolk.add_argument("--indata", default=None,
                      help="katalog utanför git: skriv <körning>.json per rad, för gh workflow run --json")
    args = tolk.parse_args(argv)
    try:
        rader = las_lista(Path(args.lista))
    except OgiltigLista as fel:
        print(f"Listan går inte att använda: {fel}", file=sys.stderr)
        return 2
    repo = args.korar_repo or os.environ.get("KA_KORAR_REPO") or None
    if args.indata and Path(args.indata).resolve().is_relative_to(ROT):
        print("Indatans katalog ska ligga utanför repot, underlagen kommer ur riktiga ärenden.", file=sys.stderr)
        return 2
    plan = planera(rader, korar_repo=repo, tak_ore=args.tak_ore, arbetskatalog=args.arbetskatalog)
    filer = skriv_indata(plan, Path(args.indata)) if args.indata else None
    _skriv(plan, filer, repo)
    if not args.kor:
        print("Torrkörning: ingenting startades. Med --kor startas körningarna genom köraren.")
        return 0
    nyckel = os.environ.get("KA_KORAR_NYCKEL", "")
    if not repo or not nyckel:
        print("KA_KORAR_REPO (eller --korar-repo) och KA_KORAR_NYCKEL ska vara satta i miljön. "
              "Ingenting startades.", file=sys.stderr)
        return 2
    hindrade = [p for p in plan if p.hinder]
    if hindrade:
        for p in hindrade:
            print(f"{p.rad['arende']}: {'; '.join(p.hinder)}", file=sys.stderr)
        print("Ingenting startades.", file=sys.stderr)
        return 2
    return asyncio.run(_starta_alla(plan, repo, nyckel, transport, args.tak_ore))


if __name__ == "__main__":
    sys.exit(main())
