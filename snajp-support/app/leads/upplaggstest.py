"""Produktens test: två till fyra armar som lottas mellan nya leads (planen P6).

En arm är ett upplägg, och om kunden vill ett visst erbjudande. Testet lottar
med samma hash som erbjudandena (`upplagg.for_trad`), och mätningen är samma
räkning och samma regel för ledare som där (`erbjudanden._arm`, `_ledare`):
en arm kallas ledande först när minst två armar har `MIN_SKICKADE` skickade
och skillnaden håller i ett tvåproportions z-test. Annars är det för tidigt
att säga, för alla.

Armarna är låsta när testet startat: ett test som byter arm halvvägs mäter
ingenting. Den som vill ändra avslutar testet och startar ett nytt.
"""

from __future__ import annotations

from typing import Any

from . import erbjudanden

MIN_ARMAR = 2
MAX_ARMAR = 4
MIN_VIKT = 1
MAX_VIKT = 10


class Testfel(ValueError):
    """Ett fel kunden kan rätta. `kod` är stabil; texterna finns på båda språken."""

    def __init__(self, kod: str, sv: str, en: str, status: int = 422) -> None:
        super().__init__(sv)
        self.kod, self.sv, self.en, self.status = kod, sv, en, status


def _vikt(raw: Any) -> int:
    if raw is None:
        return 1
    if isinstance(raw, bool) or not isinstance(raw, int) or not MIN_VIKT <= raw <= MAX_VIKT:
        raise Testfel(
            "vikt",
            f"Vikten ska vara ett heltal från {MIN_VIKT} till {MAX_VIKT}.",
            f"The weight must be a whole number from {MIN_VIKT} to {MAX_VIKT}.",
        )
    return raw


async def valbara_erbjudanden(storage, tenant_id: str, produktnamn: str) -> list[dict[str, str]]:
    """Erbjudandena en arm kan bära: de som har villkor för produkten."""
    installningar = await storage.get_agent_settings(tenant_id, agent_type="leads")
    val = erbjudanden.normalisera(installningar.get("erbjudanden"))
    return [
        {"nyckel": nyckel, "namn": e.namn}
        for nyckel, e in erbjudanden.armar(val).items()
        if erbjudanden.villkor_for(val["villkor"].get(nyckel), produktnamn)
    ]


async def validera_armar(
    storage, tenant_id: str, produkt: dict[str, Any], armar: Any
) -> list[dict[str, Any]]:
    """Armarna som de sparas: `[{nyckel, upplagg_id, erbjudande, vikt}]`.

    Två till fyra, vikt 1 till 10, uppläggen hör till produkten och är inte
    arkiverade, erbjudandet finns och har villkor för produkten, och ingen arm
    står två gånger (två likadana armar mäter slumpen).

    En arm med erbjudande kräver ett upplägg som bär delen Erbjudande
    (granskningen av P6, S3): ett eget upplägg där delen är avslagen skriver
    inget erbjudande, så (X, erbjudande) och (X, inget) hade skrivit samma mejl.
    A och B bär alltid sitt erbjudande."""
    from .upplagg import fran_rad

    if not isinstance(armar, list) or not MIN_ARMAR <= len(armar) <= MAX_ARMAR:
        raise Testfel(
            "antal_armar",
            f"Ett test har {MIN_ARMAR} till {MAX_ARMAR} armar.",
            f"A test has {MIN_ARMAR} to {MAX_ARMAR} arms.",
        )
    egna = {str(u["id"]): u for u in await storage.lista_upplagg(tenant_id, produkt["id"])}
    erbjudbara = {e["nyckel"] for e in await valbara_erbjudanden(storage, tenant_id, produkt["namn"])}
    ut: list[dict[str, Any]] = []
    sedda: set[tuple[str, str | None]] = set()
    for nr, arm in enumerate(armar, start=1):
        if not isinstance(arm, dict):
            raise Testfel("arm", "Armen är inte läsbar.", "The arm cannot be read.")
        upplagg_id = str(arm.get("upplagg_id") or "")
        if upplagg_id not in egna:
            raise Testfel(
                "upplagg_saknas",
                "Upplägget finns inte bland produktens upplägg.",
                "The format is not one of the product's formats.",
            )
        erbjudande = arm.get("erbjudande") or None
        if erbjudande is not None and erbjudande not in erbjudbara:
            raise Testfel(
                "erbjudande_saknas",
                "Erbjudandet saknar villkor för produkten. Fyll i villkoren under Erbjudanden först.",
                "The offer has no terms for the product. Fill in the terms under Offers first.",
            )
        if erbjudande is not None and fran_rad(egna[upplagg_id]).eget and not fran_rad(egna[upplagg_id])._pa("erbjudande"):
            raise Testfel(
                "erbjudande_utan_del",
                "Upplägget har delen Erbjudande avslagen, så armens erbjudande hamnar aldrig i mejlet. "
                "Slå på delen i upplägget eller ta bort erbjudandet från armen.",
                "The format has the Offer part turned off, so the arm's offer never reaches the email. "
                "Turn the part on in the format or remove the offer from the arm.",
            )
        if (upplagg_id, erbjudande) in sedda:
            raise Testfel(
                "dubbel_arm",
                "Två armar är likadana. Varje arm ska skilja sig i upplägg eller erbjudande.",
                "Two arms are identical. Each arm must differ in format or offer.",
            )
        sedda.add((upplagg_id, erbjudande))
        ut.append({"nyckel": f"arm{nr}", "upplagg_id": upplagg_id, "erbjudande": erbjudande, "vikt": _vikt(arm.get("vikt"))})
    return ut


