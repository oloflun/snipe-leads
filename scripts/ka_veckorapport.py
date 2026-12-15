#!/usr/bin/env python
"""Veckorapporten för den kodande agenten (planen 2026-12-13, uppgift 6.6).

    python scripts/ka_veckorapport.py --env development                 # förra hela veckan
    python scripts/ka_veckorapport.py --env main --vecka 2026-W49 --json
    LOKAL_DSN=postgresql://...@127.0.0.1:5432/ka_prov python scripts/ka_veckorapport.py --env lokal --sprak en

Andel lösta utan människa per spår, tid, varv, kostnad och skälen till överlämning, plus
räknaren (uppgift 5.4) och kedjans facit (uppgift 6.5, `scripts/ka_facit.py`, körs här utan nät
och utan modell). Rapporten byggs av `app/ka/veckorapport.py` och bär bara koder, tal, datum och
ärendenummer: inga kundord, och den går att klistra in var som helst.

Skriptet läser bara. Lösenordet till miljöns databas läses ur .env.deploy och skrivs aldrig ut.
Lokalt läses bara den databas som `LOKAL_DSN` pekar ut.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROT = Path(__file__).resolve().parent.parent
for _sokvag in (ROT / "scripts", ROT / "snajp-support"):
    if str(_sokvag) not in sys.path:
        sys.path.insert(0, str(_sokvag))

import ka_facit  # noqa: E402

from app.ka import veckorapport  # noqa: E402


def tolka(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Veckorapporten för den kodande agenten (uppgift 6.6).")
    p.add_argument("--env", required=True, choices=["main", "development", "lokal"],
                   help="miljöns databas; lokal kräver LOKAL_DSN")
    p.add_argument("--vecka", help="ISO-veckan, till exempel 2026-W49 (förval: förra hela veckan)")
    p.add_argument("--json", action="store_true", help="rapporten som json")
    p.add_argument("--sprak", choices=["sv", "en"], default="sv", help="textens språk")
    p.add_argument("--utan-facit", action="store_true", help="kör inte kedjans facit")
    return p.parse_args(argv)


def adress(env: str) -> str:
    """Databasens adress för miljön. Lokalt bara den `LOKAL_DSN` pekar ut, aldrig en standard."""
    if env == "lokal":
        dsn = os.environ.get("LOKAL_DSN", "")
        if not dsn:
            sys.exit("--env lokal kräver LOKAL_DSN.")
        return dsn
    from railway_migrate import dsn, env_read

    return dsn(env_read(), env)


async def kor(storage: Any, *, sedan: datetime, till: datetime, med_facit: bool = True) -> dict[str, Any]:
    """Facit och rapporten. Facit kör sina rader med egen händelseloop, därför i en egen tråd."""
    facit = await asyncio.to_thread(ka_facit.sammanstall) if med_facit else None
    return await veckorapport.hamta(storage, sedan=sedan, till=till, facit=facit)


async def _main(args: argparse.Namespace) -> int:
    import asyncpg

    from app.storage.postgres import PostgresStorage

    if args.vecka:
        try:
            sedan, till, _ = veckorapport.vecka_ur_text(args.vecka)
        except ValueError as fel:
            sys.exit(str(fel))
    else:
        sedan, till, _ = veckorapport.veckans_granser(datetime.now(timezone.utc))
    # Skriptet läser bara, och databasen håller det: varje transaktion är skrivskyddad.
    pool = await asyncpg.create_pool(adress(args.env), min_size=1, max_size=2,
                                     server_settings={"default_transaction_read_only": "on"})
    try:
        rapport = await kor(PostgresStorage(pool), sedan=sedan, till=till, med_facit=not args.utan_facit)
    finally:
        await pool.close()
    if args.json:
        print(json.dumps(rapport, ensure_ascii=False, indent=2))
    else:
        print(veckorapport.som_text(rapport, args.sprak), end="")
    return 0


def main(argv: list[str] | None = None) -> int:
    return asyncio.run(_main(tolka(argv)))


if __name__ == "__main__":
    sys.exit(main())
