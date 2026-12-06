"""Del F Fas A + Del C punkt 1: kontextpaketet.

mk:-skills läser `.agents/product-marketing.md` enligt sitt eget kontrakt
("Check for product marketing context first: if .agents/product-marketing.md
exists..."). Vi uppfyller det kontraktet i stället för att slåss mot det
(Del C): innehållet materialiseras BÅDE som en fil på den exakta sökvägen
OCH som textinjektion rubricerad med samma sökväg, så dagens
funktionsanropande agent (utan ett filsystemsverktyg i loopen) ändå möter
kontextet precis där skillen säger att det ska finnas.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# snajp-support/app/leads/context_pack.py -> snajp-support/var/tenant_context
VAR_ROOT = Path(__file__).resolve().parents[2] / "var" / "tenant_context"
PRODUCT_MARKETING_RELATIVE_PATH = ".agents/product-marketing.md"


def materialize_product_marketing(tenant_id: str, content: str) -> Path:
    """Skriver kontextdokumentet till disk på den sökväg mk:-skills letar
    efter, scopat per tenant (aldrig delat mellan tenants — samma princip
    som databasens tenant_id-isolering, fast på filsystemet). Returnerar
    den skrivna filens sökväg."""
    tenant_dir = VAR_ROOT / tenant_id / ".agents"
    tenant_dir.mkdir(parents=True, exist_ok=True)
    path = tenant_dir / "product-marketing.md"
    path.write_text(content, encoding="utf-8")
    return path


def render_context_pack(
    *,
    product_marketing: str | None,
    customer_research: str | None,
    retention_playbook: str | None = None,
    gap_notice: str = "",
    icp: str = "",
    kb_salj: str = "",
) -> str:
    """Textinjektionen som kompletterar filmaterialiseringen. Rubriceras med
    samma sökväg skillens eget kontrakt refererar till.

    `gap_notice` (från leads/onboarding_state.render_gap_notice) läggs FÖRST
    när onboarding är ofullständig — agenten ska se luckorna innan den ser
    underlaget, inte tvärtom.

    `icp` (från leads/icp.render_icp) läggs ÖVER produktbeskrivningen: frågan
    "ska det här prospektet bearbetas alls" kommer före hur erbjudandet
    formuleras. SOUL styr ton, ICP styr urval."""
    parts = []
    if gap_notice:
        parts.append(gap_notice)
    if icp:
        parts.append(icp)
    parts.append(f"### Kontextpaket: {PRODUCT_MARKETING_RELATIVE_PATH}")
    parts.append(
        product_marketing
        or "(Inget kontextdokument ännu. Fråga kunden sektion för sektion enligt "
        "mk:product-marketing — ställ inte alla frågor på en gång.)"
    )
    if customer_research:
        parts.append("### Kontextpaket: kundresearch (mk:customer-research, senaste körning)")
        parts.append(customer_research)
    if retention_playbook:
        parts.append("### Kontextpaket: retentionsplaybook (mk:churn-prevention)")
        parts.append(retention_playbook)
    if kb_salj:
        parts.append(f"### {KB_SALJ_RUBRIK}")
        parts.append(kb_salj)
    return "\n\n".join(parts)


#: Rubriken på avsnittet med kundens tillagda säljfakta (kategorin "salj").
KB_SALJ_RUBRIK = "Kundens egna fakta ur kunskapsbasen"


async def _saljartiklar(storage, tenant_id: str) -> list[dict[str, Any]]:
    """Kundens TILLAGDA artiklar i kategorin "salj" som gäller i dag.

    Bara list_kb: förslag kunden inte lagt till ligger i ss_kb_forslag och
    läses aldrig. Supportartiklarna hör till supportagenten och tas inte med.
    En utgången artikel (giltig_till passerad) är inte underlag, samma regel
    som kunskapsbasens sökning."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from ..config import KB_SALJ

    idag = str(datetime.now(ZoneInfo("Europe/Stockholm")).date())
    return [
        a
        for a in await storage.list_kb(tenant_id)
        if a.get("category") == KB_SALJ and not (a.get("giltig_till") and str(a["giltig_till"]) < idag)
    ]


def _saljblock(artiklar: list[dict[str, Any]]) -> str:
    """Säljavsnittets text: först det kunden själv skrivit eller godkänt, sedan
    det som lagts till direkt ur webbplatsen, inramat.

    Kundens egna artiklar och godkända förslag är granskade av kunden (som
    product_marketing) och står som de är. En artikel med `ursprung =
    webbplats` har ingen människa läst: texten skrevs av modellen ur en
    webbsida, och rubriken bär ett produktnamn som kan komma ur sidan. Den
    stod förut orinramad, så en mening på sidan stod som vilken instruktion
    som helst i Iris prompt (granskningen 2026-12-05, 2.4). Nu ramas de
    artiklarna in som opålitligt innehåll (`rama_in_webbfakta`).

    Ramens gräns bär inga siffror: paketet är också grundningsgrindens
    underlag, och ett slumpat id med siffror hade blivit tillåtna tal. Den är
    densamma för samma text, så att `for_produkt` kan byta avsnittet på plats."""
    from .untrusted_content import rama_in_webbfakta

    def rad(a: dict[str, Any]) -> str:
        return f"#### {a['title']}\n{a['content']}"

    granskade = [rad(a) for a in artiklar if a.get("ursprung") != "webbplats"]
    ogranskade = [rad(a) for a in artiklar if a.get("ursprung") == "webbplats"]
    delar = granskade + ([rama_in_webbfakta("\n\n".join(ogranskade))] if ogranskade else [])
    return "\n\n".join(delar)


