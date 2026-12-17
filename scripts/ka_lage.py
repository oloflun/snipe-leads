#!/usr/bin/env python3
"""Vad som återstår i en miljö innan den kodande agenten, granskaren och hjälpens nya delar går.
Läser bara, ändrar ingenting.

    python scripts/ka_lage.py --env development
    python scripts/ka_lage.py --env main --utan-motparter --utan-databas

Skriptet samlar det som annars är ett dussin skript och tre tjänster:

1. Variablerna hos Railway på `api`, `web` och fångsttjänsten (`granskare`, `granskare-main`), och
   fångsttjänstens Dockerfile. Bara namn och ja eller nej; för en brytare på eller av (bara `1` och
   `true` är på, som i koden). Ingen hemlighet skrivs ut, inte heller dess längd.
2. Motparterna, med nycklarna som redan ligger på `api` (utan `--utan-motparter`): att
   `KA_KORAR_NYCKEL` läser körar-repots fyra arbetsflöden på `main` och det publika repot, och att
   `KA_RAILWAY_NYCKEL` läser projektet och är en nyckel för arbetsytan, inte en projektnyckel.
   Anropen går med samma rubriker som dirigenten använder och läser bara. Ett nej säger
   statuskoden eller skälet, aldrig svaret.
3. GitHubs miljöer `drift-development` och `drift-main` och deras grenregel (steg S3), med din
   egen inloggning i `gh`.
4. Migrationerna som inte är körda i miljöns databas (utan `--utan-databas`), som
   `railway_migrate.py` utan `--apply`, i en skrivskyddad transaktion.

Slutkod 0 när allt som påslagningen kräver finns, annars 1. Ordningen och vad varje rad betyder
står i DEPLOY.md, "Påslagningen, miljö för miljö".
"""
from __future__ import annotations

import argparse
import secrets
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

sys.path.insert(0, str(Path(__file__).resolve().parent))

MILJOER = ("development", "main")

#: Fångsttjänstens namn per miljö och dess avbild, som i `railway_granskare.py`.
FANGSTTJANST = {"development": "granskare", "main": "granskare-main"}
AVBILD = "railway/Dockerfile.granskare"

#: Motparternas sex variabler (`app/ka/motparter.py:MOTPARTERNAS_FALT`).
MOTPARTER = ("KA_KORAR_REPO", "KA_KORAR_NYCKEL", "KA_GITHUB_REPO", "KA_RAILWAY_PROJEKT",
             "KA_RAILWAY_NYCKEL", "KA_APPENS_URSPRUNG")
#: Körar-repots arbetsflöden (kontraktet).
KORAR_FLODEN = ("koda.yml", "granska.yml", "publicera.yml", "slaihop.yml")
#: Agentens migrationer, 211 till 227 (DEPLOY.md, påslagningens steg 0).
AGENTENS_MIGRATIONER = ("20261214100000", "20261215130000")


@dataclass(frozen=True)
class Rad:
    avsnitt: str
    namn: str
    lage: str
    ok: bool
    #: Krävs för påslagningen. En rad som inte krävs (brytarna, ingångarna) visas men fäller inget.
    kravs: bool = True


def pa(varde: str | None) -> bool:
    """Som backendens och webbens brytare: bara `1` och `true` är på."""
    return (varde or "").strip().lower() in ("1", "true")


def heltal_over_noll(varde: str | None) -> bool:
    try:
        return int((varde or "").strip()) > 0
    except ValueError:
        return False


def _finns(avsnitt: str, namn: str, vars_: Mapping[str, str], *, kravs: bool = True,
           kontroll: Callable[[str], bool] = bool, etikett: str | None = None) -> Rad:
    varde = vars_.get(namn) or ""
    ok = bool(varde.strip()) and kontroll(varde)
    return Rad(avsnitt, etikett or namn, "ja" if ok else "nej", ok, kravs)


def _brytare(avsnitt: str, namn: str, vars_: Mapping[str, str], *, etikett: str | None = None) -> Rad:
    """En brytare visas på eller av och fäller aldrig: påslagningen tar dem ett steg i taget."""
    pa_ = pa(vars_.get(namn))
    return Rad(avsnitt, etikett or namn, "på" if pa_ else "av", True, kravs=False)


