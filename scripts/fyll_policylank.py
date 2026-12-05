#!/usr/bin/env python
"""Letar upp policylänken på webbplatsen hos befintliga kunder som saknar den.
Torrkörning som standard, och `--apply` skriver bara det torrkörningen visade.

    python scripts/fyll_policylank.py                      # söker, visar fynden och sparar dem i en fil
    python scripts/fyll_policylank.py --kund snajp         # en kund
    python scripts/fyll_policylank.py --apply              # skriver filens fynd (development)
    python scripts/fyll_policylank.py --env main           # torrkörning mot main
    python scripts/fyll_policylank.py --env main --apply --main-godkand

Planen 2026-12-04, P1 Redo att skicka. Nya kunder får länken av uppstarten
(`POST /api/kunduppgifter/policylank`); det här är samma sökning för dem som
startade innan. Sändspärrens regel 2 stoppar varje mejl till en namngiven
person utan länken, så en kund som har en policy på sin sajt men inte i
registret får sina utkast stoppade i onödan.

Webbplatsen tas, i den ordningen, ur:
1. kundens senaste webbplatsskanning (ss_kb_skanningar, uppstarten startar den),
2. signaturens webbplats (agent_configs leads, settings.signatur.webb).

Faktureringsmejlets domän är INTE en källa (granskningen 2026-12-05): fakturan
går ofta till en byrå eller ett moderbolag, och då hade en annan verksamhets
policy hamnat i kundens mejl.

Två steg, med flit:
- Torrkörningen läser kandidaterna, STÄNGER anslutningen, söker på
  webbplatserna och sparar fynden i en fil. Ingen anslutning och ingen
  transaktion står öppen medan sidor hämtas.
- `--apply` läser filen och skriver just de länkarna. Den söker aldrig själv,
  så det som skrivs är det en människa såg i torrkörningen. Filen ska vara från
  samma miljö och högst ett dygn gammal.

Skydd:
- Bara kunder vars policy_url är tom, prövat igen i själva skrivningen. En
  ifylld länk skrivs aldrig över: kunden kan ha valt den med flit.
- Länken märks som hittad på webbplatsen (policy_url_kalla, migration 187), så
  att kunden ser "Hittad på er webbplats" tills den själv sparat.
- Varje skriven kund får en plattformshändelse i samma transaktion som länken,
  en transaktion per kund.
- Sökningen är samma kod som uppstarten (app/leads/policylank.py): bara publika
  adresser, kort timeout per hämtning.
- Filens rader prövas som om kunden själv skrivit dem (kunduppgifter.policy_url_ur).
- Main kräver --main-godkand (produktionsdata, Antons ord gäller).
Inga adresser till personer skrivs ut eller sparas, bara kundens slug, webbplats
och den hittade länken. Lösenord och Railway-token läses ur .env.deploy och
skrivs aldrig ut.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "snajp-support"))

MILJO = ("development", "main")

#: Så länge gäller en torrkörnings fil. Efter det kan kunderna ha ändrat sig.
FILENS_GILTIGHET = timedelta(hours=24)

#: Kunder utan policylänk, med sina två möjliga källor till webbplatsen.
KANDIDATER = """
    select t.id, t.slug,
           (select s.webbplats from ss_kb_skanningar s
             where s.tenant_id = t.id and coalesce(s.webbplats, '') <> ''
             order by s.startad_at desc limit 1) as skanning,
           (select a.settings->'signatur'->>'webb' from agent_configs a
             where a.tenant_id = t.id and a.agent_type = 'leads' limit 1) as signatur
      from ss_tenants t
      left join ss_customer_details d on d.tenant_id = t.id
     where t.active
       and coalesce(d.policy_url, '') = ''
       and (%(kund)s::text is null or t.slug = %(kund)s::text)
     order by t.slug
"""

#: Skriver länken bara om fältet fortfarande är tomt, och märker den som hittad.
SKRIV = """
    insert into ss_customer_details (tenant_id, policy_url, policy_url_kalla) values (%s, %s, 'webbplats')
    on conflict (tenant_id) do update
       set policy_url = excluded.policy_url, policy_url_kalla = 'webbplats', updated_at = now()
     where coalesce(ss_customer_details.policy_url, '') = ''
