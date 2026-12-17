"""Människans väg utan skrivarbete (planen 2026-12-13, uppgift 6.4).

## Varför

Protokollet (uppgift 6.3, `ka_lardomar`, migration 225) jämför agentens väg med människans. Fältet
`manniskans_vag` (vad som lästes först, vad som var sant, vad som gjordes; underlaget 5.10) ska
fyllas utan att någon skriver det, ur två källor:

* **Git.** Commits på development vars meddelande bär ärendenumret läses genom GitHub-motparten
  (`motparter.GitHub.commits_med_numret`). Dirigentens runda gör det (`fyll_ur_git`) för det
  senaste protokollet i ett ärende som nått ett av `KLARA_STATUSAR`, en gång per sådant läge:
  läget vid läsningen står i vägen (`git_vid`), så att ärendet läses igen först när det når
  main eller stängs. Högst `GIT_PER_RUNDA` ärenden per runda.
* **Sessionen.** Skillen `sessionsgenomgang` i agenternas stack (utanför repot) läser sessionens
  transkript när sessionen avslutas och skickar en sammanfattning i koder, tal och filnamn för
  ett ärendenummer till adminens väg `POST /api/admin/ka/manniskans-vag`
  (`app/api/admin_plattformsarenden.py`), som lämnar den hit (`ta_emot_sessionen`). Formen prövas
  strikt (`las_sessionen`): en fri text, en okänd nyckel eller en sökväg på en dator nekas.

## Inga kundord

Vägen bär commitens hash, slag och område (ur första radens `slag(område):`), filnamn, vyer
(`motparter.vyer_for_filer`), koder och tal. Commitens meddelande lämnar aldrig minnet.
Protokollets egna villkor (`lardomar.kontrollera_falt`, migration 225) prövar vägen igen när den
skrivs, och vägen ryms alltid i protokollets tak (`lardomar.TAK_BYTE`).

## Brytaren

`KA_MANNISKANS_VAG_PA`, av som standard i varje miljö (`pa`). Av: rundan läser ingen git och
adminens väg svarar 404. Rundan kör dessutom bara när dirigenten gör det (`KA_PA` och riktiga
motparter).
"""

from __future__ import annotations

import copy
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

from . import lardomar
from .motparter import Commit, vyer_for_filer

log = logging.getLogger("snajp-support.ka-manniskans-vag")

#: Ärendets lägen där människans arbete är gjort: en rättning finns att läsa i git.
KLARA_STATUSAR: tuple[str, ...] = ("redo_att_testa", "kund_godkand", "i_development", "i_main", "stangd")
#: Ärenden rundan högst läser git för: resten tas nästa runda, äldst först.
GIT_PER_RUNDA = 5
#: Protokoll äldre än så läses inte längre.
FONSTER = timedelta(days=60)
#: Flest commits i vägen, och flest filnamn i vägens filer.
STORSTA_COMMITS = 20
STORSTA_FILER = 100
#: Vägens git-del ryms i det här, så att sessionen alltid får plats bredvid (`lardomar.TAK_BYTE`).
GITS_TAK_BYTE = 10000
#: Flest värden i en av sessionens listor, och sessionens tak som json-text i byte.
STORSTA_LISTA = 50
SESSIONENS_TAK_BYTE = 5000

ARENDENUMMER = re.compile(r"[A-Z]{1,3}-[0-9A-Z]{1,12}")
_SHA1 = re.compile(r"[0-9a-f]{40}")
_KOD = re.compile(r"[a-z0-9_]{1,64}")
#: Första radens `slag(område)!:` i repots commitform. Allt annat på raden läses aldrig.
_SLAG = re.compile(r"([a-z]{1,20})(?:\(([a-z0-9_-]{1,40})\))?!?:")
#: En sökväg i repot: delar ur `lardomar.TOKEN` åtskilda av "/", aldrig "." eller "..", aldrig
#: från roten (ingen sökväg på en dator, ingen enhetsbokstav: ":" och "\" finns inte i formen).
_DEL = r"(?!\.\.?(?:/|$))[A-Za-z0-9_.@+()\[\]-]+"
_FILNAMN = re.compile(rf"{_DEL}(?:/{_DEL})*")

