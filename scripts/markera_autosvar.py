#!/usr/bin/env python
"""Märker autosvar som redan ligger i leads-trådarna. Torrkörning som standard.

    python scripts/markera_autosvar.py                              # development, visar antal
    python scripts/markera_autosvar.py --apply                      # gör det (development)
    python scripts/markera_autosvar.py --env main --apply --main-godkand

Antons ord 2026-12-04: "Se även till att autosvar som dessa slutar klassas som
riktiga konversationer". Nya svar märks av app/leads/svar.py (migration 174).
Det här skriptet går igenom de inkomna meddelanden som kom före ändringen med
samma regel (app/leads/autosvar.py), märker dem och räknar om trådens
last_inbound_at ur de riktiga svaren. Trådar som bara har autosvar försvinner
då ur Konversationer och följs upp igen av svepet.

Skydd:
- Kräver migration 174 (kolumnen autosvar). Avbryter annars.
- Prospektets status och svarsklass rörs inte. Står ett lead som Svarat bara
  på grund av ett autosvar sätts det tillbaka till 'contacted', men bara om
  tråden saknar riktiga svar, inget manuellt steg och status är 'replied'.
- Olästa notiser om autosvaren markeras som lästa.
- Main kräver --main-godkand (produktionsdata, Antons ord gäller).
- Allt i EN transaktion. Inga adresser eller mejltexter skrivs ut, bara antal.
Lösenordet läses ur .env.deploy och skrivs aldrig ut.
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))


def _ladda(namn: str):
    fil = REPO / "snajp-support" / "app" / "leads" / f"{namn}.py"
    spec = importlib.util.spec_from_file_location(namn, fil)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


autosvar = _ladda("autosvar")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--env", choices=("development", "main"), default="development")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--main-godkand", action="store_true")
    args = parser.parse_args()
    if args.env == "main" and args.apply and not args.main_godkand:
        sys.exit("AVBRYT: main kräver --main-godkand (Antons ord).")

    import psycopg2

    from railway_migrate import anslutning

    conn = psycopg2.connect(anslutning(args.env), connect_timeout=20)
    try:
        cur = conn.cursor()
        cur.execute(
            "select 1 from information_schema.columns "
            "where table_name = 'outreach_messages' and column_name = 'autosvar'"
        )
        if cur.fetchone() is None:
            sys.exit("AVBRYT: kolumnen outreach_messages.autosvar saknas (kör migration 174 först).")

        cur.execute(
            "select id, tenant_id, thread_id, body from outreach_messages "
            "where direction = 'inbound' and not autosvar"
        )
        traffar = [(mid, tid, trad) for mid, tid, trad, body in cur.fetchall() if autosvar.ar_autosvar(body or "")]
        tradar = sorted({(tid, trad) for _, tid, trad in traffar})
        print(f"{args.env}: {len(traffar)} autosvar i {len(tradar)} trådar hos {len({t for t, _ in tradar})} kunder.")
        if not traffar:
            return 0

        for mid, tid, trad in traffar:
            cur.execute("update outreach_messages set autosvar = true where id = %s and tenant_id = %s", (mid, tid))
        utan_svar = 0
        aterstallda = 0
        for tid, trad in tradar:
            cur.execute(
                """
                update outreach_threads t
                   set last_inbound_at = (
                     select max(m.sent_at) from outreach_messages m
                      where m.tenant_id = t.tenant_id and m.thread_id = t.id
                        and m.direction = 'inbound' and not m.autosvar)
                 where t.tenant_id = %s and t.id = %s
                returning t.last_inbound_at, t.prospect_id, t.steg
                """,
                (tid, trad),
            )
            senast, prospekt, steg = cur.fetchone()
            if senast is not None:
                continue
            utan_svar += 1
            cur.execute(
                "update lead_handelser set last_at = now() "
                "where tenant_id = %s and thread_id = %s and notis and last_at is null",
                (tid, trad),
            )
            if prospekt and steg is None:
                cur.execute(
                    "update prospects set status = 'contacted' where tenant_id = %s and id = %s and status = 'replied'",
                    (tid, prospekt),
                )
                aterstallda += cur.rowcount
        print(f"Trådar som nu saknar riktiga svar (ut ur Konversationer): {utan_svar}.")
        print(f"Leads tillbaka från Svarat till Kontaktad: {aterstallda}.")
        if args.apply:
            conn.commit()
            print("Sparat.")
        else:
            conn.rollback()
            print("Torrkörning: inget sparat. Kör med --apply.")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
