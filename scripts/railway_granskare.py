#!/usr/bin/env python3
"""Sätt upp granskarens fångsttjänst hos Railway, en miljö i taget. Går att köra om.

    python scripts/railway_granskare.py --env development            # visa läget och planen, ändra inget
    python scripts/railway_granskare.py --env development --apply    # skapa och ställ in det som saknas

Att köra skriptet med `--apply` är Antons steg S5 (planen 2026-12-13). Skriptet slår
inte på något: brytaren `GRANSKARE_PA` sätts aldrig här, utan i påslagningen
(DEPLOY.md, "Påslagningen, miljö för miljö").

## Tjänsten

| Miljö       | Tjänst           | Gren        |
|-------------|------------------|-------------|
| development | `granskare`      | development |
| main        | `granskare-main` | main        |

En tjänst hos Railway finns bara i miljön den skapades i, samma mönster som
`migrera-main` i `railway_driftjobb.py`. Tjänsten bygger `railway/Dockerfile.granskare`
ur repo-roten och har ingen publik domän: bara `api` når den, över Railways interna nät.

## Ordningen

1. Tjänsten skapas tom (utan källa), så att inget byggs innan den är inställd.
2. Bygget ställs in: rotkatalog `/`, Dockerfilen, hälsokontrollen `/halsa` och
   bevakade sökvägar, så att en push som inte rör fångsten inte bygger om avbilden
   (Playwrights avbild, ett par GB).
3. Variablerna skrivs:
   - fångsttjänsten: `PORT` (8080, så att den interna adressen går att skriva),
     `GRANSKARE_VARD` (ursprunget i `api`:s `PUBLIK_BAS_URL`, som fångsten öppnar) och
     `GRANSKARE_NYCKEL`;
   - `api`: `GRANSKARE_NYCKEL` (samma värde) och `GRANSKARE_URL`
     (`http://<tjänstens interna namn>:8080`). En ändring i `api`:s variabler bygger om `api`.
   Nyckeln skapas här när ingen av tjänsterna har en, och läggs på båda. Har den ena en
   nyckel kopieras den till den andra. Värdet skrivs aldrig ut och sparas ingenstans
   utom hos Railway. Skiljer sig nycklarna åt ändras ingen av dem: skriptet säger det.
4. Regionen kopieras från `api` i samma miljö (EU, INV-DATA-006) innan repot kopplas.
   Kan regionen inte läsas kopplas repot inte, så att tjänsten aldrig byggs utanför EU.
5. Repot kopplas och grenens trigger skapas. Då byggs tjänsten.

Kontrollera efteråt: `python scripts/railway_region.py --env <miljön>`.
"""
from __future__ import annotations

import argparse
import secrets
import sys
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

from railway import gql  # noqa: E402
from railway_driftjobb import region, skillnad  # noqa: E402
from railway_provision import (  # noqa: E402
    PROJECT_ID, REPO, ensure_trigger, envs_by_name, instance, instance_update, read_vars,
    services_by_name, set_vars, state,
)

AVBILD = "railway/Dockerfile.granskare"
PORT = "8080"
HALSA = "/halsa"

TJANSTER: dict[str, dict[str, str]] = {
    "development": {"tjanst": "granskare", "gren": "development"},
    "main": {"tjanst": "granskare-main", "gren": "main"},
}

LAGE = """query($s:String!,$e:String!){ serviceInstance(serviceId:$s, environmentId:$e){
  dockerfilePath rootDirectory healthcheckPath watchPatterns
  domains { serviceDomains { domain } customDomains { domain } }
  source { repo } latestDeployment { status createdAt } } }"""


def onskat() -> dict:
    """Ren funktion: instansens inställningar för fångsttjänsten."""
    return {
        "rootDirectory": "/",
        "dockerfilePath": AVBILD,
        "healthcheckPath": HALSA,
        "watchPatterns": ["granskare/**", "railway/Dockerfile.granskare*"],
    }


def ursprung(adress: str | None) -> str | None:
    """Ren funktion: ursprunget (schema, värd och port) i en http- eller https-adress, annars None."""
    try:
        delar = urlsplit((adress or "").strip())
    except ValueError:
        return None
    if delar.scheme not in ("http", "https") or not delar.hostname or delar.username or delar.password:
        return None
    return f"{delar.scheme}://{delar.netloc}"


