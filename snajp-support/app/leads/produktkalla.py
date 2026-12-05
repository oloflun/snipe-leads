"""Kundens produkter, för det som ska knytas till en produkt genom namnet.

P7 (planen 2026-12-04) knyter varje säljfaktum ur kundens webbplats till en av
kundens produkter eller till hela företaget, och Iris får bara fakta för
leadets produkt. P6 (produkterna som egen sak) är inte byggt: i dag ligger
produkterna i leadsagentens inställningar, `settings["produkter"]`, som
`[{namn, nytta}]`.

Det här är det enda stället P7 läser dem. När P6 finns byts kroppen i
`kundens_produkter`; `matcha` och allt som anropar dem står kvar.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

#: Kortaste namn som får träffa som början på ett längre ("IT" ska inte knyta
#: allt som börjar på "it").
_MIN_BORJAN = 4


async def kundens_produkter(storage: Any, tenant_id: str) -> list[dict[str, str]]:
    """Kundens produkter som `[{namn, nytta}]`. Tom lista när kunden inte har
    några, eller när inställningarna inte går att läsa: en hämtning av
    webbplatsen ska inte falla på det, den knyter då allt till företaget
    eller till ett föreslaget produktnamn."""
    from ..agent.leads_research_v2 import las_produkter

    try:
        installningar = await storage.get_agent_settings(tenant_id, agent_type="leads")
    except Exception:  # noqa: BLE001
        return []
    return las_produkter(installningar)


def produktnyckel(namn: str | None) -> str:
    """Namnet för jämförelse: gemener, utan accenter och skiljetecken, ett
    blanksteg mellan orden. "Mobil Växel" och "mobil-växel" är samma produkt."""
    text = unicodedata.normalize("NFKD", str(namn or "").casefold())
    text = "".join(t for t in text if not unicodedata.combining(t))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def _kortform(namn: str) -> str:
    """Det som står före kommat, parentesen eller tankstrecket: "Mobil växel,
    för företag med upp till 50 anställda" är produkten "Mobil växel"."""
    return re.split(r"\s*[,(:]\s*|\s+[-–—]\s+", str(namn or ""), maxsplit=1)[0]


def _borjar_pa(langt: str, kort: str) -> bool:
    return len(kort) >= _MIN_BORJAN and (langt == kort or langt.startswith(kort + " "))


def matcha(namn: str | None, produkter: list[dict[str, str]] | list[str]) -> str | None:
    """Kundens produktnamn för `namn`, eller None när det inte är en av dem.

    Tre steg, det första som träffar: samma namn; samma kortform (före kommat
    eller parentesen); det ena namnet är början på det andra, på en ordgräns
    ("Mobil växel" och "Mobil växel Pro" när kunden bara har den ena). Ger
    två av kundens produkter träff i samma steg är namnet tvetydigt och knyts
    inte: hellre hela företaget än fel produkt.
    """
    sokt = produktnyckel(namn)
    if not sokt:
        return None
    egna = [p["namn"] if isinstance(p, dict) else str(p) for p in produkter or []]
    egna = [n for n in egna if produktnyckel(n)]
    sokt_kort = produktnyckel(_kortform(str(namn)))
    steg = (
        lambda n: produktnyckel(n) == sokt,
        lambda n: bool(sokt_kort) and produktnyckel(_kortform(n)) == sokt_kort,
        lambda n: _borjar_pa(sokt, produktnyckel(_kortform(n))) or _borjar_pa(produktnyckel(_kortform(n)), sokt_kort),
    )
    for traffar in steg:
        funna = list(dict.fromkeys(n for n in egna if traffar(n)))
        if len(funna) == 1:
            return funna[0]
        if funna:
            return None
    return None