def sammanstall(
    test: dict[str, Any],
    rader: list[dict[str, Any]],
    *,
    upplaggsnamn: dict[str, str] | None = None,
    erbjudandenamn: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Testet som kunden ser det: varje arm med sin räkning och sitt läge
    ("leder" eller "for_tidigt"). Demolänkens mått (klick, besök) lämnas inte
    ut: de syns bara i Admin-översikten (Antons beslut 2026-11-29)."""
    per_arm = {str(r.get("nyckel")): r for r in rader or []}
    upplaggsnamn, erbjudandenamn = upplaggsnamn or {}, erbjudandenamn or {}
    armar: list[dict[str, Any]] = []
    for arm in test.get("armar") or []:
        if not isinstance(arm, dict) or not arm.get("nyckel"):
            continue
        upplagg_id = str(arm.get("upplagg_id") or "")
        armar.append(
            {
                **erbjudanden._arm(arm["nyckel"], upplaggsnamn.get(upplagg_id) or "", None, per_arm.get(arm["nyckel"]) or {}),
                "upplagg_id": upplagg_id,
                "erbjudande": arm.get("erbjudande") or None,
                "erbjudande_namn": erbjudandenamn.get(arm.get("erbjudande") or "") or None,
                "vikt": int(arm.get("vikt") or 1),
            }
        )
    ledare, p = erbjudanden._ledare(armar)
    return {
        "id": test.get("id"),
        "produkt_id": test.get("produkt_id"),
        "status": test.get("status"),
        "startat": test.get("created_at"),
        "avslutat": test.get("avslutat_at"),
        "armar": [{f: v for f, v in arm.items() if f not in erbjudanden.DEMOLANKSFALT} for arm in armar],
        "ledare": ledare,
        "p_varde": None if p is None else round(p, 4),
        "min_skickade": erbjudanden.MIN_SKICKADE,
    }


async def for_kunden(storage, tenant_id: str, test: dict[str, Any]) -> dict[str, Any]:
    """Testet med räkningen ur lagringen och namnen på upplägg och erbjudanden."""
    installningar = await storage.get_agent_settings(tenant_id, agent_type="leads")
    val = erbjudanden.normalisera(installningar.get("erbjudanden"))
    # Också arkiverade upplägg: ett avslutat tests armar ska behålla sina namn.
    namn: dict[str, str] = {}
    for arm in test.get("armar") or []:
        rad = await storage.hamta_upplagg(tenant_id, str(arm.get("upplagg_id") or "")) if isinstance(arm, dict) else None
        if rad:
            namn[str(rad["id"])] = rad["namn"]
    return sammanstall(
        test,
        await storage.testarm_utfall(tenant_id, str(test["id"])),
        upplaggsnamn=namn,
        erbjudandenamn={k: e.namn for k, e in erbjudanden.armar(val).items()},
    )