"""

#: Samma källa och form som när vägen hittar länken (app/api/beredskap.py).
HANDELSE = """
    insert into platform_events (tenant_id, level, source, message, detail)
    values (%s, 'info', 'kunduppgifter',
            'Policylänken hittades på kundens webbplats och sparades (scripts/fyll_policylank.py).', %s::jsonb)
"""


class Filfel(Exception):
    """Torrkörningens fil saknas eller går inte att använda för `--apply`."""


def standardfil(miljo: str) -> Path:
    """Filen torrkörningen skriver och `--apply` läser, en per miljö. Utanför repot."""
    return Path(tempfile.gettempdir()) / f"snajp-fyll-policylank-{miljo}.json"


def webbplats_for(*, skanning: str | None, signatur: str | None) -> str | None:
    """Kundens webbplats ur den första källan som har en, normaliserad och
    prövad som kunskapsbasens skanning (aldrig ett register eller en exempeldomän)."""
    from app.leads.discovery import normalisera_webbplats, webbplats_ar_bolagets

    for kandidat in (skanning, signatur):
        text = str(kandidat or "").strip()
        if not text:
            continue
        try:
            url = normalisera_webbplats(text)
        except Exception:  # noqa: BLE001 — en adress som inte går att tolka
            continue
        if webbplats_ar_bolagets(url):
            return url
    return None


def torrkor(
    anslut: Callable[[], Any], *, miljo: str, kund: str | None, fil: Path,
    sok: Callable[[str], str | None] | None = None, nu: datetime | None = None,
) -> dict[str, int]:
    """Läser kandidaterna, stänger anslutningen, söker och sparar fynden i `fil`.
    Skriver aldrig till databasen. `sok` är sökningen (utbytbar i testerna)."""
    if sok is None:
        from app.leads.policylank import hitta_policylank as sok
    conn = anslut()
    try:
        cur = conn.cursor()
        cur.execute(KANDIDATER, {"kund": kund})
        rader = cur.fetchall()
    finally:
        # Stängd INNAN någon sida hämtas: ingen transaktion väntar på nätet.
        conn.close()

    rakning = {"utan_webbplats": 0, "ingen_traff": 0, "hittad": 0}
    fynd: list[dict[str, str]] = []
    for tenant_id, slug, skanning, signatur in rader:
        webbplats = webbplats_for(skanning=skanning, signatur=signatur)
        if not webbplats:
            rakning["utan_webbplats"] += 1
            print(f"  {slug}: ingen webbplats att söka på. Kunden fyller i länken under Inställningar › Företaget.")
            continue
        hittad = sok(webbplats)
        if not hittad:
            rakning["ingen_traff"] += 1
            print(f"  {slug}: ingen policylänk på {webbplats}.")
            continue
        rakning["hittad"] += 1
        print(f"  {slug}: {hittad}")
        fynd.append({"tenant_id": str(tenant_id), "slug": slug, "webbplats": webbplats, "policy_url": hittad})

    skapad = (nu or datetime.now(timezone.utc)).isoformat()
    fil.write_text(
        json.dumps({"miljo": miljo, "kund": kund, "skapad": skapad, "fynd": fynd}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return rakning


def las_fil(fil: Path, *, miljo: str, kund: str | None, nu: datetime) -> list[dict[str, str]]:
    """Torrkörningens fynd att skriva, eller Filfel. Varje rad prövas: filen
    ligger på disk mellan de två stegen och ska inte kunna föra in något annat
    än en webbadress."""
    from app.leads import kunduppgifter

    if not fil.is_file():
        raise Filfel(f"Ingen torrkörning att verkställa ({fil}). Kör först utan --apply.")
    try:
        data = json.loads(fil.read_text(encoding="utf-8"))
        skapad = datetime.fromisoformat(str(data["skapad"]))
        fynd = list(data["fynd"])
    except (ValueError, KeyError, TypeError):
        raise Filfel(f"Filen {fil} går inte att läsa. Kör torrkörningen igen.") from None
    if data.get("miljo") != miljo:
        raise Filfel(f"Filen {fil} är från miljön {data.get('miljo')}, inte {miljo}. Kör torrkörningen mot {miljo}.")
    if nu - skapad > FILENS_GILTIGHET:
        raise Filfel(f"Torrkörningen i {fil} är äldre än ett dygn. Kör den igen och läs fynden.")
    filens_kund = data.get("kund")
    if filens_kund and filens_kund != kund:
        raise Filfel(f"Torrkörningen i {fil} gällde bara {filens_kund}. Ange --kund {filens_kund} eller kör den igen.")

    ut: list[dict[str, str]] = []
    for rad in fynd:
        if not isinstance(rad, dict):
            raise Filfel(f"Filen {fil} har en rad som inte är ett fynd. Kör torrkörningen igen.")
        try:
            tenant_id = str(uuid.UUID(str(rad.get("tenant_id"))))
        except ValueError:
            raise Filfel(f"Filen {fil} har ett ogiltigt tenant_id. Kör torrkörningen igen.") from None
        try:
            policy_url = kunduppgifter.policy_url_ur(str(rad.get("policy_url") or ""))
        except kunduppgifter.Faltfel:
            policy_url = ""
        if not policy_url:
            raise Filfel(f"Filen {fil} har en policy_url som inte är en webbadress. Kör torrkörningen igen.")
        slug = str(rad.get("slug") or "")
        if kund and slug != kund:
            continue
        ut.append({"tenant_id": tenant_id, "slug": slug, "webbplats": str(rad.get("webbplats") or ""), "policy_url": policy_url})
    return ut


def verkstall(anslut: Callable[[], Any], *, miljo: str, kund: str | None, fil: Path, nu: datetime | None = None) -> int:
    """Skriver filens fynd, och bara dem. Ingen sökning, inga nätverksanrop.
    En transaktion per kund: länken och plattformshändelsen står och faller ihop."""
    fynd = las_fil(fil, miljo=miljo, kund=kund, nu=nu or datetime.now(timezone.utc))
    skrivna = 0
    conn = anslut()
    try:
        for rad in fynd:
            with conn:
                cur = conn.cursor()
                cur.execute(SKRIV, (rad["tenant_id"], rad["policy_url"]))
                if cur.rowcount != 1:
                    print(f"  {rad['slug']}: redan ifylld, inget skrivet.")
                    continue
                detalj = {"policy_url": rad["policy_url"], "webbplats": rad["webbplats"], "skript": "fyll_policylank"}
                cur.execute(HANDELSE, (rad["tenant_id"], json.dumps(detalj, ensure_ascii=False)))
                skrivna += 1
                print(f"  {rad['slug']}: {rad['policy_url']}")
    finally:
        conn.close()
    return skrivna


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--env", choices=MILJO, default="development")
    parser.add_argument("--kund", default=None, help="bara den här kundens slug")
    parser.add_argument("--apply", action="store_true", help="skriv det torrkörningens fil visade")
    parser.add_argument("--fil", default=None, help="torrkörningens fil (standard: en fil per miljö i tempkatalogen)")
    parser.add_argument("--main-godkand", action="store_true", help="krävs för --apply mot main")
    args = parser.parse_args()
    if args.env == "main" and args.apply and not args.main_godkand:
        sys.exit("AVBRYTER: --apply mot main kräver --main-godkand (Antons uttryckliga ord).")
    fil = Path(args.fil) if args.fil else standardfil(args.env)

    def anslut():
        import psycopg2
        from railway_migrate import dsn
        from railway_provision import env_read

        return psycopg2.connect(dsn(env_read(), args.env), connect_timeout=20)

    if args.apply:
        print(f"Miljö: {args.env}. Skriver fynden i {fil}.")
        try:
            skrivna = verkstall(anslut, miljo=args.env, kund=args.kund, fil=fil)
        except Filfel as fel:
            sys.exit(f"AVBRYTER: {fel}")
        print(f"Skrev {skrivna} länkar.")
        return 0

    print(f"Miljö: {args.env} (torrkörning)")
    rakning = torrkor(anslut, miljo=args.env, kund=args.kund, fil=fil)
    print(
        f"Hittade {rakning['hittad']}, ingen träff hos {rakning['ingen_traff']}, "
        f"utan webbplats {rakning['utan_webbplats']}."
    )
    print(f"Inget ändrat. Fynden står i {fil}; kör med --apply inom ett dygn för att skriva just dem.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