#: Sessionens fält (det skillen skickar): listor av koder, listor av filnamn (eller koder), en
#: kod, ett val och tal. Alla får utelämnas.
SESSIONENS_KODLISTOR: tuple[str, ...] = ("sant", "gjort", "kontroller")
SESSIONENS_FILLISTOR: tuple[str, ...] = ("forst_last", "filer_lasta", "filer_andrade")
SESSIONENS_KODER: tuple[str, ...] = ("spar",)
SESSIONENS_VAL: dict[str, tuple[str, ...]] = {"fall_eller_klass": ("fall", "klass")}
SESSIONENS_TAL: tuple[str, ...] = ("minuter", "meddelanden", "verktygsanrop")
SESSIONENS_FALT: tuple[str, ...] = (*SESSIONENS_KODLISTOR, *SESSIONENS_FILLISTOR, *SESSIONENS_KODER,
                                    *SESSIONENS_VAL, *SESSIONENS_TAL)
#: Vägens nycklar ur git. Sessionen står under `sessionen`, och `kalla` säger vilka som finns.
GITS_FALT: tuple[str, ...] = ("commits", "filer", "vyer", "i_main", "git_vid", "utelamnade_filer", "avkortat")


def pa(settings: Any) -> bool:
    """`KA_MANNISKANS_VAG_PA`: bara sant räknas, aldrig en text."""
    return getattr(settings, "ka_manniskans_vag_pa", False) is True


def tid(varde: Any) -> datetime | None:
    """En tid ur lagringen (datetime eller ISO-text), alltid med tidszon."""
    from .tillstand import _tid

    t = _tid(varde)
    if t is not None and t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t


def _bytes(varde: Any) -> int:
    return len(json.dumps(varde, ensure_ascii=False).encode("utf-8"))


def _slag(meddelande: str) -> dict[str, str]:
    """Commitens slag och område som koder, ur första raden. Tomt när raden har en annan form."""
    m = _SLAG.match((meddelande or "").splitlines()[0] if meddelande else "")
    if not m:
        return {}
    return {"slag": m.group(1), **({"omrade": m.group(2)} if m.group(2) else {})}


def ar_filnamn(varde: Any) -> bool:
    return isinstance(varde, str) and len(varde) <= 200 and _FILNAMN.fullmatch(varde) is not None


def vag_ur_commits(commits: list[Commit], *, status: str) -> dict[str, Any]:
    """Vägens git-del ur commits som bär ärendenumret, i den ordning de kom (nyast först).
    `status` är ärendets läge vid läsningen (`git_vid`). Ett filnamn i fel form utelämnas och
    räknas (`utelamnade_filer`). Ryms inte delen i `GITS_TAK_BYTE` kortas filerna först, sedan
    commits, och `avkortat` sätts."""
    rader: list[dict[str, Any]] = []
    filer: list[str] = []
    utelamnade = 0
    avkortat = len(commits) > STORSTA_COMMITS
    for c in commits[:STORSTA_COMMITS]:
        if not _SHA1.fullmatch(c.sha or ""):
            continue
        rader.append({"sha": c.sha, **_slag(c.meddelande), "antal_filer": len(c.filer), "i_main": bool(c.i_main)})
        for f in c.filer:
            if not ar_filnamn(f):
                utelamnade += 1
            elif f not in filer:
                filer.append(f)
    if len(filer) > STORSTA_FILER:
        filer, avkortat = filer[:STORSTA_FILER], True
    git: dict[str, Any] = {
        "commits": rader, "filer": filer, "vyer": list(vyer_for_filer(filer)),
        "i_main": bool(rader) and all(r["i_main"] for r in rader),
        "git_vid": status if _KOD.fullmatch(status or "") else "okant",
        "utelamnade_filer": utelamnade, "avkortat": avkortat,
    }
    while _bytes(git) > GITS_TAK_BYTE and git["filer"]:
        git["filer"].pop()
        git["avkortat"] = True
    while _bytes(git) > GITS_TAK_BYTE and git["commits"]:
        git["commits"].pop()
        git["avkortat"] = True
    return git


