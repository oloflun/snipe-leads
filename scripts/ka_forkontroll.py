#!/usr/bin/env python3
"""Förkontrollen: vad som återstår innan den autonoma supportagenten kan slås på i en miljö, och
vad som är nästa steg. Läser bara och ändrar ingenting, någonstans.

    python scripts/ka_forkontroll.py --env development
    python scripts/ka_forkontroll.py --env development --korar-repo <ägare>/<namn>
    python scripts/ka_forkontroll.py --env main --databas

Sex kontroller. Varje rad är KLART, SAKNAS eller GÅR INTE ATT LÄSA (med skälet), med ägarens steg
(S1 till S8 i planen 2026-12-13, eller påslagningens steg i DEPLOY.md) och det exakta nästa
kommandot eller klicket:

(a) Byggets kod finns i miljöns gren hos GitHub (din inloggning i gh, bara GET).
(b) Migrationerna 211 till 227 är körda i miljöns databas. Läses genom api:s smala läsväg
    `GET /api/drift/schema` med api:s egen `SCHEMA_LASNYCKEL`, utan databas och utan lösenord. Med
    `--databas` läses liggaren i stället direkt, i en skrivskyddad transaktion (som
    `railway_migrate.py` utan `--apply`).
(c) Variablerna på `api`, `web` och fångsttjänsten, grupperade efter påslagningens steg i DEPLOY.md
    ("Påslagningen, miljö för miljö"), hjälpen och lägesbilden, och ingångarna: vilka som är satta,
    vilka som saknas för nästa steg och vilka brytare som är på. Med api:s nycklar prövas också att
    `KA_KORAR_NYCKEL` läser körar-repots arbetsflöden och det publika repot och att
    `KA_RAILWAY_NYCKEL` läser projektet, som `ka_lage.py` gör (utan `--utan-motparter`).
(d) Körar-repot (namnet ur `KA_KORAR_REPO` på api eller `--korar-repo`): att det finns, att
    arbetsflödena ligger på huvudgrenen, att miljöerna `ka-agent` och `publika-repot` finns med sina
    hemligheters namn och bara grenen `main`, eller att reserven gäller (hemligheterna på reponivå).
(e) Det publika repot: miljöerna `drift-development` och `drift-main` med sin gren, hemligheterna i
    dem (som `ci_hemligheter_till_miljoer.py` fördelar dem), och skyddet på `development`.
(f) Miljöns api svarar på `/health/ready`.

Inget värde skrivs ut: bara namn, "satt" eller "saknas", och för en nyckel med längdkrav om längden
räcker. Hemligheterna läses inne i skriptet (Railways variabler, `.env.deploy` genom
`railway.py`) och lämnar det aldrig, inte heller som längd. En källa som inte går att nå (ingen
`.env.deploy`, gh inte inloggad, körar-repot finns inte än) står på sin rad, och skriptet går vidare.

Sist kommer "Det här återstår, i ordning", en lista som går att följa utan att läsa koden.

Slutkod 0 när miljön är redo för påslagningens första steg, granskaren (steg 1 i DEPLOY.md): byggets
kod ligger i grenen, migrationerna är körda, api svarar och GitHubs driftmiljö för grenen finns med sin
grenregel. Annars 1. Allt annat visas men fäller inte slutkoden: det hör till senare steg.
"""
from __future__ import annotations

import argparse
import json
import secrets
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ci_hemligheter_till_miljoer as cih  # noqa: E402
import ka_lage as kl  # noqa: E402
from railway_hemlighet import ANDRA_VAGAR, VARIABLER  # noqa: E402
from releasens_migrationer import repots_versioner  # noqa: E402

MILJOER = ("development", "main")
REPO = cih.REPO

KLART, SAKNAS, OLAST = "KLART", "SAKNAS", "GÅR INTE ATT LÄSA"

#: Filer som bara finns när byggets kod finns i grenen: sista agentmigrationen, köraren mot
#: GitHub Actions och fångsttjänstens avbild. (`motparter.py` fanns före bygget och duger inte.)
MARKORER = ("db/migrations/20261215130000_227_ka_varv_slutkontroll.sql",
            "snajp-support/app/ka/korare.py", kl.AVBILD)

#: Körar-repots miljöer och den hemlighet var och en bär (körar-repots README, "Antons steg hos GitHub").
KORAR_MILJOER = {"ka-agent": "ANTHROPIC_API_KEY", "publika-repot": "PUBLIKA_REPOT_NYCKEL"}
KORAR_GREN = "main"

#: Skyddet på `development` (DEPLOY.md, S3 steg 4).
SKYDDETS_REGLER = ("deletion", "non_fast_forward", "pull_request", "required_status_checks")
SKYDDETS_KONTROLLER = ("Verify", "säkerhets- och AI-frågan besvarad")

#: Brytarna per tjänst. Bara `1` och `true` är på (`ka_lage.pa`).
BRYTARE_API = ("KA_PA", "KA_SKUGGA", "KA_KRASCHRAPPORTER_PA", "KA_BARA_KRASCHRAPPORTER", "GRANSKARE_PA",
               "KA_BACKEND_PA", "KA_MASKNING_PA", "KA_KUNSKAP_PA", "KA_MAIN_PA", "KA_MANNISKANS_VAG_PA",
               "PROAKTIVA_PA", "HJALP_LAGESBILD_UTOKAD", "MEJLINGANG_PA")
BRYTARE_WEB = ("GRANSKARE_PA", "CHATT_HJALP_PA", "NEXT_PUBLIC_KA_PA")


# -- Raderna ---------------------------------------------------------------------------------------


