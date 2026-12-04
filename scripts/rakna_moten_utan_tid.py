#!/usr/bin/env python
"""Räknar äldre leads i Möte bokat som saknar en mötespost. Bara torrkörning.

    python scripts/rakna_moten_utan_tid.py                  # development
    python scripts/rakna_moten_utan_tid.py --env main

Planen 2026-12-04, del E steg 15 och beslut 5. Före migration 179 satte ett
positivt svar leadet som Möte (prospects.status = 'meeting') utan tid, och
människor satte steget för hand. De leadsen behåller sin status (att flytta
dem skulle ändra kundernas tal, och mötet kan vara bokat utanför Snajp) och
ska få en mötespost i läget `utan_tid`, så att de syns som "Ange tid".

Det här steget RÄKNAR bara: per kund hur många leads i Möte (eller Vunnen)
som saknar en mötespost, hur många av dem som har en tråd, och hur många som
är arkiverade. Att skapa posterna är nästa steg och görs genom
app/leads/moten.py (`bekrafta_manuellt` utan tid), efter att Anton sett
siffrorna. Iris skriver aldrig på eget initiativ till prospekten i de gamla
trådarna.

Inga namn, adresser eller texter skrivs ut, bara antal och kundens id.
Lösenordet läses ur .env.deploy och skrivs aldrig ut.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

#: Lägen där en mötespost redan finns för leadet (migration 179).
MED_POST = ("forhandlas", "bekraftad", "inbjuden", "accepterad", "ombokas", "genomford", "uteblev", "utan_tid")


def rakna(
    prospekt: Iterable[tuple[Any, Any, Any, Any, Any]],
    moten: Iterable[tuple[Any, Any, Any]],
) -> dict[str, Any]:
    """Ren funktion, utan databas.

    `prospekt`: (prospect_id, tenant_id, status, arkiverad_at, thread_id) för
    leads i Möte eller Vunnen. `moten`: (tenant_id, prospect_id, lage).

    Svarar med antalen totalt och per kund, och vilka leads som skulle få en
    post (bara id:n)."""
    med_post = {(str(t), str(p)) for t, p, lage in moten if lage in MED_POST}
    att_skapa: list[str] = []
    per_kund: Counter[str] = Counter()
    utan_trad = arkiverade = redan = 0
    for pid, tenant, _status, arkiverad, trad in prospekt:
        if (str(tenant), str(pid)) in med_post:
            redan += 1
            continue
        if arkiverad:
            arkiverade += 1
            continue
        if not trad:
            utan_trad += 1
        att_skapa.append(str(pid))
        per_kund[str(tenant)] += 1
    return {
        "att_skapa": len(att_skapa),
        "redan_med_post": redan,
        "arkiverade": arkiverade,
        "utan_trad": utan_trad,
        "per_kund": dict(per_kund),
        "prospekt": att_skapa,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--env", choices=("development", "main"), default="development")
    args = parser.parse_args()

    import psycopg2

    from railway_migrate import anslutning

    conn = psycopg2.connect(anslutning(args.env), connect_timeout=20)
    try:
        conn.set_session(readonly=True)
        cur = conn.cursor()
        cur.execute("select 1 from information_schema.tables where table_name = 'lead_moten'")
        if cur.fetchone() is None:
            sys.exit("AVBRYT: tabellen lead_moten saknas (kör migration 179 först).")
        cur.execute(
            """
            select p.id, p.tenant_id, p.status, p.arkiverad_at,
                   (select t.id from outreach_threads t where t.prospect_id = p.id and t.tenant_id = p.tenant_id limit 1)
              from prospects p
             where p.status in ('meeting', 'won') and coalesce(p.origin, '') not in ('test', 'example')
            """
        )
        prospekt = cur.fetchall()
        cur.execute("select tenant_id, prospect_id, lage from lead_moten")
        utfall = rakna(prospekt, cur.fetchall())
    finally:
        conn.rollback()
        conn.close()

    print(f"{args.env}: {utfall['att_skapa']} leads i Möte bokat eller Vunnen saknar en mötespost.")
    print(f"  Varav utan tråd (en tråd skapas med posten): {utfall['utan_trad']}.")
    print(f"  Har redan en mötespost: {utfall['redan_med_post']}. Arkiverade, räknas inte: {utfall['arkiverade']}.")
    for tenant, antal in sorted(utfall["per_kund"].items(), key=lambda x: -x[1]):
        print(f"  Kund {tenant}: {antal}")
    print("Torrkörning: inget skrivet. Posterna skapas i nästa steg, efter Antons ja.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