def _lista(namn: str, varde: Any, prova) -> list[str]:
    if not isinstance(varde, list) or len(varde) > STORSTA_LISTA or not all(prova(x) for x in varde):
        raise ValueError(f"Sessionens {namn} är en lista med högst {STORSTA_LISTA} värden i rätt form.")
    return list(varde)


def las_sessionen(sammanfattning: Any) -> dict[str, Any]:
    """Sessionens sammanfattning i fast form, eller ValueError. Bara `SESSIONENS_FALT`: listor av
    koder, listor av filnamn i repot (eller koder), en kod för spåret, fall eller klass, och tal
    från noll. Inget annat, inga mellanslag, inga sökvägar på en dator."""
    if not isinstance(sammanfattning, Mapping):
        raise ValueError("Sessionen är ett objekt.")
    okanda = set(sammanfattning) - set(SESSIONENS_FALT)
    if okanda:
        raise ValueError(f"Okända fält i sessionen: {sorted(str(k) for k in okanda)[:5]}")
    ut: dict[str, Any] = {}
    for namn in SESSIONENS_FALT:  # fast ordning och fasta namn, aldrig ur anroparen
        if namn not in sammanfattning:
            continue
        varde = sammanfattning[namn]
        if namn in SESSIONENS_KODLISTOR:
            ut[namn] = _lista(namn, varde, lambda x: isinstance(x, str) and _KOD.fullmatch(x) is not None)
        elif namn in SESSIONENS_FILLISTOR:
            ut[namn] = _lista(namn, varde, ar_filnamn)
        elif namn in SESSIONENS_KODER:
            if not (isinstance(varde, str) and _KOD.fullmatch(varde)):
                raise ValueError(f"Sessionens {namn} är en kod.")
            ut[namn] = varde
        elif namn in SESSIONENS_VAL:
            if varde not in SESSIONENS_VAL[namn]:
                raise ValueError(f"Sessionens {namn} är ett av {SESSIONENS_VAL[namn]}.")
            ut[namn] = varde
        else:
            if not isinstance(varde, int) or isinstance(varde, bool) or not 0 <= varde <= 1_000_000:
                raise ValueError(f"Sessionens {namn} är ett heltal från noll.")
            ut[namn] = varde
    if _bytes(ut) > SESSIONENS_TAK_BYTE:
        raise ValueError("Sessionen är för stor.")
    return ut