@dataclass
class Kontroll:
    kod: str
    rubrik: str
    utfall: str
    skal: str = ""
    #: Ägarens steg: S1 till S8 i planen, eller påslagningens steg i DEPLOY.md.
    steg: str = ""
    #: Det exakta nästa kommandot eller klicket.
    nasta: str = ""
    #: En mening på vanlig svenska för listan "Det här återstår".
    atgard: str = ""
    ordning: int = 99
    #: Krävs för påslagningens första steg; fäller slutkoden när raden inte är KLART.
    blockerar: bool = False
    detaljer: list[str] = field(default_factory=list)


class Olast(Exception):
    """En källa gick inte att läsa. Texten är skälet och bär aldrig ett värde."""


@dataclass
class RailwayLage:
    api: dict[str, str] | None
    web: dict[str, str] | None
    fangst: dict[str, str] | None
    fangst_namn: str
    avbild: str | None
    api_url: str | None


def _forsta_rad(text: object, langd: int = 200) -> str:
    rad = str(text or "").strip().splitlines()
    return rad[0][:langd] if rad else ""


# -- Källorna (ersätts i proven) -------------------------------------------------------------------


class Kallor:
    """Allt skriptet läser utåt. Varje metod läser bara. Proven ersätter hela klassen."""

    def gh(self, args: list[str]) -> tuple[int, str, str]:
        return cih.gh_kor(args)

    def git(self, *args: str) -> tuple[int, str]:
        from verify_railway import _git

        return _git(*args)

    def http(self, url: str) -> tuple[int, str]:
        from verify_railway import http

        return http(url)

    def schema(self, bas: str, nyckel: str) -> set[str]:
        from releasens_migrationer import hamta

        return hamta(bas, nyckel)

    def databas(self, env: str) -> list[kl.Rad]:
        return kl.databasens_rader(env)

    def motparter(self, api: Mapping[str, str]) -> list[kl.Rad]:
        return kl.motparternas_rader(api)

    def env_deploy_finns(self) -> bool:
        from railway import env_deploy

        return env_deploy().exists()

    def env_url(self, env: str) -> str | None:
        from railway_provision import env_read

        return (env_read().get(f"RAILWAY_{env.upper()}_API_URL") or "").strip() or None

    def railway(self, env: str) -> RailwayLage:
        from railway import gql
        from railway_provision import envs_by_name, instance, read_vars, services_by_name, state

        projekt = state()
        miljo_id = envs_by_name(projekt).get(env)
        if not miljo_id:
            raise Olast(f"miljön {env} finns inte i Railway-projektet")
        tjanster = services_by_name(projekt)

        def inst(namn: str) -> dict | None:
            t = tjanster.get(namn)
            return instance(t, miljo_id) if t else None

        def vars_for(namn: str) -> dict[str, str] | None:
            return read_vars(tjanster[namn]["id"], miljo_id) if inst(namn) else None

        domaner = ((inst("api") or {}).get("domains") or {}).get("serviceDomains") or []
        fangst_namn = kl.FANGSTTJANST[env]
        avbild = None
        if inst(fangst_namn):
            svar = gql("query($s:String!,$e:String!){ serviceInstance(serviceId:$s, environmentId:$e)"
                       "{ dockerfilePath } }", {"s": tjanster[fangst_namn]["id"], "e": miljo_id})
            avbild = (svar.get("serviceInstance") or {}).get("dockerfilePath")
        return RailwayLage(api=vars_for("api"), web=vars_for("web"), fangst=vars_for(fangst_namn),
                           fangst_namn=fangst_namn, avbild=avbild,
                           api_url=f"https://{domaner[0]['domain']}" if domaner else None)


def _json(kod: int, ut: str):
    return cih._json(kod, ut)


def _saknas_hos_github(fel: str) -> bool:
    return "404" in fel or "Not Found" in fel


# -- Värdena: bara namn, satt eller saknas ---------------------------------------------------------


def beskriv(vars_: Mapping[str, str] | None, namn: str) -> tuple[bool, str]:
    """(ok, text) för en variabel. Texten är "satt", "saknas" eller "satt, men <vad som är fel>", och
    bär aldrig värdet eller dess längd. Formen prövas som `railway_hemlighet.py` prövar den."""
    varde = ((vars_ or {}).get(namn) or "").strip()
    if not varde:
        return False, "saknas"
    if namn == "HJALP_LAGESBILD_NYCKEL":
        return (True, "satt, längden räcker") if len(varde) >= 32 else (False, "satt, för kort (minst 32 tecken)")
    variabel = VARIABLER.get(namn)
    fel = variabel.kontroll(varde) if variabel else None
    return (False, f"satt, men {fel}") if fel else (True, "satt")


def _rad(tjanst: str, namn: str, vars_: Mapping[str, str] | None) -> tuple[bool, str]:
    ok, text = beskriv(vars_, namn)
    return ok, f"{tjanst}: {namn} {text}"


def _brytare(vars_: Mapping[str, str] | None, namn: str) -> bool:
    return kl.pa((vars_ or {}).get(namn))


def _satt_kommando(namn: str, env: str) -> str:
    """Kommandot som sätter variabeln utan att värdet syns."""
    if namn in ANDRA_VAGAR:
        return ANDRA_VAGAR[namn].replace("<miljön>", env)
    variabel = VARIABLER.get(namn)
    if variabel is None:
        return f"Railway, miljön {env}, tjänsten api, Variables: {namn}"
    tillagg = " --varde <värde>" if variabel.sort == "oppen" and not variabel.givet else ""
    return f"python scripts/railway_hemlighet.py --namn {namn} --env {env}{tillagg} --apply"


# -- (a) byggets kod i grenen ----------------------------------------------------------------------


