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


#: Ord som inleder en beskrivande fortsättning på ett produktnamn: "Mobil
#: växel för småföretag" är produkten "Mobil växel". Allt annat efter namnet
#: ("Pro", "Plus", "2", "Enterprise") är en annan produkt. Nycklarna är i
#: `produktnyckel`-form (utan accenter).
_FORTSATTNING = frozenset({"for", "av", "till", "med", "i", "pa", "at", "hos", "som", "fran", "inom", "vid", "of", "with"})


def _borjar_pa(langt: str, kort: str) -> bool:
    """Sant när `langt` är `kort` plus en beskrivande fortsättning.

    Granskningen 2026-12-05 (2.11): "Mobil växel Pro" knöts till kundens
    "Mobil växel", och Pro-priset stod sedan i mejlet om Mobil växel. Ett
    tillägg som ändrar innebörden gör en annan produkt: bara en fortsättning
    som börjar med ett av orden i `_FORTSATTNING` är samma."""
    if len(kort) < _MIN_BORJAN:
        return False
    if langt == kort:
        return True
    if not langt.startswith(kort + " "):
        return False
    return langt[len(kort) + 1 :].split(" ", 1)[0] in _FORTSATTNING


def matcha(namn: str | None, produkter: list[dict[str, str]] | list[str]) -> str | None:
    """Kundens produktnamn för `namn`, eller None när det inte är en av dem.

    Tre steg, det första som träffar: samma namn; samma kortform (före kommat
    eller parentesen); det ena namnet är det andra plus en beskrivande
    fortsättning ("Mobil växel" och "Mobil växel för småföretag"). "Mobil
    växel Pro" är en annan produkt än "Mobil växel" (se `_borjar_pa`). Ger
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


def flyttad_titel(titel: str, gammal_produkt: str, ny_rubrikdel: str) -> str:
    """Rubriken efter flytten: "Mobil växel: Pris" blir "Växeln i fickan:
    Pris". En rubrik som inte börjar med det gamla produktnamnet står kvar."""
    forled = f"{gammal_produkt}: "
    if gammal_produkt and titel.lower().startswith(forled.lower()):
        return f"{ny_rubrikdel}: {titel[len(forled):]}"[:200]
    return titel


async def flytta_saljfakta(
    storage: Any, tenant_id: str, *, fran: set[str], till: str | None, rubrikdel: str
) -> dict[str, Any]:
    """Flyttar säljfakta vars produkt har en av nycklarna i `fran`
    (`produktnyckel`) till produkten `till`, eller till hela företaget (None).
    POST /api/kb/salj/produkt och ett namnbyte på produkten
    (produkter.andra) går båda hit.

    Flytten skriver aldrig över: har målet redan en artikel ur webbplatsen för
    samma slag, eller en artikel med samma rubrik, står den flyttade kvar och
    redovisas i `krockar`. Förslagen som väntar följer med; ett som ändrar en
    artikel följer sin artikel, och ett nytt får inte bli den andra artikeln
    för samma slag."""
    from ..cache import versioner
    from ..config import KB_SALJ, SALJSLAG
    from ..kunskapsluckor import titelnyckel

    nyckel = produktnyckel
    artiklar = [a for a in await storage.list_kb(tenant_id) if not a.get("is_placeholder")]
    titlar = {titelnyckel(a.get("title", "")) for a in artiklar}
    # Artiklarna ur webbplatsen är en per produkt och slag (sammanfoga_saljfakta).
    upptagna = {
        a["slag"] for a in artiklar
        if a.get("category") == KB_SALJ and a.get("ursprung") and nyckel(a.get("produkt")) == nyckel(till)
    }
    flyttade: set[str] = set()
    krockar: list[dict] = []
    for artikel in artiklar:
        if artikel.get("category") != KB_SALJ or artikel.get("slag") not in SALJSLAG:
            continue
        if nyckel(artikel.get("produkt")) not in fran:
            continue
        titel = flyttad_titel(artikel.get("title", ""), str(artikel.get("produkt") or ""), rubrikdel)
        krock = None
        if artikel.get("ursprung") and artikel["slag"] in upptagna:
            krock = "slag_finns"
        elif titel != artikel.get("title") and titelnyckel(titel) in titlar:
            krock = "rubrik_finns"
        if krock is None and not await storage.satt_kb_produkt(
            tenant_id, str(artikel["id"]), produkt=till, title=titel
        ):
            krock = "slag_finns"
        if krock:
            krockar.append(
                {"artikel_id": str(artikel["id"]), "title": artikel.get("title", ""), "slag": artikel["slag"], "kod": krock}
            )
            continue
        flyttade.add(str(artikel["id"]))
        titlar.add(titelnyckel(titel))
        if artikel.get("ursprung"):
            upptagna.add(artikel["slag"])

    vantar = [f for f in await storage.list_kb_forslag(tenant_id, status="vantar") if f.get("slag") in SALJSLAG]
    vantande_slag = {f["slag"] for f in vantar if not f.get("ersatter_artikel_id") and nyckel(f.get("produkt")) == nyckel(till)}
    forslag = 0
    for rad in vantar:
        if nyckel(rad.get("produkt")) not in fran:
            continue
        ersatter = str(rad.get("ersatter_artikel_id") or "")
        if ersatter:
            if ersatter not in flyttade:
                continue  # artikeln stod kvar (redovisad ovan): förslaget står kvar hos den
        elif rad["slag"] in upptagna or rad["slag"] in vantande_slag:
            krockar.append({"forslag_id": str(rad["id"]), "title": rad.get("title", ""), "slag": rad["slag"], "kod": "slag_finns"})
            continue
        titel = flyttad_titel(rad.get("title", ""), str(rad.get("produkt") or ""), rubrikdel)
        if await storage.satt_kb_forslag_produkt(tenant_id, str(rad["id"]), produkt=till, title=titel):
            forslag += 1
            if not ersatter:
                vantande_slag.add(rad["slag"])
    if flyttade:
        await versioner.bumpa_kb(tenant_id)
    return {"flyttade": len(flyttade), "forslag": forslag, "krockar": krockar}