def sla_ihop(befintlig: Mapping[str, Any] | None, *, git: Mapping[str, Any] | None = None,
             sessionen: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Vägen med en ny git-del eller session. Den ena ersätter aldrig den andra: en ny läsning av
    git byter bara git-delen, och en ny session bara `sessionen`."""
    ut = copy.deepcopy(dict(befintlig)) if isinstance(befintlig, Mapping) else {}
    if git is not None:
        for namn in GITS_FALT:
            ut.pop(namn, None)
        ut.update(copy.deepcopy(dict(git)))
    if sessionen is not None:
        ut["sessionen"] = copy.deepcopy(dict(sessionen))
    kallor = {"git"} if "git_vid" in ut else set()
    if "sessionen" in ut:
        kallor.add("sessionen")
    ut["kalla"] = sorted(kallor)
    return {"kalla": ut.pop("kalla"), **ut}


def _senaste_per_arende(protokoll: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Det senaste protokollet i varje ärende: människan tog över efter det."""
    ut: dict[str, dict[str, Any]] = {}
    for p in protokoll:
        if p["arende_id"] not in ut or int(p["varv"]) > int(ut[p["arende_id"]]["varv"]):
            ut[p["arende_id"]] = p
    return ut


async def _las_git(github: Any, arende: Mapping[str, Any]) -> dict[str, Any]:
    sedan = tid(arende.get("created_at")) or datetime.now(timezone.utc) - FONSTER
    commits = await github.commits_med_numret(str(arende["nummer"]), sedan=sedan)
    return vag_ur_commits(list(commits), status=str(arende.get("status") or ""))


async def _skriv(storage: Any, protokoll: Mapping[str, Any], **delar: Any) -> dict[str, Any] | None:
    """Läser protokollet igen strax före skrivningen, så att en session eller en git-läsning som
    hunnit före inte skrivs över, och skriver vägen."""
    farska = [p for p in await storage.list_ka_lardomar(arende_ids=[protokoll["arende_id"]])
              if p["id"] == protokoll["id"]]
    befintlig = farska[0].get("manniskans_vag") if farska else protokoll.get("manniskans_vag")
    vag = sla_ihop(befintlig, **delar)
    lardomar.kontrollera_falt({"manniskans_vag": vag})
    return await storage.andra_ka_lardom(protokoll["id"], falt={"manniskans_vag": vag})


async def fyll_ur_git(storage: Any, github: Any, *, nu: datetime) -> list[str]:
    """Rundans steg: vägen ur git för de senaste protokollen vars ärende nått ett av
    `KLARA_STATUSAR` sedan förra läsningen. Ett fel hos GitHub fäller aldrig rundan: protokollet
    prövas igen nästa runda. Returnerar en rad per ifylld väg (nummer, varv och antal commits)."""
    protokoll = await storage.list_ka_lardomar(sedan=nu - FONSTER)
    if not protokoll:
        return []
    arenden = {a["id"]: a for a in await storage.list_plattformsarenden(limit=200, kalla="kund")}
    att_lasa = []
    for p in _senaste_per_arende(protokoll).values():
        a = arenden.get(p["arende_id"])
        if a is None:
            # Ärendet är äldre än kundens 200 senaste men protokollet yngre än `FONSTER`: det
            # slås upp för sig, så att fler ärenden aldrig tränger ut ett protokoll.
            a = await storage.hamta_plattformsarende(p["arende_id"])
        if a is None or a.get("status") not in KLARA_STATUSAR:
            continue
        if (p.get("manniskans_vag") or {}).get("git_vid") == a.get("status"):
            continue
        att_lasa.append((p, a))
    logg: list[str] = []
    for p, a in sorted(att_lasa, key=lambda x: str(x[1].get("created_at")))[:GIT_PER_RUNDA]:
        try:
            git = await _las_git(github, a)
            if await _skriv(storage, p, git=git) is not None:
                logg.append(f"{a['nummer']} v{p['varv']}: människans väg ur git ({len(git['commits'])} commits)")
        except Exception:  # noqa: BLE001 - en läsning får aldrig fälla rundan
            log.warning("Människans väg: git kunde inte läsas för %s.", a.get("nummer"), exc_info=True)
    return logg


async def ta_emot_sessionen(storage: Any, github: Any | None, *, nummer: str, sammanfattning: Any,
                            nu: datetime) -> dict[str, Any] | None:
    """Mottagaren för skillen `sessionsgenomgang`: sessionens sammanfattning för ärendenumret
    läggs i det senaste protokollets väg, och git läses samtidigt när GitHub-motparten finns.
    None när ärendet inte har något protokoll inom `FONSTER`. ValueError för ett nummer eller en
    sammanfattning i fel form. Ett fel hos GitHub hindrar aldrig sessionen: rundan läser git sedan."""
    if not isinstance(nummer, str) or not ARENDENUMMER.fullmatch(nummer):
        raise ValueError("Ärendenumret har fel form.")
    sessionen = las_sessionen(sammanfattning)
    protokoll = [p for p in await storage.list_ka_lardomar(sedan=nu - FONSTER) if p.get("nummer") == nummer]
    if not protokoll:
        return None
    p = max(protokoll, key=lambda x: int(x["varv"]))
    git = None
    if github is not None:
        try:
            arende = await storage.hamta_plattformsarende(p["arende_id"])
            if arende is not None:
                git = await _las_git(github, arende)
        except Exception:  # noqa: BLE001 - sessionen sparas ändå
            log.warning("Människans väg: git kunde inte läsas för %s.", nummer, exc_info=True)
    return await _skriv(storage, p, git=git, sessionen=sessionen)
