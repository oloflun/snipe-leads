#!/usr/bin/env python
"""Provet med kundlista i en riktig miljö (planen P10, 2026-12-05).

Planens ord: "en snäv provkörning i development ger kandidaterna. Hälften läggs
som kundlista hos testkunden via Admin, körningen görs om. Godkänt när inget
listat bolag finns bland leads, ringlistan, ej kvalificerade eller webbpoolen,
och de olistade finns där."

Två testkunder behövs, eftersom bolagen från den första körningen redan är
leads hos den som körde: de hade uteslutits i omkörningen oavsett kundlistan.

    1. Kör en snäv provkörning hos KÄLLKUNDEN (Kör Iris i gränssnittet).
    2. python scripts/prova_kundlista.py --env development --kalla-var X --kund-var Y
       Torrkörning: räknar bolagen ur källkundens körning och hur många som
       skulle läggas i listan. Skriver ingenting.
    3. Samma kommando med --apply: lägger vartannat bolag som kundlista
       (kalla='crm') hos TESTKUNDEN.
    4. Kör samma snäva körning hos testkunden (samma målgrupp, samma antal).
    5. Samma kommando med --kontrollera: jämför testkundens leads och listor
       mot de listade och de olistade bolagen.

`--kalla-var` och `--kund-var` är NAMNEN på två variabler i .env.deploy som bär
kundernas API-nycklar. Nycklarna läses därifrån och skrivs aldrig ut.

Skriptet skriver bara antal och utfall. Aldrig ett bolagsnamn, ett
organisationsnummer, en adress eller en nyckel: development är en spegel av
produktionen. Webbpoolen prövas inte här (den är gemensam för alla kunder och
går inte att knyta till en körning utifrån); den prövas av
snajp-support/tests/leads/test_isolering_kundlista.py.
"""

from __future__ import annotations

import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "snajp-support"))

TITEL = "Prov: befintliga kunder (P10)"


def bolagsnyckel(rad: dict) -> str:
    """Bolaget jämförbart mellan två kunder: numret när det finns, annars
    namnet utan bolagsform (samma regler som körningen, app/leads/upptagna.py)."""
    from app.leads import upptagna

    return upptagna.orgnr_nyckel(rad.get("orgnr")) or upptagna.nyckel(rad.get("company_name"))


def unika(rader: list[dict]) -> list[dict]:
    """En rad per bolag, i stabil ordning (efter nyckeln), så att samma hälft
    väljs i torrkörningen, vid --apply och vid --kontrollera."""
    sedda: dict[str, dict] = {}
    for rad in rader:
        if rad.get("company_name"):
            sedda.setdefault(bolagsnyckel(rad), rad)
    return [sedda[n] for n in sorted(sedda)]


def halften(rader: list[dict]) -> tuple[list[dict], list[dict]]:
    """(de som läggs i kundlistan, de som lämnas fria): vartannat bolag."""
    alla = unika(rader)
    return alla[0::2], alla[1::2]


def jamfor(listade: list[dict], fria: list[dict], utfall: dict[str, list[dict]]) -> dict:
    """Utfallet som antal. `utfall` är testkundens rader per plats (leads,
    listor). Godkänt när inget listat bolag finns någonstans och varje fritt
    bolag finns på någon plats."""
    from app.leads import upptagna

    listnycklar = upptagna.bolagsnycklar(listade)
    lackor = {
        plats: sum(1 for r in rader if upptagna.upptagen(listnycklar, r.get("company_name"), r.get("orgnr")))
        for plats, rader in utfall.items()
    }
    funna = upptagna.bolagsnycklar([r for rader in utfall.values() for r in rader])
    saknade = sum(1 for r in fria if not upptagna.upptagen(funna, r.get("company_name"), r.get("orgnr")))
    return {
        "listade": len(listade),
        "fria": len(fria),
        "lackor": lackor,
        "fria_som_saknas": saknade,
        "godkant": not any(lackor.values()) and saknade == 0,
    }


