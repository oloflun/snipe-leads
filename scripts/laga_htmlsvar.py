#!/usr/bin/env python
"""Lagar inkomna mejl som lästes in som rå HTML. Torrkörning som standard.

    python scripts/laga_htmlsvar.py --env main                       # visar bara antal
    python scripts/laga_htmlsvar.py --env main --kund snajp --apply  # en kund
    python scripts/laga_htmlsvar.py --env main --tabell svar --apply # bara leadsvaren

Skälet (Snajp 2026-12-11): ett svar utan textdel (Outlook i mobilen,
ärendesystem) sparades med HTML-koden som den stod, och konversationen visade
taggar och stilar i stället för svaret. Inläsningen är rättad
(app/email_pipeline/htmltext.py); det här skriptet lagar det som redan låg
sparat, med samma funktion.

Två tabeller: leadsvaren (`outreach_messages`, inkomna) och kundtjänstens
inkorg (`ss_emails`). Bara rader vars text ÄR HTML-kod rörs
(htmltext.ser_ut_som_html). Texten före bytet sparas i en reservfil utanför
repot, så att bytet går att göra ogjort. Inläsningen klippte texten vid 8 000
tecken: ett långt mejl kan därför sakna slutet också efter lagningen.

Ingen mejltext skrivs ut, bara antal och längder. Lösenordet läses ur
.env.deploy och skrivs aldrig ut.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROT / "scripts"))
sys.path.insert(0, str(ROT / "snajp-support"))

import asyncpg  # noqa: E402
from railway_migrate import dsn, env_read  # noqa: E402

from app.email_pipeline.htmltext import html_till_text, ser_ut_som_html  # noqa: E402

#: Grovt urval i databasen; `ser_ut_som_html` avgör sedan rad för rad.
_URVAL = r"<(!doctype|html|body|div|p|table|span|br)[\s>/]"

TABELLER = {
    "svar": ("outreach_messages", "body", "direction = 'inbound'"),
    "inkorg": ("ss_emails", "body_text", "true"),
}


async def _kund_id(conn: asyncpg.Connection, kund: str | None) -> str | None:
    if not kund:
        return None
    rad = await conn.fetchrow("select id from ss_tenants where slug = $1 or id::text = $1", kund)
    if not rad:
        raise SystemExit(f"Ingen kund med slug eller id {kund!r}.")
    return str(rad["id"])


async def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--env", required=True, choices=["main", "development"])
    p.add_argument("--kund", help="slug eller id; utan: alla kunder")
    p.add_argument("--tabell", choices=[*TABELLER, "alla"], default="alla")
    p.add_argument("--apply", action="store_true", help="skriv ändringarna")
    args = p.parse_args()

    conn = await asyncpg.connect(dsn(env_read(), args.env))
    try:
        kund = await _kund_id(conn, args.kund)
        reserv: list[dict] = []
        for namn, (tabell, kolumn, villkor) in TABELLER.items():
            if args.tabell not in (namn, "alla"):
                continue
            rader = await conn.fetch(
                f"select id, tenant_id, {kolumn} as text from public.{tabell} "
                f"where {villkor} and {kolumn} ~* $1 and ($2::uuid is null or tenant_id = $2::uuid)",
                _URVAL, kund,
            )
            per_kund: Counter[str] = Counter()
            andrade = 0
            for rad in rader:
                gammal = rad["text"] or ""
                if not ser_ut_som_html(gammal):
                    continue
                ny = html_till_text(gammal)
                if not ny.strip() or ny == gammal:
                    continue  # en tom text lagar ingenting: raden står kvar
                per_kund[str(rad["tenant_id"])[:8]] += 1
                reserv.append({"tabell": tabell, "kolumn": kolumn, "id": str(rad["id"]), "tenant_id": str(rad["tenant_id"]), "text": gammal})
                if args.apply:
                    # Bara om texten står kvar som vi läste den: en samtidig ändring vinner.
                    utfall = await conn.execute(
                        f"update public.{tabell} set {kolumn} = $1 where id = $2 and tenant_id = $3 and {kolumn} = $4",
                        ny, rad["id"], rad["tenant_id"], gammal,
                    )
                    andrade += int(utfall.split()[-1])
            utfall = f"{andrade} lagade" if args.apply else f"{sum(per_kund.values())} skulle lagas"
            print(f"{namn} ({tabell}): {utfall} av {len(rader)} i urvalet, per kund: {dict(per_kund)}")
        if reserv and args.apply:
            fil = Path(tempfile.gettempdir()) / f"htmlsvar-{args.env}-{datetime.now():%Y%m%d-%H%M%S}.json"
            fil.write_bytes(json.dumps(reserv, ensure_ascii=False).encode("utf-8"))
            print(f"Texterna före bytet: {fil}")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