def kontroll_a(env: str, k: Kallor, gh_skal: str | None) -> Kontroll:
    gren = env
    rubrik = f"Byggets kod finns i grenen {gren} hos GitHub"
    steg = "S3 steg 3, ihopslagningen" if env == "development" else "releasen development till main (S8)"
    if gh_skal:
        return Kontroll("a", rubrik, OLAST, gh_skal, steg, "gh auth login", "Logga in i gh", 30, True)
    saknade = []
    for vag in MARKORER:
        kod, _, fel = k.gh(["api", f"repos/{REPO}/contents/{vag}?ref={gren}", "--jq", ".sha"])
        if kod != 0:
            if not _saknas_hos_github(fel):
                return Kontroll("a", rubrik, OLAST, f"GitHub svarade inte: {_forsta_rad(fel)}", steg,
                                "gh auth status", "Se att gh når GitHub", 30, True)
            saknade.append(vag)
    detaljer = [f"{vag}: {'saknas' if vag in saknade else 'finns'} i {gren}" for vag in MARKORER]

    kod, sha = k.git("rev-parse", "HEAD")
    kod2, lokal = k.git("rev-parse", "--abbrev-ref", "HEAD")
    lokal = lokal.strip() if kod2 == 0 else ""
    inne = None
    skal_sha = ""
    if kod == 0 and sha.strip():
        sha = sha.strip()
        kod, ut, fel = k.gh(["api", f"repos/{REPO}/compare/{gren}...{sha}", "--jq",
                             "{status: .status, ahead: .ahead_by}"])
        data = _json(kod, ut)
        if isinstance(data, dict):
            inne = data.get("status") in ("identical", "behind")
            if not inne:
                skal_sha = f"{data.get('ahead')} commits i den lokala grenen saknas i {gren}"
            detaljer.append(f"den lokala grenens commit {sha[:8]}: "
                            + ("finns i " + gren if inne else skal_sha))
        elif _saknas_hos_github(fel) or "No common ancestor" in fel:
            inne = False
            skal_sha = f"den lokala grenens senaste commit {sha[:8]} finns inte hos GitHub (inte pushad)"
            detaljer.append(skal_sha)
        else:
            detaljer.append(f"den lokala grenens commit {sha[:8]} gick inte att jämföra ({_forsta_rad(fel, 120)})")
    pr = ""
    if lokal and lokal not in ("HEAD", gren):
        kod, ut, _ = k.gh(["pr", "list", "--repo", REPO, "--head", lokal, "--base", gren,
                           "--state", "open", "--json", "number"])
        lista = _json(kod, ut)
        if isinstance(lista, list) and lista:
            pr = f"#{lista[0].get('number')}"
            detaljer.append(f"ändringsbegäran {pr} från {lokal} till {gren} är öppen")

    # Markörfilerna avgör. Den lokala grenens commit fäller bara medan en ändringsbegäran från
    # den står öppen: efter en ihopslagning med squash eller rebase finns commiten aldrig i grenen.
    if not saknade and (inne is not False or not pr):
        if inne is False:
            detaljer.append("den lokala grenens commit finns inte i grenen och ingen ändringsbegäran står öppen: "
                            "väntat efter en ihopslagning med squash, annars är lokalt arbete inte pushat")
        return Kontroll("a", rubrik, KLART, steg=steg, ordning=30, blockerar=True, detaljer=detaljer)
    skal = "; ".join(filter(None, [f"{len(saknade)} av byggets filer saknas i {gren}" if saknade else "", skal_sha]))
    if env == "main":
        nasta = ("Release-PR:en development till main, som du slår ihop (code owner), efter att "
                 "migrationerna gått i development")
    elif skal_sha.endswith("(inte pushad)"):
        nasta = (f"git push origin {lokal or '<grenen>'}, och slå sedan ihop ändringsbegäran "
                 f"{pr or 'till development'} i GitHub (Merge pull request)")
    else:
        nasta = f"Slå ihop ändringsbegäran {pr or 'från byggets gren'} till {gren} i GitHub (Merge pull request)"
    return Kontroll("a", rubrik, SAKNAS, skal, steg, nasta,
                    "Slå ihop byggets kod till grenen, efter miljöerna och migrationerna", 30, True, detaljer)


# -- (b) migrationerna -----------------------------------------------------------------------------


def kontroll_b(env: str, k: Kallor, lage: RailwayLage | None, api_url: str | None, databas: bool) -> Kontroll:
    forsta, sista = kl.AGENTENS_MIGRATIONER
    rubrik = f"Migrationerna 211 till 227 ({forsta} till {sista}) är körda i databasen i {env}"
    steg = "påslagningens steg 0, före ihopslagningen"
    if env == "development":
        nasta = ("Från grenens utcheckning: python scripts/railway_migrate.py --env development "
                 "(torrkörning), sedan python scripts/railway_migrate.py --env development --apply")
    else:
        nasta = ("migrera.yml kör dem när release-PR:en slås ihop: kontrollen 'releasens migrationer' och "
                 "jobbet 'kör migrationerna' ska vara gröna")
    planerade = sorted(repots_versioner())

    if databas:
        try:
            rader = k.databas(env)
        except (Exception, SystemExit) as fel:  # noqa: BLE001 - bara felets sort, aldrig adressen
            return Kontroll("b", rubrik, OLAST, f"databasen gick inte att läsa ({type(fel).__name__})", steg,
                            f"python scripts/railway_migrate.py --env {env}",
                            "Se att databasen går att nå från den här datorn", 20, True)
    else:
        nyckel = ((lage.api if lage else None) or {}).get("SCHEMA_LASNYCKEL", "").strip()
        if not (nyckel and api_url):
            skal = ("api:s adress gick inte att läsa" if not api_url
                    else "Railway gick inte att läsa, så api:s SCHEMA_LASNYCKEL är okänd" if lage is None
                    else "SCHEMA_LASNYCKEL är inte satt på api, så schemavägen är stängd")
            return Kontroll("b", rubrik, OLAST, skal, steg,
                            f"python scripts/ka_forkontroll.py --env {env} --databas (liggaren i en "
                            f"skrivskyddad transaktion), eller python scripts/railway_migrate.py --env {env}",
                            "Läs liggaren med --databas", 20, True)
        try:
            korda = k.schema(api_url, nyckel)
        except RuntimeError as fel:
            return Kontroll("b", rubrik, OLAST, str(fel).replace(api_url.rstrip("/"), "api"), steg,
                            f"python scripts/ka_forkontroll.py --env {env} --databas",
                            "Läs liggaren med --databas", 20, True)
        rader = kl.bedom_migrationer(korda, planerade)

    from verify_railway import _lista

    fallna = [r for r in rader if not r.ok]
    detaljer = [f"{r.namn}: {_lista(r.lage.removeprefix('nej: ').split(', ')) if not r.ok else 'ja'}" for r in rader]
    if not fallna:
        return Kontroll("b", rubrik, KLART, steg=steg, ordning=20, blockerar=True, detaljer=detaljer)
    return Kontroll("b", rubrik, SAKNAS, "okörda migrationer", steg, nasta,
                    "Kör migrationerna i miljöns databas", 20, True, detaljer)


