"""Hårdtestets filer åt webbens listimport (Antons handoff 2026-11-30 § 5).

Samma kundstock och samma former som API:t mäts med (`kunddata.py`), skrivna
som filer: det är de byte en kund skulle ladda upp under Leads, Listor.
Webbens läsare är TypeScript (`lib/leads/import*.ts`), så filerna ligger i
`lib/leads/fixtures/kunddata/` och mäts av `lib/leads/importkunddata.test.ts`.
Samma fil genom båda vägarna är hela poängen: en kund ska inte få olika
utfall beroende på var filen lämnas.

Filerna skrivs om härifrån, aldrig för hand:

    python -m tests.crm.kunddata_fixturer      (från snajp-support/)

`test_hardtest_kunddata.py` fäller om de incheckade filerna inte är de som
korpusen ger i dag.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import kunddata as kd

MAPP = Path(__file__).resolve().parents[3] / "lib" / "leads" / "fixtures" / "kunddata"
#: Färre än API-mätningens 120: filerna checkas in. Sextio rader bär varje skrivsätt minst fyra gånger.
ANTAL = 60
#: Fälten webbens import bär som egna kolumner, med facits namn.
FALT = ("name", "org_number", "domain", "email", "phone", "address.city", "contract_end")


def former() -> list[kd.Form]:
    """Korpusens former som är filer. JSON-formerna är API:ts sak."""
    return [f for f in kd.FORMER if f.namn.startswith(("csv_", "tsv_"))]


def filer() -> dict[str, bytes]:
    sann = kd.sanning(ANTAL)
    ut = {f"{form.namn}.csv": form.bygg(sann).kropp for form in former()}
    facit = {
        "antal": ANTAL,
        "former": [{"fil": f"{form.namn}.csv", "beskrivning": form.beskrivning} for form in former()],
        "bolag": [{f: s[f] for f in FALT} for s in sann],
    }
    ut["facit.json"] = (json.dumps(facit, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    return ut


if __name__ == "__main__":
    MAPP.mkdir(parents=True, exist_ok=True)
    for namn, innehall in filer().items():
        (MAPP / namn).write_bytes(innehall)
        print(f"skrev {namn} ({len(innehall)} byte)")
