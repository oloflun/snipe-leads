#!/usr/bin/env python
"""Räknar hur många äldre leadssvar som går att para med sitt mejl i inkorgen. Bara torrkörning.

    python scripts/rakna_svarsavsandare.py                  # development
    python scripts/rakna_svarsavsandare.py --env main

Fel 4 (planen 2026-12-04, del A steg 10). Migration 175 sparar avsändaren på
nya svar (outreach_messages.avsandare_epost). Svar från före migrationen
saknar den. Avsändaren finns på mejlet i inkorgen (ss_emails.from_email), men
det finns ingen främmande nyckel från meddelandet till mejlet.

Kopplingen prövas så här, och bara en parning som håller i alla led räknas:

1. Inkorgens beslutslogg (ss_decision_log, event 'lead') pekar ut mejlet och
   tråden det hanterades i (`detail->>'thread_id'`), skriven av
   email_pipeline/processor.py:_hantera_lead.
2. Meddelandets text är exakt mejlets text (svar.py sparar `body_text` som det
   kom), i samma tråd och hos samma kund.
3. Parningen är entydig åt båda håll: ett mejl, ett meddelande.

Allt annat (flera möjliga, inget mejl, svar inlagda via API:t) räknas som
tvetydigt eller oparat och skulle lämnas tomt.

Skriptet SKRIVER INGENTING. Om de parade ska fyllas i bakåt är ett eget beslut
(Antons): siffrorna här är underlaget. Inga adresser eller mejltexter skrivs
ut, bara antal. Lösenordet läses ur .env.deploy och skrivs aldrig ut.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))


def _nyckel(tenant: Any, trad: Any, text: str | None) -> tuple[str, str, str]:
    return str(tenant), str(trad), (text or "").strip()


def para(
    meddelanden: Iterable[tuple[Any, Any, Any, str | None]],
    mejl: Iterable[tuple[Any, Any, Any, str | None, str | None, str | None]],
) -> dict[str, Any]:
    """Ren funktion, utan databas.

    `meddelanden`: (id, tenant_id, thread_id, body) för inkomna svar utan avsändare.
    `mejl`: (email_id, tenant_id, thread_id ur beslutsloggen, body_text, from_email, kontaktadress).

    Svarar med antalen och, per parat meddelande, mejlets id (aldrig adressen)."""
    per_nyckel_m: dict[tuple, list] = defaultdict(list)
    for mid, tenant, trad, body in meddelanden:
        per_nyckel_m[_nyckel(tenant, trad, body)].append(mid)
    per_nyckel_e: dict[tuple, list] = defaultdict(list)
    for eid, tenant, trad, body, fran, kontakt in mejl:
        per_nyckel_e[_nyckel(tenant, trad, body)].append((eid, fran, kontakt))

    parade: dict[Any, Any] = {}
    tvetydiga = 0
    annan_avsandare = 0
    for nyckel, mids in per_nyckel_m.items():
        if not nyckel[2]:
            tvetydiga += len(mids)
            continue
        kandidater = {e[0]: e for e in per_nyckel_e.get(nyckel, [])}
        if not kandidater:
            continue
        if len(mids) != 1 or len(kandidater) != 1:
            tvetydiga += len(mids)
            continue
        eid, fran, kontakt = next(iter(kandidater.values()))
        parade[mids[0]] = eid
        if fran and str(fran).strip().casefold() != str(kontakt or "").strip().casefold():
            annan_avsandare += 1
    totalt = sum(len(v) for v in per_nyckel_m.values())
    return {
        "utan_avsandare": totalt,
        "parade": len(parade),
        "tvetydiga": tvetydiga,
        "oparade": totalt - len(parade) - tvetydiga,
        "annan_avsandare": annan_avsandare,
        "par": parade,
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
        cur.execute(
            "select 1 from information_schema.columns "
            "where table_name = 'outreach_messages' and column_name = 'avsandare_epost'"
        )
        if cur.fetchone() is None:
            sys.exit("AVBRYT: kolumnen outreach_messages.avsandare_epost saknas (kör migration 175 först).")
        cur.execute(
            "select id, tenant_id, thread_id, body from outreach_messages "
            "where direction = 'inbound' and avsandare_epost is null"
        )
        meddelanden = cur.fetchall()
        cur.execute(
            """
            select e.id, e.tenant_id, d.detail->>'thread_id', e.body_text, e.from_email, p.contact_email
              from ss_decision_log d
              join ss_emails e on e.id = d.email_id and e.tenant_id = d.tenant_id
              left join outreach_threads t on t.id::text = d.detail->>'thread_id' and t.tenant_id = d.tenant_id
              left join prospects p on p.id = t.prospect_id
             where d.event = 'lead' and coalesce(d.detail->>'thread_id', '') <> ''
            """
        )
        utfall = para(meddelanden, cur.fetchall())
    finally:
        conn.rollback()
        conn.close()

    print(f"{args.env}: {utfall['utan_avsandare']} inkomna svar saknar avsändare.")
    print(f"  Entydigt parade med sitt mejl: {utfall['parade']}"
          f" (varav {utfall['annan_avsandare']} från någon annan än kontakten).")
    print(f"  Tvetydiga (flera möjliga mejl eller meddelanden, eller tom text): {utfall['tvetydiga']}.")
    print(f"  Utan mejl i inkorgen (t.ex. inlagda via API:t): {utfall['oparade']}.")
    print("Torrkörning: inget skrivet. Att fylla i bakåt är ett eget beslut.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
