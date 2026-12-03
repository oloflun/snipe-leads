"""Den spårade länken till kundens egen webbplats (tillägget `webblank`).

Antons beställning 2026-12-03: "lägg även till detta som tilläggsfunktion för
kunderna att kunna länka sin webbplats på samma sätt och se det precis som
vi." Hela kedjan, valen och skälen: docs/crm/SPARAD-LANK.md.

## Formen

Samma plats och samma regler som demolänken (app/leads/demolank.py): ett eget
stycke efter mejlets sista mening och före hälsningsfrasen, skrivet av KODEN
och aldrig av modellen, en token per tråd, aldrig i ett svar till någon som
redan svarat. Ett mejl bär en länk: har produkten en webbplatslänk och kunden
tillägget står den i stället för demolänken.

    Länk till vår webbplats, där du kan läsa mer om oss: https://acme.se/tjanster?snajp_besok=k7Hq2xYpQ1c

## Varför en direkt länk och inte /prova på Snajps domän

Kunden skickar från sin egen domän. En länk till snajp.se i ett mejl från
acme.se, som leder vidare till acme.se, är just det mönster filter och
mottagare läser som nätfiske (länkens domän är varken avsändarens eller
målets), och alla kunders kalla mejl hade delat Snajps domänrykte. Den
direkta länken går till avsändarens egen sajt, utan omväg. Priset: inget
klick loggas på servern. Skriptet på kundens sajt (public/besok.js) loggar
klicket när sidan öppnas med token och besöket vid första interaktionen. Utan
skriptet ser kunden ingenting, och inställningen säger just det.

## Grinden

Tillägget `webblank` på arbetsytan (workspaces.addons, migration 173), läst
här i backenden och inte bara i gränssnittet. Utan tillägget: ingen rad, inga
besök i API:t, och adressen går inte att spara. I testläge (app/testlage.py)
går adressen och provlänken inte att ändra, som övriga kopplingar.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qsl, urlparse, urlunparse

from .demolank import URL_MAX, demo_for

#: Nyckeln i lib/addons.ts och workspaces_addons_check (migration 173).
TILLAGG = "webblank"
#: Parametern med token i länken till kundens sajt. Inte `besok` som Snajps
#: egen demo (app/prova/[token] → /demo?besok=): på kundens sajt måste namnet
#: vara ett som bara kan vara Snajps, så att skriptet och widgeten aldrig rör
#: en parameter kunden själv använder (granskningen 2026-12-03, fynd 2).
PARAM = "snajp_besok"
#: Skriptet kunden lägger på sin sajt (public/besok.js i Next).
SKRIPTVAG = "/besok.js"

RAD = {
    "du": "Länk till vår webbplats, där du kan läsa mer om oss:",
    "ni": "Länk till vår webbplats, där ni kan läsa mer om oss:",
    "en": "Here is a link to our website, where you can read more about us:",
}

_TOKEN = r"[A-Za-z0-9_-]{6,64}"
_LANK = re.compile(rf"[?&]{PARAM}={_TOKEN}(?:#\S*)?(?=\s|$)")


def giltig_url(raw: Any) -> str | None:
    """En absolut http(s)-adress med värd, eller None. Till skillnad från
    demolänken finns ingen väg på Snajps egen webbplats här: länken går till
    kundens sajt. En adress som redan bär `snajp_besok=` avvisas (den hade gett två)."""
    text = str(raw or "").strip()
    if not text or len(text) > URL_MAX or " " in text:
        return None
    if not re.match(r"^https?://", text, re.IGNORECASE):
        text = f"https://{text}"
    try:
        delar = urlparse(text)
        host = delar.hostname or ""
    except ValueError:
        return None
    if delar.scheme not in ("http", "https") or "." not in host:
        return None
    if any(k == PARAM for k, _ in parse_qsl(delar.query, keep_blank_values=True)):
        return None
    return text


def normalisera(raw: Any) -> str | dict[str, str] | None:
    """Kundens webbplatslänk tolerant läst: en adress för alla, eller {produkt: adress}."""
    if isinstance(raw, str):
        return giltig_url(raw)
    if isinstance(raw, dict):
        per = {str(p).strip(): u for p, v in raw.items() if str(p).strip() and (u := giltig_url(v))}
        return per or None
    return None


def validera(raw: Any, produkter: list[str]) -> str | dict[str, str] | None:
    """Skrivvägen: kastar ValueError med ett svenskt besked."""
    if raw is None or raw == "" or raw == {}:
        return None
    if isinstance(raw, str):
        url = giltig_url(raw)
        if not url:
            raise ValueError("Webbplatslänken måste vara en webbadress (https://…) till er egen sajt.")
        return url
    if not isinstance(raw, dict):
        raise ValueError("Webbplatslänken är en webbadress eller en adress per produkt.")
    kanda = {p.strip().casefold() for p in produkter}
    ut: dict[str, str] = {}
    for produkt, varde in raw.items():
        if not str(varde or "").strip():
            continue
        if str(produkt).strip().casefold() not in kanda:
            raise ValueError(f"Webbplatslänken gäller produkten \"{produkt}\", som inte finns bland era produkter.")
        url = giltig_url(varde)
        if not url:
            raise ValueError(f"Webbplatslänken för {produkt} måste vara en webbadress (https://…).")
        ut[str(produkt).strip()] = url
    return ut or None


def lank(mal_url: str, token: str) -> str:
    """Kundens adress med `snajp_besok=<token>` sist i frågan och före ett
    eventuellt #-fragment, så att raden slutar på token (stilkontrollens
    mönster). Resten av frågesträngen lämnas tecken för tecken som kunden
    skrev den: den byggs inte om."""
    delar = urlparse(mal_url)
    fraga = f"{delar.query}&{PARAM}={token}" if delar.query else f"{PARAM}={token}"
    return urlunparse(delar._replace(query=fraga))


def rad(url: str, *, sprak: str, du: bool) -> str:
    return f"{RAD['en' if sprak == 'en' else ('du' if du else 'ni')]} {url}"


def har_webblank(text: str) -> bool:
    return bool(_LANK.search(text or ""))


#: Raden i sitt stycke: en rad som bär länken, med tomraden före.
_RADEN = re.compile(rf"\n*^[^\n]*[?&]{PARAM}={_TOKEN}(?:#\S*)?[ \t]*$", re.MULTILINE)


def utan_rad(text: str) -> str:
    """Texten utan webbplatsraden, när tillägget eller adressen tagits bort
    innan mejlet godkänts (fynd 3). Ett redan skickat mejl ändras aldrig."""
    return _RADEN.sub("", text or "", count=1)


def vard(url: str | None) -> str:
    """Värden utan www, i gemener: samma jämförelse som SQL-funktionen
    webblank_handelse (migration 173) gör mot sidans origin."""
    try:
        host = (urlparse(str(url or "")).hostname or "").lower()
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def samma_webbplats(mal_url: str | None, origin: str | None) -> bool:
    """Är `origin` samma webbplats som tokenens mål? Samma värd, eller en
    underdomän åt endera hållet (acme.se och shop.acme.se)."""
    mal, fran = vard(mal_url), vard(origin)
    if not mal or not fran:
        return False
    return fran == mal or fran.endswith(f".{mal}") or mal.endswith(f".{fran}")


def skriptrad(bas_url: str) -> str:
    """Raden kunden klistrar in på sin sajt."""
    return f'<script src="{bas_url.rstrip("/")}{SKRIPTVAG}" async></script>'


async def har_tillagg(storage: Any, tenant_id: str) -> bool:
    """Har arbetsytan tillägget? Samma läsväg som CRM-tillägget
    (`app/crm/tillgang.grund`): workspaces.addons, oskopad. Utan arbetsyta: nej."""
    from ..crm import tillgang

    try:
        grund = await tillgang.grund(storage, str(tenant_id))
    except Exception:  # noqa: BLE001 — okänt läge = inget tillägg
        return False
    return bool(grund) and TILLAGG in (grund.get("addons") or [])


async def mal_for(
    storage: Any, tenant_id: str, installningar: dict[str, Any], produkt: str | None
) -> str | None:
    """Webbplatslänkens mål för produkten, eller None när kunden saknar
    tillägget eller adressen."""
    adress = normalisera((installningar.get("erbjudanden") or {}).get("webbplats"))
    if not adress:
        return None
    if not await har_tillagg(storage, tenant_id):
        return None
    return demo_for(adress, produkt)
