#!/usr/bin/env python
"""Förhandsvisningens inbyggda svarspaket (planen 2026-12-13, uppgift 3.4).

`?svarspaket=exempel`, `exempel-tom` och `exempel-fel` på sidan Bolag i förhandsvisningen
laddar paketen i `app/forhandsvisning/crm/svar/svarspaket-exempel.ts`. De byggs här, av
`snajp-support/app/granskare/svarspaket.py` självt, ur påhittade inspelningar av sidan i
fångsttjänstens form: fyra bolag, en tom lista och ett fel i listan. Inspelningarna bär de
anrop sidan faktiskt gör när den laddas (`components/crm/app/BolagVy.tsx`: listan med
`limit` och `sort`, och översikten), så att läsaren känner igen dem. Varje värde är påhittat
två gånger om: i inspelningen och av paketet.

Körs för hand när paketets regler eller sidans anrop ändrats, och utfallet läses i bild:

    python scripts/ka_svarspaket_exempel.py                # skriver om filen
    python scripts/ka_svarspaket_exempel.py --kontrollera  # slutkod 1 om filen inte stämmer

`snajp-support/tests/granskare/test_svarspaket_exempel.py` fäller när filen och Python-sidan
går isär, och `lib/crm/svarspaket.test.ts` kör sidans anrop mot paketen.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROT = Path(__file__).resolve().parents[1]
FIL = ROT / "app" / "forhandsvisning" / "crm" / "svar" / "svarspaket-exempel.ts"

#: Den påhittade värden inspelningen gjordes på. Den följer aldrig med i paketet.
VARD = "https://app.inspelning.example"
#: Sidans adress i appen (lib/crm/adress.ts: APPENS_BAS och vyn).
SIDAN = "/dashboard/bolag"
#: Anropen sidan Bolag gör när den laddas (BolagVy.tsx: `limit: String(SIDSTORLEK)`, `sort: sortering`
#: med "-updated" först, och översikten), genom crmAnrop (lib/crm/api.ts: /api/snajp-support/crm).
LISTAN = "/api/snajp-support/crm/v1/companies?limit=50&sort=-updated"
OVERSIKTEN = "/api/snajp-support/crm/oversikt"

_RELATIONER = ("customer", "customer", "prospect", "partner")


def _bolag(i: int) -> dict[str, Any]:
    """Ett påhittat bolag i API:ts form (lib/crm/api.ts: Bolag)."""
    return {
        "id": f"{i + 1:08x}-1111-4222-8333-444455556666", "name": f"Inspelat Bolag {i}",
        "org_number": f"55123456{i:02d}", "vat_number": f"SE55123456{i:02d}01", "legal_form": "AB",
        "sni_code": "43221", "website": None if i == 3 else f"https://inspelat{i}.example",
        "domain": None if i == 3 else f"inspelat{i}.example", "email": None if i == 3 else f"info@inspelat{i}.example",
        "phone": f"+4690123{i:04d}", "employees": 11 + i * 7, "revenue_sek": 3_100_000 + i * 900_000,
        "relation": _RELATIONER[i], "customer_since": f"2020-0{i + 2}-11" if _RELATIONER[i] == "customer" else None,
        "contract_end": None, "owner": "Inspelad Ansvarig" if i != 2 else None, "do_not_contact": i == 2,
        "sole_proprietor": False, "private_person": False,
        "address": {"street": f"Inspelgatan {i + 3}", "co": None, "postal_code": "90325", "city": "Inspelstad",
                    "country": "SE"},
        "registry_status": "active" if i % 2 == 0 else None,
        "registry_checked_at": "2026-12-10T08:00:00+00:00" if i % 2 == 0 else None,
        "source": "synk",
        "external_ids": [{"connection": "inspelad", "id": str(77000 + i), "last_seen_at": "2026-12-13T07:00:00+00:00"}],
        "created_at": f"2026-0{i + 1}-02T10:00:00+00:00", "updated_at": f"2026-12-1{i}T09:30:00+00:00",
        "deleted_at": None,
    }


def _post(vag: str, kropp: Any, *, vy: str, status: int = 200) -> dict[str, Any]:
    return {"vy": vy, "metod": "GET", "url": VARD + vag, "typ": "fetch", "status": status,
            "innehallstyp": "application/json", "kropp": json.dumps(kropp, ensure_ascii=False)}


def _inspelning(lista: Any, oversikt: Any, *, listans_status: int = 200) -> dict[str, Any]:
    svar = [_post(vag, kropp, vy=vy, status=status)
            for vy in ("bred", "telefon")
            for vag, kropp, status in ((LISTAN, lista, listans_status), (OVERSIKTEN, oversikt, 200))]
    return {"adress": VARD + SIDAN, "status": {"bred": 200, "telefon": 200}, "svar": svar,
            "bilder": {}, "text": "", "konsolfel": [], "nekade": []}


def inspelningar() -> dict[str, dict[str, Any]]:
    """De tre påhittade inspelningarna, med samma namn som läsarens exempel."""
    rader = [_bolag(i) for i in range(4)]
    # Översiktens räkning per relation, som backenden lämnar den (lagringens koder).
    oversikt = {"bolag": {"alla": 4, "kund": 2, "prospekt": 1, "partner": 1}, "personer": 6, "anslutningar": 1,
                "korningar": [], "senast_hos_kunderna": []}
    tom = {"bolag": {"alla": 0}, "personer": 0, "anslutningar": 0, "korningar": [], "senast_hos_kunderna": []}
    return {
        "exempel": _inspelning({"data": rader, "next_cursor": None}, oversikt),
        "exempel-tom": _inspelning({"data": [], "next_cursor": None}, tom),
        # Ett oväntat fel i listan: FastAPI:s eget svar. Översikten svarar med tomma räknare, eftersom
        # räknare utan en lista i paketet blir påhittade och då inte stämmer med varandra.
        "exempel-fel": _inspelning({"detail": "Internal Server Error"}, tom, listans_status=500),
    }


def paketen() -> dict[str, Any]:
    sys.path.insert(0, str(ROT / "snajp-support"))
    from app.granskare.svarspaket import bygg_svarspaket

    pa = SimpleNamespace(granskare_pa=True)
    return {namn: bygg_svarspaket(inspelning, settings=pa) for namn, inspelning in inspelningar().items()}


_HUVUD = '''/**
 * Förhandsvisningens inbyggda svarspaket (planen för den autonoma supportagenten, uppgift 3.4):
 * `?svarspaket=exempel`, `exempel-tom` och `exempel-fel` på sidan Bolag. Byggda av
 * `snajp-support/app/granskare/svarspaket.py` ur påhittade inspelningar av sidan: fyra bolag,
 * en tom lista och ett fel i listan. Varje värde är påhittat två gånger om. Läses av
 * svar/svarspaket.ts.
 *
 * Skriv inte för hand: filen byggs av `python scripts/ka_svarspaket_exempel.py`.
 */
import type { Svarspaketsexempel } from "@/lib/crm/svarspaket";

export const SVARSPAKETSEXEMPEL: Record<Svarspaketsexempel, unknown> = '''


def text() -> str:
    return _HUVUD + json.dumps(paketen(), ensure_ascii=False, indent=2) + ";\n"


def main(argv: list[str] | None = None) -> int:
    tolk = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    tolk.add_argument("--kontrollera", action="store_true", help="slutkod 1 om filen inte stämmer med Python-sidan")
    args = tolk.parse_args(argv)
    ny = text()
    if args.kontrollera:
        gammal = FIL.read_bytes().decode("utf-8").replace("\r\n", "\n") if FIL.exists() else ""
        if gammal != ny:
            print("svarspaket-exempel.ts stämmer inte: kör python scripts/ka_svarspaket_exempel.py", file=sys.stderr)
            return 1
        return 0
    FIL.write_bytes(ny.encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