# -- (c) variablerna -------------------------------------------------------------------------------


def kontroller_c(env: str, k: Kallor, lage: RailwayLage, motparter: bool) -> list[Kontroll]:
    api, web, fangst = lage.api or {}, lage.web or {}, lage.fangst
    ut: list[Kontroll] = []

    # Steg 1, granskaren (S5).
    rader = [_rad("api", "GRANSKARE_URL", api), _rad("api", "GRANSKARE_NYCKEL", api)]
    if fangst is None:
        rader.append((False, f"fångsttjänsten {lage.fangst_namn}: finns inte i miljön"))
    else:
        rader.append((True, f"fångsttjänsten {lage.fangst_namn}: finns"))
        ratt = lage.avbild == kl.AVBILD
        rader.append((ratt, f"fångsttjänsten bygger {kl.AVBILD}: {'ja' if ratt else 'nej'}"))
        rader += [_rad(lage.fangst_namn, n, fangst) for n in ("GRANSKARE_VARD", "GRANSKARE_NYCKEL", "PORT")]
        a, f = (api.get("GRANSKARE_NYCKEL") or ""), (fangst.get("GRANSKARE_NYCKEL") or "")
        lika = bool(a) and bool(f) and secrets.compare_digest(a.encode("utf-8"), f.encode("utf-8"))
        del a, f
        rader.append((lika, f"GRANSKARE_NYCKEL samma på api och {lage.fangst_namn}: {'ja' if lika else 'nej'}"))
    brytare = (f"brytaren GRANSKARE_PA: api {'på' if _brytare(api, 'GRANSKARE_PA') else 'av'}, web "
               f"{'på' if _brytare(web, 'GRANSKARE_PA') else 'av'}, {lage.fangst_namn} "
               f"{'på' if _brytare(fangst, 'GRANSKARE_PA') else 'av'}")
    ok = all(o for o, _ in rader)
    ut.append(Kontroll(
        "c", "Steg 1, granskaren: fångsttjänsten och api:s variabler", KLART if ok else SAKNAS,
        "" if ok else "fångsttjänsten eller en av dess variabler saknas", "S5",
        f"python scripts/railway_granskare.py --env {env} --apply (två gånger: GRANSKARE_URL går att skriva "
        f"först när tjänsten byggts), sedan python scripts/railway_region.py --env {env}",
        "Sätt upp granskarens fångsttjänst", 50, False, [t for _, t in rader] + [brytare]))

    # Hjälpen och lägesbilden (S4).
    rader = [_rad("api", "HJALP_LAGESBILD_NYCKEL", api), _rad("web", "SNAJP_KEY_SNAJP_HJALP", web)]
    ok = all(o for o, _ in rader)
    saknade = [n for (o, _), n in zip(rader, ("HJALP_LAGESBILD_NYCKEL", "SNAJP_KEY_SNAJP_HJALP")) if not o]
    nasta = "; ".join("python scripts/snajps_egna_kunder.py web --env main --apply"
                      if n == "SNAJP_KEY_SNAJP_HJALP" and env == "main" else _satt_kommando(n, env) for n in saknade)
    ut.append(Kontroll(
        "c", "Hjälpen och lägesbilden: nycklarna", KLART if ok else SAKNAS,
        "" if ok else "en av hjälpens nycklar saknas eller är för kort", "S4", nasta,
        "Sätt hjälpens nycklar", 60, False,
        [t for _, t in rader] + [f"brytaren HJALP_LAGESBILD_UTOKAD: {'på' if _brytare(api, 'HJALP_LAGESBILD_UTOKAD') else 'av'}"]))

    # Steg 2, motparterna och dirigenten (S2, S6).
    rader = [_rad("api", n, api) for n in kl.MOTPARTER]
    saknade = [n for (o, _), n in zip(rader, kl.MOTPARTER) if not o]
    forst = saknade[0] if saknade else None
    if forst is None and motparter:
        try:
            for r in k.motparter(api):
                rader.append((r.ok, f"{r.namn}: {r.lage}"))
        except Exception as fel:  # noqa: BLE001
            rader.append((False, f"motparternas läsprov gick inte att köra ({type(fel).__name__})"))
    ok = all(o for o, _ in rader)
    if forst:
        nasta = "; ".join(_satt_kommando(n, env) for n in saknade)
        if "KA_KORAR_NYCKEL" in saknade or "KA_RAILWAY_NYCKEL" in saknade:
            nasta += (". KA_KORAR_NYCKEL är en finkornig personlig nyckel hos GitHub (en apps nyckel går ut efter "
                      "en timme), och KA_RAILWAY_NYCKEL är en nyckel för arbetsytan hos Railway (en projektnyckel "
                      "kan inte skapa förhandsmiljöer). Rättigheterna står i DEPLOY.md under Nycklarnas sort")
    elif not ok:
        nasta = (f"Läs raden som föll: en nyckel som svarar 401, 403 eller 404 byts med "
                 f"python scripts/railway_hemlighet.py --namn <namnet> --env {env} --apply --byt")
    else:
        nasta = ""
    ut.append(Kontroll(
        "c", "Steg 2, motparterna: de sex variablerna dirigenten kräver", KLART if ok else SAKNAS,
        "" if ok else ("en av motparternas variabler saknas eller är felformad" if forst
                       else "en nyckel läser inte det den ska"),
        "S2 (KA_KORAR_NYCKEL), S6 (KA_RAILWAY_NYCKEL)", nasta,
        "Sätt motparternas sex variabler på api", 70, False, [t for _, t in rader]))

    # Steg 4 och 5, kundernas ärenden: förhandsvisningen på web.
    rader = [_rad("web", "NEXT_PUBLIC_KA_FORHANDS_MONSTER", web)]
    ok = rader[0][0]
    ut.append(Kontroll(
        "c", "Steg 4 och 5, kundernas ärenden: förhandsvisningen på web", KLART if ok else SAKNAS,
        "" if ok else "förhandsmiljöernas mönster saknas på web", "S6",
        f"Railway, miljön {env}, tjänsten web, Variables: NEXT_PUBLIC_KA_FORHANDS_MONSTER (byggs in vid bygget, "
        "så web byggs om); kontrollera mönstret mot Railways faktiska adressform först",
        "Sätt förhandsvisningens mönster på web", 95, False,
        [t for _, t in rader] + [f"brytaren NEXT_PUBLIC_KA_PA: {'på' if _brytare(web, 'NEXT_PUBLIC_KA_PA') else 'av'}"]))

    # Ingångarna (S7).
    rader = [_rad("api", "MEJLINGANG_BETRODDA", api), _rad("api", "SNAJP_SUPPORTADRESS", api)]
    ok = all(o for o, _ in rader)
    ut.append(Kontroll(
        "c", "Ingångarna: mejlvägen och chatten", KLART if ok else SAKNAS,
        "" if ok else "mejlvägens inställningar saknas", "S7",
        f"Railway, miljön {env}, tjänsten api, Variables: MEJLINGANG_BETRODDA (servern som skriver "
        "Authentication-Results i Snajps inkorg) och SNAJP_SUPPORTADRESS"
        + (". I development: koppla först en egen testbrevlåda under kunden snajp" if env == "development" else ""),
        "Ställ in mejlingången", 90, False,
        [t for _, t in rader] + [f"brytaren MEJLINGANG_PA: {'på' if _brytare(api, 'MEJLINGANG_PA') else 'av'}",
                                 f"brytaren CHATT_HJALP_PA (web): {'på' if _brytare(web, 'CHATT_HJALP_PA') else 'av'}"]))

    ut.append(kontroll_brytare(env, lage, all(beskriv(api, n)[0] for n in kl.MOTPARTER)))
    return ut


