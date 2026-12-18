#!/usr/bin/env python3
"""Sätt en av agentens, hjälpens eller kopplingarnas variabler hos Railway, utan att värdet
syns. En variabel och en miljö i taget, och det går att köra om.

    python scripts/railway_hemlighet.py --namn HJALP_LAGESBILD_NYCKEL --env development          # läget, ändrar inget
    python scripts/railway_hemlighet.py --namn HJALP_LAGESBILD_NYCKEL --env development --apply  # skapar och sätter
    python scripts/railway_hemlighet.py --namn KA_KORAR_NYCKEL --env development --apply         # frågar efter värdet (dolt)
    python scripts/railway_hemlighet.py --namn KA_KORAR_REPO --env development --varde agare/namn --apply

Tre sorters variabler (`VARIABLER` nedan):

* **skapas**: en slumpad nyckel som bara appen själv använder (`HJALP_LAGESBILD_NYCKEL`).
  Skriptet skapar värdet med `secrets` och skriver det rakt till Railway. Det skrivs aldrig
  ut och sparas inte lokalt: ingen annan än tjänsten behöver det.
* **klistras**: en nyckel som kommer från en leverantör (GitHub, Railway, Google, Microsoft).
  Värdet läses med dold inmatning (`getpass`), eller med `--fran-env-deploy` ur raden med
  samma namn i den gitignorerade `.env.deploy`. Aldrig som argument, aldrig i skalets miljö.
* **öppen**: ett värde som inte är hemligt (ett repo, ett projekt-id, ett ursprung). Det ges
  med `--varde` och visas. Har variabeln ett givet värde (projektets id, det publika repot)
  används det när `--varde` saknas.

Om en hemlighet visas bara om den finns, längden och ett fingeravtryck (de åtta första
tecknen i sha256), så att två miljöer eller två tjänster går att jämföra utan värdet. Inget
leverantörsprov görs: en nyckel som GitHub eller Railway avvisar syns i dirigentens logg
("GitHub avvisade starten ...") och i `python scripts/ka_lage.py`.

Har tjänsten redan ett annat värde ändras det bara med `--byt`. En ändrad variabel gör att
Railway bygger om tjänsten.

Två hemligheter sätts INTE här, eftersom de har egna skript som också sätter motparten:
`GRANSKARE_NYCKEL` (`scripts/railway_granskare.py`, samma värde på `api` och fångsttjänsten)
och hjälpens kundnyckel `SNAJP_KEY_SNAJP_HJALP` på `web` (`scripts/snajps_egna_kunder.py`).
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import re
import secrets
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

MILJOER = ("development", "main")

#: Det publika repot och Railway-projektet, samma som resten av driftskripten
#: (`railway_provision.py`). Upprepade här så att filen går att läsa och prova utan nät.
PUBLIKA_REPOT = "oloflun/snipe-leads"
PROJEKTETS_ID = "b4ec4f98-2d00-4410-bfae-12fb69652d0b"

_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def _repo(v: str) -> str | None:
    return None if _REPO.match(v) else "ska vara ägare/namn"


def _uuid(v: str) -> str | None:
    return None if _UUID.match(v) else "ska vara ett id i formen xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"


def _ursprung(v: str) -> str | None:
    try:
        d = urlsplit(v)
    except ValueError:
        return "ska vara ett ursprung, https://värd"
    if d.scheme != "https" or not d.hostname or d.username or d.password or d.path not in ("", "/") \
            or d.query or d.fragment:
        return "ska vara ett ursprung, https://värd, utan sökväg"
    return None


def _minst(n: int) -> Callable[[str], str | None]:
    return lambda v: None if len(v) >= n else f"ska vara minst {n} tecken"


def _hel(v: str) -> str | None:
    """Ett klistrat värde får inte bära mellanslag eller radbrytningar (en halv inklistring)."""
    return "innehåller mellanslag eller radbrytning" if any(c.isspace() for c in v) else None


@dataclass(frozen=True)
class Variabel:
    sort: str  # "skapas", "klistras" eller "oppen"
    tjanster: tuple[str, ...]
    vad: str
    kontroll: Callable[[str], str | None] = _hel
    givet: str | None = None


VARIABLER: dict[str, Variabel] = {
    "HJALP_LAGESBILD_NYCKEL": Variabel(
        "skapas", ("api",), "hjälpens lägesbild, minst 32 tecken, egen per miljö", _minst(32)),
    "KA_KORAR_NYCKEL": Variabel(
        "klistras", ("api",), "dirigentens nyckel hos GitHub: körar-repots arbetsflöden och läsning av det publika repot"),
    "KA_RAILWAY_NYCKEL": Variabel(
        "klistras", ("api",), "nyckel för arbetsytan hos Railway, för förhandsmiljöerna (inte en projektnyckel: den är bunden till en miljö)"),
    "KA_KORAR_REPO": Variabel("oppen", ("api",), "körar-repot, ägare/namn", _repo),
    "KA_GITHUB_REPO": Variabel("oppen", ("api",), "det publika repot, ägare/namn", _repo, PUBLIKA_REPOT),
    "KA_RAILWAY_PROJEKT": Variabel("oppen", ("api",), "Railway-projektets id", _uuid, PROJEKTETS_ID),
    "KA_APPENS_URSPRUNG": Variabel(
        "oppen", ("api",), "appens ursprung; förhandsmiljön får bara ramas in av det", _ursprung),
    "KALENDER_MICROSOFT_KLIENT_ID": Variabel(
        "oppen", ("api", "web"), "kalenderns appregistrering hos Microsoft (Application ID)", _hel),
    "KALENDER_MICROSOFT_KLIENTHEMLIGHET": Variabel("klistras", ("api",), "kalenderns klienthemlighet hos Microsoft"),
    "KALENDER_GOOGLE_KLIENT_ID": Variabel("oppen", ("api", "web"), "kalenderns OAuth-klient hos Google", _hel),
    "KALENDER_GOOGLE_KLIENTHEMLIGHET": Variabel("klistras", ("api",), "kalenderns klienthemlighet hos Google"),
    "INKORG_MICROSOFT_KLIENT_ID": Variabel("oppen", ("api",), "inkorgens appregistrering hos Microsoft", _hel),
    "INKORG_MICROSOFT_KLIENTHEMLIGHET": Variabel("klistras", ("api",), "inkorgens klienthemlighet hos Microsoft"),
    "INKORG_GOOGLE_KLIENT_ID": Variabel("oppen", ("api",), "inkorgens OAuth-klient hos Google", _hel),
    "INKORG_GOOGLE_KLIENTHEMLIGHET": Variabel("klistras", ("api",), "inkorgens klienthemlighet hos Google"),
}

#: Hemligheter som har ett eget skript, eftersom de sätts på två ställen samtidigt.
ANDRA_VAGAR = {
    "GRANSKARE_NYCKEL": "python scripts/railway_granskare.py --env <miljön> --apply "
                        "(skapar nyckeln och sätter samma värde på api och fångsttjänsten)",
    "SNAJP_KEY_SNAJP_HJALP": "python scripts/snajps_egna_kunder.py bas --kund hjalp --env <miljön> "
                             "--skapa-utanfor-main --apply, och sedan "
                             "python scripts/snajps_egna_kunder.py web --env <miljön> --apply",
}


def fingeravtryck(varde: str | None) -> str:
    """Ren funktion: det som får visas om ett värde. Aldrig värdet."""
    if not varde:
        return "saknas"
    return f"satt, {len(varde)} tecken, fingeravtryck {hashlib.sha256(varde.encode('utf-8')).hexdigest()[:8]}"


def visa(namn: str, varde: str | None) -> str:
    """Ren funktion: en öppen variabel visas, en hemlighet bara som fingeravtryck."""
    if VARIABLER[namn].sort == "oppen":
        return varde if varde else "saknas"
    return fingeravtryck(varde)


def plan(namn: str, befintliga: dict[str, str | None], nytt: str | None, *, byt: bool = False
         ) -> tuple[dict[str, str], list[str], bool]:
    """Ren funktion: (tjänst -> värde att skriva, rader att visa, stopp).

    `befintliga` är tjänstens nuvarande värde per tjänst (None = saknas). `nytt` är värdet som
    ska in, eller None när det ännu inte är känt (läget utan --apply). Raderna bär aldrig ett
    hemligt värde."""
    v = VARIABLER[namn]
    skriv: dict[str, str] = {}
    rader: list[str] = []
    stopp = False
    if nytt is not None:
        fel = _hel(nytt) or v.kontroll(nytt)
        if fel:
            return {}, [f"STOPP: värdet för {namn} {fel}. Inget skrivs."], True
    for tjanst in v.tjanster:
        nu = befintliga.get(tjanst) or None
        if nytt is None:
            rader.append(f"{tjanst}: {visa(namn, nu)}")
            continue
        if nu is not None and secrets.compare_digest(nu.encode("utf-8"), nytt.encode("utf-8")):
            rader.append(f"{tjanst}: stämmer ({visa(namn, nu)})")
        elif nu is not None and not byt:
            rader.append(f"{tjanst}: STOPP, har redan ett annat värde ({visa(namn, nu)}). Kör med --byt för att ersätta det.")
            stopp = True
        else:
            skriv[tjanst] = nytt
            rader.append(f"{tjanst}: {'ersätts' if nu else 'sätts'} ({visa(namn, nytt)})")
    if stopp:
        skriv = {}
    return skriv, rader, stopp


def las_env_deploy(namn: str, fil: Path) -> str | None:
    """Raden `NAMN=värde` i .env.deploy, eller None. Värdet lämnar aldrig funktionen utom som retur."""
    if not fil.exists():
        return None
    for rad in fil.read_text(encoding="utf-8").splitlines():
        rad = rad.strip()
        if rad.startswith(f"{namn}="):
            return rad.split("=", 1)[1].strip().strip('"').strip("'") or None
    return None


def nytt_varde(namn: str, args: argparse.Namespace, *, befintligt: bool,
               fraga: Callable[[str], str] | None = None,
               skapa: Callable[[], str] = lambda: secrets.token_urlsafe(48),
               env_fil: Callable[[], Path] | None = None) -> str | None:
    """Värdet som ska in, eller None när det inte finns något att skriva."""
    v = VARIABLER[namn]
    if v.sort == "oppen":
        if args.varde is not None:
            return args.varde.strip()
        return v.givet
    if args.varde is not None:
        raise SystemExit(f"{namn} är hemlig och tas aldrig som argument. Kör utan --varde.")
    if v.sort == "skapas":
        if befintligt and not args.byt:
            return None  # finns redan, och ska inte bytas
        return skapa()
    if args.fran_env_deploy:
        if env_fil is None:
            from railway import env_deploy
            env_fil = env_deploy
        return las_env_deploy(namn, env_fil())
    fraga = fraga or getpass.getpass
    return fraga(f"  {namn} ({v.vad}). Klistra in, syns inte: ").strip() or None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--namn", required=True, choices=sorted({*VARIABLER, *ANDRA_VAGAR}))
    ap.add_argument("--env", required=True, choices=MILJOER)
    ap.add_argument("--varde", help="värdet för en öppen variabel (aldrig för en hemlighet)")
    ap.add_argument("--fran-env-deploy", action="store_true",
                    help="läs hemligheten ur raden med samma namn i .env.deploy i stället för att fråga")
    ap.add_argument("--byt", action="store_true", help="ersätt ett annat värde som redan är satt")
    ap.add_argument("--apply", action="store_true", help="skriv till Railway (annars visas bara läget)")
    args = ap.parse_args(argv)

    if args.namn in ANDRA_VAGAR:
        print(f"{args.namn} sätts inte här. Kör:\n  {ANDRA_VAGAR[args.namn].replace('<miljön>', args.env)}")
        return 2
    v = VARIABLER[args.namn]

    from railway_provision import envs_by_name, instance, read_vars, services_by_name, set_vars, state

    projekt = state()
    miljo_id = envs_by_name(projekt).get(args.env)
    if not miljo_id:
        print(f"STOPP: miljön {args.env} finns inte i projektet.")
        return 1
    tjanster = services_by_name(projekt)
    befintliga: dict[str, str | None] = {}
    ids: dict[str, str] = {}
    for tjanst in v.tjanster:
        t = tjanster.get(tjanst)
        if not t or not instance(t, miljo_id):
            print(f"STOPP: tjänsten {tjanst} finns inte i miljön {args.env}.")
            return 1
        ids[tjanst] = t["id"]
        befintliga[tjanst] = read_vars(t["id"], miljo_id).get(args.namn)

    print(f"\n{args.namn} i {args.env}: {v.vad}")
    if not args.apply:
        _, rader, _ = plan(args.namn, befintliga, None)
        for rad in rader:
            print(f"  {rad}")
        if v.sort == "oppen" and args.varde is None and v.givet:
            print(f"  Givet värde om --varde saknas: {v.givet}")
        print("\nInget ändrat. Kör med --apply.")
        return 0

    nytt = nytt_varde(args.namn, args, befintligt=all(befintliga.values()))
    if nytt is None:
        if v.sort == "skapas":
            _, rader, _ = plan(args.namn, befintliga, None)
            for rad in rader:
                print(f"  {rad}")
            print("  Finns redan. Inget skapas (kör med --byt för att skapa en ny).")
            return 0
        print("  STOPP: inget värde att skriva" + (" (--varde saknas)." if v.sort == "oppen" else "."))
        return 1
    if v.sort == "skapas" and any(befintliga.values()) and not args.byt:
        # Någon tjänst har värdet men inte alla: kopiera inte, skapa inte ett andra.
        print("  STOPP: värdet finns på en tjänst men inte på alla. Kör med --byt för att skapa ett nytt på alla.")
        return 1
    skriv, rader, stopp = plan(args.namn, befintliga, nytt, byt=args.byt)
    del nytt
    for rad in rader:
        print(f"  {rad}")
    if stopp:
        return 1
    for tjanst, varde in skriv.items():
        set_vars(ids[tjanst], miljo_id, {args.namn: varde})
    if skriv:
        print(f"  Railway bygger om {', '.join(sorted(skriv))}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
