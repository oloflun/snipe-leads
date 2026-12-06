"""Sätter en kunds Snajp-adress uttryckligen, till exempel buddy@<domänen>.

    python scripts/snajpadress.py --env development --kund <slug> --doman <avsändardomänen> --adress buddy
    python scripts/snajpadress.py ... --apply          # skriv
    python scripts/snajpadress.py --env main --lista --doman <avsändardomänen>

Varför: Snajp-adressen byggs annars av företagsnamnet när den skapas
(snajp-support/app/leads/avsandare.py: lokaldel_ur_namn). Ibland ska en kund
ha en bestämd adress innan domänen slagits på i tjänsten, som Buddy
(Sebbe 2026-12-07). Raden som skapas här är samma rad som tjänsten själv
hade skapat. När SNAJP_AVSANDARDOMAN sedan sätts hittar tjänsten den
(`sakra_snajp_adress` tar den som redan finns på domänen) och skapar ingen
ny.

Reglerna, samma som tjänstens:

* Lokaldelen är a–z, 0–9 och bindestreck, högst 40 tecken, och aldrig en
  adress som hör till domänen själv (postmaster, abuse …).
* En Snajp-adress tillhör en enda kund (unikt index, migration 186).
* En adress som redan skickat mejl byts aldrig: svar kan vara på väg till
  den. Skriptet vägrar då och säger varför.
* Mejlvalet och vidare-adressen rörs inte. Kunden väljer själv hur den
  skickar, och vart svaren går, under Inställningar › Mejl.

Torrkörning som standard. Anslutningen som railway_migrate.py.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

#: Samma lista som avsandare._RESERVERADE_LOKALDELAR (testet jämför dem).
RESERVERADE = {
    "postmaster", "abuse", "hostmaster", "webmaster", "security", "noc", "mailer-daemon",
    "noreply", "no-reply", "dmarc", "bounce", "bounces", "admin", "root", "support",
    "info", "kontakt", "hej", "svar", "snajp", "iris", "jev",
}

_DOMAN = re.compile(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")


def kontrollera(lokal: str, doman: str) -> str:
    """Hela adressen, eller ValueError med skälet."""
    lokal = (lokal or "").strip().lower()
    doman = (doman or "").strip().lower().rstrip(".")
    if "@" in lokal:
        lokal, given = lokal.split("@", 1)
        if given != doman:
            raise ValueError(f"adressen ligger på {given}, inte på {doman}")
    if not _DOMAN.fullmatch(doman):
        raise ValueError(f"domänen {doman!r} är ingen domän")
    if not re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,38}[a-z0-9])?", lokal) or "--" in lokal:
        raise ValueError("lokaldelen får bara ha a–z, 0–9 och enstaka bindestreck, högst 40 tecken")
    if lokal in RESERVERADE:
        raise ValueError(f"{lokal}@ hör till domänen själv och blir aldrig en kunds")
    return f"{lokal}@{doman}"


def planera(*, ny: str, doman: str, egen: dict | None, upptagen_av: str | None, skickade: int) -> tuple[str, str]:
    """Ren funktion: (åtgärd, förklaring). Åtgärden är `inget`, `skapa`,
    `byt` eller `vagra`. `egen`: kundens nuvarande Snajp-rad på domänen."""
    if upptagen_av:
        return "vagra", f"{ny} tillhör redan en annan kund ({upptagen_av})"
    if egen is None:
        return "skapa", f"skapar {ny}"
    if egen["adress"] == ny:
        return "inget", f"kunden har redan {ny}"
    if skickade:
        return "vagra", f"{egen['adress']} har skickat {skickade} mejl och byts inte (svar kan vara på väg)"
    return "byt", f"byter {egen['adress']} mot {ny} (inget skickat från den)"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--env", choices=("development", "main"), required=True)
    p.add_argument("--doman", required=True, help="avsändardomänen, samma som SNAJP_AVSANDARDOMAN")
    p.add_argument("--kund", help="kundens slug")
    p.add_argument("--adress", help="lokaldelen (eller hela adressen på domänen)")
    p.add_argument("--lista", action="store_true", help="visa alla Snajp-adresser på domänen")
    p.add_argument("--apply", action="store_true")
    a = p.parse_args()

    import psycopg2
    from railway_migrate import dsn
    from railway_provision import env_read

    doman = a.doman.strip().lower().rstrip(".")
    with psycopg2.connect(dsn(env_read(), a.env)) as conn, conn.cursor() as cur:
        if a.lista:
            cur.execute(
                """select t.slug, t.name, x.adress, coalesce(x.vidare_till, '')
                     from public.ss_avsandare x join public.ss_tenants t on t.id = x.tenant_id
                    where x.slag = 'snajp' and x.adress like %s order by 1""",
                (f"%@{doman}",),
            )
            for rad in cur.fetchall():
                print("  ", " | ".join(str(v) for v in rad))
            return 0
        if not (a.kund and a.adress):
            p.error("--kund och --adress krävs (eller --lista)")
        try:
            ny = kontrollera(a.adress, doman)
        except ValueError as fel:
            print(f"Nej: {fel}.")
            return 2
        cur.execute("select id, coalesce(name, '') from public.ss_tenants where slug = %s",
                    (a.kund,))
        kund = cur.fetchone()
        if not kund:
            print(f"Nej: ingen kund med sluggen {a.kund!r} i {a.env}.")
            cur.execute("select slug, name from public.ss_tenants where slug ilike %s or name ilike %s order by 1",
                        (f"%{a.kund}%", f"%{a.kund}%"))
            for slug, namn in cur.fetchall():
                print(f"   menade du: {slug} ({namn})")
            return 2
        tenant_id, namn = str(kund[0]), " ".join(str(kund[1]).split())[:120]
        cur.execute(
            "select t.slug from public.ss_avsandare x join public.ss_tenants t on t.id = x.tenant_id "
            "where x.slag = 'snajp' and x.adress = %s and x.tenant_id <> %s", (ny, tenant_id),
        )
        upptagen = cur.fetchone()
        cur.execute(
            "select id, adress from public.ss_avsandare where tenant_id = %s and slag = 'snajp' and adress like %s",
            (tenant_id, f"%@{doman}"),
        )
        r = cur.fetchone()
        egen = {"id": str(r[0]), "adress": r[1]} if r else None
        skickade = 0
        if egen and egen["adress"] != ny:
            cur.execute(
                "select count(*) from public.outreach_messages m join public.outreach_threads t on t.id = m.thread_id "
                "where t.tenant_id = %s and lower(m.fran_adress) = %s", (tenant_id, egen["adress"]),
            )
            skickade = cur.fetchone()[0]
        atgard, text = planera(ny=ny, doman=doman, egen=egen, upptagen_av=upptagen[0] if upptagen else None,
                               skickade=skickade)
        print(f"{a.env}: {a.kund} ({namn or 'utan namn'}): {text}.")
        if atgard == "vagra":
            return 2
        if atgard == "inget":
            return 0
        if not a.apply:
            print("Torrkörning: inget skrivet. Kör med --apply.")
            return 0
        if atgard == "skapa":
            cur.execute(
                "insert into public.ss_avsandare (tenant_id, namn, adress, slag, svarslage) "
                "values (%s, %s, %s, 'snajp', 'via_snajp')", (tenant_id, namn, ny),
            )
        else:
            cur.execute("update public.ss_avsandare set adress = %s, updated_at = now() where id = %s",
                        (ny, egen["id"]))
        conn.commit()
        print("Skrivet.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