def _alla_prospekt(api) -> list[dict]:
    ut: list[dict] = []
    offset = 0
    while True:
        svar = api.get(f"/api/leads/prospects?limit=500&offset={offset}")
        ut.extend(svar.get("prospects") or [])
        if not svar.get("fler"):
            return ut
        offset = int(svar.get("nasta") or offset + 500)


def _listrader(api, *, utom_kundlistor: bool = True) -> list[dict]:
    ut: list[dict] = []
    for lista in api.get("/api/leads/listor").get("lists") or []:
        if utom_kundlistor and lista.get("kalla") == "crm":
            continue
        ut.extend(api.get(f"/api/leads/listor/{lista['id']}").get("items") or [])
    return ut


def main() -> None:
    from seed_demo import Api, deploy_env

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--env", required=True, choices=["development"],
                        help="bara development: provet läggs aldrig i produktionen")
    parser.add_argument("--kalla-var", required=True, help="variabeln i .env.deploy med källkundens nyckel")
    parser.add_argument("--kund-var", required=True, help="variabeln i .env.deploy med testkundens nyckel")
    lage = parser.add_mutually_exclusive_group()
    lage.add_argument("--apply", action="store_true", help="lägg hälften som kundlista hos testkunden")
    lage.add_argument("--kontrollera", action="store_true", help="jämför testkundens utfall efter omkörningen")
    args = parser.parse_args()

    store = deploy_env()
    bas = store.get(f"RAILWAY_{args.env.upper()}_API_URL")
    kalla_nyckel, kund_nyckel = store.get(args.kalla_var), store.get(args.kund_var)
    if not bas or not kalla_nyckel or not kund_nyckel:
        sys.exit("AVBRYTER: adressen eller någon av de två nycklarna saknas i .env.deploy.")
    if kalla_nyckel == kund_nyckel:
        sys.exit("AVBRYTER: källkunden och testkunden måste vara två olika kunder.")
    kalla = Api(bas, kalla_nyckel, skarpt=False)
    kund = Api(bas, kund_nyckel, skarpt=args.apply)

    # Källkundens bolag: leads och listrader (ringlistan och ej kvalificerade
    # ligger som leads respektive listor). Bara bolagsnivå läses.
    underlag = [{"company_name": r.get("company_name"), "orgnr": r.get("orgnr"), "website": r.get("website")}
                for r in (*_alla_prospekt(kalla), *_listrader(kalla))]
    listade, fria = halften(underlag)
    print(f"Källkunden: {len(listade) + len(fria)} bolag. I kundlistan: {len(listade)}. Fria: {len(fria)}.")
    if len(listade) < 2 or len(fria) < 2:
        sys.exit("AVBRYTER: för få bolag för ett prov. Kör en provkörning hos källkunden först.")

    if args.kontrollera:
        utfall = {"leads": _alla_prospekt(kund), "listor": _listrader(kund)}
        ut = jamfor(listade, fria, utfall)
        print(f"Testkunden: {len(utfall['leads'])} leads, {len(utfall['listor'])} listrader.")
        for plats, antal in ut["lackor"].items():
            print(f"  Bolag ur kundlistan bland {plats}: {antal}")
        print(f"  Fria bolag som saknas hos testkunden: {ut['fria_som_saknas']} av {ut['fria']}")
        print("GODKÄNT" if ut["godkant"] else "UNDERKÄNT")
        sys.exit(0 if ut["godkant"] else 1)

    befintliga = [l for l in kund.get("/api/leads/listor").get("lists") or [] if l.get("titel") == TITEL]
    if befintliga:
        sys.exit("AVBRYTER: testkunden har redan provets kundlista. Radera den i Listor och kör om.")
    rader = [{k: v for k, v in rad.items() if v} for rad in listade]
    kund.skriv("POST", "/api/leads/import", {"titel": TITEL, "kalla": "crm", "rader": rader},
               f"lägger {len(rader)} bolag som kundlista hos testkunden")
    if not args.apply:
        print("Torrkörning: ingenting skrevs. Kör med --apply för att lägga listan.")
    else:
        print("Kör nu samma snäva körning hos testkunden, och sedan skriptet med --kontrollera.")


if __name__ == "__main__":
    main()