def bedom_variabler(api: Mapping[str, str], web: Mapping[str, str], fangst: Mapping[str, str] | None,
                    fangstens_avbild: str | None) -> list[Rad]:
    """Ren funktion: raderna för variablerna hos Railway. Bär aldrig ett värde."""
    rader: list[Rad] = []
    a = "api, motparterna"
    rader += [_finns(a, n, api) for n in MOTPARTER]
    rader.append(_finns("api, dirigenten", "KA_POLL_SEKUNDER", api, kontroll=heltal_over_noll))
    rader += [_brytare("api, dirigenten", n, api)
              for n in ("KA_PA", "KA_SKUGGA", "KA_KRASCHRAPPORTER_PA", "KA_BARA_KRASCHRAPPORTER")]

    g = "api, granskaren"
    rader += [_finns(g, "GRANSKARE_URL", api), _finns(g, "GRANSKARE_NYCKEL", api), _brytare(g, "GRANSKARE_PA", api)]
    rader.append(_brytare("web", "GRANSKARE_PA", web))

    f = "fångsttjänsten"
    if fangst is None:
        rader.append(Rad(f, "tjänsten finns", "nej", False))
    else:
        rader.append(Rad(f, "tjänsten finns", "ja", True))
        ratt = fangstens_avbild == AVBILD
        rader.append(Rad(f, f"bygger {AVBILD}", "ja" if ratt else "nej", ratt))
        rader += [_finns(f, n, fangst) for n in ("GRANSKARE_VARD", "GRANSKARE_NYCKEL", "PORT")]
        rader.append(_brytare(f, "GRANSKARE_PA", fangst))
        hos_api, hos_fangst = api.get("GRANSKARE_NYCKEL") or "", fangst.get("GRANSKARE_NYCKEL") or ""
        lika = bool(hos_api) and bool(hos_fangst) and secrets.compare_digest(
            hos_api.encode("utf-8"), hos_fangst.encode("utf-8"))
        rader.append(Rad(f, "GRANSKARE_NYCKEL samma som api:s", "ja" if lika else "nej", lika))

    h = "hjälpen"
    rader.append(_finns(h, "HJALP_LAGESBILD_NYCKEL", api, kontroll=lambda v: len(v) >= 32,
                        etikett="HJALP_LAGESBILD_NYCKEL (api, minst 32 tecken)"))
    rader.append(_finns(h, "SNAJP_KEY_SNAJP_HJALP", web, etikett="SNAJP_KEY_SNAJP_HJALP (web)"))

    i = "ingångarna (eget beslut, utanför påslagningen)"
    rader.append(_brytare(i, "MEJLINGANG_PA", api))
    rader.append(_finns(i, "MEJLINGANG_BETRODDA", api, kravs=False))
    rader.append(_finns(i, "SNAJP_SUPPORTADRESS", api, kravs=False))
    rader.append(_brytare(i, "CHATT_HJALP_PA", web, etikett="CHATT_HJALP_PA (web)"))
    return rader


def bedom_migrationer(korda: set[str], planerade: list[str]) -> list[Rad]:
    """Ren funktion: en rad för agentens migrationer (versionerna i `AGENTENS_MIGRATIONER`) och en
    för andra som står okörda."""
    forsta, sista = AGENTENS_MIGRATIONER
    agentens = [v for v in planerade if forsta <= v[:14] <= sista]
    okorda = [v for v in planerade if v not in korda]
    agentens_okorda = [v for v in okorda if v in agentens]
    andra = [v for v in okorda if v not in agentens]
    rader = [Rad("databasen", f"migrationerna {forsta} till {sista} körda",
                 "ja" if not agentens_okorda else "nej: " + ", ".join(agentens_okorda), not agentens_okorda)]
    rader.append(Rad("databasen", "inga andra okörda migrationer",
                     "ja" if not andra else "nej: " + ", ".join(andra), not andra))
    return rader