def kontroll_brytare(env: str, lage: RailwayLage, motparter_satta: bool) -> Kontroll:
    """Vilka brytare som är på, och en halv påslagning: en brytare på utan det den kräver."""
    api, web, fangst = lage.api or {}, lage.web or {}, lage.fangst or {}
    pa = [f"api {n}" for n in BRYTARE_API if _brytare(api, n)]
    pa += [f"web {n}" for n in BRYTARE_WEB if _brytare(web, n)]
    pa += [f"{lage.fangst_namn} GRANSKARE_PA"] if _brytare(fangst, "GRANSKARE_PA") else []
    poll = kl.heltal_over_noll(api.get("KA_POLL_SEKUNDER"))
    detaljer = [f"på: {', '.join(pa) or 'inga'}",
                f"KA_POLL_SEKUNDER ett heltal över noll: {'ja' if poll else 'nej'} (sätts med brytarna i steg 2)"]
    halva: list[str] = []
    if _brytare(api, "KA_PA") and not (poll and motparter_satta):
        halva.append("KA_PA är på men KA_POLL_SEKUNDER eller en motparts variabel saknas: dirigenten startar inte")
    granskare = {_brytare(api, "GRANSKARE_PA"), _brytare(web, "GRANSKARE_PA"), _brytare(fangst, "GRANSKARE_PA")}
    if granskare == {True, False}:
        halva.append("GRANSKARE_PA är på i en tjänst men inte i alla tre (api, web, fångsttjänsten)")
    if _brytare(api, "PROAKTIVA_PA") and not _brytare(api, "GRANSKARE_PA"):
        halva.append("PROAKTIVA_PA är på men GRANSKARE_PA är av: de proaktiva kontrollerna startar inte")
    if _brytare(api, "HJALP_LAGESBILD_UTOKAD") and not beskriv(api, "HJALP_LAGESBILD_NYCKEL")[0]:
        halva.append("HJALP_LAGESBILD_UTOKAD är på men HJALP_LAGESBILD_NYCKEL saknas eller är för kort")
    if _brytare(api, "MEJLINGANG_PA") and not beskriv(api, "MEJLINGANG_BETRODDA")[0]:
        halva.append("MEJLINGANG_PA är på men MEJLINGANG_BETRODDA saknas: inget mejl går till hjälpen")
    if not halva:
        return Kontroll("c", "Brytarna", KLART, steg="S8", ordning=5, detaljer=detaljer)
    return Kontroll("c", "Brytarna: en halv påslagning", SAKNAS, "; ".join(halva), "S8",
                    f"Slå av brytaren eller sätt det den kräver, i Railway, miljön {env} (DEPLOY.md, påslagningen)",
                    "Rätta den halva påslagningen", 5, False, detaljer)


# -- (d) körar-repot -------------------------------------------------------------------------------


