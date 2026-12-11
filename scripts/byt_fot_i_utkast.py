#!/usr/bin/env python
"""Bygger om foten i en kunds osända utkast efter kundens nuvarande val. Torrkörning som standard.

    python scripts/byt_fot_i_utkast.py --env main --kund kund-62efc34e           # visar bara
    python scripts/byt_fot_i_utkast.py --env main --kund kund-62efc34e --apply

Skälet (Anton 2026-12-11): foten byggs om när ett utkast godkänns
(scheduler._fot_vid_godkannande), så det som skickas följer alltid kundens val.
Men utkasten som väntar på granskning visar foten de köades med. Byter en kund
form på foten (jag-form, den minimala foten) ser granskaren den gamla tills
utkastet godkänns. Det här skriptet bygger om foten i de osända utkasten med
samma kod som utskicket (`utskicksfot.bygg_fot`, underlaget ur
`leads_tools._fotunderlag`).

Varje utkast behåller sin egen avregistreringslänk, sitt språk och sin form:
en fot med stycket om personuppgifter är till en namngiven person, och en fot
som nämner Kaspr behåller källan (Kasprs villkor). Utkast utan fot eller utan
länk rörs inte. Status och godkännande rörs inte: foten är kodens text.

Ingen mejltext skrivs ut, bara antal. Lösenordet läses ur .env.deploy.
"""

from __future__ import annotations

import argparse
import asyncio
import re
import sys
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROT / "scripts"))
sys.path.insert(0, str(ROT / "snajp-support"))

import asyncpg  # noqa: E402
from railway_migrate import dsn, env_read  # noqa: E402

from app.agent.leads_tools import _fotunderlag  # noqa: E402
from app.leads.utskicksfot import KALLOR, bygg_fot, byt_fot  # noqa: E402
from app.storage.postgres import PostgresStorage  # noqa: E402

_LANK = re.compile(r"https?://[^\s/]+/(?:a|avregistrera)/[A-Za-z0-9]+")
_FOTSTART = "\n--\n"


def ny_text(body: str, underlag: dict) -> str | None:
    """Utkastets text med foten ombyggd, eller None när det inte finns en fot att byta."""
    i = body.rfind(_FOTSTART)
    if i < 0:
        return None
    gammal = body[i:]
    lank = _LANK.search(gammal)
    if not lank:
        return None
    kaspr = "kaspr" in gammal.lower()
    fot = bygg_fot(
        **{**underlag, "minimal": underlag["minimal"] and not kaspr},
        lank=lank.group(0),
        kalla=KALLOR["kaspr"] if kaspr else KALLOR[None],
        personlig=kaspr or "personuppgiftsansvarig" in gammal,
        sprak="en" if "?l=en" in gammal or "Click here" in gammal else "sv",
    )
    return byt_fot(body, fot=fot)


async def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--env", required=True, choices=["main", "development"])
    p.add_argument("--kund", required=True, help="kundens slug eller id")
    p.add_argument("--apply", action="store_true", help="skriv ändringarna")
    args = p.parse_args()

    pool = await asyncpg.create_pool(dsn(env_read(), args.env), min_size=1, max_size=2)
    try:
        async with pool.acquire() as conn:
            rad = await conn.fetchrow("select id from ss_tenants where slug = $1 or id::text = $1", args.kund)
        if not rad:
            raise SystemExit(f"Ingen kund med slug eller id {args.kund!r}.")
        tenant_id = str(rad["id"])
        storage = PostgresStorage(pool)
        # Den publika adressen behövs inte här: varje utkast behåller sin egen länk.
        _, underlag = await _fotunderlag(storage, tenant_id)
        if not underlag["foretagsnamn"]:
            raise SystemExit("Företagsnamnet saknas i kundregistret. Inget ändrat.")
        print(f"[{args.env}] {underlag['foretagsnamn']}: minimal fot = {underlag['minimal']}, jag-form = {underlag['jag']}, policylänk = {bool(underlag['policy_url'])}")

        utkast = await storage.osanda_utkast(tenant_id)
        byten: list[tuple[str, str]] = []
        utan_fot = 0
        for u in utkast:
            body = u.get("body") or ""
            ny = ny_text(body, underlag)
            if ny is None:
                utan_fot += 1
            elif ny != body:
                byten.append((str(u["message_id"]), ny))
        print(f"{len(utkast)} osända utkast: {len(byten)} får ny fot, {len(utkast) - len(byten) - utan_fot} har den redan, {utan_fot} utan fot att byta.")
        if byten and args.apply:
            await storage.skriv_utkasttexter(tenant_id, byten)
            print(f"{len(byten)} utkast skrivna.")
        elif byten:
            print("Inget ändrat; kör med --apply.")
    finally:
        await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
