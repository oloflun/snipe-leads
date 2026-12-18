#!/usr/bin/env python3
"""Snajps egna kunder i en miljö, genom appens eget API: kunskapsbaserna, hjälpens kund och dess nyckel.

    python scripts/snajps_egna_kunder.py bas --kund snajp --env main             # visa vad som skulle ändras
    python scripts/snajps_egna_kunder.py bas --kund snajp --env main --apply
    python scripts/snajps_egna_kunder.py bas --kund snajp --env main --fran-gren origin/main --apply
    python scripts/snajps_egna_kunder.py bas --kund hjalp --env main --bara-klassisk --apply
    python scripts/snajps_egna_kunder.py fraga --kund hjalp --env main --sida /dashboard "Hur kör jag Iris?"
    python scripts/snajps_egna_kunder.py web --env main --apply

En fråga till hjälpen utan `--sida` körs utan hjälpens samtalsregler och artikelurval
(agenten gör den till en hjälpfråga bara när den bär en sida). Hjälprutan skickar alltid
sidan och mejlvägen `/`, så ett prov av hjälpen ska ha en sida.

## Varför skriptet finns

Handoffen 2026-11-30 § 2.1 steg 1 och 2 är skrivna för ett skal inne i
api-tjänsten (`railway ssh`): `python -m app.tenants.snajp_hjalp` och
`python -m app.scripts.seed_kb snajp`. Railways CLI går inte att köra på varje
dator, och mains databas ska inte nås med en egen anslutning. Det här gör
samma sak genom de två vägar som redan är avsedda för det: appens API (med
masternyckeln och kundens egen nyckel, som railway_tenantnyckel.py) och
Railways API (med projekttokenen).

Kunskapsbasen synkas av samma kod som backenden kör vid uppstart
(app/tenants/egen_kb.py: synka). Här får den en lagring som talar med
`/api/kb` i stället för med databasen, så reglerna är desamma: filen äger
artiklarna, en ändrad läggs in innan den gamla tas bort, förlegade rubriker
raderas och en rubrik som aldrig stått i filen rörs inte.

## Ordningen för hjälpens kund, och varför

  1. `bas --kund hjalp --apply`: skapar kunden utan avtalsgrind (den är
     Snajps egen; grinden hade annars svarat 403 på varje fråga), utfärdar
     nyckeln, sparar den i .env.deploy och fyller kunskapsbasen.
  2. `fraga --kund hjalp "..."`: en fråga till agenten, märkt som test.
     Svaret ska komma ur basen innan någon kund kan nå agenten.
  3. `web --apply`: sätter SNAJP_KEY_SNAJP_HJALP på web och startar om
     tjänsten. Först nu svarar Hjälp och fel i appen.

Sätts nyckeln på web före steg 1 är klart möter kunderna en agent med tom
bas. `--bara-klassisk` behövs i en miljö vars kod ännu inte väljer artiklar
efter gränssnitt (före PR 120): där får basen inte bära artiklarna om Snajp
CRM, för agenten skulle visa dem för kunder i arbetsytan. När koden väl är
ute fyller uppstarten på resten av sig själv.

`--fran-gren origin/main` fyller chatten på snajp.se ur den grenens snajp_kb.py i
stället för ur arbetskopians. Det är vad `seed_kb snajp` i tjänsten hade
gjort, och det håller en text som inte är granskad och mergad borta från
produktionen. Den kommer då med releasen, när uppstarten synkar basen.

Nycklar skrivs aldrig ut, bara längd. Utan `--apply` ändras ingenting.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

HAR = Path(__file__).resolve().parent
sys.path.insert(0, str(HAR))
sys.path.insert(0, str(HAR.parent / "snajp-support"))

import railway_provision as rp  # noqa: E402
import railway_token  # noqa: E402
from app.tenants import egen_kb, snajp_hjalp, snajp_kb  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

#: Hjälpens kund. Samma standard som Settings.hjalp_tenant_slug (app/config.py); web läser
#: nyckeln ur SNAJP_KEY_SNAJP_HJALP (lib/snajp/hjalp.ts), så namnet går inte att byta bara här.
HJALP_SLUG = "snajp-hjalp"
KUNDER = {"snajp": "SNAJP", "hjalp": "SNAJP_HJALP"}
WEBBVARIABEL = "SNAJP_KEY_SNAJP_HJALP"


class Avbrott(Exception):
    """Ett besked till den som kör, utan stackspår."""


def _anrop(metod: str, url: str, nyckel: str, kropp: dict | None = None, *, tidsgrans: int = 60) -> tuple[int, dict]:
    """(status, svar). Nyckeln går i huvudet och står aldrig i ett fel; felkroppen läses inte ut."""
    req = urllib.request.Request(
        url,
        data=json.dumps(kropp).encode() if kropp is not None else None,
        headers={"X-API-Key": nyckel, "Content-Type": "application/json", "User-Agent": "snajp-egna-kunder/1.0"},
        method=metod,
    )
    try:
        with urllib.request.urlopen(req, timeout=tidsgrans) as svar:
            text = svar.read().decode("utf-8", "replace")
            return svar.status, (json.loads(text) if text.strip() else {})
    except urllib.error.HTTPError as fel:
        return fel.code, {}
    except urllib.error.URLError as fel:
        raise Avbrott(f"Backenden gick inte att nå ({fel.reason}).") from None


class ApiLager:
    """Det av lagringen som egen_kb.synka använder, genom kundens egen nyckel mot /api/kb."""

    def __init__(self, api_url: str, nyckel: str) -> None:
        self.api_url, self.nyckel = api_url.rstrip("/"), nyckel

    async def list_kb(self, tenant_id: str) -> list[dict]:
        status, svar = _anrop("GET", f"{self.api_url}/api/kb", self.nyckel)
        if status != 200:
            raise Avbrott(f"GET /api/kb svarade {status}. Gäller nyckeln för kunden?")
        return list(svar.get("articles") or [])

    async def add_kb_article(self, tenant_id: str, *, title: str, content: str, category: str, embedding=None) -> dict:
        kropp = {"articles": [{"title": title, "content": content, "category": category}]}
        status, svar = _anrop("POST", f"{self.api_url}/api/kb", self.nyckel, kropp, tidsgrans=120)
        if status != 201:
            raise Avbrott(f"POST /api/kb svarade {status} för artikeln {title!r}. Inget mer skrivs.")
        return (svar.get("created") or [{}])[0]

    async def delete_kb_article(self, tenant_id: str, artikel_id: str) -> bool:
        status, _ = _anrop("DELETE", f"{self.api_url}/api/kb/{artikel_id}", self.nyckel)
        if status not in (200, 204, 404):
            raise Avbrott(f"DELETE /api/kb svarade {status}. Inget mer skrivs.")
        return status != 404


class TorrLager:
    """Läser på riktigt och skriver ingenting: det synken hade gjort samlas i `plan`."""

    def __init__(self, riktigt: ApiLager | None) -> None:
        self.riktigt, self.plan = riktigt, []

    async def list_kb(self, tenant_id: str) -> list[dict]:
        return await self.riktigt.list_kb(tenant_id) if self.riktigt else []

    async def add_kb_article(self, tenant_id: str, *, title: str, **_) -> dict:
        self.plan.append(("läggs in", title))
        return {}

    async def delete_kb_article(self, tenant_id: str, artikel_id: str) -> bool:
        self.plan.append(("tas bort", str(artikel_id)))
        return True


def _miljo(env: str) -> tuple[dict, str, str]:
    """(.env.deploy som ordbok, backendens adress, namnprefixet)."""
    store = rp.env_read()
    prefix = f"RAILWAY_{env.upper()}"
    api_url = store.get(f"{prefix}_API_URL")
    if not api_url:
        raise Avbrott(f"{prefix}_API_URL saknas i .env.deploy.")
    return store, api_url.rstrip("/"), prefix


SNAJP_KB_FIL = "snajp-support/app/tenants/snajp_kb.py"


def _snajp_kb_fran(gren: str) -> tuple[list[dict], tuple[str, ...]]:
    """Den publika basens artiklar som de står på en annan gren. Filen är ren data utan importer."""
    visa = subprocess.run(
        ["git", "-C", str(HAR.parent), "show", f"{gren}:{SNAJP_KB_FIL}"], capture_output=True, text=True, encoding="utf-8"
    )
    if visa.returncode != 0:
        raise Avbrott(f"{SNAJP_KB_FIL} gick inte att läsa på grenen {gren}. Finns den? Kör `git fetch` först.")
    modul: dict = {}
    exec(compile(visa.stdout, f"{gren}:{SNAJP_KB_FIL}", "exec"), modul)  # noqa: S102 — repots egen datafil
    return list(modul["KB_ARTICLES"]), tuple(modul.get("FORLEGADE_RUBRIKER", ()))


def _artiklar(kund: str, bara_klassisk: bool, gren: str = "", ka_pa: bool = False) -> tuple[list[dict], tuple[str, ...]]:
    if gren:
        if kund != "snajp":
            raise Avbrott("--fran-gren gäller bara --kund snajp: hjälpens artiklar läses ur arbetskopian.")
        return _snajp_kb_fran(gren)
    if kund == "snajp":
        if ka_pa:
            raise Avbrott("--ka-pa gäller bara --kund hjalp: löftesartikeln finns bara i hjälpens bas.")
        return snajp_kb.KB_ARTICLES, tuple(snajp_kb.FORLEGADE_RUBRIKER)
    ytor = (snajp_hjalp.KLASSISK,) if bara_klassisk else None
    return snajp_hjalp.artiklar_for(ytor, ka_pa=ka_pa), snajp_hjalp.forlegade()


def _skapa_hjalpens_kund(api_url: str, master: str) -> str:
    """Kunden utan avtalsgrind, och dess nyckel. En kund som redan finns MED grinden stoppar här."""
    kropp = {"tenant_name": snajp_hjalp.HJALP_TENANT_NAME, "slug": HJALP_SLUG, "kraver_avtal": False}
    status, svar = _anrop("POST", f"{api_url}/api/keys", master, kropp)
    nyckel = svar.get("api_key")
    if status != 201 or not nyckel:
        raise Avbrott(f"POST /api/keys svarade {status}. Kunden skapades inte.")
    if svar.get("kraver_avtal"):
        # create_tenant är en upsert som aldrig rör en befintlig kunds flagga.
        raise Avbrott(
            f"Kunden {HJALP_SLUG} fanns redan MED avtalsgrinden på. Slå av den i Kunder & Data och kör igen; "
            "med den på svarar agenten 403 på varje fråga. Nyckeln som utfärdades är inte sparad."
        )
    print(f"  kunden {svar.get('tenant_slug')} finns, utan avtalsgrind. Nyckel utfärdad ({len(nyckel)} tecken).")
    return nyckel


def _spara(namn: str, varde: str) -> None:
    """Nyckeln till .env.deploy, utan att den skrivs ut och utan att en annan rad i filen rör sig."""
    railway_token.skriv_rad(rp.ENV_DEPLOY, namn, varde)
    print(f"  .env.deploy: {namn} sparad ({len(varde)} tecken)")


def bas(args) -> int:
    store, api_url, prefix = _miljo(args.env)
    nyckelnamn = f"{prefix}_KEY_{KUNDER[args.kund]}"
    nyckel = store.get(nyckelnamn)
    artiklar, forlegade = _artiklar(args.kund, args.bara_klassisk, args.fran_gren, args.ka_pa)
    urval = " (utan artiklarna om Snajp CRM)" if args.kund == "hjalp" and args.bara_klassisk else ""
    urval += f" (som de står på {args.fran_gren})" if args.fran_gren else ""
    print(f"Miljö: {args.env}  Backend: {api_url}  Kund: {args.kund}  Filen bär {len(artiklar)} artiklar{urval}")

    if not nyckel:
        if args.kund != "hjalp":
            raise Avbrott(f"{nyckelnamn} saknas i .env.deploy.")
        if args.env != "main" and not args.skapa_utanfor_main:
            raise Avbrott(
                f"Hjälpens kund skapas bara i main (Antons regel 2026-11-30: {args.env} får den först på hans ord). "
                "Med --skapa-utanfor-main görs det ändå."
            )
        if not args.apply:
            print(f"  {nyckelnamn} saknas: kunden {HJALP_SLUG} skapas utan avtalsgrind och nyckeln sparas i .env.deploy.")
            print(f"  Sedan läggs alla {len(artiklar)} artiklar in. TORRKÖRNING: ingenting är ändrat.")
            return 0
        master = store.get(f"{prefix}_MASTER_API_KEY")
        if not master:
            raise Avbrott(f"{prefix}_MASTER_API_KEY saknas i .env.deploy.")
        nyckel = _skapa_hjalpens_kund(api_url, master)
        _spara(nyckelnamn, nyckel)

    riktigt = ApiLager(api_url, nyckel)
    lager = riktigt if args.apply else TorrLager(riktigt)
    fore = await_(riktigt.list_kb(""))
    utfall = await_(egen_kb.synka(lager, "", artiklar, forlegade=forlegade))
    print(f"  basen bar {len(fore)} artiklar. Nya: {utfall['tillagda']}, bytta: {utfall['bytta']}, borttagna: {utfall['borttagna']}.")
    if not args.apply:
        per_id = {str(a.get("id")): a.get("title") for a in fore}
        for vad, vilken in lager.plan:
            print(f"    {vad}: {per_id.get(vilken, vilken)}")
        print("  TORRKÖRNING: ingenting är ändrat.")
        return 0
    efter = await_(riktigt.list_kb(""))
    saknas = {a["title"] for a in artiklar} - {a.get("title") for a in efter}
    print(f"  verifierat: basen bär nu {len(efter)} artiklar, och {'ALLA filens finns' if not saknas else f'{len(saknas)} SAKNAS'}.")
    return 1 if saknas else 0


def fraga(args) -> int:
    store, api_url, prefix = _miljo(args.env)
    nyckel = store.get(f"{prefix}_KEY_{KUNDER[args.kund]}")
    if not nyckel:
        raise Avbrott(f"{prefix}_KEY_{KUNDER[args.kund]} saknas i .env.deploy.")
    doman = "kund.snajp.se" if args.kund == "hjalp" else "session.snajp.se"
    kropp = {"message": args.text, "channel": "web", "customer_email": f"prov-{uuid.uuid4().hex[:12]}@{doman}",
             "customer_name": "Driftprov", "is_test": True}
    if args.sida:
        kropp["sida"] = args.sida
    status, svar = _anrop("POST", f"{api_url}/api/chat", nyckel, kropp)
    if status != 202 or not svar.get("job_id"):
        raise Avbrott(f"POST /api/chat svarade {status}." + (" 403 brukar vara avtalsgrinden." if status == 403 else ""))
    slut = time.monotonic() + args.vanta
    while True:
        time.sleep(2)
        status, jobb = _anrop("GET", f"{api_url}/api/jobs/{svar['job_id']}", nyckel)
        lage = jobb.get("status")
        if lage in ("completed", "failed") or time.monotonic() > slut:
            break
    resultat = jobb.get("result") or {}
    print(f"Miljö: {args.env}  Kund: {args.kund}  Fråga: {args.text!r}")
    print(f"  jobbet: {lage or f'HTTP {status}'}" + (f" ({jobb.get('error')})" if jobb.get("error") else ""))
    print(f"  lämnat till en människa: {bool(resultat.get('escalated'))}"
          + (f" ({resultat.get('escalation_code')})" if resultat.get("escalation_code") else ""))
    # Det som förklarar ett svar: språket agenten valde, kategorin och artiklarna sökningen gav den.
    # Rubrikerna är Snajps egna artiklar; inget ur någon kunds data.
    print(f"  språk: {resultat.get('sprak') or '-'}  kategori: {resultat.get('category') or '-'}")
    kallor = [str(k.get("title")) for k in resultat.get("kb_sources") or []]
    print(f"  artiklar agenten fick: {' | '.join(kallor) if kallor else '(inga)'}")
    print(f"  svaret: {str(resultat.get('reply') or '').strip()[:900] or '(inget)'}")
    return 0 if lage == "completed" and resultat.get("reply") else 1


def web(args) -> int:
    store, _, prefix = _miljo(args.env)
    nyckel = store.get(f"{prefix}_KEY_SNAJP_HJALP")
    if not nyckel:
        raise Avbrott(f"{prefix}_KEY_SNAJP_HJALP saknas i .env.deploy. Kör `bas --kund hjalp --apply` först.")
    projekt = rp.state()
    miljo = rp.envs_by_name(projekt).get(args.env)
    tjanst = rp.services_by_name(projekt).get("web")
    if not miljo or not tjanst:
        raise Avbrott(f"Miljön {args.env} eller tjänsten web syns inte med den token som används.")
    finns = WEBBVARIABEL in rp.read_vars(tjanst["id"], miljo)
    print(f"Miljö: {args.env}  {WEBBVARIABEL} på web: {'finns redan' if finns else 'saknas'}")
    if not args.apply:
        print(f"  TORRKÖRNING: skulle sätta {WEBBVARIABEL} ({len(nyckel)} tecken) på web och starta om tjänsten.")
        return 0
    rp.set_vars(tjanst["id"], miljo, {WEBBVARIABEL: nyckel})
    # Variabeln når inte den körande processen utan en ny deploy.
    rp.deploy(tjanst["id"], miljo)
    print(f"  web ({args.env}) startas om med {WEBBVARIABEL}. Hjälp och fel svarar när deployen är klar.")
    return 0


def await_(coro):
    return asyncio.run(coro)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Snajps egna kunder i en miljö, genom appens API.")
    kommandon = ap.add_subparsers(dest="kommando", required=True)

    def gemensamt(p, kund=True):
        p.add_argument("--env", choices=["main", "development"], required=True)
        if kund:
            p.add_argument("--kund", choices=sorted(KUNDER), required=True)

    p = kommandon.add_parser("bas", help="synka kundens kunskapsbas mot filen (skapar hjälpens kund om den saknas)")
    gemensamt(p)
    p.add_argument("--bara-klassisk", action="store_true", help="hjälpen: utan artiklarna om Snajp CRM")
    p.add_argument("--skapa-utanfor-main", action="store_true", help="skapa hjälpens kund i en annan miljö än main")
    p.add_argument("--fran-gren", default="", help="snajp: läs artiklarna ur den här grenens fil, till exempel origin/main")
    p.add_argument("--ka-pa", action="store_true",
                   help="hjälpen: löftesartikeln som den står när KA_PA är på i miljön (uppstarten väljer själv)")
    p.add_argument("--apply", action="store_true")
    p.set_defaults(kor=bas)

    p = kommandon.add_parser("fraga", help="ställ en testmärkt fråga till kundens agent och visa svaret")
    gemensamt(p)
    p.add_argument("text")
    p.add_argument("--sida", default="", help="sidan frågan ställs från, till exempel /dashboard/leads; "
                   "hjälpen kör samtalsreglerna och urvalet bara med en sida (mejlvägen: /)")
    p.add_argument("--vanta", type=int, default=120, help="sekunder att vänta på svaret")
    p.set_defaults(kor=fraga)

    p = kommandon.add_parser("web", help=f"sätt {WEBBVARIABEL} på web och starta om tjänsten")
    gemensamt(p, kund=False)
    p.add_argument("--apply", action="store_true")
    p.set_defaults(kor=web)

    args = ap.parse_args(argv)
    try:
        return args.kor(args)
    except Avbrott as fel:
        print(f"AVBRYTER: {fel}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
