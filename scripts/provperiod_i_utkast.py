#!/usr/bin/env python
"""Byter provperiodens längd från tre till två månader i utkast som inte gått ut.
Torrkörning som standard.

    python scripts/provperiod_i_utkast.py                    # visar vad som skulle ändras (development)
    python scripts/provperiod_i_utkast.py --bara-antal       # bara antalen, inga meningar
    python scripts/provperiod_i_utkast.py --kund snajp       # en kund (kan upprepas)
    python scripts/provperiod_i_utkast.py --apply            # gör det (development)
    python scripts/provperiod_i_utkast.py --env main --apply --main-godkand

Antons beslut 2026-11-30 (handoffen § 2.4): provperioden är två månader, också
i utkast som redan är skrivna, och inget utkast i kön får gå ut oändrat. Spärren
i sändvägen (scheduler, `provperiod_tre_manader`) håller de gamla utkasten;
det här skriptet skriver om dem, utan modell: bara talet byts ("tre" mot
"två", "3" mot "2", "three" mot "two"), allt annat står tecken för tecken som
förut (`app/leads/provperiod.py:med_tva_manader`).

Vad som händer med ett utkast:

- **Skrivs om** när varje ställe där spärren slår till är provperiodens längd:
  ordet om provet (pilot, provperiod, kostnadsfri, gratis …) står i samma
  mening, och meningen talar inte om tre månader bakåt i tiden.
- **Lämnas till en människa** när något ställe är oklart ("Vi har en
  kostnadsfri pilot. Ni öppnade butiken för tre månader sedan."). Inget i det
  utkastet ändras, spärren håller det kvar, och meddelandets id skrivs ut.

Köposten: ett utkast som spärren redan lagt i granskning får spärrens skäl
borttaget (texten nämner inte längre tre månader) och står kvar i granskningen;
spärren tog godkännandet, så en människa säger ja till den nya lydelsen. Ett
godkänt utkast som sändaren inte hunnit till behåller sitt godkännande och går
ut med två månader, om inte `--till-granskning` anges: då läggs också de i
granskningskön utan godkännande.

Skydd:
- Bara utkast: `direction='outbound'`, `sent_at` och `kasserad_at` null. Ett
  skickat mejl ändras aldrig.
- Bara Snajps egna avsändare som standard (samma som spärren,
  `provperiod.KUNDER_STANDARD`): en annan kunds egen provperiod på tre månader
  rörs inte. `--kund` eller `--alla-kunder` ändrar urvalet.
- Varje ändring skrivs bara om texten är den som lästes; ett utkast som någon
  hann ändra under körningen hoppas över och räknas.
- Efter omskrivningen prövas varje text mot spärrens fråga: slår den
  fortfarande till avbryts allt och rullas tillbaka.
- Main kräver --main-godkand (produktionsdata, Antons ord gäller).
- Allt i EN transaktion. Inga adresser skrivs ut; meningarna som visas är
  erbjudandets, ihopräknade över alla utkast.
Lösenordet läses ur .env.deploy och skrivs aldrig ut.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

MILJOER = ("development", "main")
SPARRENS_REGEL = "provperiod_tre_manader"
SPARRENS_NYCKLAR = ("send_guard_regel", "send_guard_skal", "send_guard_skal_en")
GODKANNANDETS_NYCKLAR = ("approved_by", "via", "godkand_at", "godkand_i")


def _ladda(namn: str):
    """En modul i app/leads laddad direkt ur filen: provperiod.py beror bara på
    standardbiblioteket, medan paketet app drar in hela backendens beroenden."""
    fil = REPO / "snajp-support" / "app" / "leads" / f"{namn}.py"
    spec = importlib.util.spec_from_file_location(namn, fil)
    modul = importlib.util.module_from_spec(spec)
    sys.modules[namn] = modul  # dataclass slår upp sin modul under import
    spec.loader.exec_module(modul)
    return modul


provperiod = _ladda("provperiod")

#: Varje utkast som inte gått ut, med trådens senaste köpost.
URVAL = """
    select m.id, t.slug, m.subject, m.body, q.id, q.status, q.gate_checks
      from outreach_messages m
      join ss_tenants t on t.id = m.tenant_id
      left join lateral (
        select id, status, gate_checks from send_queue
         where tenant_id = m.tenant_id and thread_id = m.thread_id
         order by scheduled_at desc limit 1
      ) q on true
     where m.direction = 'outbound' and m.sent_at is null and m.kasserad_at is null
       and (%(alla)s or t.slug = any(%(kunder)s))
     order by t.slug, m.created_at, m.id
