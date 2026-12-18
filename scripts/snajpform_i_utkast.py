#!/usr/bin/env python
"""Skriver om Snajps osända första mejl till Snajps egen form. Torrkörning som standard.

    python scripts/snajpform_i_utkast.py                         # antalen (development)
    python scripts/snajpform_i_utkast.py --apply --max 5         # prova på fem
    python scripts/snajpform_i_utkast.py --apply                 # alla (development)
    python scripts/snajpform_i_utkast.py --env main --apply --main-godkand

Sebbe 2026-12-18, kväll: "Alla utskick som Iris gör framöver och som den har
gjort ska ändras till precis dessa du har gjort." Formen står i
`snajp-support/app/leads/utkaststruktur.py` (`snajp_block`), och sändvägen
håller kvar ett första mejl i gammal form (`scheduler.haller_fore_snajpform`).
Det här skriptet skriver om dem med Iris egen väg, "Skapa om utkast"
(`POST /api/leads/prospects/processa-om`, scope utkast): det nya utkastet
skrivs ur leadets sparade research, och det gamla kasseras först, så att det
aldrig kan gå ut efter det nya.

Urvalet:
- Bara Snajps egna avsändare (`provperiod.KUNDER_STANDARD`).
- Bara ett första mejl: inget utgående mejl skickat i tråden och inget svar
  från bolaget. Uppföljningar och svar i samtal rörs inte.
- Bara köposter som väntar på granskning eller på sändfönstret
  (`awaiting_review`, `queued`). Spärrade och inställda rörs inte.
- Bara text som inte redan är i formen.

Ett godkänt utkast som skrivs om behöver godkännas igen: Skapa om utkast
lägger det nya i granskningen. Sändfönstrets utkast skrivs om först, sedan
granskningens, äldst först.

Databasen läses bara (urvalet). Lösenord och nycklar läses ur .env.deploy och
skrivs aldrig ut, och inga adresser eller bolagsnamn skrivs ut.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

# Den nya ingången (Sebbe 2026-12-18, sent): "hur företag arbetar inom". Den gamla
# byts i hälsningspasset (`utkaststruktur.ny_snajpingang`) och skrivs aldrig om här.
INGANG = "Vi har kollat på hur företag arbetar inom"
KUNDER = ("snajp", "kund-d2ae900d")

URVAL = """
with x as (
  select t.tenant_id, k.slug, q.status, t.prospect_id, m.body,
         coalesce(m.created_at, q.created_at) as skapad,
         (select count(*) from outreach_messages o
           where o.thread_id = t.id and o.direction = 'outbound' and o.sent_at is not null) as skickade,
         t.last_inbound_at
  from send_queue q
  join outreach_threads t on t.id = q.thread_id
  join ss_tenants k on k.id = q.tenant_id
  join lateral (
    select * from outreach_messages om
    where om.thread_id = q.thread_id and om.direction = 'outbound'
      and om.sent_at is null and om.kasserad_at is null
    order by om.created_at desc, om.id desc limit 1
  ) m on true
  where k.slug = any(%(kunder)s) and q.status in ('awaiting_review', 'queued')
    and t.prospect_id is not null and m.kampanj_id is null
    and coalesce(t.struktur, 'a') = 'a'
)
select tenant_id::text, slug, status, prospect_id::text
from x
where skickade = 0 and last_inbound_at is null and position(%(ingang)s in coalesce(body, '')) = 0
order by (status = 'queued') desc, skapad asc
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--env", default="development", choices=["development", "main"])
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--main-godkand", action="store_true", help="main kräver uttryckligt godkännande")
    parser.add_argument("--max", type=int, default=0, help="högst så många leads (0 = alla)")
    parser.add_argument("--batch", type=int, default=25, help="leads per anrop")
    args = parser.parse_args()
    if args.env == "main" and args.apply and not args.main_godkand:
        sys.exit("AVBRYTER: --apply mot main kräver --main-godkand.")

    import psycopg2
    from railway_migrate import dsn
    from railway_provision import env_read

    env = env_read()
    conn = psycopg2.connect(dsn(env, args.env), connect_timeout=20)
    try:
        conn.set_session(readonly=True)
        with conn.cursor() as cur:
            cur.execute(URVAL, {"kunder": list(KUNDER), "ingang": INGANG})
            rader = cur.fetchall()
    finally:
        conn.close()

    # Ett lead en gång, även om det har flera köposter.
    sett: set[str] = set()
    urval = [r for r in rader if not (r[3] in sett or sett.add(r[3]))]
    print(f"Miljö: {args.env}{'' if args.apply else ' (torrkörning)'}.")
    for (slug, status), antal in sorted(Counter((r[1], r[2]) for r in urval).items()):
        print(f"  {slug:16} {status:16} {antal:5} första mejl i gammal form")
    if args.max:
        urval = urval[: args.max]
    if not args.apply:
        print(f"Inget ändrat. --apply skriver om {len(urval)}.")
        return

    from seed_demo import Api

    prefix = f"RAILWAY_{args.env.upper()}"
    bas, master = env.get(f"{prefix}_API_URL"), env.get(f"{prefix}_MASTER_API_KEY")
    if not bas or not master:
        sys.exit(f"AVBRYTER: {prefix}_API_URL eller {prefix}_MASTER_API_KEY saknas i .env.deploy.")
    admin = Api(bas, master, skarpt=True)
    kunder = {t["slug"]: t for t in admin.get("/api/admin/tenants").get("tenants") or [] if t.get("slug") in KUNDER}

    per_kund: dict[str, list[str]] = {}
    for _tid, slug, _status, pid in urval:
        per_kund.setdefault(slug, []).append(pid)
    for slug, pids in per_kund.items():
        kund = kunder.get(slug)
        if not kund:
            print(f"  {slug}: finns inte i {args.env}, hoppas över.")
            continue
        status, svar = admin.anrop("POST", "/api/keys", {"tenant_name": kund["name"], "slug": slug})
        nyckel = (svar or {}).get("api_key") or (svar or {}).get("key")
        if not 200 <= status < 300 or not nyckel:
            sys.exit(f"AVBRYTER: kunde inte hämta nyckel för {slug} ({status}).")
        api = Api(bas, nyckel, skarpt=True)
        klara = 0
        for i in range(0, len(pids), args.batch):
            del_ = pids[i : i + args.batch]
            status, svar = api.anrop(
                "POST", "/api/leads/prospects/processa-om",
                {"prospect_ids": del_, "scope": "utkast", "ersatt": True, "behall_autopilot": True},
            )
            if not 200 <= status < 300:
                sys.exit(f"AVBRYTER: {slug} svarade {status} efter {klara} leads — {(svar or {}).get('detail', '')}")
            klara += len(del_)
            print(f"  {slug}: {klara}/{len(pids)} köade för omskrivning")
            time.sleep(1)
    print("Klart. Omskrivningen körs i Iris jobbkö; följ den under Leads › Körningar.")


if __name__ == "__main__":
    main()