def skriv(rader: list[Rad]) -> int:
    avsnitt = None
    for r in rader:
        if r.avsnitt != avsnitt:
            avsnitt = r.avsnitt
            print(f"\n{avsnitt}")
        print(f"  {r.namn:<44} {r.lage}")
    saknas = [r for r in rader if r.kravs and not r.ok]
    if saknas:
        print("\nÅterstår:")
        for r in saknas:
            print(f"  {r.avsnitt}: {r.namn}")
        return 1
    print("\nInget återstår av det påslagningen kräver. Brytarna slås på ett steg i taget (DEPLOY.md).")
    return 0


# -- Anropen, som läser ---------------------------------------------------------------------------


def _github_status(nyckel: str, vag: str) -> int | None:
    """Statuskoden för ett GET mot GitHubs API med dirigentens rubriker, eller None vid nätfel."""
    import httpx

    try:
        svar = httpx.get(f"https://api.github.com/{vag}", timeout=20,
                         headers={"Authorization": f"Bearer {nyckel}", "Accept": "application/vnd.github+json",
                                  "X-GitHub-Api-Version": "2022-11-28"})
    except httpx.HTTPError:
        return None
    return svar.status_code


#: Svaret när nyckeln läser projektet men är en projektnyckel: den är bunden till en miljö.
PROJEKTNYCKEL = ("nej, nyckeln är en projektnyckel som är bunden till en miljö: den kan inte skapa "
                 "förhandsmiljöer. Lägg en nyckel för arbetsytan")


def _railway_status(nyckel: str, projekt: str) -> str:
    """'ja' när nyckeln läser projektet och är en nyckel för kontot eller arbetsytan, annars skälet.
    Sorten avgörs som hos dirigenten (motparter.railways_rubriker): frågan som bara en projektnyckel
    svarar på. En projektnyckel läser projektet men är bunden till en miljö, och dirigenten skapar en
    miljö per ärende."""
    import httpx

    adress, ua = "https://backboard.railway.com/graphql/v2", "snajp-railway-client/1.0"
    try:
        sond = httpx.post(adress, timeout=20, headers={"Project-Access-Token": nyckel, "User-Agent": ua},
                          json={"query": "query{ projectToken{ projectId environmentId } }", "variables": {}})
        projektnyckel = False
        if sond.status_code == 200:
            try:
                data = sond.json()
            except ValueError:
                data = None
            if isinstance(data, dict):
                projektnyckel = bool((((data.get("data") or {}).get("projectToken")) or {}).get("projectId"))
        bar = {"Project-Access-Token": nyckel} if projektnyckel else {"Authorization": f"Bearer {nyckel}"}
        svar = httpx.post(adress, timeout=20, headers={**bar, "User-Agent": ua},
                          json={"query": "query($id:String!){ project(id:$id){ id } }", "variables": {"id": projekt}})
    except httpx.HTTPError:
        return "nej, nätfel"
    if svar.status_code != 200:
        return f"nej, HTTP {svar.status_code}"
    try:
        data = svar.json()
    except ValueError:
        return "nej, svaret var inte json"
    if data.get("errors") or not ((data.get("data") or {}).get("project") or {}).get("id"):
        return "nej, projektet gick inte att läsa"
    return PROJEKTNYCKEL if projektnyckel else "ja"


def motparternas_rader(api: Mapping[str, str]) -> list[Rad]:
    m = "motparterna (läser, med api:s nycklar)"
    korar, nyckel = (api.get("KA_KORAR_REPO") or "").strip(), (api.get("KA_KORAR_NYCKEL") or "").strip()
    publika = (api.get("KA_GITHUB_REPO") or "").strip()
    rader: list[Rad] = []
    if korar and nyckel:
        for flode in KORAR_FLODEN:
            kod = _github_status(nyckel, f"repos/{korar}/actions/workflows/{flode}")
            rader.append(Rad(m, f"körar-repots {flode} på main", "ja" if kod == 200 else f"nej, {kod or 'nätfel'}",
                             kod == 200))
    else:
        rader.append(Rad(m, "körar-repots arbetsflöden", "nej, KA_KORAR_REPO eller KA_KORAR_NYCKEL saknas", False))
    if publika and nyckel:
        kod = _github_status(nyckel, f"repos/{publika}")
        rader.append(Rad(m, "KA_KORAR_NYCKEL läser det publika repot", "ja" if kod == 200 else f"nej, {kod or 'nätfel'}",
                         kod == 200))
    projekt, rnyckel = (api.get("KA_RAILWAY_PROJEKT") or "").strip(), (api.get("KA_RAILWAY_NYCKEL") or "").strip()
    if projekt and rnyckel:
        lage = _railway_status(rnyckel, projekt)
        rader.append(Rad(m, "KA_RAILWAY_NYCKEL läser projektet", lage, lage == "ja"))
    else:
        rader.append(Rad(m, "KA_RAILWAY_NYCKEL läser projektet", "nej, variabeln saknas", False))
    return rader