"""


@dataclass(frozen=True)
class Utkast:
    id: str
    slug: str
    subject: str
    body: str
    ko_id: str | None = None
    ko_status: str | None = None
    grindar: dict = field(default_factory=dict)

    @property
    def godkant(self) -> bool:
        return self.grindar.get("approved_by") == "human"

    @property
    def hallet_av_sparren(self) -> bool:
        return self.grindar.get("send_guard_regel") == SPARRENS_REGEL


@dataclass(frozen=True)
class Andring:
    utkast: Utkast
    subject: str
    body: str
    meningar: tuple[tuple[str, str], ...]


@dataclass
class Plan:
    lasta: int = 0
    andras: list[Andring] = field(default_factory=list)
    for_hand: list[Utkast] = field(default_factory=list)


def _grindar(varde) -> dict:
    """gate_checks som dict (psycopg2 avkodar jsonb; en äldre rad kan bära en sträng)."""
    if isinstance(varde, str):
        try:
            varde = json.loads(varde)
        except ValueError:
            return {}
    return varde if isinstance(varde, dict) else {}


def utkast_ur_rad(rad) -> Utkast:
    msg_id, slug, subject, body, ko_id, ko_status, grindar = rad
    return Utkast(
        id=str(msg_id), slug=slug, subject=subject or "", body=body or "",
        ko_id=str(ko_id) if ko_id else None, ko_status=ko_status, grindar=_grindar(grindar),
    )


def planera(utkast: list[Utkast]) -> Plan:
    """Vad som ska ändras och vad som lämnas till en människa. Rör inget."""
    plan = Plan(lasta=len(utkast))
    for u in utkast:
        if not provperiod.namner_tre_manaders_provperiod(u.subject, u.body):
            continue
        amne, text = provperiod.med_tva_manader(u.subject), provperiod.med_tva_manader(u.body)
        if amne.oklara or text.oklara or not (amne.bytta or text.bytta):
            plan.for_hand.append(u)
            continue
        if provperiod.namner_tre_manaders_provperiod(amne.text, text.text):
            raise RuntimeError(f"utkastet {u.id} nämner tre månaders provperiod också efter omskrivningen")
        plan.andras.append(Andring(u, amne.text, text.text, amne.bytta + text.bytta))
    return plan


def nya_grindar(u: Utkast, *, nu: str, till_granskning: bool) -> tuple[str | None, dict]:
    """Köpostens nya status (None = oförändrad) och grindanteckningar."""
    grindar = dict(u.grindar)
    status = None
    if u.hallet_av_sparren:
        for nyckel in SPARRENS_NYCKLAR:
            grindar.pop(nyckel, None)
    if till_granskning and u.godkant and u.ko_status == "queued":
        for nyckel in GODKANNANDETS_NYCKLAR:
            grindar.pop(nyckel, None)
        grindar["till_granskning"] = "provperiod_i_utkast"
        status = "awaiting_review"
    grindar["provperiod_omskriven"] = nu
    return status, grindar


def rapport(plan: Plan, *, visa: int, till_granskning: bool) -> None:
    print(f"Utkast som inte gått ut: {plan.lasta}")
    print(f"Nämner tre månaders provperiod: {len(plan.andras) + len(plan.for_hand)}")
    print(f"  skrivs om till två månader: {len(plan.andras)}")
    per = Counter((a.utkast.slug, a.utkast.ko_status or "utan köpost") for a in plan.andras)
    for (slug, status), n in sorted(per.items()):
        print(f"    {slug}, {status}: {n}")
    hallna = sum(1 for a in plan.andras if a.utkast.hallet_av_sparren)
    godkanda = sum(1 for a in plan.andras if a.utkast.godkant and a.utkast.ko_status == "queued")
    print(f"  varav hållna av spärren (står kvar i granskningen, utan spärrens skäl): {hallna}")
    if till_granskning:
        print(f"  varav godkända som läggs i granskningskön utan godkännande: {godkanda}")
    else:
        print(f"  varav godkända som går ut med två månader (--till-granskning lägger dem i granskning): {godkanda}")
    print(f"  lämnas till en människa (oklart ställe, inget ändras): {len(plan.for_hand)}")
    for u in plan.for_hand[:50]:
        print(f"    {u.slug}, {u.ko_status or 'utan köpost'}: meddelande {u.id}")
    if len(plan.for_hand) > 50:
        print(f"    … och {len(plan.for_hand) - 50} till")
    if visa > 0 and plan.andras:
        meningar = Counter(par for a in plan.andras for par in a.meningar)
        print(f"Meningarna som ändras ({len(meningar)} olika, de {min(visa, len(meningar))} vanligaste):")
        for (fore, efter), n in meningar.most_common(visa):
            print(f"  {n} st")
            print(f"    före:  {fore}")
            print(f"    efter: {efter}")


def verkstall(cur, plan: Plan, *, nu: str, till_granskning: bool) -> tuple[int, int]:
    """Skriver ändringarna. Returnerar (ändrade, hoppade för att texten hunnit ändras)."""
    andrade = hoppade = 0
    for a in plan.andras:
        u = a.utkast
        cur.execute(
            "update outreach_messages set subject = %s, body = %s"
            " where id = %s and sent_at is null and kasserad_at is null and subject = %s and body = %s",
            (a.subject, a.body, u.id, u.subject, u.body),
        )
        if cur.rowcount != 1:
            hoppade += 1
            continue
        andrade += 1
        if not u.ko_id:
            continue
        status, grindar = nya_grindar(u, nu=nu, till_granskning=till_granskning)
        if status:
            cur.execute(
                "update send_queue set status = %s, gate_checks = %s::jsonb where id = %s and status = 'queued'",
                (status, json.dumps(grindar), u.ko_id),
            )
        else:
            cur.execute(
                "update send_queue set gate_checks = %s::jsonb where id = %s and status = %s",
                (json.dumps(grindar), u.ko_id, u.ko_status),
            )
        if cur.rowcount != 1:
            raise RuntimeError(f"köposten {u.ko_id} ändrades under körningen; rullar tillbaka")
    return andrade, hoppade


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--env", choices=MILJOER, default="development")
    parser.add_argument("--kund", action="append", default=None, help="kundens slug; kan upprepas")
    parser.add_argument("--alla-kunder", action="store_true", help="alla kunder, inte bara Snajps avsändare")
    parser.add_argument("--till-granskning", action="store_true",
                        help="godkända utkast som skrivs om läggs i granskningskön utan godkännande")
    parser.add_argument("--visa", type=int, default=20, help="antal olika meningar som visas (0 = inga)")
    parser.add_argument("--bara-antal", action="store_true", help="visa inga meningar")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--main-godkand", action="store_true", help="krävs för --apply mot main")
    args = parser.parse_args()
    if args.env == "main" and args.apply and not args.main_godkand:
        sys.exit("AVBRYTER: --apply mot main kräver --main-godkand (Antons uttryckliga ord).")
    if args.kund and args.alla_kunder:
        sys.exit("AVBRYTER: ange --kund eller --alla-kunder, inte båda.")
    kunder = args.kund or [k.strip() for k in provperiod.KUNDER_STANDARD.split(",") if k.strip()]

    from datetime import datetime, timezone

    import psycopg2
    from railway_migrate import dsn
    from railway_provision import env_read

    conn = psycopg2.connect(dsn(env_read(), args.env), connect_timeout=20)
    try:
        with conn, conn.cursor() as cur:
            urval = "alla kunder" if args.alla_kunder else ", ".join(kunder)
            print(f"Miljö: {args.env}{'' if args.apply else ' (torrkörning)'}. Kunder: {urval}.")
            cur.execute(URVAL, {"alla": args.alla_kunder, "kunder": kunder})
            plan = planera([utkast_ur_rad(rad) for rad in cur.fetchall()])
            rapport(plan, visa=0 if args.bara_antal else args.visa, till_granskning=args.till_granskning)
            if not args.apply:
                print("Inget ändrat; kör med --apply.")
                return 0
            andrade, hoppade = verkstall(
                cur, plan, nu=datetime.now(timezone.utc).isoformat(), till_granskning=args.till_granskning
            )
            print(f"{andrade} utkast omskrivna i {args.env}.")
            if hoppade:
                print(f"{hoppade} hann ändras under körningen och är orörda; kör skriptet igen.")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
