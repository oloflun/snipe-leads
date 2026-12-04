#!/usr/bin/env python
"""Letar upp policylänken på webbplatsen hos befintliga kunder som saknar den.
Torrkörning som standard.

    python scripts/fyll_policylank.py                      # visar vad som skulle göras
    python scripts/fyll_policylank.py --kund snajp         # en kund
    python scripts/fyll_policylank.py --apply              # gör det (development)
    python scripts/fyll_policylank.py --env main --apply --main-godkand

Planen 2026-12-04, P1 Redo att skicka. Nya kunder får länken av uppstarten
(`POST /api/kunduppgifter/policylank`); det här är samma sökning för dem som
startade innan. Sändspärrens regel 2 stoppar varje mejl till en namngiven
person utan länken, så en kund som har en policy på sin sajt men inte i
registret får sina utkast stoppade i onödan.

Webbplatsen tas, i den ordningen, ur:
1. kundens senaste webbplatsskanning (ss_kb_skanningar, uppstarten startar den),
2. signaturens webbplats (agent_configs leads, settings.signatur.webb),
3. domänen i faktureringsmejlet (aldrig en gratisdomän, orgnr.harled_webbplats).

Skydd:
- Bara kunder vars policy_url är tom. En ifylld länk skrivs aldrig över, inte
  heller om sökningen hittar en annan: kunden kan ha valt den med flit.
- Testkunder (slug testkund-…) och plattformens egna tenants utan kundrad hoppas
  inte över, men en kund utan någon webbplats får bara besked.
- Sökningen är samma kod som uppstarten (app/leads/policylank.py): bara publika
  adresser, kort timeout per hämtning. Torrkörningen hämtar sidorna men skriver
  ingenting.
- Main kräver --main-godkand (produktionsdata, Antons ord gäller).
- Varje skrivning sker i EN transaktion och bara om fältet fortfarande är tomt.
  Inga adresser till personer skrivs ut, bara kundens slug och den hittade länken.
Lösenord och Railway-token läses ur .env.deploy och skrivs aldrig ut.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "snajp-support"))

MILJO = ("development", "main")

#: Kunder utan policylänk, med sina tre möjliga källor till webbplatsen.
KANDIDATER = """
    select t.id, t.slug,
           (select s.webbplats from ss_kb_skanningar s
             where s.tenant_id = t.id and coalesce(s.webbplats, '') <> ''
             order by s.startad_at desc limit 1) as skanning,
           (select a.settings->'signatur'->>'webb' from agent_configs a
             where a.tenant_id = t.id and a.agent_type = 'leads' limit 1) as signatur,
           d.faktureringsmejl
      from ss_tenants t
      left join ss_customer_details d on d.tenant_id = t.id
     where t.active
       and coalesce(d.policy_url, '') = ''
       and (%(kund)s::text is null or t.slug = %(kund)s::text)
     order by t.slug
"""

SKRIV = """
    insert into ss_customer_details (tenant_id, policy_url) values (%s, %s)
    on conflict (tenant_id) do update set policy_url = excluded.policy_url, updated_at = now()
     where coalesce(ss_customer_details.policy_url, '') = ''
"""


def webbplats_for(*, skanning: str | None, signatur: str | None, faktureringsmejl: str | None) -> str | None:
    """Kundens webbplats ur den första källan som har en, normaliserad och
    prövad som kunskapsbasens skanning (aldrig ett register eller en exempeldomän)."""
    from app.leads import orgnr
    from app.leads.discovery import normalisera_webbplats, webbplats_ar_bolagets

    for kandidat in (skanning, signatur, orgnr.harled_webbplats(faktureringsmejl or "")):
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


def kor(cur, *, kund: str | None, apply: bool, sok=None) -> dict[str, int]:
    """Går igenom kunderna utan länk. `sok` är sökningen (utbytbar i testerna)."""
    if sok is None:
        from app.leads.policylank import hitta_policylank as sok
    cur.execute(KANDIDATER, {"kund": kund})
    rakning = {"utan_webbplats": 0, "ingen_traff": 0, "hittad": 0, "skriven": 0}
    for tenant_id, slug, skanning, signatur, mejl in cur.fetchall():
        webbplats = webbplats_for(skanning=skanning, signatur=signatur, faktureringsmejl=mejl)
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
        if apply:
            cur.execute(SKRIV, (tenant_id, hittad))
            rakning["skriven"] += cur.rowcount
    return rakning


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--env", choices=MILJO, default="development")
    parser.add_argument("--kund", default=None, help="bara den här kundens slug")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--main-godkand", action="store_true", help="krävs för --apply mot main")
    args = parser.parse_args()
    if args.env == "main" and args.apply and not args.main_godkand:
        sys.exit("AVBRYTER: --apply mot main kräver --main-godkand (Antons uttryckliga ord).")

    import psycopg2
    from railway_migrate import dsn
    from railway_provision import env_read

    conn = psycopg2.connect(dsn(env_read(), args.env), connect_timeout=20)
    try:
        with conn, conn.cursor() as cur:
            print(f"Miljö: {args.env}{'' if args.apply else ' (torrkörning)'}")
            rakning = kor(cur, kund=args.kund, apply=args.apply)
            print(
                f"Hittade {rakning['hittad']}, ingen träff hos {rakning['ingen_traff']}, "
                f"utan webbplats {rakning['utan_webbplats']}."
            )
            if args.apply:
                print(f"Skrev {rakning['skriven']} länkar.")
            else:
                print("Inget ändrat; kör med --apply.")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
