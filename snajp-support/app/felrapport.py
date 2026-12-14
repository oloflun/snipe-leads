"""Varje fel når Snajp direkt: ett plattformsärende och ett prioriterat mejl.

Antons beställning 2026-11-30 (docs/crm/HANDOFF-2026-11-30-TILL-SEBBE.md § 2.3):
alla felkoder ska nå Snajp när de uppstår, och användaren får bara veta att
något verkar ha gått fel och att supporten åtgärdar det.

## Vad som blir ett ärende

- Ett ohanterat fel i backenden (500): `api/events.py` anropar `rapportera`
  efter att felet loggats i `platform_events`.
- En rapport från webben (`POST /api/felrapporter`, `api/felrapporter.py`):
  en felgräns som slog till, ett oväntat svar på ett anrop från webbläsaren,
  eller ett fel när servern ritade sidan.

Ärendet hamnar i samma tabell som Hjälprutans felrapporter (migration 156)
och syns i adminytan. Rapportören är den fasta identiteten `FELRAPPORTOR`,
som ingen kund är, så Hjälprutans lista visar det aldrig för någon.

## Vad ärendet bär, och inte bär

Källan, felkoden, metoden och SÖKVÄGEN med id:n utbytta mot `:id`, backendens
referens (samma id som står på loggraderna) och vilken kund det hände hos
(sluggen). Aldrig en frågesträng, en kropp, ett namn eller ett felmeddelande:
de kan bära kunddata, och ett ärende är inte rätt ställe för den.

## Ett fel, ett ärende

Samma källa, kod, metod och väg är SAMMA fel, vilken kund det än drabbar: ett
avbrott som träffar trettio kunder ska ge ett ärende och ett mejl, inte
trettio. Finns ett öppet ärende för felet får det en intern händelse i
stället, högst en per `_FONSTER_SEKUNDER`. Först när ärendet stängts ger
samma fel ett nytt.

## Kraschens spår (uppgift 2.7)

Med `GRANSKARE_PA` på bär ärendet också kraschens spår: en rad per ram,
innerst först, `fil:rad[:kolumn] funktion`. Backendens spår läses ur
undantagets traceback (`spar_ur_undantag`), webbens kommer färdigt från
`lib/felrapport.ts:sparUrFel`. Båda tvättas rad för rad (`ren_spar`): bara
filnamn, radnummer och funktionsnamn, aldrig felmeddelandet eller
källkodsraden. Spåret ingår inte i signaturen: samma krasch hos trettio kunder
är fortfarande ett ärende. Brytaren är av som standard, och då är ärendet som
förut.

Rapporteringen får aldrig fälla något och kastar aldrig. Av med
`FELRAPPORTER=0`.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import time
import traceback
import uuid
from typing import Any

from .config import get_settings
from .notifications.prioriterat_mejl import felrapportlank, skicka_prioriterat
from . import omfang

logger = logging.getLogger("snajp-support.felrapport")

#: Felrapporteringens identitet som rapportör. Fast: samma värde i varje miljö,
#: och ingen användare kan ha det (som `crm.supportrapport.SYSTEMRAPPORTOR`).
FELRAPPORTOR = str(uuid.uuid5(uuid.NAMESPACE_URL, "https://snajp.se/plattform/fel"))
FELRAPPORTOR_NAMN = "Snajp, felrapporteringen"

#: Ärendet hör till plattformen, inte till en kund: felet är detsamma var det
#: än händer. Tabellen kräver en arbetsyta och en slug, så de är fasta.
PLATTFORMENS_ARBETSYTA = "00000000-0000-0000-0000-000000000000"
PLATTFORMENS_SLUG = "plattformen"

#: Källorna en rapport får ha.
KALLOR = ("api", "webb", "webbserver")

#: Så länge räknas samma fel som en och samma händelse: inget nytt uppslag,
#: ingen ny händelse på ärendet. Antons ord: "samma fel inom några minuter
#: blir ett ärende".
_FONSTER_SEKUNDER = 10 * 60

#: Högst så här många NYA ärenden per timme och process. Webbens rapporter
#: bär en sökväg som användaren styr, och utan ett tak kunde en enda
#: webbläsare fylla adminytan med ärenden.
_TAK_PER_TIMME = 30

#: signatur -> (senast sedd, ärendets nummer). I processens minne: två
#: processer kan ge var sin händelse, aldrig två ärenden (uppslaget i
#: databasen avgör det).
_sedda: dict[str, tuple[float, str | None]] = {}
_nya: list[float] = []
_pagaende: set[asyncio.Task] = set()

_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_LANGT_ID = re.compile(r"(?<=/)(?:\d+|[0-9a-fA-F]{16,}|[A-Za-z0-9_-]{24,})(?=/|$)")
_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,99}$")
_METODER = ("GET", "POST", "PUT", "PATCH", "DELETE")


def pa() -> bool:
    return os.environ.get("FELRAPPORTER", "1").strip() != "0"


def granskare_pa() -> bool:
    """Brytaren för kraschens spår (`GRANSKARE_PA`), av som standard. Samma
    läsning som webbens `granskarePa`."""
    return os.environ.get("GRANSKARE_PA", "").strip().lower() in ("1", "true", "ja", "on", "yes")


#: Så många ramar av spåret följer med, innerst först. Samma tal som webbens `SPARRADER`.
SPARRADER = 8

#: Ett filnamn i spåret: en kodfils ändelse, aldrig `..`, en rotad sökväg eller
#: en värd. Backendens egna filer bär sin väg inom appen (`app/leads/korning.py`).
_SPARFIL = re.compile(r"(?!.*\.\.)(?!.*//)[A-Za-z0-9_][A-Za-z0-9_.\-/]{0,79}\.(?:py|js|mjs|cjs|jsx|ts|tsx)")
#: Ett funktionsnamn som `kor` eller `<module>`, eller `?` när ramen saknar namn.
_SPARFUNKTION = re.compile(r"\?|[A-Za-z_$<][A-Za-z0-9_$.<>]{0,99}")
_SPARRAD = re.compile(r"([^\s:]+):(\d{1,7})(?::(\d{1,7}))? (\S+)")
_APPMAPP = os.path.dirname(os.path.abspath(__file__))


def ren_spar(text: str | None) -> str | None:
    """Spåret i fast form, eller None när ingen rad håller. Varje rad prövas
    för sig, och en rad som inte håller stryks hel: text ur ett felmeddelande
    ska aldrig kunna smita med. Samma regel som webbens `renSpar`."""
    rader: list[str] = []
    for rad in (text or "").split("\n"):
        m = _SPARRAD.fullmatch(rad.strip())
        if not m or not _SPARFIL.fullmatch(m[1]) or not _SPARFUNKTION.fullmatch(m[4]):
            continue
        rader.append(f"{m[1]}:{int(m[2])}{f':{int(m[3])}' if m[3] else ''} {m[4]}")
        if len(rader) >= SPARRADER:
            break
    return "\n".join(rader) or None


def _sparfil(sokvag: str) -> str:
    """Appens egna filer med sin väg inom appen, allt annat (bibliotek,
    Python själv) med bara filnamnet: ingen sökväg på maskinen följer med."""
    absolut = os.path.abspath(sokvag)
    try:
        if os.path.commonpath([absolut, _APPMAPP]) == _APPMAPP:
            return "app/" + os.path.relpath(absolut, _APPMAPP).replace(os.sep, "/")
    except ValueError:  # en annan enhet på Windows: inte appens fil
        pass
    return os.path.basename(absolut)


def spar_ur_undantag(fel: BaseException | None) -> str | None:
    """Kraschens spår ur ett undantag: filnamn, radnummer och funktionsnamn,
    innerst först. Bara ramarnas namn och tal läses, aldrig meddelandet eller
    källkodsraden. None utan traceback. Kastar aldrig."""
    try:
        if fel is None or fel.__traceback__ is None:
            return None
        ramar = traceback.extract_tb(fel.__traceback__)
        # Ett namn som inte håller (appen har funktioner med svenska bokstäver)
        # blir `?`, så att ramens fil och rad inte stryks med det. Samma som
        # webbens `funktion`.
        rader = [
            f"{_sparfil(ram.filename)}:{ram.lineno or 0} {ram.name if _SPARFUNKTION.fullmatch(ram.name or '') else '?'}"
            for ram in reversed(ramar)
        ]
        return ren_spar("\n".join(rader))
    except Exception:  # noqa: BLE001 — spåret får aldrig fälla rapporten
        return None


def ren_vag(vag: str | None) -> str:
    """Sökvägen utan frågesträng, med id:n utbytta mot `:id`.

    Ett id i vägen är en kunds lead, körning eller ärende. Det behövs inte för
    att hitta felet (referensen pekar ut anropet i loggen), och utan det blir
    samma fel på två poster samma signatur."""
    text = (vag or "").strip().split("?", 1)[0].split("#", 1)[0]
    if not text.startswith("/") or text.startswith("//") or any(t.isspace() for t in text):
        return "/"
    text = _UUID.sub(":id", text)
    text = _LANGT_ID.sub(":id", text)
    return text[:200] or "/"


def signatur(kalla: str, kod: int | None, metod: str | None, vag: str) -> str:
    """Felets identitet, och ärendets första rad: "Fel 500 i api: GET /api/leads/queue"."""
    kodtext = str(kod) if kod else "utan kod"
    var = f"{metod} {vag}" if metod else vag
    return f"Fel {kodtext} i {kalla}: {var}"


def nollstall_minnet() -> None:
    """För tester: glömmer vad som setts och hur många ärenden som skapats."""
    _sedda.clear()
    _nya.clear()


def _inom_taket(nu: float) -> bool:
    _nya[:] = [t for t in _nya if nu - t < 3600]
    return len(_nya) < _TAK_PER_TIMME


async def _mejla(nummer: str, arende_id: str, gjorde: str) -> None:
    """Mejlet till Snajp om ett NYTT fel. Bär numret, felets signatur och en
    länk, aldrig vilken kund eller användare det gällde."""
    try:
        await skicka_prioriterat(
            "Fel i plattformen",
            tenant_id=PLATTFORMENS_SLUG,
            vad=f"Ärende {nummer}: {gjorde}.",
            varfor="Ett fel uppstod för en användare. Användaren har fått beskedet att supporten åtgärdar det.",
            lank=felrapportlank(get_settings().publik_bas_url, arende_id),
            nyckel=f"systemfel:{arende_id}",
        )
    except Exception:  # noqa: BLE001 — mejlet får aldrig fälla ärendet
        logger.warning("Mejlet om fel %s kunde inte skickas.", nummer, exc_info=True)


def _hande(*, kalla: str, kod: int | None, metod: str | None, vag: str, referens: str | None,
           feltyp: str | None, kund: str | None, spar: str | None = None) -> str:
    rader = [
        f"Källa: {kalla}",
        f"Felkod: {kod if kod else 'ingen (felet uppstod innan ett svar fanns)'}",
        f"Väg: {(metod + ' ') if metod else ''}{vag}",
    ]
    if feltyp:
        rader.append(f"Sort: {feltyp}")
    if referens:
        rader.append(f"Referens (sök på den i loggen): {referens}")
    if kund:
        rader.append(f"Först hos kund: {kund}")
    if spar:
        rader.append("Spår (innerst först):")
        rader.extend(f"  {rad}" for rad in spar.split("\n"))
    rader.append("Användaren har fått beskedet att felet är skickat till supporten.")
    return "\n".join(rader)


async def rapportera(
    storage: Any,
    *,
    kalla: str,
    kod: int | None,
    vag: str | None,
    metod: str | None = None,
    referens: str | None = None,
    feltyp: str | None = None,
    kund: str | None = None,
    spar: str | None = None,
    undantag: BaseException | None = None,
) -> str | None:
    """Gör felet till ett plattformsärende, eller till en händelse på det
    öppna ärendet för samma fel. Ger ärendets nummer, eller None när inget
    skrevs (avstängt, inom fönstret utan känt nummer, taket nått, eller ett
    fel här). Kastar aldrig.

    `spar` är webbens färdiga spår, `undantag` backendens eget fel; spåret
    läses ur det (`spar_ur_undantag`). Båda används bara med `GRANSKARE_PA`
    på, och ingår aldrig i signaturen."""
    try:
        if not pa() or storage is None or kalla not in KALLOR:
            return None
        metod = (metod or "").strip().upper() or None
        if metod not in _METODER:
            metod = None
        kod = kod if isinstance(kod, int) and 400 <= kod <= 599 else None
        vag = ren_vag(vag)
        referens = (referens or "").strip()[:64] or None
        feltyp = re.sub(r"[^A-Za-z0-9_.-]", "", (feltyp or ""))[:60] or None
        kund = kund if kund and _SLUG.fullmatch(kund) else None
        if granskare_pa():
            spar = ren_spar(spar) if spar else spar_ur_undantag(undantag)
        else:
            spar = None
        gjorde = signatur(kalla, kod, metod, vag)

        nu = time.monotonic()
        sedd = _sedda.get(gjorde)
        if sedd and nu - sedd[0] < _FONSTER_SEKUNDER:
            return sedd[1]
        # Märk felet som sett INNAN något väntas in: två samtidiga anrop med
        # samma fel ska inte båda gå vidare och skapa var sitt ärende.
        _sedda[gjorde] = (nu, sedd[1] if sedd else None)
        if len(_sedda) > 2000:
            for nyckel in [n for n, (t, _) in _sedda.items() if nu - t >= _FONSTER_SEKUNDER]:
                _sedda.pop(nyckel, None)

        igen = "Samma fel igen" + (f" hos kund {kund}" if kund else "") + (f" (referens {referens})" if referens else "")
        for _ in range(3):
            oppet = await storage.hitta_oppet_plattformsarende(
                rapportor_user_id=FELRAPPORTOR, kund_workspace_id=PLATTFORMENS_ARBETSYTA,
                kund_tenant_slug=PLATTFORMENS_SLUG, gjorde=gjorde)
            if oppet is None:
                break
            andrat = await storage.andra_plattformsarende(
                oppet["id"], status=oppet["status"], kraver_status=(oppet["status"],),
                handelse={"typ": "fel", "synlig_for_kund": False, "aktor": "system", "meddelande": igen})
            if andrat is not None:
                _sedda[gjorde] = (nu, oppet["nummer"])
                return oppet["nummer"]
        else:
            logger.warning("Felärendet bytte status under skrivningen tre gånger: %s", gjorde)
            return None

        if not _inom_taket(nu):
            logger.warning("Taket för nya felärenden är nått (%s per timme); inget ärende för: %s", _TAK_PER_TIMME, gjorde)
            return None

        from .api.schemas import PlattformsarendeRequest

        falt = PlattformsarendeRequest(
            rapportor_user_id=FELRAPPORTOR, rapportor_namn=FELRAPPORTOR_NAMN,
            kund_workspace_id=PLATTFORMENS_ARBETSYTA, kund_tenant_slug=PLATTFORMENS_SLUG,
            vy="system", roll="system", besok_av_admin=False, sida=vag, gjorde=gjorde,
            hande=_hande(kalla=kalla, kod=kod, metod=metod, vag=vag, referens=referens, feltyp=feltyp, kund=kund,
                         spar=spar),
            vantade="Att sidan eller anropet fungerade.",
        ).model_dump()
        arende = await storage.skapa_plattformsarende(falt, aktor="system", synlig_for_kund=False)
        _nya.append(nu)
        _sedda[gjorde] = (nu, arende["nummer"])
        uppgift = asyncio.create_task(omfang.bakgrund(_mejla(arende["nummer"], arende["id"], gjorde)))
        _pagaende.add(uppgift)
        uppgift.add_done_callback(_pagaende.discard)
        return arende["nummer"]
    except Exception as fel:  # noqa: BLE001 — rapporten får aldrig fälla det som rapporterar
        logger.warning("Felrapporten kunde inte skrivas (%s).", type(fel).__name__)
        return None


def rapportera_i_bakgrunden(storage: Any, **falt: Any) -> None:
    """Som `rapportera`, utan att svaret väntar på den. Referensen håller
    uppgiften vid liv (asyncio.create_task är svag)."""
    try:
        uppgift = asyncio.create_task(omfang.bakgrund(rapportera(storage, **falt)))
    except RuntimeError:  # ingen händelseloop: inget att rapportera ifrån
        return
    _pagaende.add(uppgift)
    uppgift.add_done_callback(_pagaende.discard)
