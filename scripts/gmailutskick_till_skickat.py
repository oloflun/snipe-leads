#!/usr/bin/env python3
"""Lägg utskick som gick ut för hand från Gmail i kundens Skickat hos Iris.

    python scripts/gmailutskick_till_skickat.py --slug snajp --env development --data utskick.json
    python scripts/gmailutskick_till_skickat.py --slug snajp --env main --jag-menar-produktion --data utskick.json --apply

## Varför skriptet finns

Sebbe skickade 2026-12-18 nittio säljmejl direkt från team@snajp.se (Gmail),
utanför Iris sändväg, och ville ha dem "under skickat hos Iris på snajp".
Iris vet bara om det som gått genom kön, så utan det här skulle bolagen:

  * saknas i Skickat och i översiktens nyckeltal,
  * stå kvar som okontaktade och kunna få ett Iris-mejl till (dubbelutskick),
  * inte få sina svar kopplade till en tråd.

## Vad det gör, per mejl i datafilen

`--data` är en JSON-lista med `to`, `company`, `subject`, `body` (ren text) och
`sent_at` (ISO, UTC). Datafilen innehåller kontaktuppgifter och ska ligga
utanför repot.

  1. Prospektet: det befintliga med samma kontaktadress, annars ett nytt
     (origin 'manual', bolagsnamnet ur filen).
  2. Tråden: prospektets enda tråd, annars en ny (samma regel som
     `ensure_outreach_thread`).
  3. Väntande Iris-utkast i tråden ställs in och kasseras, precis som
     `cancel_pending_sends`. Annars hade kön skickat ett andra första mejl.
  4. Mejlet läggs in som skickat (outbound, `sent_at` satt) med avsändaren
     team@snajp.se. Ingen send_queue-rad skapas, så schemaläggaren rör det aldrig.
  5. Prospektet blir Kontaktat om det stod som nytt, under research eller
     klart (samma regel som scheduler.py efter ett utskick).

En omkörning gör ingenting: ett skickat mejl med samma ämne i tråden hoppas
över. Utan `--apply` skrivs ingenting, och torrkörningen säger vad som skulle
hända. Inga adresser eller mejltexter skrivs ut, bara antal.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from railway_provision import env_read  # noqa: E402

AVSANDARE = {"fran_adress": "team@snajp.se", "fran_namn": "Snajp"}
KONTAKTBAR = ("new", "researching", "ready")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", required=True)
    ap.add_argument("--env", choices=("main", "development"), default="development")
    ap.add_argument("--jag-menar-produktion", action="store_true")
    ap.add_argument("--data", required=True, help="JSON-lista: to, company, subject, body, sent_at")
    ap.add_argument("--apply", action="store_true", help="skriv; utan flaggan bara torrkörning")
    args = ap.parse_args()
    if args.env == "main" and not args.jag_menar_produktion:
        sys.exit("Vägrar mot main utan --jag-menar-produktion.")

    poster = json.loads(Path(args.data).read_text(encoding="utf-8"))
    for p in poster:
        saknas = [k for k in ("to", "company", "subject", "body", "sent_at") if not p.get(k)]
        if saknas:
            sys.exit(f"AVBRYTER: en post saknar {saknas}.")
    if len({p["to"].strip().lower() for p in poster}) != len(poster):
        sys.exit("AVBRYTER: samma mottagare står flera gånger i datafilen.")

    import psycopg2

    from railway_migrate import dsn

    conn = psycopg2.connect(dsn(env_read(), args.env), connect_timeout=20)
    conn.autocommit = False
    cur = conn.cursor()
    cur.execute("select id::text from public.ss_tenants where slug = %s", (args.slug,))
    rad = cur.fetchone()
    if not rad:
        sys.exit(f"AVBRYTER: ingen tenant med sluggen {args.slug!r} i {args.env}.")
    tenant_id = rad[0]

    utfall: Counter[str] = Counter()
    try:
        for p in poster:
            adress = p["to"].strip().lower()
            cur.execute(
                """select id::text, coalesce(status, 'new') from public.prospects
                    where tenant_id = %s and lower(contact_email) = %s
                    order by created_at limit 1""",
                (tenant_id, adress),
            )
            prospekt = cur.fetchone()
            if prospekt:
                prospect_id, status = prospekt
                utfall["prospekt fanns"] += 1
            else:
                utfall["prospekt skapas"] += 1
                status = "new"
                if not args.apply:
                    utfall["tråd skapas"] += 1
                    utfall["mejl läggs i Skickat"] += 1
                    continue
                cur.execute(
                    """insert into public.prospects (tenant_id, company_name, contact_email, origin)
                       values (%s, %s, %s, 'manual') returning id::text""",
                    (tenant_id, p["company"].strip(), adress),
                )
                prospect_id = cur.fetchone()[0]

            cur.execute(
                "select id::text from public.outreach_threads where tenant_id = %s and prospect_id = %s "
                "order by created_at limit 1",
                (tenant_id, prospect_id),
            )
            trad = cur.fetchone()
            if trad:
                thread_id = trad[0]
            else:
                utfall["tråd skapas"] += 1
                if not args.apply:
                    utfall["mejl läggs i Skickat"] += 1
                    if status in KONTAKTBAR:
                        utfall["blir Kontaktat"] += 1
                    continue
                cur.execute(
                    "insert into public.outreach_threads (tenant_id, prospect_id) values (%s, %s) returning id::text",
                    (tenant_id, prospect_id),
                )
                thread_id = cur.fetchone()[0]

            cur.execute(
                """select count(*) from public.outreach_messages
                    where tenant_id = %s and thread_id = %s and direction = 'outbound'
                      and sent_at is not null and subject = %s""",
                (tenant_id, thread_id, p["subject"]),
            )
            if cur.fetchone()[0]:
                utfall["låg redan i Skickat"] += 1
                continue

            cur.execute(
                """select status, count(*) from public.send_queue
                    where tenant_id = %s and thread_id = %s and status in ('queued', 'awaiting_review')
                    group by status""",
                (tenant_id, thread_id),
            )
            vantande = 0
            for kostatus, antal in cur.fetchall():
                vantande += antal
                utfall[f"  varav i kön som {kostatus}"] += antal
            cur.execute(
                """select count(*) from public.outreach_messages
                    where tenant_id = %s and thread_id = %s and direction = 'outbound'
                      and sent_at is null and kasserad_at is null""",
                (tenant_id, thread_id),
            )
            utkast = cur.fetchone()[0]
            if vantande or utkast:
                utfall["väntande Iris-utkast ställs in"] += max(vantande, utkast)
            utfall["mejl läggs i Skickat"] += 1
            if status in KONTAKTBAR:
                utfall["blir Kontaktat"] += 1
            if not args.apply:
                continue

            cur.execute(
                """update public.send_queue set status = 'cancelled'
                    where tenant_id = %s and thread_id = %s and status in ('queued', 'awaiting_review')""",
                (tenant_id, thread_id),
            )
            cur.execute(
                """update public.outreach_messages set kasserad_at = now()
                    where tenant_id = %s and thread_id = %s and direction = 'outbound'
                      and sent_at is null and kasserad_at is null""",
                (tenant_id, thread_id),
            )
            cur.execute(
                """insert into public.outreach_messages
                     (tenant_id, thread_id, direction, body, subject, humanizer_variant, sent_at,
                      fran_adress, fran_namn)
                   values (%s, %s, 'outbound', %s, %s, 'gmail', %s, %s, %s)""",
                (tenant_id, thread_id, p["body"], p["subject"], p["sent_at"],
                 AVSANDARE["fran_adress"], AVSANDARE["fran_namn"]),
            )
            if status in KONTAKTBAR:
                cur.execute(
                    "update public.prospects set status = 'contacted' where tenant_id = %s and id = %s",
                    (tenant_id, prospect_id),
                )
        if args.apply:
            conn.commit()
        else:
            conn.rollback()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    print(f"miljö: {args.env}  tenant: {args.slug}  poster: {len(poster)}  {'SKREV' if args.apply else 'torrkörning'}")
    for nyckel, antal in sorted(utfall.items()):
        print(f"  {nyckel}: {antal}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
