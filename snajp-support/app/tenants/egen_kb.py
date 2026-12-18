"""Snajps egna kunskapsbaser följer sina filer.

Två kunder i systemet är Snajps egna, och deras artiklar ägs av en fil och
inte av en kund som kan ha ändrat i dem:

  * `snajp`: chatten på snajp.se (snajp_kb.py).
  * hjälpens kund, förvalt `snajp-hjalp`: Hjälp och fel i appen (snajp_hjalp.py).

## Varför synken körs vid uppstart

Förut nådde en ändrad artikel databasen bara när en människa körde ett skript
i varje miljö. Det glömdes två gånger: 2026-10-05 nådde en rättelse om kvitton
aldrig development, och 2026-11-30 bar development åtta artiklar med gammal
text, bland dem priserna som tagits bort ur filen dagen innan. En artikel som
beskriver gränssnittet måste dessutom byta text i samma deploy som
gränssnittet byter utseende.

Uppstarten SKAPAR aldrig en kund. Att skapa hjälpens kund i en miljö är ett
driftsteg med en människa bakom (se snajp_hjalp.py). Finns kunden följer
dess bas filen; finns den inte händer ingenting.

## Flera processer samtidigt

Api-tjänsten startar flera processer, och de synkar samtidigt. Två som båda
ser en ändrad artikel lägger båda in den nya texten. Det läks i stället för
att låsas bort: efter skrivningarna läses basen om, och av flera rader med
samma filrubrik och rätt text behålls den äldsta (lägsta id vid lika tid).
Varje process väljer samma rad, så utfallet är en rad vem som än går sist.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("snajp-support.egen_kb")


def _nyckel(rubrik: str | None) -> str:
    return (rubrik or "").strip().lower()


def _alder(rad: dict[str, Any]) -> tuple[str, str]:
    return str(rad.get("created_at") or ""), str(rad.get("id") or "")


async def _per_rubrik(storage, tenant_id: str) -> dict[str, list[dict[str, Any]]]:
    ut: dict[str, list[dict[str, Any]]] = {}
    for rad in await storage.list_kb(tenant_id):
        ut.setdefault(_nyckel(rad.get("title")), []).append(rad)
    return ut


def _samma(rad: dict[str, Any], artikel: dict[str, Any]) -> bool:
    """Bär raden exakt det filen säger: texten, kategorin och rubriken som den är skriven.

    Kategorin räknas, eftersom agenten kräver att svaret kommer ur ärendets
    kategori och läser den ur raden. Rubriken jämförs som den står, så att en
    ändring som bara rör skiftläget också når basen."""
    return (
        (rad.get("content") or "").strip() == artikel["content"].strip()
        and rad.get("category") == artikel["category"]
        and rad.get("title") == artikel["title"]
    )


async def synka(
    storage, tenant_id: str, artiklar: list[dict[str, Any]], *, forlegade: tuple[str, ...] = ()
) -> dict[str, int]:
    """Basen mot filens artiklar. Går att köra om, också av två processer samtidigt.

    En artikel som saknas läggs till, en ändrad byts, en oförändrad lämnas,
    och förlegade rubriker raderas. En rubrik som aldrig stått i filen rörs
    inte: den är lagd för hand. En filartikel som någon ändrat för hand i
    basen skrivs däremot över: filen äger den, och rubrikerna loggas.

    Det finns ingen update, så en ändrad artikel läggs in och den gamla raden
    tas bort EFTERÅT. Då finns artikeln hela tiden för en process som söker
    under tiden (en tom träfflista blir en eskalering); under ett ögonblick
    står den två gånger i stället.

    Artiklarna läggs in utan vektor. Fulltexten hittar dem direkt;
    vektorsökningen först när scripts/fyll_embeddings.py har körts.

    Returnerar {"tillagda": n, "bytta": n, "borttagna": n}.
    """
    per_rubrik = await _per_rubrik(storage, tenant_id)
    tillagda: list[str] = []
    bytta: list[str] = []
    borttagna = 0
    for rubrik in forlegade:
        for rad in per_rubrik.pop(_nyckel(rubrik), []):
            borttagna += bool(await storage.delete_kb_article(tenant_id, rad["id"]))
    for artikel in artiklar:
        finns = per_rubrik.get(_nyckel(artikel["title"]), [])
        if any(_samma(r, artikel) for r in finns):
            continue
        (bytta if finns else tillagda).append(artikel["title"])
        await storage.add_kb_article(
            tenant_id,
            title=artikel["title"],
            content=artikel["content"],
            category=artikel["category"],
            embedding=None,
        )
        for rad in finns:
            await storage.delete_kb_article(tenant_id, rad["id"])
    # Läkningen (se filens början): basen läses om EFTER skrivningarna, så att
    # det en annan process hann lägga in under tiden syns.
    per_rubrik = await _per_rubrik(storage, tenant_id)
    for artikel in artiklar:
        finns = per_rubrik.get(_nyckel(artikel["title"]), [])
        ratt = sorted((r for r in finns if _samma(r, artikel)), key=_alder)
        if not ratt:
            continue
        for rad in finns:
            if rad is not ratt[0]:
                borttagna += bool(await storage.delete_kb_article(tenant_id, rad["id"]))
    if tillagda or bytta:
        # Snajps egna rubriker, inget kundinnehåll. En överskriven handändring ska gå att se i loggen.
        logger.info("Kunskapsbasen %s följer filen. Nya: %s. Bytta: %s.", tenant_id, tillagda, bytta)
    return {"tillagda": len(tillagda), "bytta": len(bytta), "borttagna": borttagna}


async def kund_med_slug(storage, slug: str) -> dict[str, Any] | None:
    """Kunden med sluggen, eller None. Skapar ingenting."""
    for tenant in await storage.list_tenants():
        if tenant.get("slug") == slug:
            return tenant
    return None


async def synka_vid_uppstart(storage) -> dict[str, dict[str, int]]:
    """Synkar de av Snajps egna kunder som FINNS i miljön. Returnerar utfallet per slug.

    Får aldrig fälla uppstarten: ett fel för en kund loggas, och nästa prövas.
    """
    from ..config import get_settings
    from . import snajp_hjalp, snajp_kb

    settings = get_settings()
    hjalp = settings.hjalp_tenant_slug
    egna = (
        ("snajp", snajp_kb.KB_ARTICLES, snajp_kb.FORLEGADE_RUBRIKER),
        # Löftesartikeln följer KA_PA (hjalp_loften.artikel): Railway startar om api när
        # variabeln ändras, och synken här byter då artikeln.
        (hjalp, snajp_hjalp.artiklar_for(ka_pa=settings.ka_pa), snajp_hjalp.forlegade()),
    )
    utfall: dict[str, dict[str, int]] = {}
    for slug, artiklar, forlegade in egna:
        try:
            tenant = await kund_med_slug(storage, slug)
            if tenant is None:
                continue
            utfall[slug] = await synka(storage, tenant["id"], artiklar, forlegade=tuple(forlegade))
        except Exception:  # noqa: BLE001 — en kunskapsbas får aldrig stoppa tjänsten
            logger.exception("Kunskapsbasen för %s gick inte att synka mot filen.", slug)
    return utfall