def galler_produkt(artikel: dict[str, Any], produkt: str, produkter: list[dict[str, str]]) -> bool:
    """Sant när säljartikeln får stå i ett mejl om `produkt` (P7, bilaga B 9).

    En artikel utan produkt gäller hela företaget, också kundens egna
    säljartiklar från före P7. Annars ska artikelns produkt vara leadets:
    samma namn, eller ett namn som `produktkalla.matcha` knyter till leadets
    produkt bland kundens produkter (kortformen före kommat). En tjänst som
    inte finns bland kundens produkter (en föreslagen produkt) är aldrig
    leadets produkt."""
    from .produktkalla import matcha, produktnyckel

    egen = " ".join(str(artikel.get("produkt") or "").split())
    if not egen:
        return True
    sokt = produktnyckel(produkt)
    if produktnyckel(egen) == sokt:
        return True
    knuten = matcha(egen, produkter)
    return knuten is not None and produktnyckel(knuten) == sokt


async def _kb_salj(storage, tenant_id: str, produkt: str | None = None) -> str:
    """Säljavsnittets text (kunddemon 2026-11-24).

    Utan `produkt` alla kundens säljartiklar: så byggs kontextpaketet, och
    researchen som väljer produkten behöver se alla. Med `produkt` bara det
    som gäller den produkten plus hela företaget (P7): se `for_produkt`."""
    from .produktkalla import kundens_produkter

    artiklar = await _saljartiklar(storage, tenant_id)
    produkt = " ".join(str(produkt or "").split())
    if produkt and artiklar:
        produkter = await kundens_produkter(storage, tenant_id)
        artiklar = [a for a in artiklar if galler_produkt(a, produkt, produkter)]
    return _saljblock(artiklar)


async def for_produkt(storage, tenant_id: str, context_pack: str, produkt: str | None) -> str:
    """Kontextpaketet för ett mejl om `produkt`: säljavsnittet byts mot det
    som gäller leadets produkt plus hela företaget (P7, bilaga B punkt 9).

    Paketet byggs en gång per körning med alla säljfakta. Utkastet och
    uppföljningen vet leadets produkt och anropar det här, så att både
    prompten och grundningsgrinden får det avgränsade paketet: ett pris som
    bara står under en annan produkt är inte belagt för det här mejlet.

    Utan känd produkt (kunden har inga produkter, eller ingen gick att välja)
    är paketet oförändrat, som före P7. Resten av paketet rörs aldrig.
    Avsnittet står sist i paketet (`render_context_pack`) och byts därför från
    rubriken och ut när artiklarna hunnit ändras sedan paketet byggdes. Går
    artiklarna inte att läsa tas avsnittet bort: hellre ett mejl med mindre
    underlag än ett med en annan produkts pris."""
    produkt = " ".join(str(produkt or "").split())
    rubrik = f"### {KB_SALJ_RUBRIK}"
    if not produkt:
        return context_pack
    if context_pack.startswith(f"{rubrik}\n\n"):
        plats = 0
    else:
        plats = context_pack.rfind(f"\n\n{rubrik}\n\n")
        if plats < 0:
            return context_pack
        plats += 2

    from .produktkalla import kundens_produkter

    try:
        artiklar = await _saljartiklar(storage, tenant_id)
        produkter = await kundens_produkter(storage, tenant_id)
    except Exception:  # noqa: BLE001 — utkastet ska inte falla på kunskapsbasen
        logger.warning("Säljfakta för tenant %s gick inte att läsa: avsnittet utelämnas", tenant_id, exc_info=True)
        return context_pack[:plats].removesuffix("\n\n")

    # Leadets produkt som kunden kallar den. Den gamla kedjan skickar
    # researchens eget namn ("Mobil växel för småföretag"), som annars inte
    # träffade kundens "Mobil växel" (granskningen 2026-12-05, 2.11).
    from .produktkalla import matcha

    produkt = matcha(produkt, produkter) or produkt
    kvar = [a for a in artiklar if galler_produkt(a, produkt, produkter)]
    hela = f"{rubrik}\n\n{_saljblock(artiklar)}"
    if artiklar and context_pack[plats:].startswith(hela):
        fore, efter = context_pack[:plats], context_pack[plats + len(hela):]
    else:
        fore, efter = context_pack[:plats], ""
    if kvar:
        return f"{fore}{rubrik}\n\n{_saljblock(kvar)}{efter}"
    fore = fore.removesuffix("\n\n")
    return f"{fore}{efter}" if fore else efter.removeprefix("\n\n")


