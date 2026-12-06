#!/usr/bin/env python3
"""Förläng ett test i development, så att main inte skriver över det.

    python scripts/spegel_behall.py --lista
    python scripts/spegel_behall.py --kund <slug> --timmar 72 --skal "prov av mejlvalet"
    python scripts/spegel_behall.py --alla --dagar 5 --skal "release-prov"
    python scripts/spegel_behall.py --kund <slug> --avsluta

Antons beslut 2026-12-07 (docs/BESLUT.md): development är en spegel av main,
och det som ändras i development skrivs över av main efter
railway_synk.TTL_TIMMAR. Ett längre test förlängs här, per kund eller för
alla, högst railway_synk.MAX_BEHALL_DAGAR. Förlängningen räknas från nu.
--avsluta lägger en förlängning som redan gått ut, så att nästa synk gör
kunden lik main igen (inom fönstret räknas fortfarande ändringens egen tid).

Skriver bara till development, och vägrar om databasen inte bär
spegelmarkören `development`. Skriver ut kundens kortnamn, aldrig kunddata.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import psycopg2  # noqa: E402

from railway_migrate import dsn  # noqa: E402
from railway_provision import env_read  # noqa: E402
from railway_synk import MAX_BEHALL_DAGAR, TTL_TIMMAR, las_behall  # noqa: E402


def lopetid(timmar: float | None, dagar: float | None, nu: datetime) -> datetime:
    """Ren funktion: förlängningens sluttid, högst MAX_BEHALL_DAGAR från nu."""
    langd = timedelta(hours=timmar or 0) + timedelta(days=dagar or 0)
    if langd <= timedelta(0):
        langd = timedelta(hours=TTL_TIMMAR)
    if langd > timedelta(days=MAX_BEHALL_DAGAR):
        sys.exit(f"En förlängning är högst {MAX_BEHALL_DAGAR} dagar. Förläng igen när den löper ut.")
    return nu + langd


def main() -> int:
    ap = argparse.ArgumentParser()
    vem = ap.add_mutually_exclusive_group()
    vem.add_argument("--kund", help="kundens slug eller id")
    vem.add_argument("--alla", action="store_true", help="alla kunder")
    ap.add_argument("--timmar", type=float)
    ap.add_argument("--dagar", type=float)
    ap.add_argument("--skal", default="", help="varför testet förlängs")
    ap.add_argument("--avsluta", action="store_true")
    ap.add_argument("--lista", action="store_true")
    args = ap.parse_args()

    dc = psycopg2.connect(dsn(env_read(), "development"), connect_timeout=20).cursor()
    dc.execute("select to_regclass('public.mirror_meta') is not null")
    if not dc.fetchone()[0]:
        sys.exit("AVBRYT: databasen saknar spegelmarkören. Det är inte development.")
    dc.execute("select environment from public.mirror_meta")
    if (dc.fetchone() or [None])[0] != "development":
        sys.exit("AVBRYT: spegelmarkören säger inte 'development'.")
    las_behall(dc, skriver=True)
    nu = datetime.now(timezone.utc)

    if args.lista or not (args.kund or args.alla):
        dc.execute(
            """select coalesce(t.slug, 'alla kunder'), b.behall_till, b.skal, b.satt_av
                 from public.spegel_behall b left join public.ss_tenants t on t.id = b.tenant_id
                where b.behall_till > now() order by b.behall_till desc"""
        )
        rader = dc.fetchall()
        print(f"Fönster utan förlängning: {TTL_TIMMAR} h. Aktiva förlängningar: {len(rader)}")
        for slug, till, skal, av in rader:
            print(f"  {slug:28} till {till:%Y-%m-%d %H:%M} UTC  {skal or ''}  ({av or 'okänd'})")
        return 0

    tenant = None
    if args.kund:
        dc.execute("select id::text, slug from public.ss_tenants where slug = %s or id::text = %s",
                   (args.kund, args.kund))
        rad = dc.fetchone()
        if not rad:
            sys.exit(f"Ingen kund med slug eller id {args.kund} i development.")
        tenant, slug = rad
    else:
        slug = "alla kunder"
    till = nu - timedelta(seconds=1) if args.avsluta else lopetid(args.timmar, args.dagar, nu)
    import getpass

    dc.execute(
        "insert into public.spegel_behall (tenant_id, behall_till, satt_av, skal) values (%s, %s, %s, %s)",
        (tenant, till, getpass.getuser(), args.skal or None),
    )
    if args.avsluta:
        dc.execute(
            "update public.spegel_behall set behall_till = %s where behall_till > now() and "
            "tenant_id is not distinct from %s::uuid",
            (till, tenant),
        )
    dc.connection.commit()
    print(f"{slug}: {'förlängningen avslutad' if args.avsluta else f'behålls till {till:%Y-%m-%d %H:%M} UTC'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
