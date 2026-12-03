#!/usr/bin/env python3
"""Prov av chatten genom Next-proxyn, som widgeten gör det.

    python scripts/chattprov.py --bas http://localhost:3005 --kund livrustning --besokare 1 --fragor 100
    python scripts/chattprov.py --bas http://localhost:3005 --kund livrustning --besokare 30 --fragor 3
    python scripts/chattprov.py --bas http://localhost:3005 --kund livrustning --besokare 30 --fragor 3 --samma-adress

## Varför skriptet finns

Sebbes krav 2026-12-01: chatten får inte ge felkoder eller bli slö efter 100
frågor, ska hantera många frågor samtidigt och får inte låsa sig
(docs/PLAN-CHATT-STABILITET-2026-12-01.md). `scripts/lasttest.py` går rakt mot
api:t med en nyckel och `is_test`, förbi proxyns skurspärr, ursprungskontroll
och koder. Det här skriptet går samma väg som en besökare: POST
/api/snajp-support/chat och GET /api/snajp-support/jobs/<id>, utan nyckel, med
en chattsession per besökare.

## Vad det mäter

Varje fråga får ett utfall: `svar`, `nekad` (med beskedets kod), `fel` (jobbet
föll) eller `tidsgrans` (inget svar inom väntetiden). Provet är godkänt bara
när varje fråga fick svar. Ett samtal med minst tjugo frågor ger också kvoten
mellan medianen för de tio sista svaren och de tio första.

## Vad det gör med miljön

Frågorna är riktiga frågor: de blir ärenden hos kunden, räknas mot kundens tak
och budget, och kostar modellanrop mot en riktig modell. Kör det bara mot den
lokala stacken eller mot en testkund, aldrig mot en riktig kund.

`x-real-ip` sätts per besökare för att pröva adressens tak. Det fungerar bara
lokalt: bakom Railways kant skrivs huvudet över, och alla besökare härifrån
har då samma adress.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

#: Samma väntan som chattfönstret (lib/snajp/chattfas.ts): tjugo hämtningar
#: med en sekunds mellanrum, trettio med en och en halv, sedan två och en halv.
VANTA_S = 215.0
FRAGA = "Hur kan jag betala? (fråga {n})"


def pollpaus(forsok: int) -> float:
    if forsok < 20:
        return 1.0
    if forsok < 50:
        return 1.5
    return 2.5


def adress_for(besokare: int, *, samma: bool) -> str:
    """Besökarens adress i x-real-ip. Dokumentationsnäten (RFC 5737), aldrig en riktig adress."""
    if samma:
        return "203.0.113.50"
    return f"198.51.{100 + besokare // 250}.{1 + besokare % 250}"


def kod_ur_svar(status: int, kropp: object) -> str:
    """Beskedets kod, som chatten läser den (lib/snajp/chattbesked.ts). Utan kod: statusen."""
    if isinstance(kropp, dict):
        if isinstance(kropp.get("kod"), str):
            return kropp["kod"]
        detalj = kropp.get("detail")
        if isinstance(detalj, dict) and isinstance(detalj.get("kod"), str):
            return detalj["kod"]
        if kropp.get("offline") is True:
            return "offline"
    return f"http_{status}"


def _median(varden: list[float]) -> float | None:
    return round(statistics.median(varden), 2) if varden else None


def sammanfatta(matningar: list[dict]) -> dict:
    """Räknar ihop provet. Godkänt bara när varje fråga fick svar."""
    svar = [m for m in matningar if m["utfall"] == "svar"]
    tider = [float(m["sekunder"]) for m in svar]
    nekade = sorted(m.get("kod") or "okand" for m in matningar if m["utfall"] == "nekad")
    fel = [m for m in matningar if m["utfall"] in ("fel", "tidsgrans")]

    # Kvoten per besökare, för den som ställt minst tjugo frågor som fick svar.
    # Det samtal som blev mest långsammare är det som redovisas.
    per_besokare: dict[object, list[dict]] = {}
    for m in svar:
        per_besokare.setdefault(m.get("besokare"), []).append(m)
    samst: tuple[float, float, float] | None = None
    for rader in per_besokare.values():
        if len(rader) < 20:
            continue
        ordnade = [float(m["sekunder"]) for m in sorted(rader, key=lambda m: m["nr"])]
        forsta, sista = statistics.median(ordnade[:10]), statistics.median(ordnade[-10:])
        kvot = sista / forsta if forsta > 0 else float("inf")
        if samst is None or kvot > samst[0]:
            samst = (kvot, forsta, sista)

    return {
        "antal": len(matningar),
        "svar": len(svar),
        "nekade": nekade,
        "fel": len(fel),
        "sag_ko": sum(1 for m in matningar if m.get("sag_ko")),
        "median_s": _median(tider),
        "langsta_s": round(max(tider), 2) if tider else None,
        "median_forsta_10_s": round(samst[1], 2) if samst else None,
        "median_sista_10_s": round(samst[2], 2) if samst else None,
        "kvot_sista_mot_forsta": round(samst[0], 2) if samst else None,
        "godkant": bool(matningar) and len(svar) == len(matningar),
    }


# -- Nätet ---------------------------------------------------------------------


def _anropa(url: str, *, metod: str, huvuden: dict, kropp: dict | None = None, tidsgrans: float = 45.0):
    data = json.dumps(kropp).encode() if kropp is not None else None
    req = urllib.request.Request(url, data=data, headers=huvuden, method=metod)
    try:
        with urllib.request.urlopen(req, timeout=tidsgrans) as svar:
            return svar.status, _json(svar.read())
    except urllib.error.HTTPError as fel:
        return fel.code, _json(fel.read())
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
        return 0, None


def _json(ra: bytes) -> object:
    try:
        return json.loads(ra.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None


def stall_fraga(bas: str, kund: str, session: str, text: str, adress: str | None, vanta_s: float) -> dict:
    """En fråga, från POST till svar. Returnerar utfallet utan besökare och nummer."""
    huvuden = {"Content-Type": "application/json", "User-Agent": "snajp-chattprov/1.0"}
    if adress:
        huvuden["x-real-ip"] = adress
    borjade = time.monotonic()
    status, kropp = _anropa(
        f"{bas}/api/snajp-support/chat",
        metod="POST",
        huvuden=huvuden,
        kropp={
            "message": text,
            "klient_id": str(uuid.uuid4()),
            "channel": "web",
            "customer_email": f"{session}@session.snajp.se",
            "customer_name": "Webbesökare",
            "session_key": session,
            "tenant": kund,
            "attachments": [],
        },
    )
    jobb = kropp.get("job_id") if isinstance(kropp, dict) else None
    if status != 202 or not jobb:
        return {
            "utfall": "nekad",
            "kod": kod_ur_svar(status, kropp),
            "http": status,
            "sekunder": round(time.monotonic() - borjade, 2),
        }

    sag_ko = False
    forsok = 0
    while time.monotonic() - borjade < vanta_s:
        time.sleep(pollpaus(forsok))
        forsok += 1
        status, lage = _anropa(
            f"{bas}/api/snajp-support/jobs/{jobb}?tenant={kund}", metod="GET", huvuden=huvuden, tidsgrans=25.0
        )
        if not isinstance(lage, dict):
            continue
        if status == 429:
            # Skurspärren för pollningen: chatten väntar fem sekunder och frågar igen.
            time.sleep(5)
            continue
        if lage.get("fas") == "ko":
            sag_ko = True
        if lage.get("status") == "completed":
            resultat = lage.get("result") or {}
            return {
                "utfall": "svar",
                "sekunder": round(time.monotonic() - borjade, 2),
                "sag_ko": sag_ko,
                "tecken": len(resultat.get("reply") or ""),
                "overlamnad": bool(resultat.get("overlamnad")),
            }
        if lage.get("status") == "failed" or status == 404:
            return {
                "utfall": "fel",
                "kod": lage.get("error_kod") or kod_ur_svar(status, lage),
                "sekunder": round(time.monotonic() - borjade, 2),
                "sag_ko": sag_ko,
            }
    return {"utfall": "tidsgrans", "sekunder": round(time.monotonic() - borjade, 2), "sag_ko": sag_ko}


def kor(bas: str, kund: str, besokare: int, fragor: int, *, samma_adress: bool, satt_adress: bool,
        vanta_s: float, mall: str) -> list[dict]:
    """Varje besökare ställer sina frågor i följd, och besökarna går samtidigt."""
    matningar: list[dict] = []
    las = threading.Lock()

    def en_besokare(b: int) -> None:
        session = str(uuid.uuid4())
        adress = adress_for(b, samma=samma_adress) if satt_adress else None
        for nr in range(1, fragor + 1):
            utfall = stall_fraga(bas, kund, session, mall.format(n=nr, b=b), adress, vanta_s)
            with las:
                matningar.append({"besokare": b, "nr": nr, **utfall})
                if utfall["utfall"] != "svar":
                    print(f"  besökare {b} fråga {nr}: {utfall['utfall']} {utfall.get('kod', '')}".rstrip())

    tradar = [threading.Thread(target=en_besokare, args=(b,), daemon=True) for b in range(besokare)]
    for trad in tradar:
        trad.start()
    for trad in tradar:
        trad.join()
    return sorted(matningar, key=lambda m: (m["besokare"], m["nr"]))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bas", required=True, help="Webbens adress, t.ex. http://localhost:3005")
    ap.add_argument("--kund", required=True, help="Kundens slug. Bara den lokala stacken eller en testkund.")
    ap.add_argument("--besokare", type=int, default=1)
    ap.add_argument("--fragor", type=int, default=3)
    ap.add_argument("--samma-adress", action="store_true", help="Alla besökare bakom samma adress.")
    ap.add_argument("--utan-adress", action="store_true", help="Sätt inte x-real-ip (mot en driftsatt miljö).")
    ap.add_argument("--vanta", type=float, default=VANTA_S, help="Sekunder att vänta på ett svar.")
    ap.add_argument("--fraga", default=FRAGA, help="Frågans mall. {n} är frågans nummer, {b} besökarens.")
    ap.add_argument("--ut", help="Fil att skriva mätningarna till (JSON).")
    args = ap.parse_args()

    bas = args.bas.rstrip("/")
    print(f"Prov mot {bas}, kund {args.kund}: {args.besokare} besökare, {args.fragor} frågor var.")
    borjade = time.monotonic()
    matningar = kor(
        bas, args.kund, args.besokare, args.fragor,
        samma_adress=args.samma_adress, satt_adress=not args.utan_adress, vanta_s=args.vanta, mall=args.fraga,
    )
    summa = {**sammanfatta(matningar), "provet_tog_s": round(time.monotonic() - borjade, 1)}
    print(json.dumps(summa, ensure_ascii=False, indent=2))
    if args.ut:
        ut = Path(args.ut)
        ut.parent.mkdir(parents=True, exist_ok=True)
        ut.write_text(
            json.dumps(
                {
                    "korning": {
                        "bas": bas, "kund": args.kund, "besokare": args.besokare, "fragor": args.fragor,
                        "samma_adress": args.samma_adress, "utan_adress": args.utan_adress, "vanta_s": args.vanta,
                        "nar": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                    },
                    "sammanfattning": summa,
                    "matningar": matningar,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"Mätningarna står i {ut}")
    return 0 if summa["godkant"] else 1


if __name__ == "__main__":
    sys.exit(main())