def _med_overrides(icp: dict | None, overrides: dict | None) -> dict | None:
    """Lägger körningens överskrivningar OVANPÅ arbetsytans sparade ICP.

    Ett lager, inte en andra sanning: den sparade ICP:n rörs aldrig, och
    överskrivningarna lever bara så länge körningen gör det. Den som kör en
    gång mot en särskild nisch ska inte behöva ändra sin målgrupp och komma
    ihåg att ändra tillbaka — glöms det bearbetas nästa körning fel målgrupp
    utan att någon ser det.

    None betyder "använd det sparade". Det är INTE samma sak som en tom lista,
    som betyder "inga branscher alls" — den skillnaden är hela poängen med att
    fälten är valfria.
    """
    if not overrides:
        return icp

    # Lokal import av samma skäl som render_icp nedan: icp.py importerar
    # härifrån, och en toppnivåimport ger en cirkel.
    from .icp import LIST_FIELDS
    from .sources.allabolag import ar_ortnamn

    # En ort i branschfältet är ett område, inte en bransch. Main 2026-10-22:
    # "Umeå" som bransch blev sökordet "Umeå" hos allabolag, i kundens
    # Göteborg, och en körning på 100 leads undersökte 3 bolag.
    branscher = overrides.get("industries")
    if branscher:
        orter = [b for b in branscher if ar_ortnamn(b)]
        if orter:
            kvar = [b for b in branscher if b not in orter]
            overrides = {
                **overrides,
                "industries": kvar or None,
                "geography": list(dict.fromkeys([*(overrides.get("geography") or []), *orter])),
            }

    sammanslagen = dict(icp or {})

    # LIST_FIELDS och inte en egen lista: två listor över samma fält glider
    # isär, och den som glider blir en override som tyst inte gör något.
    for nyckel in LIST_FIELDS:
        varde = overrides.get(nyckel)
        if varde is not None:
            sammanslagen[nyckel] = varde

    lo, hi = overrides.get("anstallda_min"), overrides.get("anstallda_max")
    if lo is not None or hi is not None:
        storlek = dict(sammanslagen.get("company_size") or {})
        if lo is not None:
            storlek["min"] = lo
        if hi is not None:
            storlek["max"] = hi
        sammanslagen["company_size"] = storlek
        # `size` är fältet normalize_icp läser SIST (company_size är bara
        # utgångsläget), och en sparad ICP bär båda. Utan raderna nedan skrevs
        # formulärets storlek över av den sparade - uppmätt 2026-09-15: en
        # körning beställd på 10–49 anställda fällde Filed AB mot "1-49".
        size = dict(sammanslagen.get("size") or {})
        if lo is not None:
            size["anstallda_min"] = lo
        if hi is not None:
            size["anstallda_max"] = hi
        sammanslagen["size"] = size

    return sammanslagen


async def build_context_pack(
    storage, tenant_id: str, *, overrides: dict | None = None
) -> tuple[str, tuple[str, ...]]:
    """Den enda vägen Fas B/C ska bygga kontextpaketet på. Returnerar
    (renderat paket, saknade onboarding-delar) — paketet är ALLTID
    användbart, så förvillkoret context_pack kan alltid uppfyllas och
    pipelinen aldrig dödlåser sig på utebliven onboarding."""
    from . import erbjudanden
    from .icp import render_icp
    from .onboarding_state import OnboardingState, get_onboarding_state, render_gap_notice
    from .profil import utan_adminrader

    state = await get_onboarding_state(storage, tenant_id)
    settings = await storage.get_agent_settings(tenant_id, agent_type="leads")
    luckor = state
    if "retention_playbook" in state.missing and erbjudanden.normalisera(settings.get("erbjudanden"))["aktiva"]:
        # Kundens aktiva erbjudanden ÄR de godkända erbjudandena (Anton
        # 2026-10-25): luckan "Du har INGA godkända erbjudanden … Erbjud
        # ingenting" stod ändå i varje research hos Snajp, och modellen
        # lämnade produktvalet tomt (27 av 57 bolag fällda 2026-10-24).
        luckor = OnboardingState(
            present=state.present, missing=tuple(k for k in state.missing if k != "retention_playbook")
        )
    docs = {
        kind: await storage.get_latest_context_doc(tenant_id, kind=kind)
        for kind in ("product_marketing", "customer_research", "retention_playbook")
    }
    rendered = render_context_pack(
        # Adminraderna (orgnr = personnummer för en enskild firma,
        # fakturaadress, villkorsdatum) når aldrig en prompt — se profil.py.
        product_marketing=utan_adminrader(docs["product_marketing"]["content"])
        if docs["product_marketing"]
        else None,
        customer_research=docs["customer_research"]["content"] if docs["customer_research"] else None,
        retention_playbook=docs["retention_playbook"]["content"] if docs["retention_playbook"] else None,
        gap_notice=render_gap_notice(luckor),
        icp=render_icp(_med_overrides(settings.get("icp"), overrides)),
        kb_salj=await _kb_salj(storage, tenant_id),
    )
    return rendered, state.missing