def kontroll_d(env: str, k: Kallor, gh_skal: str | None, korar: str | None, varifran: str,
               katalog: str | None) -> Kontroll:
    rubrik = "Körar-repot: arbetsflödena, miljöerna ka-agent och publika-repot och deras hemligheter"
    steg = "S1 (ANTHROPIC_API_KEY), S2 (PUBLIKA_REPOT_NYCKEL)"
    if not korar:
        return Kontroll("d", rubrik, OLAST, f"namnet saknas: {varifran}", steg,
                        f"python scripts/ka_forkontroll.py --env {env} --korar-repo <ägare>/<namn>",
                        "Ge körar-repots namn", 65)
    if gh_skal:
        return Kontroll("d", rubrik, OLAST, gh_skal, steg, "gh auth login", "Logga in i gh", 65)
    kod, ut, fel = k.gh(["api", f"repos/{korar}", "--jq", "{privat: .private, gren: .default_branch}"])
    fel = fel.replace(korar, "<körar-repot>")  # namnet är ett värde ur KA_KORAR_REPO
    data = _json(kod, ut)
    if not isinstance(data, dict):
        if _saknas_hos_github(fel):
            return Kontroll("d", rubrik, SAKNAS, "körar-repot finns inte hos GitHub än (eller din inloggning når det inte)",
                            steg, 'gh repo create "$KORAR_REPOT" --private --source <körar-repots lokala katalog> '
                                  "--push (Git Bash, KORAR_REPOT=<ägare>/<namn>)",
                            "Skapa körar-repot hos GitHub, privat, och pusha det", 65)
        return Kontroll("d", rubrik, OLAST, f"GitHub svarade inte: {_forsta_rad(fel)}", steg,
                        "gh auth status", "Se att gh når GitHub", 65)

    detaljer = [f"finns, {'privat' if data.get('privat') else 'publikt'}, huvudgren {data.get('gren')}"]
    if data.get("privat"):
        detaljer.append("privat repo: Actions-minuterna och artefaktlagringen dras från kontots kvot "
                        "(Settings, Billing and plans)")
    saknade_floden = []
    for flode in kl.KORAR_FLODEN:
        kod, _, fel = k.gh(["api", f"repos/{korar}/contents/.github/workflows/{flode}?ref={KORAR_GREN}",
                            "--jq", ".sha"])
        if kod != 0:
            saknade_floden.append(flode)
    detaljer.append("arbetsflödena på main: " + ("alla fyra" if not saknade_floden
                                                 else "saknas " + ", ".join(saknade_floden)))
    if katalog:
        kod, ut, _ = k.gh(["api", f"repos/{korar}/commits/{KORAR_GREN}", "--jq", ".sha"])
        kod2, lokal = k.git("-C", katalog, "rev-parse", KORAR_GREN)
        if kod == 0 and kod2 == 0:
            samma = ut.strip() == lokal.strip()
            detaljer.append(f"main hos GitHub är den lokala katalogens main: {'ja' if samma else 'nej'}")
            if not samma:
                saknade_floden = saknade_floden or ["(main hos GitHub är inte den lokala)"]

    repo_hemligheter, _ = cih.repohemligheter(k.gh, korar)
    repo_hemligheter = repo_hemligheter or set()
    saknade_miljoer: list[tuple[str, str, bool]] = []  # (miljö, hemlighet, miljön finns)
    reserv = False
    for miljo, hemlighet in KORAR_MILJOER.items():
        finns, regler = cih.miljons_lage(k.gh, miljo, korar)
        i_miljon = hemlighet in (cih.miljons_hemligheter(k.gh, miljo, korar) or set()) if finns else False
        if finns and regler == {KORAR_GREN} and i_miljon:
            detaljer.append(f"{miljo}: finns, bara grenen main, {hemlighet} satt")
        elif hemlighet in repo_hemligheter:
            reserv = True
            detaljer.append(f"{miljo}: reserven, {hemlighet} satt på reponivå"
                            + (" (miljön finns men utan grenregeln main)" if finns and regler != {KORAR_GREN} else ""))
        else:
            delar = ["finns inte" if not finns else
                     ("tar emot alla grenar" if regler is None else
                      ("tar inte bara emot main" if regler != {KORAR_GREN} else "finns, bara grenen main")),
                     f"{hemlighet} {'satt' if i_miljon else 'saknas'}"]
            detaljer.append(f"{miljo}: " + ", ".join(delar))
            saknade_miljoer.append((miljo, hemlighet, finns and regler == {KORAR_GREN}))
    if reserv:
        detaljer.append("reserven är oprövad: första körningen visar om jobben startar med raderna "
                        "environment: kvar (körar-repots README)")

    if not saknade_floden and not saknade_miljoer:
        return Kontroll("d", rubrik, KLART, steg=steg, ordning=65, detaljer=detaljer)
    if saknade_floden:
        nasta = "Pusha körar-repots main (git push origin main i körar-repots katalog)"
        atgard = "Pusha körar-repots arbetsflöden till main"
    elif not all(f for _, _, f in saknade_miljoer):
        miljo = next(m for m, _, f in saknade_miljoer if not f)
        nasta = (f"Skapa miljön {miljo} med grenregeln main: körar-repots README, 'Antons steg hos GitHub' "
                 f"(gh api -X PUT \"repos/$KORAR_REPOT/environments/{miljo}\" och en POST till "
                 "deployment-branch-policies med name=main), i Git Bash")
        atgard = "Skapa körar-repots miljöer med grenregeln main"
    else:
        miljo, hemlighet, _ = saknade_miljoer[0]
        nasta = f'gh secret set {hemlighet} --env {miljo} --repo "$KORAR_REPOT" (gh frågar efter värdet, dold inmatning)'
        atgard = f"Lägg {hemlighet} i körar-repots miljö {miljo}"
    skal = "; ".join(filter(None, ["arbetsflödena saknas på main" if saknade_floden else "",
                                   ", ".join(f"{m} saknar {h}" for m, h, _ in saknade_miljoer)]))
    return Kontroll("d", rubrik, SAKNAS, skal, steg, nasta, atgard, 65, False, detaljer)


# -- (e) det publika repot -------------------------------------------------------------------------