def intern_adress(privat_doman: str | None) -> str | None:
    """Ren funktion: `GRANSKARE_URL` för `api`, eller None när tjänsten saknar internt namn."""
    doman = (privat_doman or "").strip()
    return f"http://{doman}:{PORT}" if doman else None


def variabelplan(
    api: dict[str, str],
    granskaren: dict[str, str],
    privat_doman: str | None,
    ny_nyckel: Callable[[], str] = lambda: secrets.token_urlsafe(32),
) -> tuple[dict[str, str], dict[str, str], list[str]]:
    """Ren funktion: (variabler till fångsttjänsten, variabler till api, rader att visa).

    Raderna bär aldrig nyckelns värde. `GRANSKARE_PA` står aldrig i planen."""
    till_granskaren: dict[str, str] = {}
    till_api: dict[str, str] = {}
    rader: list[str] = []

    if granskaren.get("PORT") != PORT:
        till_granskaren["PORT"] = PORT

    # Samma ordning som backendens inställning läser namnen (config.py, publik_bas_url).
    bas = api.get("PUBLIK_BAS_URL") or api.get("PUBLIC_BASE_URL")
    vard = ursprung(bas)
    if vard is None:
        rader.append("STOPP: api saknar en giltig PUBLIK_BAS_URL, så GRANSKARE_VARD går inte att sätta.")
    elif granskaren.get("GRANSKARE_VARD") != vard:
        till_granskaren["GRANSKARE_VARD"] = vard
        rader.append(f"GRANSKARE_VARD blir {vard} (ursprunget i api:s PUBLIK_BAS_URL).")

    hos_api = api.get("GRANSKARE_NYCKEL") or ""
    hos_granskaren = granskaren.get("GRANSKARE_NYCKEL") or ""
    if not hos_api and not hos_granskaren:
        nyckel = ny_nyckel()
        till_api["GRANSKARE_NYCKEL"] = nyckel
        till_granskaren["GRANSKARE_NYCKEL"] = nyckel
        rader.append("GRANSKARE_NYCKEL skapas och läggs på båda tjänsterna (värdet visas inte).")
    elif not hos_granskaren:
        till_granskaren["GRANSKARE_NYCKEL"] = hos_api
        rader.append("GRANSKARE_NYCKEL kopieras från api till fångsttjänsten (värdet visas inte).")
    elif not hos_api:
        till_api["GRANSKARE_NYCKEL"] = hos_granskaren
        rader.append("GRANSKARE_NYCKEL kopieras från fångsttjänsten till api (värdet visas inte).")
    elif not secrets.compare_digest(hos_api, hos_granskaren):
        rader.append("STOPP: GRANSKARE_NYCKEL skiljer sig mellan api och fångsttjänsten. Ingen av dem ändras.")

    url = intern_adress(privat_doman)
    if url is None:
        rader.append("GRANSKARE_URL väntar: tjänsten har inget internt namn än. Kör skriptet igen efter första bygget.")
    elif api.get("GRANSKARE_URL") != url:
        till_api["GRANSKARE_URL"] = url
        rader.append(f"GRANSKARE_URL på api blir {url}.")

    return till_granskaren, till_api, rader


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", choices=sorted(TJANSTER), required=True, help="miljön")
    ap.add_argument("--apply", action="store_true", help="skapa och ställ in (annars visas bara planen)")
    args = ap.parse_args()
    val = TJANSTER[args.env]
    namn, gren = val["tjanst"], val["gren"]

    projekt = state()
    miljo_id = envs_by_name(projekt)[args.env]
    tjanster = services_by_name(projekt)
    api = tjanster.get("api")
    if not api or not instance(api, miljo_id):
        print(f"STOPP: tjänsten api finns inte i miljön {args.env}.")
        return 1
    tjanst = tjanster.get(namn)
    finns = bool(tjanst and instance(tjanst, miljo_id))
    print(f"\n{namn} ({args.env}, gren {gren})")
    if tjanst and not finns:
        print(f"  STOPP: tjänsten {namn} finns men inte i miljön {args.env}. Rör den inte härifrån.")
        return 1
    if not finns:
        print("  tjänsten saknas" + (": skapas" if args.apply else " (skulle skapas)"))
        if not args.apply:
            print("\nInget ändrat. Kör med --apply.")
            return 0
        tjanst = gql(
            "mutation($in: ServiceCreateInput!){ serviceCreate(input:$in){ id name } }",
            {"in": {"projectId": PROJECT_ID, "name": namn, "environmentId": miljo_id}},
        )["serviceCreate"]
        print(f"  skapad: {tjanst['name']}")
    sid = tjanst["id"]

    nu = gql(LAGE, {"s": sid, "e": miljo_id})["serviceInstance"] or {}
    andra = skillnad(nu, onskat())
    print("  inställningar: " + (", ".join(sorted(andra)) + (" skrivs" if args.apply else " (skulle skrivas)") if andra else "stämmer"))
    if andra and args.apply:
        instance_update(sid, miljo_id, **andra)

    domaner = (nu.get("domains") or {})
    publika = [d["domain"] for d in (domaner.get("serviceDomains") or []) + (domaner.get("customDomains") or [])]
    if publika:
        print(f"  VARNING: tjänsten har en publik domän ({', '.join(publika)}). Ta bort den: bara api ska nå fångsten.")

    api_vars = read_vars(api["id"], miljo_id)
    granskarens_vars = read_vars(sid, miljo_id)
    till_granskaren, till_api, rader = variabelplan(
        api_vars, granskarens_vars, granskarens_vars.get("RAILWAY_PRIVATE_DOMAIN")
    )
    for rad in rader:
        print(f"  {rad}")
    stopp = any(r.startswith("STOPP") for r in rader)
    print("  fångsttjänstens variabler: " + (", ".join(sorted(till_granskaren)) + (" skrivs" if args.apply else " (skulle skrivas)") if till_granskaren else "stämmer"))
    print("  api:s variabler: " + (", ".join(sorted(till_api)) + (" skrivs, och api byggs om" if args.apply else " (skulle skrivas, och api byggas om)") if till_api else "stämmer"))
    if args.apply:
        if till_granskaren:
            set_vars(sid, miljo_id, till_granskaren)
        if till_api:
            set_vars(api["id"], miljo_id, till_api)

    kopplad = bool((nu.get("source") or {}).get("repo")) or any(
        t["node"]["serviceId"] == sid and t["node"]["environmentId"] == miljo_id
        for t in projekt["deploymentTriggers"]["edges"]
    )
    print("  källa: " + ("kopplad" if kopplad else "kopplas" if args.apply else "(skulle kopplas)"))
    if args.apply:
        if not kopplad:
            if stopp:
                print("  källan kopplas inte förrän STOPP-raderna ovan är lösta.")
                return 1
            # Regionen sätts före första bygget, så att tjänsten aldrig startar utanför EU.
            reg = region(projekt, miljo_id)
            if not reg:
                print("  STOPP: api:s region gick inte att läsa. Källan kopplas inte, så att inget byggs utanför EU.")
                return 1
            instance_update(sid, miljo_id, multiRegionConfig=reg)
            print(f"  region: {', '.join(reg)}")
            gql(
                "mutation($id:String!,$in:ServiceConnectInput!){ serviceConnect(id:$id, input:$in){ id } }",
                {"id": sid, "in": {"repo": REPO, "branch": gren}},
            )
        ensure_trigger(state(), sid, miljo_id, gren)
        if not granskarens_vars.get("RAILWAY_PRIVATE_DOMAIN"):
            print("  Kör skriptet igen efter första bygget, så att api får GRANSKARE_URL.")

    senaste = (gql(LAGE, {"s": sid, "e": miljo_id})["serviceInstance"] or {}).get("latestDeployment") or {}
    if senaste:
        print(f"  senaste bygget: {senaste.get('status')} {str(senaste.get('createdAt'))[:16]}")
    print(f"\nKontrollera regionen: python scripts/railway_region.py --env {args.env}")
    if not args.apply:
        print("Inget ändrat. Kör med --apply.")
    return 1 if stopp else 0


if __name__ == "__main__":
    sys.exit(main())