def githubs_miljoer() -> list[Rad]:
    from ci_hemligheter_till_miljoer import MILJOER as GH_MILJOER
    from ci_hemligheter_till_miljoer import gh_kor, miljons_lage

    rader: list[Rad] = []
    for miljo, gren in GH_MILJOER.items():
        finns, regler = miljons_lage(gh_kor, miljo)
        ok = finns and regler == {gren}
        lage = "ja" if ok else ("nej, finns inte" if not finns else f"nej, tar inte bara emot {gren}")
        rader.append(Rad("GitHubs miljöer (S3)", f"{miljo} med bara grenen {gren}", lage, ok))
    return rader


def databasens_rader(env: str) -> list[Rad]:
    import psycopg2

    from railway_migrate import anslutning, planned

    planerade = [v for v, _ in planned()]
    try:
        conn = psycopg2.connect(anslutning(env), connect_timeout=20,
                                options="-c default_transaction_read_only=on")
    except Exception as fel:  # noqa: BLE001 - bara felets sort skrivs, aldrig adressen
        return [Rad("databasen", "anslutningen", f"nej, {type(fel).__name__}", False)]
    try:
        cur = conn.cursor()
        cur.execute("select to_regclass('supabase_migrations.schema_migrations') is not null")
        if not cur.fetchone()[0]:
            return bedom_migrationer(set(), planerade)
        cur.execute("select version from supabase_migrations.schema_migrations")
        return bedom_migrationer({r[0] for r in cur.fetchall()}, planerade)
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--env", required=True, choices=MILJOER)
    ap.add_argument("--utan-motparter", action="store_true", help="fråga inte GitHub och Railway med api:s nycklar")
    ap.add_argument("--utan-github", action="store_true", help="läs inte GitHubs miljöer med gh")
    ap.add_argument("--utan-databas", action="store_true", help="läs inte migrationerna i miljöns databas")
    args = ap.parse_args(argv)

    from railway import gql
    from railway_provision import envs_by_name, instance, read_vars, services_by_name, state

    projekt = state()
    miljo_id = envs_by_name(projekt).get(args.env)
    if not miljo_id:
        print(f"STOPP: miljön {args.env} finns inte i projektet.")
        return 1
    tjanster = services_by_name(projekt)

    def vars_for(namn: str) -> dict[str, str] | None:
        t = tjanster.get(namn)
        return read_vars(t["id"], miljo_id) if t and instance(t, miljo_id) else None

    api, web = vars_for("api"), vars_for("web")
    if api is None or web is None:
        print(f"STOPP: api eller web finns inte i miljön {args.env}.")
        return 1
    fangst_namn = FANGSTTJANST[args.env]
    fangst = vars_for(fangst_namn)
    avbild = None
    if fangst is not None:
        inst = gql("query($s:String!,$e:String!){ serviceInstance(serviceId:$s, environmentId:$e){ dockerfilePath } }",
                   {"s": tjanster[fangst_namn]["id"], "e": miljo_id})["serviceInstance"] or {}
        avbild = inst.get("dockerfilePath")

    print(f"Läget i {args.env} (bara namn och ja eller nej, inga värden)")
    rader = bedom_variabler(api, web, fangst, avbild)
    if not args.utan_motparter:
        rader += motparternas_rader(api)
    if not args.utan_github:
        rader += githubs_miljoer()
    if not args.utan_databas:
        rader += databasens_rader(args.env)
    del api, web, fangst
    return skriv(rader)


if __name__ == "__main__":
    sys.exit(main())
