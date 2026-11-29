"""Skriver docs/crm/vaxling/PUNKTERNA.md ur docs/crm/vaxling/punkter.json.

Datafilen är källan för varje punkt som krävs för att köra Snajp CRM skarpt på main (kartlagd
2026-11-29). Uppdatera läget i datafilen, aldrig i den genererade filen, och kör sedan:

    python scripts/crm_vaxling_dokument.py

Ändra en punkts läge så här: sätt `lage` (klart, delvis, saknas, vantar_anton, okant) och lägg en rad
i `logg` med datum, vem och vad som hände, till exempel
`{"datum": "2026-11-30", "vem": "agent", "text": "CSP-huvudet byggt i a1b2c3d4, testat i ..."}`.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent
DATA = ROT / "docs/crm/vaxling/punkter.json"
UT = ROT / "docs/crm/vaxling/PUNKTERNA.md"

OMRADESNAMN = {
    "backend": "Backend och databas",
    "gransnitt": "Gränssnittet och adresserna",
    "release": "Grenar, sammanslagning och release",
    "sakerhet": "Säkerhet, sekretess och dataskydd",
    "verifiering": "Verifiering, öppna beslut och kunderna",
    "fullstandighet": "Det fullständighetsgranskaren hittade",
}
LAGESNAMN = {
    "klart": "klart",
    "delvis": "delvis",
    "saknas": "saknas",
    "vantar_anton": "väntar på Anton",
    "okant": "okänt",
}
PRIONAMN = {"leads": "Leads skarpt", "senare": "senare", "support_demo": "Support i demo, sist"}
VEMNAMN = {"agent": "agent", "anton": "Anton", "sebbe_eller_agent": "Sebbe eller agent", "kund": "kund"}


def cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def main() -> int:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    rader: list[str] = []
    alla = [p for o in data["omraden"] for p in o["punkter"]]
    lagen = Counter(p["lage"] for p in alla)
    rader += [
        "# Punkterna för skarp drift på main (genererad fil)",
        "",
        "Genererad av `scripts/crm_vaxling_dokument.py` ur `docs/crm/vaxling/punkter.json`. Redigera inte",
        "den här filen: ändra datafilen och kör skriptet. Ordningen och besluten står i",
        "`docs/crm/VAXLINGEN-TILL-MAIN.md`.",
        "",
        f"Kartlagd {data.get('datum', '?')}. {len(alla)} punkter: "
        + ", ".join(f"{LAGESNAMN[k]} {lagen.get(k, 0)}" for k in LAGESNAMN) + ".",
        "",
        f"**Prioritering:** {data.get('prioritering', '')}",
        "",
        "## Leads skarpt på main: alla punkter som inte är klara",
        "",
        "Bara punkter med prioriteten Leads skarpt, per område. Ordningen (L1 till L8) står i `docs/crm/VAXLINGEN-TILL-MAIN.md` § 0. Resten väntar tills Leads är i drift.",
        "",
        "| Id | Punkt | Läge | Vem |",
        "|---|---|---|---|",
    ]
    for p in alla:
        if p.get("prioritet") == "leads" and p["lage"] != "klart":
            rader.append(f"| [{p['id']}](#{p['id'].lower()}) | {cell(p['rubrik'])} | {LAGESNAMN.get(p['lage'], p['lage'])} | {VEMNAMN.get(p['vem'], p['vem'])} |")
    rader += [
        "",
        "## Sammanställning per område",
        "",
        "| Område | Punkter | " + " | ".join(LAGESNAMN.values()) + " |",
        "|---|---|" + "---|" * len(LAGESNAMN),
    ]
    for o in data["omraden"]:
        c = Counter(p["lage"] for p in o["punkter"])
        rader.append(f"| {OMRADESNAMN.get(o['omrade'], o['omrade'])} | {len(o['punkter'])} | "
                     + " | ".join(str(c.get(k, 0)) for k in LAGESNAMN) + " |")
    rader.append("")
    for o in data["omraden"]:
        rader += [f"## {OMRADESNAMN.get(o['omrade'], o['omrade'])}", "",
                  "| Id | Punkt | Prioritet | Läge | Vem | Beror på |", "|---|---|---|---|---|---|"]
        for p in o["punkter"]:
            rader.append(f"| [{p['id']}](#{p['id'].lower()}) | {cell(p['rubrik'])} | {PRIONAMN.get(p.get('prioritet'), '-')} | {LAGESNAMN.get(p['lage'], p['lage'])} | "
                         f"{VEMNAMN.get(p['vem'], p['vem'])} | {cell(', '.join(p.get('beror_pa') or [])) or '-'} |")
        rader.append("")
        for p in o["punkter"]:
            rader += [
                f"### {p['id']}",
                "",
                f"**{p['rubrik']}** ({LAGESNAMN.get(p['lage'], p['lage'])}, {VEMNAMN.get(p['vem'], p['vem'])}, prioritet: {PRIONAMN.get(p.get('prioritet'), '-')})",
                "",
                f"- **Vad som ska vara sant:** {p['vad']}",
                f"- **Bevis för läget:** {p['bevis']}",
                f"- **Åtgärd:** {p['atgard']}",
                f"- **Risk om det missas:** {p['risk_om_det_missas']}",
            ]
            if p.get("beror_pa"):
                rader.append(f"- **Beror på:** {', '.join(p['beror_pa'])}")
            for l in p.get("logg") or []:
                rader.append(f"- **{l.get('datum', '?')}, {l.get('vem', '?')}:** {l.get('text', '')}")
            rader.append("")
        if o.get("osakert"):
            rader += ["#### Det läsaren inte kunde avgöra", ""] + [f"- {t}" for t in o["osakert"]] + [""]
    UT.write_bytes("\n".join(rader).encode("utf-8"))
    print(f"{UT.relative_to(ROT)}: {len(alla)} punkter, " + ", ".join(f"{k} {lagen.get(k, 0)}" for k in LAGESNAMN))
    return 0


if __name__ == "__main__":
    sys.exit(main())