def kontroller_e(env: str, k: Kallor, gh_skal: str | None) -> list[Kontroll]:
    if gh_skal:
        return [Kontroll("e", "Det publika repots miljöer och skyddet på development", OLAST, gh_skal,
                         "S3", "gh auth login", "Logga in i gh", 10, True)]
    ut: list[Kontroll] = []

    lagen = {m: cih.miljons_lage(k.gh, m) for m in cih.MILJOER}
    detaljer, egen_ok = [], True
    for miljo, gren in cih.MILJOER.items():
        finns, regler = lagen[miljo]
        ok = finns and regler == {gren}
        detaljer.append(f"{miljo}: " + ("finns, bara grenen " + gren if ok else
                                        "finns inte" if not finns else f"tar inte bara emot grenen {gren}"))
        if gren == env:
            egen_ok = ok
    alla_ok = all(f and r == {cih.MILJOER[m]} for m, (f, r) in lagen.items())
    ut.append(Kontroll(
        "e", "Det publika repot: miljöerna drift-development och drift-main med sin gren",
        KLART if alla_ok else SAKNAS, "" if alla_ok else "en miljö saknas eller tar emot fel grenar",
        "S3 steg 1", "python scripts/ci_hemligheter_till_miljoer.py --apply (skapar miljöerna, sätter inga värden)",
        "Skapa GitHubs driftmiljöer", 10, not egen_ok, detaljer))

    repo, fel = cih.repohemligheter(k.gh)
    if repo is None:
        ut.append(Kontroll("e", "Det publika repot: hemligheterna i driftmiljöerna", OLAST,
                           f"repots hemligheter gick inte att läsa ({_forsta_rad(fel)})", "S3 steg 2",
                           "python scripts/ci_hemligheter_till_miljoer.py", "Läs repots hemligheter", 12))
    else:
        plan, _ = cih.fordelning(repo)
        detaljer, saknas = [], False
        for miljo in cih.MILJOER:
            har = (cih.miljons_hemligheter(k.gh, miljo) or set()) if lagen[miljo][0] else set()
            fattas = [n for n in plan[miljo] if n not in har]
            saknas = saknas or bool(fattas)
            detaljer.append(f"{miljo}: " + ("alla satta" if not fattas else "saknar " + ", ".join(fattas)))
        detaljer.append("repohemligheter i dag: " + (", ".join(sorted(repo)) or "inga"))
        ut.append(Kontroll(
            "e", "Det publika repot: hemligheterna i driftmiljöerna", SAKNAS if saknas else KLART,
            "en hemlighet saknas i en driftmiljö (jobben läser repohemligheten ENV_DEPLOY så länge den finns)"
            if saknas else "", "S3 steg 2",
            "python scripts/ci_hemligheter_till_miljoer.py (skriver ett gh secret set per hemlighet och miljö; "
            "ENV_DEPLOY sätts med < .env.deploy i Git Bash)",
            "Sätt hemligheterna i driftmiljöerna", 12, False, detaljer))

    kod, svar, fel = k.gh(["api", f"repos/{REPO}/rules/branches/development"])
    regler = _json(kod, svar)
    rubrik = "Det publika repot: skyddet på development"
    klick = ("GitHub, oloflun/snipe-leads, Settings, Rules, Rulesets, New branch ruleset, mål development: "
             "Restrict deletions, Block force pushes, Require a pull request, Require status checks: "
             + " och ".join(SKYDDETS_KONTROLLER))
    if not isinstance(regler, list):
        ut.append(Kontroll("e", rubrik, OLAST, f"reglerna gick inte att läsa ({_forsta_rad(fel)})",
                           "S3 steg 4", klick, "Lägg skyddet på development", 85))
    else:
        typer = {r.get("type") for r in regler if isinstance(r, dict)}
        kontroller = {c.get("context") for r in regler if isinstance(r, dict) and r.get("type") == "required_status_checks"
                      for c in (r.get("parameters") or {}).get("required_status_checks", [])}
        fattas = [t for t in SKYDDETS_REGLER if t not in typer] + [c for c in SKYDDETS_KONTROLLER if c not in kontroller]
        ut.append(Kontroll(
            "e", rubrik, KLART if not fattas else SAKNAS, "" if not fattas else "saknas: " + ", ".join(fattas),
            "S3 steg 4", klick, "Lägg skyddet på development", 85, False,
            [f"regler: {', '.join(sorted(t for t in typer if t)) or 'inga'}"]))
    return ut


# -- (f) hälsan ------------------------------------------------------------------------------------


def kontroll_f(env: str, k: Kallor, api_url: str | None) -> Kontroll:
    rubrik = f"api i {env} svarar på /health/ready"
    steg = "driften"
    if not api_url:
        return Kontroll("f", rubrik, OLAST, f"api:s adress gick inte att läsa (Railway eller "
                        f"RAILWAY_{env.upper()}_API_URL i .env.deploy)", steg,
                        f"python scripts/ka_forkontroll.py --env {env} --api-url https://<api:s adress>",
                        "Ge api:s adress", 35, True)
    status, kropp = k.http(api_url.rstrip("/") + "/health/ready")
    if status != 200:
        return Kontroll("f", rubrik, SAKNAS, f"svarade {status or 'inte (nätfel)'}", steg,
                        f"Se api:s senaste deploy och logg hos Railway: railway logs --service api --environment {env}",
                        "Få api att svara", 35, True)
    detaljer = []
    try:
        data = json.loads(kropp)
        detaljer.append(f"lagring: {'postgres' if data.get('storage') == 'postgres' else 'inte postgres'}")
        if data.get("degraded"):
            detaljer.append("api säger själv att det är degraderat")
    except (ValueError, AttributeError):
        detaljer.append("svaret var inte json")
    return Kontroll("f", rubrik, KLART, steg=steg, ordning=35, blockerar=True, detaljer=detaljer)


# -- Utskriften ------------------------------------------------------------------------------------

#: Det som inte går att läsa härifrån men hör till morgondagen.
LASES_INTE = (
    "Kontots Actions-minuter och artefaktlagring för det privata körar-repot (GitHub, Settings, Billing and plans).",
    "Att KA_KORAR_NYCKEL får starta arbetsflöden: ett läsprov visar inte skrivrätt. Ett nej syns som "
    "\"GitHub avvisade starten\" i api:s logg.",
    "Raden \"Den kodande agentens dirigent aktiv\" i api:s logg efter steg 2.",
    "Artiklarnas vektorer efter deployen: python scripts/fyll_embeddings.py --env <miljön> (torrkörning), sedan med --apply.",
)


def skriv(env: str, kontroller: list[Kontroll]) -> int:
    print(f"Förkontrollen för den autonoma supportagenten i {env}")
    print("Läser bara. Inga värden skrivs ut: bara namn, satt eller saknas.\n")
    for kt in kontroller:
        print(f"{kt.utfall:<18} ({kt.kod}) {kt.rubrik}")
        if kt.skal:
            print(f"{'':<23}Skäl: {kt.skal}")
        for d in kt.detaljer:
            print(f"{'':<23}- {d}")
        if kt.utfall != KLART:
            if kt.steg:
                print(f"{'':<23}Ägarens steg: {kt.steg}")
            if kt.nasta:
                print(f"{'':<23}Nästa: {kt.nasta}")
        print()

    kvar = sorted((kt for kt in kontroller if kt.utfall != KLART), key=lambda kt: kt.ordning)
    print("Det här återstår, i ordning:")
    if not kvar:
        print("  Inget. Brytarna slås på ett steg i taget enligt DEPLOY.md, påslagningen.")
    for i, kt in enumerate(kvar, 1):
        text = kt.atgard if kt.utfall == SAKNAS else f"{kt.atgard} (kontroll {kt.kod} gick inte att läsa: {kt.skal})"
        print(f"  {i}. {text} [{kt.steg}]. {kt.nasta}.")
    print("\nLäses inte härifrån:")
    for rad in LASES_INTE:
        print(f"  - {rad.replace('<miljön>', env)}")

    hinder = [kt for kt in kontroller if kt.blockerar and kt.utfall != KLART]
    if hinder:
        print(f"\nInte redo för påslagningens första steg (granskaren). Hindren: "
              + ", ".join(f"({kt.kod}) {kt.rubrik}" for kt in hinder) + ".")
        return 1
    print("\nRedo för påslagningens första steg (granskaren, DEPLOY.md steg 1).")
    return 0


def main(argv: list[str] | None = None, kallor: Kallor | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--env", required=True, choices=MILJOER)
    ap.add_argument("--korar-repo", help="körar-repot, ägare/namn (annars KA_KORAR_REPO på api)")
    ap.add_argument("--korar-katalog", help="körar-repots lokala katalog: jämför dess main med GitHubs")
    ap.add_argument("--api-url", help="api:s adress (annars Railway eller RAILWAY_<ENV>_API_URL i .env.deploy)")
    ap.add_argument("--databas", action="store_true",
                    help="läs migrationsliggaren direkt i en skrivskyddad transaktion i stället för api:s schemaväg")
    ap.add_argument("--utan-motparter", action="store_true", help="pröva inte api:s nycklar mot GitHub och Railway")
    args = ap.parse_args(argv)
    k = kallor or Kallor()
    env = args.env

    gh_skal = None
    kod, _, fel = k.gh(["auth", "status"])
    if kod != 0:
        gh_skal = f"gh är inte inloggad eller saknas ({_forsta_rad(fel) or f'kod {kod}'})"

    lage, railway_skal = None, ""
    try:
        lage = k.railway(env)
    except Olast as fel_:
        railway_skal = str(fel_)
    except SystemExit as fel_:
        railway_skal = _forsta_rad(fel_.code) or "Railway gick inte att läsa"
    except Exception as fel_:  # noqa: BLE001 - bara felets sort
        railway_skal = f"Railway gick inte att läsa ({type(fel_).__name__})"
    if lage is not None and (lage.api is None or lage.web is None):
        railway_skal, lage = f"api eller web finns inte i miljön {env}", None
    if railway_skal:
        try:
            finns = k.env_deploy_finns()
        except Exception:  # noqa: BLE001
            finns = True
        if not finns:
            railway_skal = f"ingen .env.deploy, och RAILWAY_TOKEN finns inte i miljön ({railway_skal})"

    api_url = args.api_url or (lage.api_url if lage else None)
    if not api_url:
        try:
            api_url = k.env_url(env)
        except Exception:  # noqa: BLE001
            api_url = None

    kontroller: list[Kontroll] = [kontroll_a(env, k, gh_skal),
                                  kontroll_b(env, k, lage, api_url, args.databas)]
    if lage is None:
        kontroller.append(Kontroll(
            "c", "Variablerna på api, web och fångsttjänsten", OLAST, railway_skal,
            "S2, S4, S5, S6, S7", "railway login, eller RAILWAY_TOKEN i .env.deploy, och kör igen",
            "Gör Railway läsbart", 40))
        korar, varifran = args.korar_repo, "KA_KORAR_REPO gick inte att läsa hos Railway; ge --korar-repo"
    else:
        kontroller += kontroller_c(env, k, lage, not args.utan_motparter)
        korar = args.korar_repo or ((lage.api or {}).get("KA_KORAR_REPO") or "").strip() or None
        varifran = "KA_KORAR_REPO är inte satt på api; ge --korar-repo"
    kontroller.append(kontroll_d(env, k, gh_skal, korar, varifran, args.korar_katalog))
    kontroller += kontroller_e(env, k, gh_skal)
    kontroller.append(kontroll_f(env, k, api_url))
    del lage
    return skriv(env, kontroller)


if __name__ == "__main__":
    sys.exit(main())
