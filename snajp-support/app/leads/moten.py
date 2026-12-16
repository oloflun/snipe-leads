"""Mötet som post (planen 2026-12-04, del E): inställningarna, regeln för
bekräftat och vad som händer när ett möte bekräftas.

Antons ord: "systemet ska automatiskt identifiera och registrera ett bekräftat
bokat möte från konversationen ... utan något ytterligare steg från
användaren".

## Modellen läser, koden avgör

Klassningen i `svar.py` läser ut vad prospektets meddelande säger om tid.
Koden tolkar samma uttryck själv (`tidsuttryck.py`), håller reda på vem som
föreslagit vad (`lead_mote_tider`) och kallar mötet bekräftat bara när dess
egna prövningar går igenom. Modellens egen uppskattning av hur säker den är
används aldrig som grind.

Läget `bekraftad` sätts bara här, av koden eller av en människa
(INV-MOTE-002, tests/invariants/test_inv_mote_002.py). Ingen annan modul
skriver mötet direkt i lagringen.
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import konversation, svarsadress
from .tidsuttryck import Tolkning, tolka, tolka_ett

logger = logging.getLogger("snajp-support.leads-moten")

#: Arbetsytans mötesinställningar under nyckeln `moten` i leads-inställningarna
#: (agent_configs.settings). Europe/Stockholm, 30 minuter och vardagar 9 till 16
#: (planen, del E: datamodellen).
STANDARD_INSTALLNINGAR: dict[str, Any] = {
    "tidszon": "Europe/Stockholm",
    "langd_minuter": 30,
    # Veckodagar som Python räknar dem: måndag 0 till söndag 6.
    "dagar": [0, 1, 2, 3, 4],
    "fran": "09:00",
    "till": "16:00",
    "form": "teams",
    # Den som håller mötena (planen 2026-12-04, del F, antagande 7): mötet skapas
    # i den personens kopplade kalender. None = arbetsytans ägare.
    "vard_user_id": None,
    # Brytaren för del G1 (autonomy.MOTESBRYTARE): Iris skickar möteslogistiken
    # själv på nivån Till bokat möte. Avstängd som standard, utan yta för
    # kunden (schemat MotesInstallningarRequest förbjuder fältet, och
    # `for_kunden` tar bort det ur svaren): plattformsadmin slår på den.
    "iris_bokar_sjalv": False,
}

_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

LANGDER = (15, 20, 30, 45, 60, 90)
FORMER_ATT_VALJA = ("teams", "meet", "telefon", "besok", "lank")

_KLOCKSLAG = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _klockslag(varde: Any, standard: str) -> str:
    text = str(varde or "").strip()
    return text if _KLOCKSLAG.match(text) else standard


def _tidszon(varde: Any) -> str:
    namn = str(varde or "").strip()
    if not namn:
        return STANDARD_INSTALLNINGAR["tidszon"]
    try:
        ZoneInfo(namn)
    except (ZoneInfoNotFoundError, ValueError):
        return STANDARD_INSTALLNINGAR["tidszon"]
    return namn


def normalisera(varde: Any) -> dict[str, Any]:
    """Kundens mötesinställningar med standardvärdena för det som saknas eller
    inte går att tolka. Ett ogiltigt värde ersätts, det fäller aldrig något."""
    val = varde if isinstance(varde, dict) else {}
    ut = dict(STANDARD_INSTALLNINGAR)
    ut["tidszon"] = _tidszon(val.get("tidszon"))
    try:
        langd = int(val.get("langd_minuter", ut["langd_minuter"]))
    except (TypeError, ValueError):
        langd = ut["langd_minuter"]
    ut["langd_minuter"] = langd if langd in LANGDER else STANDARD_INSTALLNINGAR["langd_minuter"]
    dagar = val.get("dagar")
    if isinstance(dagar, list):
        rena = sorted({int(d) for d in dagar if isinstance(d, int) and 0 <= d <= 6})
        ut["dagar"] = rena or list(STANDARD_INSTALLNINGAR["dagar"])
    ut["fran"] = _klockslag(val.get("fran"), STANDARD_INSTALLNINGAR["fran"])
    ut["till"] = _klockslag(val.get("till"), STANDARD_INSTALLNINGAR["till"])
    if ut["till"] <= ut["fran"]:
        ut["fran"], ut["till"] = STANDARD_INSTALLNINGAR["fran"], STANDARD_INSTALLNINGAR["till"]
    form = str(val.get("form") or "").strip()
    ut["form"] = form if form in FORMER_ATT_VALJA else STANDARD_INSTALLNINGAR["form"]
    vard = str(val.get("vard_user_id") or "").strip().lower()
    ut["vard_user_id"] = vard if _UUID.match(vard) else None
    # Bara exakt True slår på brytaren: ett skrivfel ger färre befogenheter.
    ut["iris_bokar_sjalv"] = val.get("iris_bokar_sjalv") is True
    return ut


def installningar_ur(leadsinstallningar: dict[str, Any] | None) -> dict[str, Any]:
    """Mötesinställningarna ur hela leads-inställningarna."""
    return normalisera((leadsinstallningar or {}).get("moten"))


def for_kunden(installningar: dict[str, Any]) -> dict[str, Any]:
    """Mötesinställningarna som kundens API visar dem: utan brytaren för del
    G1, som bara plattformsadmin ändrar."""
    return {k: v for k, v in installningar.items() if k != "iris_bokar_sjalv"}


def inom_motestiderna(start: datetime, slut: datetime, installningar: dict[str, Any]) -> bool:
    """Ligger tiden helt inom arbetsytans mötestider: en mötesdag, från
    tidigast till senast, samma dag (del G1 punkt 5)?"""
    zonen = zon_ur(installningar)
    a, b = start.astimezone(zonen), slut.astimezone(zonen)
    return (
        a.date() == b.date()
        and a.weekday() in installningar["dagar"]
        and a.time() >= klockslag(installningar["fran"])
        and b.time() <= klockslag(installningar["till"])
    )


def nasta_arbetsdag(fran: datetime, installningar: dict[str, Any]) -> datetime:
    """Början av nästa mötesdag efter `fran`, i arbetsytans zon. Ett möte som
    Iris bokar själv ligger aldrig tidigare (del G1 punkt 3)."""
    zonen = zon_ur(installningar)
    d = fran.astimezone(zonen).date() + timedelta(days=1)
    for _ in range(14):
        if d.weekday() in installningar["dagar"]:
            break
        d += timedelta(days=1)
    return datetime.combine(d, time(0, 0), zonen)


def zon(installningar: dict[str, Any]) -> ZoneInfo:
    return ZoneInfo(installningar.get("tidszon") or STANDARD_INSTALLNINGAR["tidszon"])


def klockslag(text: str) -> time:
    timme, minut = text.split(":")
    return time(int(timme), int(minut))


def zon_ur(installningar: dict[str, Any]) -> ZoneInfo:
    return zon(installningar)


# -- Det modellen läser ut (steg 5) --------------------------------------------


class UtlastTid(BaseModel):
    """En tid som klassningen läst ut: orden ur svaret och modellens tolkning i
    lokal tid. Okända fält förbjudna."""

    model_config = ConfigDict(extra="forbid")

    uttryck: str = Field(min_length=1, max_length=300)
    start: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")
    slut: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")
    slag: Literal["exakt", "fonster", "dag"] = "exakt"


class MotesUtlasning(BaseModel):
    """Klassningens block om mötet (steg 5), som ett strängt objekt."""

    model_config = ConfigDict(extra="forbid")

    tider: list[UtlastTid] = Field(default_factory=list, max_length=5)
    accepterar_forslag: int | None = Field(default=None, ge=0, le=9)
    form: Literal["teams", "meet", "telefon", "besok", "lank"] | None = None
    avbokning: bool = False
    ombokning: bool = False
    extra_deltagare: list[str] = Field(default_factory=list, max_length=5)


def las_utlasning(ratt: Any) -> tuple[MotesUtlasning, str | None]:
    """Klassningens mötesblock, validerat. Ett block som inte håller formen
    ger ett tomt block och skälet: då läses ingen tid ut, och en människa
    avgör som förut."""
    if ratt in (None, "", {}):
        return MotesUtlasning(), None
    try:
        return MotesUtlasning.model_validate(ratt), None
    except ValidationError as fel:
        logger.info("Klassningens mötesblock höll inte formen: %s fel", fel.error_count())
        return MotesUtlasning(), "ogiltigt_block"


# -- Kodens godkännande av en utläst tid (steg 6) ------------------------------

#: Längst fram en tid får ligga.
LANGST_FRAM = timedelta(days=60)
#: Mellan de här lokala klockslagen ligger ett möte.
TIDIGAST, SENAST = time(7, 0), time(19, 0)

_NEKANDE = re.compile(
    r"\b(?:inte|ej|icke|aldrig|ingen|inget|inga|not|no|never|cannot|can't|can’t|won't|won’t|don't|don’t|"
    r"doesn't|doesn’t|isn't|isn’t)\b",
    re.IGNORECASE,
)


def _rent(text: str) -> str:
    return " ".join((text or "").replace("\u2013", "-").replace("\xa0", " ").split()).casefold()


def _mening_med(body: str, uttryck: str) -> str | None:
    """Meningen i svaret som innehåller uttrycket, eller None om uttrycket
    inte står ordagrant i svaret."""
    for mening in re.split(r"(?<!\bkl)(?<!\d)[.!?]+(?!\d)|\n+", body or "", flags=re.IGNORECASE):
        if _rent(uttryck) and _rent(uttryck) in _rent(mening):
            return mening
    return None


def _lokal(text: str | None, zonen: ZoneInfo) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(text))
    except (TypeError, ValueError):
        return None
    return t.replace(tzinfo=zonen) if t.tzinfo is None else t.astimezone(zonen)


#: Ord som ber om en annan tid för ett möte. Kodens prövning av modellens
#: ombokningsflagga (rättelsen efter mätningen 2026-12-04).
_FLYTTA = re.compile(
    r"\b(?:flytta\w*|boka\s+om|omboka\w*|byta\s+tid|ändra\s+tid\w*|ny\s+tid|annan\s+tid|i\s+stället|istället|"
    r"move|moving|reschedul\w*|instead|another\s+time|different\s+time|push\s+(?:it|the\s+meeting))\b",
    re.IGNORECASE,
)


def ar_ombokning(utlasning: MotesUtlasning, body: str, *, aktivt: dict[str, Any] | None) -> bool:
    """Ber svaret om en annan tid för ett möte? Koden avgör, modellen läser.

    Svaret måste säga det med ord (flytta, boka om, i stället, move,
    reschedule, instead …). Då räcker modellens flagga, eller, när tråden har
    ett bokat möte, att modellen läst ut en ny tid. Modellens flagga utan
    sådana ord gäller inte: "nästa vecka passar bättre" är ett förslag, ingen
    ombokning."""
    if not _FLYTTA.search(body or ""):
        return False
    if utlasning.ombokning:
        return True
    return bool(aktivt) and aktivt.get("lage") in BOKADE + ("ombokas",) and bool(utlasning.tider)


def godtagen_tid(
    utlasning: MotesUtlasning, *, body: str, mottaget: datetime, installningar: dict[str, Any]
) -> Tolkning | None:
    """Den enda tid i utläsningen som koden godtar (prova_utlast_tid), eller None."""
    godtagna = [
        t for t in (
            prova_utlast_tid(x, body=body, mottaget=mottaget, installningar=installningar)[0] for x in utlasning.tider
        ) if t is not None
    ]
    return godtagna[0] if len(godtagna) == 1 else None


_DAGDELSORD = {
    "formiddag": re.compile(r"\b(?:förmiddag(?:en)?|morning)\b", re.IGNORECASE),
    "eftermiddag": re.compile(r"\b(?:eftermiddag(?:en)?|afternoon)\b", re.IGNORECASE),
    "lunch": re.compile(r"\blunch(?:en|tid|time)?\b", re.IGNORECASE),
}


def _flera_alternativ(body: str, *, mottaget: datetime, installningar: dict[str, Any]) -> bool:
    """Nämner svaret mer än en möjlig dag eller tid? Då godtas ingen tid,
    vad modellen än läst ut (rättelsen efter ommätningen 2026-12-04:
    "Tisdag eller onsdag kl 10" godtogs som tisdag).

    Prövas på hela svaret: fler än ett datum (flera veckodagar, "eller"/"or"
    mellan dagar), eller två tider samma dag där ingen ligger inom den andra
    (två klockslag, två fönster). Ett klockslag inom ett fönster samma dag
    ("förmiddag, gärna kl 10") är en tid, liksom en dag och dess klockslag."""
    zonen = zon_ur(installningar)
    # Tolken läser bara den första dagdelen i en mening: två olika dagdelar
    # ("förmiddag eller eftermiddag") är två alternativ.
    if len({d for d, m in _DAGDELSORD.items() if m.search(body or "")}) > 1:
        return True
    alla = tolka(body, mottaget=mottaget, tidszon=installningar["tidszon"], langd_minuter=installningar["langd_minuter"])
    if len({t.start.astimezone(zonen).date() for t in alla}) > 1:
        return True
    tider = [t for t in alla if t.slag != "dag"]
    return any(
        not (a.start >= b.start and a.slut <= b.slut) and not (b.start >= a.start and b.slut <= a.slut)
        for i, a in enumerate(tider) for b in tider[i + 1:]
    )


def _kodens_tid(
    tid: UtlastTid,
    *,
    body: str,
    mottaget: datetime,
    installningar: dict[str, Any],
    modellens_start: datetime | None,
    modellens_slut: datetime | None,
) -> tuple[Tolkning | None, str | None]:
    """Kodens tolkning som modellens tid jämförs med (rättelsen efter
    mätningen 2026-12-04, svarsklass 2 av 5 fönster).

    Kandidaterna är kodens tolkning av modellens uttryck och kodens tolkning
    av hela svaret samma dag. Det senare behövs när modellen ger ett uttryck
    utan dag ("mellan 09:30 - 12:00") som står efter dagen i svaret
    ("Imorgon förmiddag funkar mellan 09:30 - 12:00"). Ett uttryckligt
    klockintervall i svaret går före dagdelens standard (förmiddag 9–12).

    En exakt tid godtas bara när koden ger samma start. Ett fönster godtas när
    koden och modellen är överens om dagen och fönstren överlappar; då gäller
    snittet, det snävare. Snittet ligger alltid inom kodens fönster, så inget
    mer än texten medger blir godtaget. Flera möjliga tider ger ingen."""
    if modellens_start is None:
        return None, "tolkningarna_gar_isar"
    zonen = zon_ur(installningar)
    dag = modellens_start.astimezone(zonen).date()
    lang = installningar["langd_minuter"]
    egen = tolka_ett(tid.uttryck, mottaget=mottaget, tidszon=installningar["tidszon"], langd_minuter=lang)
    i_svaret = [
        t for t in tolka(body, mottaget=mottaget, tidszon=installningar["tidszon"], langd_minuter=lang)
        if t.slag != "dag" and t.start.astimezone(zonen).date() == dag
    ]
    kandidater = ([egen] if egen is not None and egen.slag != "dag" else []) + i_svaret
    if not kandidater:
        if egen is not None and egen.slag == "dag":
            return None, "bara_en_dag"
        return None, "koden_tolkar_inte_uttrycket"
    # Ett uttryckligt intervall går före en dagdel som omsluter det.
    intervall = [k for k in kandidater if k.slag == "fonster" and (k.start, k.slut) not in _dagdelsfonster(k, zonen)]
    kandidater = [
        k for k in kandidater
        if not (
            k.slag == "fonster" and (k.start, k.slut) in _dagdelsfonster(k, zonen)
            and any(i.start >= k.start and i.slut <= k.slut and (i.start, i.slut) != (k.start, k.slut) for i in intervall)
        )
    ]
    unika = {(k.start, k.slut, k.slag): k for k in kandidater}
    traffar: dict[tuple, Tolkning] = {}
    for k in unika.values():
        if k.slag == "exakt":
            if k.start == modellens_start:
                traffar[(k.start, k.slut, k.slag)] = k
            continue
        m_slut = modellens_slut or k.slut
        a, b = max(k.start, modellens_start), min(k.slut, m_slut)
        if b > a:
            traffar[(a, b, "fonster")] = Tolkning(a, b, "fonster", k.uttryck)
    if len(traffar) == 1:
        return next(iter(traffar.values())), None
    if len(traffar) > 1:
        return None, "flera_tider"
    return None, "tolkningarna_gar_isar"


def _dagdelsfonster(k: Tolkning, zonen: ZoneInfo) -> set[tuple[datetime, datetime]]:
    """Dagdelarnas standardfönster (tidsuttryck.DELAR) samma dag som `k`."""
    from .tidsuttryck import DELAR

    d = k.start.astimezone(zonen).date()
    return {(datetime.combine(d, a, zonen), datetime.combine(d, b, zonen)) for a, b in DELAR.values()}


def prova_utlast_tid(
    tid: UtlastTid, *, body: str, mottaget: datetime, installningar: dict[str, Any]
) -> tuple[Tolkning | None, str | None]:
    """Godtar koden den här tiden? (tolkningen, None) när allt stämmer, annars
    (None, skälet). Allt ska stämma (planen, steg 6):

    - uttrycket står ordagrant i meddelandet;
    - kodens tolk och modellen ger samma tid;
    - tiden ligger i framtiden, inom 60 dagar och mellan 7 och 19 lokal tid;
    - inget nekande ord står i samma mening.
    """
    zonen = zon_ur(installningar)
    mening = _mening_med(body, tid.uttryck)
    if mening is None:
        return None, "uttrycket_star_inte_i_svaret"
    if _flera_alternativ(body, mottaget=mottaget, installningar=installningar):
        return None, "flera_tider"
    modellens_start = _lokal(tid.start, zonen)
    modellens_slut = _lokal(tid.slut, zonen) if tid.slut else None
    kodens, skal = _kodens_tid(
        tid, body=body, mottaget=mottaget, installningar=installningar,
        modellens_start=modellens_start, modellens_slut=modellens_slut,
    )
    if kodens is None:
        return None, skal
    if kodens.start <= mottaget or kodens.start - mottaget > LANGST_FRAM:
        return None, "utanfor_tidsramen"
    lokal_start, lokal_slut = kodens.start.astimezone(zonen), kodens.slut.astimezone(zonen)
    if lokal_start.time() < TIDIGAST or lokal_slut.time() > SENAST or lokal_slut.date() != lokal_start.date():
        return None, "utanfor_dagen"
    if _NEKANDE.search(mening):
        return None, "nekande_i_meningen"
    return kodens, None


# -- Prospektets kalenderinbjudan (steg 11) ----------------------------------------
#
# En inbjudan ur prospektets kalender blir en exakt tid från prospektet i
# lead_mote_tider. Mötet bekräftas först när vi tackat ja i ett skickat mejl
# (regel c, `prospektets_inbjudan`): bekräftelsen bär då ett svar på inbjudan
# (METHOD:REPLY, PARTSTAT=ACCEPTED) med prospektets eget UID, inte en ny
# inbjudan från oss.

#: Ett möte från en inbjudan är högst så långt.
LANGST_INBJUDAN = timedelta(hours=4)
#: Tidens uttryck när tiden kommer ur en kalenderinbjudan. Raden bär
#: inbjudans UID och SEQUENCE, så att svaret och en senare ändring eller
#: inställning av samma händelse går att känna igen.
_INBJUDANS_UTTRYCK = re.compile(r"^Kalenderinbjudan SEQUENCE:(\d{1,5}) UID:(.+)$")


def inbjudans_uttryck(uid: str, sekvens: int) -> str:
    return f"Kalenderinbjudan SEQUENCE:{int(sekvens)} UID:{uid}"[:300]


def ur_inbjudans_uttryck(uttryck: str | None) -> tuple[str, int] | None:
    """(UID, SEQUENCE) när tidens uttryck kommer ur en kalenderinbjudan."""
    m = _INBJUDANS_UTTRYCK.match(str(uttryck or ""))
    return (m[2], int(m[1])) if m else None


def valj_inbjudan(inbjudningar: list[Any] | None) -> tuple[Any | None, str | None]:
    """Den enda händelsen i mejlets kalenderdel, eller (None, skälet). Flera
    olika händelser i samma mejl tolkas inte: en människa avgör."""
    if not inbjudningar:
        return None, None
    if len({i.uid for i in inbjudningar}) > 1:
        return None, "flera_handelser"
    return inbjudningar[0], None


def prova_inbjudan(
    inbjudan: Any, *, avsandare: str | None, mottaget: datetime, installningar: dict[str, Any]
) -> tuple[Tolkning | None, str | None]:
    """Godtar koden tiden i prospektets inbjudan? Samma ramar som för en tid i
    texten (steg 6): i framtiden, inom 60 dagar, mellan 7 och 19 lokal tid och
    samma dag. Dessutom: inbjudan är en inbjudan (METHOD:REQUEST), arrangören
    är den som skickade mejlet, tiden har en känd zon, och händelsen är inte
    hel dag eller återkommande. Filen är prospektets och är opålitlig: inget
    annat ur den läses."""
    if inbjudan.fel:
        return None, inbjudan.fel
    if inbjudan.metod != "REQUEST":
        return None, "inte_en_inbjudan"
    if not avsandare or (inbjudan.arrangor or "") != avsandare.strip().casefold():
        return None, "annan_arrangor"
    if inbjudan.aterkommande:
        return None, "aterkommande"
    start, slut = inbjudan.start, inbjudan.slut
    if start is None or slut is None or slut <= start:
        return None, "ogiltig_tid"
    if slut - start > LANGST_INBJUDAN:
        return None, "for_langt"
    if start <= mottaget or start - mottaget > LANGST_FRAM:
        return None, "utanfor_tidsramen"
    zonen = zon_ur(installningar)
    lokal_start, lokal_slut = start.astimezone(zonen), slut.astimezone(zonen)
    if lokal_start.time() < TIDIGAST or lokal_slut.time() > SENAST or lokal_slut.date() != lokal_start.date():
        return None, "utanfor_dagen"
    return Tolkning(lokal_start, lokal_slut, "exakt", inbjudans_uttryck(inbjudan.uid, inbjudan.sekvens)), None


async def ar_installd_inbjudan(storage, tenant_id: str, thread_id: str, inbjudan: Any, avsandare: str | None) -> bool:
    """Ställer prospektet in en händelse ur sin egen inbjudan i den här
    tråden (METHOD:CANCEL med samma UID, från samma arrangör)?"""
    if inbjudan is None or inbjudan.metod != "CANCEL" or not inbjudan.uid:
        return False
    if not avsandare or (inbjudan.arrangor or "") != avsandare.strip().casefold():
        return False
    mote = await storage.aktivt_mote(tenant_id, thread_id)
    if not mote:
        return False
    return any(
        (ur_inbjudans_uttryck(t.get("uttryck")) or ("", 0))[0] == inbjudan.uid
        for t in await storage.list_motestider(tenant_id, str(mote["id"]))
    )


# -- Våra förslag och vår bekräftelse -------------------------------------------


def _krockar(start: datetime, slut: datetime, upptaget: list[tuple[datetime, datetime]] | None) -> bool:
    return any(a < slut and start < b for a, b in (upptaget or []))


def foresla_tider(
    installningar: dict[str, Any],
    *,
    fran: datetime,
    antal: int = 3,
    dag: datetime | None = None,
    upptaget: list[tuple[datetime, datetime]] | None = None,
) -> list[tuple[datetime, datetime]]:
    """Två till tre tider ur arbetsytans mötestider, från dagen efter `fran`
    (eller den dag prospektet nämnt). Omväxlande förmiddag och eftermiddag,
    högst en per dag.

    `upptaget`: när värden är upptagen, ur den kopplade kalendern (del F,
    kalender/koppling.py:upptagen_tid). En tid som krockar hoppas över, och
    dagens andra kandidat prövas. Bara intervall: koden väljer tiderna."""
    zonen = zon_ur(installningar)
    langd = timedelta(minutes=installningar["langd_minuter"])
    borjan, slut = klockslag(installningar["fran"]), klockslag(installningar["till"])
    kandidater = (time(10, 0), time(14, 0))
    ut: list[tuple[datetime, datetime]] = []
    if dag is not None:
        d = dag.astimezone(zonen).date()
        for k in kandidater:
            start = datetime.combine(d, max(k, borjan), zonen)
            if start + langd <= datetime.combine(d, slut, zonen) and start > fran and not _krockar(start, start + langd, upptaget):
                ut.append((start, start + langd))
        return ut[:antal]
    d = fran.astimezone(zonen).date() + timedelta(days=1)
    for _ in range(21):
        if len(ut) >= antal:
            break
        if d.weekday() in installningar["dagar"]:
            forst = len(ut) % len(kandidater)
            for k in (kandidater[forst], kandidater[1 - forst]):
                senast_start = (datetime.combine(d, slut) - langd).time()
                k = min(max(k, borjan), senast_start)
                start = datetime.combine(d, k, zonen)
                if start + langd <= datetime.combine(d, slut, zonen) and not _krockar(start, start + langd, upptaget):
                    ut.append((start, start + langd))
                    break
                if not upptaget:
                    break
        d += timedelta(days=1)
    return ut


def tid_i_fonster(fonster: Tolkning, installningar: dict[str, Any]) -> tuple[datetime, datetime]:
    """Vår tid inom prospektets fönster: fönstrets början, eller arbetsytans
    första mötestid om fönstret börjar tidigare, med mötets längd. Ryms inte
    längden slutar mötet med fönstret."""
    zonen = zon_ur(installningar)
    langd = timedelta(minutes=installningar["langd_minuter"])
    start = fonster.start.astimezone(zonen)
    tidigast = datetime.combine(start.date(), klockslag(installningar["fran"]), zonen)
    if tidigast > start and tidigast + langd <= fonster.slut:
        start = tidigast
    return start, min(start + langd, fonster.slut)


_VECKODAG = {
    "sv": ("måndag", "tisdag", "onsdag", "torsdag", "fredag", "lördag", "söndag"),
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
}
_MANAD = {
    "sv": ("januari", "februari", "mars", "april", "maj", "juni", "juli", "augusti", "september", "oktober",
           "november", "december"),
    "en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"),
}


def formatera_tid(start: datetime, slut: datetime, *, sprak: str, tidszon: str) -> str:
    """Tiden som en människa skriver den: "onsdag 9 december kl. 14.00" eller
    "Wednesday 9 December at 14:00 (Swedish time)". Längden står i inbjudan.

    Zonen skrivs aldrig i ett svenskt mejl när arbetsytan ligger i Sverige
    (Sebbe 2026-12-13): båda vet vilken tid som gäller. En mottagare som
    skriver engelska kan sitta någon annanstans, och en annan zon än den
    svenska är aldrig självklar; då står den kvar."""
    a = start.astimezone(ZoneInfo(tidszon))
    svensk_zon = tidszon == "Europe/Stockholm"
    if sprak == "en":
        return (f"{_VECKODAG['en'][a.weekday()]} {a.day} {_MANAD['en'][a.month - 1]} at {a:%H:%M} "
                f"({'Swedish time' if svensk_zon else tidszon})")
    return (f"{_VECKODAG['sv'][a.weekday()]} {a.day} {_MANAD['sv'][a.month - 1]} kl. {a:%H.%M}"
            + ("" if svensk_zon else f" ({tidszon})"))


def foresla_dagar(installningar: dict[str, Any], *, fran: datetime, antal: int = 2) -> list[date]:
    """Dagarna Iris får föreslå när ingen kalender är kopplad: mötesdagar
    nästa vecka, tisdag först, aldrig en röd dag eller en afton. Finns ingen
    sådan dag (julveckan) gäller veckan efter. Bara dagen: ingen vet när
    värden är ledig, så klockslaget lämnas öppet (Sebbe 2026-12-13)."""
    from .timing_gate import swedish_no_send_dates

    idag = fran.astimezone(zon_ur(installningar)).date()
    mandag = idag + timedelta(days=7 - idag.weekday())
    for _ in range(6):
        vecka = [mandag + timedelta(days=d) for d in (1, 2, 3, 0, 4, 5, 6) if d in installningar["dagar"]]
        lediga = [d for d in vecka if d not in swedish_no_send_dates(d.year)]
        if lediga:
            return sorted(lediga[:antal])
        mandag += timedelta(days=7)
    return []


def dagfras(dag: date, *, idag: date, sprak: str) -> str:
    """Dagen som den ska skrivas: "tisdag nästa vecka", annars med datum. Från
    fredag räcker "tisdag": ett utkast skrivet i helgen skickas på måndagen,
    och då hade "nästa vecka" pekat på fel vecka."""
    nasta_mandag = idag + timedelta(days=7 - idag.weekday())
    engelska = sprak == "en"
    namn = _VECKODAG["en" if engelska else "sv"][dag.weekday()]
    if nasta_mandag <= dag < nasta_mandag + timedelta(days=7):
        if idag.weekday() >= 4:
            return namn
        return f"{namn} next week" if engelska else f"{namn} nästa vecka"
    if engelska:
        return f"{namn} {dag.day} {_MANAD['en'][dag.month - 1]}"
    return f"{namn} den {dag.day} {_MANAD['sv'][dag.month - 1]}"


def manadsnamn(manad: int, sprak: str) -> str:
    return _MANAD["en" if sprak == "en" else "sv"][manad - 1]


def inaktuell_dag(message: dict[str, Any] | None, *, nu: datetime, tidszon: str = "Europe/Stockholm") -> bool:
    """Har dagen utkastet föreslår blivit fel medan det väntade? "På tisdag
    nästa vecka" skrivet i förra veckan pekar på fel tisdag när det skickas.
    Ett utkast utan föreslagen dag, eller där människan tagit bort den, är
    aldrig inaktuellt."""
    from .svarston import brodtext, veckodagar_i

    data = (message or {}).get("mote_data") or {}
    dagar = [date.fromisoformat(d) for d in data.get("dagar") or []]
    if not dagar or not data.get("skrivet"):
        return False
    kropp = brodtext(str((message or {}).get("body") or ""))
    namnda = [d for d in dagar if d.weekday() in veckodagar_i(kropp)]
    if not namnda:
        return False
    idag = nu.astimezone(ZoneInfo(tidszon)).date()
    relativt = re.search(r"\bnästa\s+vecka\b|\bnext\s+week\b", kropp, re.IGNORECASE)
    if relativt and date.fromisoformat(data["skrivet"]).isocalendar()[:2] != idag.isocalendar()[:2]:
        return True
    return min(namnda) <= idag


def kodstycke_forslag(tider: list[tuple[datetime, datetime]], *, sprak: str, tidszon: str) -> str:
    """Våra förslag som en fråga i löpande text. Bara med en kopplad kalender:
    tiderna är då lediga på riktigt. Datum och tider skrivs aldrig av modellen."""
    texter = [formatera_tid(a, b, sprak=sprak, tidszon=tidszon) for a, b in tider]
    if sprak == "en":
        return f"Would {', or '.join(texter)} work for you?"
    return f"Passar {' eller '.join(texter)}?"


def kodstycke_bekraftelse(
    start: datetime, slut: datetime, *, sprak: str, tidszon: str, inbjudan: str = "fil"
) -> str:
    """Bekräftelsens kodstycke. `inbjudan`: "fil" (kalenderfilen bifogas, del E)
    eller "kalender" (inbjudan går från värdens kopplade kalender i ett eget
    mejl, del F; schemaläggaren skickar bekräftelsen först när den gått)."""
    tid = formatera_tid(start, slut, sprak=sprak, tidszon=tidszon)
    if inbjudan == "svar":
        # Prospektets egen inbjudan (steg 11, regel c): mejlet bär vårt ja till
        # den, inte en ny inbjudan.
        if sprak == "en":
            return f"Then let's meet {tid}. I have accepted your calendar invitation."
        return f"Då ses vi {tid}. Jag har tackat ja till er kalenderinbjudan."
    if inbjudan == "kalender":
        if sprak == "en":
            return f"Then let's meet {tid}. The calendar invitation comes in a separate email from my calendar."
        return f"Då ses vi {tid}. Kalenderinbjudan kommer i ett eget mejl från min kalender."
    if sprak == "en":
        return f"Then let's meet {tid}. The calendar invitation is attached."
    return f"Då ses vi {tid}. Kalenderinbjudan är bifogad."


def kodstycke_avbokning(start: datetime | None, slut: datetime | None, *, sprak: str, tidszon: str) -> str:
    """Bekräftelsen av en avbokning (del G1). Tiden skrivs av koden ur mötet;
    händelsen i värdens kalender ställs in av kalender/utskick.py."""
    tid = formatera_tid(start, slut, sprak=sprak, tidszon=tidszon) if start and slut else None
    if sprak == "en":
        return (f"The meeting {tid} is cancelled." if tid else "The meeting is cancelled.") + (
            " Let me know if you would like to find a new time."
        )
    return (f"Mötet {tid} är inställt." if tid else "Mötet är inställt.") + (
        " Hör av dig om du vill hitta en ny tid."
    )


# -- Kalenderfilen (steg 10) -----------------------------------------------------

#: Europe/Stockholm som VTIMEZONE, så att Outlook och Google Kalender visar
#: tiden rätt också över sommartidsbytet.
_VTIMEZONE_STOCKHOLM = (
    "BEGIN:VTIMEZONE",
    "TZID:Europe/Stockholm",
    "BEGIN:DAYLIGHT",
    "TZOFFSETFROM:+0100",
    "TZOFFSETTO:+0200",
    "TZNAME:CEST",
    "DTSTART:19700329T020000",
    "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU",
    "END:DAYLIGHT",
    "BEGIN:STANDARD",
    "TZOFFSETFROM:+0200",
    "TZOFFSETTO:+0100",
    "TZNAME:CET",
    "DTSTART:19701025T030000",
    "RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU",
    "END:STANDARD",
    "END:VTIMEZONE",
)


def _ics_text(varde: str | None) -> str:
    return (varde or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _vik(rad: str) -> list[str]:
    """RFC 5545: rader längre än 75 oktetter viks med CRLF och ett blanksteg."""
    if len(rad.encode("utf-8")) <= 75:
        return [rad]
    delar: list[str] = []
    aktuell = b""
    for tecken in rad:
        b = tecken.encode("utf-8")
        if len(aktuell) + len(b) > (75 if not delar else 74):
            delar.append(aktuell.decode("utf-8"))
            aktuell = b""
        aktuell += b
    delar.append(aktuell.decode("utf-8"))
    return [delar[0], *(" " + d for d in delar[1:])]


def bygg_ics(
    *,
    uid: str,
    start: datetime,
    slut: datetime,
    tidszon: str,
    sammanfattning: str,
    arrangor_epost: str,
    arrangor_namn: str,
    deltagare_epost: str,
    deltagare_namn: str | None,
    plats: str | None = None,
    sekvens: int = 0,
    metod: str = "REQUEST",
    nu: datetime | None = None,
) -> bytes:
    """Kalenderfilen till mötets bekräftelse.

    Tiden står i arbetsytans zon med en VTIMEZONE för Europe/Stockholm, och i
    UTC för andra zoner. `uid` är mötets och ändras aldrig; `sekvens` räknas
    upp vid en ombokning, så att mottagarens kalender ersätter händelsen."""
    nu = (nu or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if tidszon == "Europe/Stockholm":
        zonen = ZoneInfo(tidszon)
        dtstart = f"DTSTART;TZID={tidszon}:{start.astimezone(zonen):%Y%m%dT%H%M%S}"
        dtend = f"DTEND;TZID={tidszon}:{slut.astimezone(zonen):%Y%m%dT%H%M%S}"
        zondel = list(_VTIMEZONE_STOCKHOLM)
    else:
        dtstart = f"DTSTART:{start.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}"
        dtend = f"DTEND:{slut.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}"
        zondel = []
    rader = [
        "BEGIN:VCALENDAR",
        "PRODID:-//Snajp//Moten//SV",
        "VERSION:2.0",
        "CALSCALE:GREGORIAN",
        f"METHOD:{metod}",
        *zondel,
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"SEQUENCE:{int(sekvens)}",
        f"DTSTAMP:{nu:%Y%m%dT%H%M%SZ}",
        dtstart,
        dtend,
        f"SUMMARY:{_ics_text(sammanfattning)}",
        *([f"LOCATION:{_ics_text(plats)}"] if plats else []),
        f"ORGANIZER;CN={_ics_text(arrangor_namn or arrangor_epost)}:mailto:{arrangor_epost}",
        f"ATTENDEE;CN={_ics_text(deltagare_namn or deltagare_epost)};ROLE=REQ-PARTICIPANT;"
        f"PARTSTAT=NEEDS-ACTION;RSVP=TRUE:mailto:{deltagare_epost}",
        f"STATUS:{'CANCELLED' if metod == 'CANCEL' else 'CONFIRMED'}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return ("\r\n".join(v for rad in rader for v in _vik(rad)) + "\r\n").encode("utf-8")


def bygg_ics_svar(
    *,
    uid: str,
    sekvens: int,
    start: datetime,
    slut: datetime,
    arrangor_epost: str,
    deltagare_epost: str,
    deltagare_namn: str | None,
    nu: datetime | None = None,
) -> bytes:
    """Vårt ja till prospektets inbjudan (RFC 5546, METHOD:REPLY): samma UID
    och SEQUENCE som inbjudan, prospektet som arrangör och vi som deltagare
    med PARTSTAT=ACCEPTED. Tiden i UTC, så att ingen zon behöver följa med."""
    nu = (nu or datetime.now(timezone.utc)).astimezone(timezone.utc)
    rader = [
        "BEGIN:VCALENDAR",
        "PRODID:-//Snajp//Moten//SV",
        "VERSION:2.0",
        "CALSCALE:GREGORIAN",
        "METHOD:REPLY",
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"SEQUENCE:{int(sekvens)}",
        f"DTSTAMP:{nu:%Y%m%dT%H%M%SZ}",
        f"DTSTART:{start.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}",
        f"DTEND:{slut.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}",
        f"ORGANIZER:mailto:{arrangor_epost}",
        f"ATTENDEE;CN={_ics_text(deltagare_namn or deltagare_epost)};PARTSTAT=ACCEPTED:mailto:{deltagare_epost}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return ("\r\n".join(v for rad in rader for v in _vik(rad)) + "\r\n").encode("utf-8")


# -- Regeln för bekräftat (steg 8) -------------------------------------------------
#
# Mötet blir `bekraftad` i tre fall, och bara här:
#   a) exakt tid: prospektet tackar ja till en tid vi föreslagit i ett skickat
#      mejl, eller vi bekräftar i ett skickat mejl en exakt tid prospektet
#      föreslagit;
#   b) fönster: prospektet anger ett fönster och vi bekräftar en tid inom det,
#      räknat när bekräftelsen gått ut;
#   c) prospektets inbjudan: prospektet skickar en kalenderinbjudan och vi
#      tackar ja i ett skickat mejl (steg 11, `_registrera_inbjudan` och
#      `prova_bekraftelse`);
# och av en människa (`manuell`). Allt annat ger `forhandlas`.

#: Lägen där tråden har ett möte som räknas som bokat.
BOKADE = ("bekraftad", "inbjuden", "accepterad", "genomford")
#: Sätten koden och en människa bekräftar på (migration 179).
SATT = ("exakt_tid", "fonster", "prospektets_inbjudan", "manuell")


def _som_tid(varde: Any) -> datetime | None:
    if varde in (None, ""):
        return None
    return konversation._som_tid(varde)


async def _deltagare(storage, tenant_id: str, thread: dict[str, Any]) -> dict[str, Any]:
    """Deltagaren: trådens svarsadress (den som svarade, del A) eller kontakten.
    Aldrig en adress modellen läst ut."""
    epost = svarsadress.mottagare(thread) or None
    namn = thread.get("svarsnamn") if thread.get("svarsadress") else None
    if not namn and thread.get("prospect_id"):
        prospekt = await storage.get_prospect(tenant_id, str(thread["prospect_id"])) or {}
        namn = prospekt.get("contact_name")
    return {"deltagare_epost": epost, "deltagare_namn": namn}


async def mote_for_trad(
    storage, tenant_id: str, thread: dict[str, Any], *, inbjuden_av: str | None = None
) -> dict[str, Any]:
    """Trådens aktiva möte, eller ett nytt i läget förhandlas."""
    befintligt = await storage.aktivt_mote(tenant_id, str(thread["id"]))
    if befintligt:
        return befintligt
    installningar = installningar_ur(await storage.get_agent_settings(tenant_id, agent_type="leads"))
    return await storage.skapa_mote(
        tenant_id, prospect_id=str(thread["prospect_id"]), thread_id=str(thread["id"]),
        falt={
            **await _deltagare(storage, tenant_id, thread),
            "tidszon": installningar["tidszon"],
            **({"inbjuden_av": inbjuden_av} if inbjuden_av else {}),
        },
    )


async def _bekrafta(
    storage,
    tenant_id: str,
    *,
    mote: dict[str, Any],
    start: datetime,
    slut: datetime,
    satt: str,
    meddelande_id: str | None,
    kalla: str = "kod",
    ical_uid: str | None = None,
) -> dict[str, Any]:
    """Det enda stället som sätter läget bekräftat (INV-MOTE-002). `ical_uid`:
    prospektets UID när mötet kommer ur prospektets inbjudan (regel c). Mötet får
    tiden, leadet status Möte och steget Möte bokat, händelsen `mote` och
    notisen Bokat möte till kundens användare (del B). Köade säljutskick ställs
    in; mötets logistik står kvar."""
    from ..notifications.kundnotis import skicka_kundnotis

    if satt not in SATT:
        raise ValueError(f"Okänt sätt att bekräfta: {satt}")
    fore = mote.get("lage")
    ombokat = (fore in BOKADE and _som_tid(mote.get("start_at")) != start) or fore == "ombokas"
    uppdaterat = await storage.uppdatera_mote(
        tenant_id, str(mote["id"]),
        falt={
            "lage": "bekraftad", "start_at": start, "slut_at": slut, "bekraftat_genom": satt,
            "bekraftande_meddelande_id": meddelande_id,
            "ical_uid": ical_uid or mote.get("ical_uid") or f"mote-{mote['id']}@snajp.se",
            "ical_sekvens": int(mote.get("ical_sekvens") or 0) + (1 if ombokat else 0),
        },
    ) or mote
    thread_id = str(mote.get("thread_id") or "")
    prospect_id = str(mote["prospect_id"])
    prospekt = await storage.get_prospect(tenant_id, prospect_id) or {}
    if prospekt.get("status") != "won":
        bytt = prospekt.get("status") != "meeting"
        uppdaterat_lead = await storage.update_prospect(tenant_id, prospect_id, status="meeting")
        if bytt and uppdaterat_lead:
            # Bytet till Möte når kundens HubSpot eller Pipedrive också när systemet gör det (planens fynd 5,
            # del I steg 2). Som vid en människas byte: i bakgrunden, och synken fäller aldrig bekräftelsen.
            from . import crm_synk

            crm_synk.synka_i_bakgrunden(storage, tenant_id, uppdaterat_lead, handelse="status", text="meeting")
    # Lead blir bolag i CRM:et, med tillägget (del I steg 1, antagande 11). Bolagets och affärens id
    # skrivs på mötet här, eftersom mötet bara skrivs i den här modulen (INV-MOTE-002).
    from ..crm import fran_lead

    koppling = await fran_lead.vid_bekraftat_mote(storage, tenant_id, mote=uppdaterat, ombokat=ombokat)
    if koppling and (koppling["crm_bolag_id"] != uppdaterat.get("crm_bolag_id") or koppling["crm_affar_id"] != uppdaterat.get("crm_affar_id")):
        uppdaterat = await storage.uppdatera_mote(tenant_id, str(mote["id"]), falt=koppling) or uppdaterat
    if thread_id:
        await stall_in_saljutskick(storage, tenant_id, thread_id)
        try:
            await storage.satt_trad_steg(tenant_id, thread_id, steg="mote", aterkom_datum=None)
        except Exception:  # noqa: BLE001 — steget får inte fälla bekräftelsen
            logger.exception("Steget för tråd %s gick inte att sätta", thread_id)
    await konversation.logga(
        storage, tenant_id, prospect_id=prospect_id, thread_id=thread_id or None,
        typ="mote_andrat" if ombokat else "mote", kalla=kalla,
        detalj={
            "mote_id": str(mote["id"]), "start": start.isoformat(), "slut": slut.isoformat(), "satt": satt,
            "form": uppdaterat.get("form"), "lage": "bekraftad",
        },
        last=kalla == "manuell",
    )
    await skicka_kundnotis(
        storage, tenant_id, handelse="meeting", objekt=f"mote:{mote['id']}:{start.isoformat()}",
        vag=f"/dashboard/leads/konversationer?trad={thread_id}" if thread_id else "/dashboard/leads",
    )
    return uppdaterat


async def stall_in_saljutskick(storage, tenant_id: str, thread_id: str) -> int:
    """Ställer in trådens köade säljutskick men låter mötets logistik stå
    (ett utkast med mötesdata: bekräftelse, ombokning, avbokning). Steget Möte
    bokat stoppar säljutskick, aldrig ett mejl om själva mötet (steg 10). En
    tråd har högst ett väntande utkast (2026-10-08)."""
    vantande = await storage.get_pending_outreach_message(tenant_id, thread_id)
    if ar_motesutskick(vantande):
        return 0
    return await storage.cancel_pending_sends(tenant_id, thread_id)


def ar_motesutskick(message: dict[str, Any] | None) -> bool:
    """Är utkastet ett mejl om mötets logistik (det bär mötesdata)?"""
    data = (message or {}).get("mote_data")
    # Ett svar på en prisfråga kan bära en föreslagen dag utan att vara ett
    # mejl om ett möte (svar.py, 2026-12-13): mötet är det som avgör.
    return bool(data) and (not isinstance(data, dict) or bool(data.get("mote_id")))


def _tomt_utfall(utlasning: MotesUtlasning) -> dict[str, Any]:
    return {
        "lage": None, "mote_id": None, "start": None, "slut": None, "godkand": False, "skal": None,
        "slag": None, "tid_id": None, "bekraftad": False, "ombokning": utlasning.ombokning,
        "avbokning": utlasning.avbokning, "extra_deltagare": list(utlasning.extra_deltagare), "dag": None,
        "inbjudan": False,
    }


async def registrera_svar(
    storage,
    tenant_id: str,
    *,
    thread: dict[str, Any],
    klass: str,
    body: str,
    utlasning: MotesUtlasning,
    mottaget: datetime,
    meddelande_id: str | None,
    inbjudan: Any | None = None,
    avsandare: str | None = None,
) -> dict[str, Any]:
    """Prospektets svar i förhandlingen om tid. Returnerar mötets läge för
    utfallet: `lage`, `mote_id`, `start`/`slut` (den tid koden godtog eller
    bekräftade), `godkand`, `skal` (varför ingen tid godtogs), `slag`,
    `tid_id`, `bekraftad`, `ombokning`, `avbokning`, `extra_deltagare`,
    `dag` (en dag utan klockslag som Iris kan föreslå tider på) och
    `inbjudan` (tiden kommer ur prospektets kalenderinbjudan).

    Skapar ett möte bara för ett positivt svar eller en inbjudan, eller ändrar
    ett möte som redan finns vid en om- eller avbokning.

    `inbjudan` är händelsen ur mejlets kalenderdel (steg 11,
    `kalenderinbjudan.Inbjudan`) och `avsandare` mejlets avsändare: en
    inbjudan går före tiderna i texten, och en inbjudan som koden inte godtar
    ger skälet `inbjudan_<skäl>` och ingen tid, så att en människa avgör."""
    installningar = installningar_ur(await storage.get_agent_settings(tenant_id, agent_type="leads"))
    ut = _tomt_utfall(utlasning)
    thread_id = str(thread["id"])
    befintligt = await storage.aktivt_mote(tenant_id, thread_id)
    if utlasning.avbokning:
        if befintligt:
            mote = await storage.uppdatera_mote(tenant_id, str(befintligt["id"]), falt={"lage": "avbokad"}) or befintligt
            await _avbokning_i_kalendern(storage, tenant_id, mote)
            await konversation.logga(
                storage, tenant_id, prospect_id=thread.get("prospect_id"), thread_id=thread_id, typ="mote_andrat",
                detalj={"mote_id": str(befintligt["id"]), "lage": "avbokad"},
            )
            ut.update(lage="avbokad", mote_id=str(mote["id"]))
        return ut
    ar_inbjudan = inbjudan is not None and inbjudan.metod == "REQUEST"
    if klass != "positivt" and not (befintligt and utlasning.ombokning) and not ar_inbjudan:
        if befintligt:
            ut.update(lage=befintligt["lage"], mote_id=str(befintligt["id"]))
        return ut

    mote = befintligt or await mote_for_trad(
        storage, tenant_id, thread, inbjuden_av="prospektet" if ar_inbjudan else "kunden"
    )
    if utlasning.form and mote.get("form") == "oklar":
        mote = await storage.uppdatera_mote(tenant_id, str(mote["id"]), falt={"form": utlasning.form}) or mote
    ut.update(lage=mote["lage"], mote_id=str(mote["id"]))

    if inbjudan is not None:
        return await _registrera_inbjudan(
            storage, tenant_id, thread=thread, mote=mote, inbjudan=inbjudan, avsandare=avsandare,
            mottaget=mottaget, meddelande_id=meddelande_id, installningar=installningar, ut=ut,
        )

    # a) Prospektet tackar ja till en av våra skickade tider.
    vara = [
        t for t in await storage.list_motestider(tenant_id, str(mote["id"]))
        if t["riktning"] == "vi" and t["lage"] == "oppen" and t.get("meddelande_id")
    ]
    if utlasning.accepterar_forslag is not None:
        vald = _prova_accept(vara, utlasning.accepterar_forslag, body=body, mottaget=mottaget, installningar=installningar)
        if vald is None:
            ut["skal"] = "accepten_gar_inte_att_styrka"
        else:
            start, slut = _som_tid(vald["start_at"]), _som_tid(vald["slut_at"])
            await storage.satt_motestid_lage(tenant_id, str(vald["id"]), lage="vald")
            for annan in vara:
                if annan["id"] != vald["id"]:
                    await storage.satt_motestid_lage(tenant_id, str(annan["id"]), lage="avbojd")
            await _bekrafta(
                storage, tenant_id, mote=mote, start=start, slut=slut, satt="exakt_tid", meddelande_id=meddelande_id
            )
            ut.update(lage="bekraftad", start=start.isoformat(), slut=slut.isoformat(), godkand=True,
                      bekraftad=True, slag="exakt", tid_id=str(vald["id"]), skal=None)
            return ut

    # Prospektets egen tid: koden godtar högst en.
    godtagna: list[tuple[UtlastTid, Tolkning]] = []
    skal = ut["skal"]
    for tid in utlasning.tider:
        tolkning, fel = prova_utlast_tid(tid, body=body, mottaget=mottaget, installningar=installningar)
        if tolkning is not None:
            godtagna.append((tid, tolkning))
        else:
            skal = skal or fel
    if len(godtagna) > 1:
        godtagna, skal = [], "flera_tider"
    if not godtagna:
        ut["skal"] = skal or "ingen_tid"
        # En dag utan klockslag: Iris föreslår tider den dagen.
        dagar = [
            t for x in utlasning.tider
            if _mening_med(body, x.uttryck) is not None
            and (t := tolka_ett(x.uttryck, mottaget=mottaget, tidszon=installningar["tidszon"])) is not None
            and t.slag == "dag" and t.start.date() > mottaget.astimezone(zon_ur(installningar)).date()
        ]
        if len(dagar) == 1 and len(utlasning.tider) == 1:
            ut["dag"] = dagar[0].start.isoformat()
        return ut
    tid, tolkning = godtagna[0]
    rad = await storage.skapa_motestid(
        tenant_id, mote_id=str(mote["id"]), riktning="prospektet", start_at=tolkning.start,
        slut_at=tolkning.slut, slag=tolkning.slag, uttryck=tid.uttryck, meddelande_id=meddelande_id,
    )
    if utlasning.ombokning and mote["lage"] in BOKADE:
        # Den gamla tiden står kvar tills en ny är bekräftad.
        mote = await storage.uppdatera_mote(tenant_id, str(mote["id"]), falt={"lage": "ombokas"}) or mote
        await konversation.logga(
            storage, tenant_id, prospect_id=thread.get("prospect_id"), thread_id=thread_id, typ="mote_andrat",
            detalj={"mote_id": str(mote["id"]), "lage": "ombokas", "ny_start": tolkning.start.isoformat()},
        )
    await konversation.logga(
        storage, tenant_id, prospect_id=thread.get("prospect_id"), thread_id=thread_id, typ="mote_forslag",
        detalj={"mote_id": str(mote["id"]), "riktning": "prospektet", "start": tolkning.start.isoformat(),
                "slut": tolkning.slut.isoformat(), "slag": tolkning.slag},
    )
    ut.update(lage=mote["lage"], start=tolkning.start.isoformat(), slut=tolkning.slut.isoformat(), godkand=True,
              slag=tolkning.slag, tid_id=str(rad["id"]), skal=None)
    return ut


async def _registrera_inbjudan(
    storage,
    tenant_id: str,
    *,
    thread: dict[str, Any],
    mote: dict[str, Any],
    inbjudan: Any,
    avsandare: str | None,
    mottaget: datetime,
    meddelande_id: str | None,
    installningar: dict[str, Any],
    ut: dict[str, Any],
) -> dict[str, Any]:
    """Prospektets inbjudan blir en exakt tid från prospektet (steg 11). Mötet
    bekräftas inte här: det görs när vårt ja gått ut (regel c i
    `prova_bekraftelse`). Samma inbjudan två gånger (som del och som bifogad
    fil, eller i ett nytt mejl) ger en enda rad; en ändrad inbjudan med samma
    UID ersätter den gamla tiden."""
    thread_id = str(thread["id"])
    tolkning, fel = prova_inbjudan(inbjudan, avsandare=avsandare, mottaget=mottaget, installningar=installningar)
    if tolkning is None:
        ut["skal"] = f"inbjudan_{fel}"
        return ut
    tider = await storage.list_motestider(tenant_id, str(mote["id"]))
    samma_handelse = [
        t for t in tider
        if t["riktning"] == "prospektet" and (ur_inbjudans_uttryck(t.get("uttryck")) or ("", 0))[0] == inbjudan.uid
    ]
    rad = next(
        (t for t in samma_handelse
         if t["lage"] in ("oppen", "vald") and _som_tid(t["start_at"]) == tolkning.start
         and _som_tid(t["slut_at"]) == tolkning.slut),
        None,
    )
    if mote["lage"] in BOKADE and _som_tid(mote.get("start_at")) == tolkning.start:
        # Mötet är redan bokat på just den tiden: inget nytt att tacka ja till.
        ut.update(lage=mote["lage"], skal="inbjudan_samma_tid")
        return ut
    if rad is None:
        for gammal in samma_handelse:
            if gammal["lage"] == "oppen":
                await storage.satt_motestid_lage(tenant_id, str(gammal["id"]), lage="utgangen")
        rad = await storage.skapa_motestid(
            tenant_id, mote_id=str(mote["id"]), riktning="prospektet", start_at=tolkning.start,
            slut_at=tolkning.slut, slag="exakt", uttryck=tolkning.uttryck, meddelande_id=meddelande_id,
        )
        if mote["lage"] in BOKADE:
            # En ny tid i prospektets inbjudan flyttar ett bokat möte; den
            # gamla tiden står kvar tills den nya är bekräftad.
            mote = await storage.uppdatera_mote(tenant_id, str(mote["id"]), falt={"lage": "ombokas"}) or mote
            await konversation.logga(
                storage, tenant_id, prospect_id=thread.get("prospect_id"), thread_id=thread_id, typ="mote_andrat",
                detalj={"mote_id": str(mote["id"]), "lage": "ombokas", "ny_start": tolkning.start.isoformat()},
            )
        await konversation.logga(
            storage, tenant_id, prospect_id=thread.get("prospect_id"), thread_id=thread_id, typ="mote_forslag",
            detalj={"mote_id": str(mote["id"]), "riktning": "prospektet", "start": tolkning.start.isoformat(),
                    "slut": tolkning.slut.isoformat(), "slag": "exakt", "kalla": "kalenderinbjudan"},
        )
    ut.update(lage=mote["lage"], start=tolkning.start.isoformat(), slut=tolkning.slut.isoformat(), godkand=True,
              slag="exakt", tid_id=str(rad["id"]), skal=None, inbjudan=True,
              ombokning=ut["ombokning"] or mote["lage"] == "ombokas")
    return ut


_ORDNING = {
    0: re.compile(r"\b(?:första|forsta|first|1st|alternativ 1)\b", re.IGNORECASE),
    1: re.compile(r"\b(?:andra|second|2nd|alternativ 2)\b", re.IGNORECASE),
    2: re.compile(r"\b(?:tredje|third|3rd|alternativ 3)\b", re.IGNORECASE),
}


def _prova_accept(
    vara: list[dict[str, Any]], index: int, *, body: str, mottaget: datetime, installningar: dict[str, Any]
) -> dict[str, Any] | None:
    """Kodens prövning av att prospektet tackar ja till vårt förslag nummer
    `index`: förslaget finns och är skickat, ligger i framtiden, inget nekande
    ord står i svaret, och svaret pekar ut just det förslaget (dagen och tiden
    svaret nämner, ordningstalet, eller ett enda förslag)."""
    if not 0 <= index < len(vara) or _NEKANDE.search(body or ""):
        return None
    vald = vara[index]
    start = _som_tid(vald["start_at"])
    if start is None or start <= mottaget:
        return None
    zonen = zon_ur(installningar)
    namnda = tolka(body, mottaget=mottaget, tidszon=installningar["tidszon"])
    if namnda:
        lokal = start.astimezone(zonen)
        ratt = [
            t for t in namnda
            if t.start.date() == lokal.date() and (t.slag == "dag" or t.start <= start < t.slut)
        ]
        # Alla tider svaret nämner pekar på samma förslag, och inget annat förslag.
        andra = [
            v for v in vara if v is not vald
            and any(t.start.date() == _som_tid(v["start_at"]).astimezone(zonen).date() for t in namnda)
        ]
        return vald if ratt and len(ratt) == len(namnda) and not andra else None
    if len(vara) == 1:
        return vald
    utpekade = [i for i, m in _ORDNING.items() if m.search(body or "")]
    return vald if utpekade == [index] else None


async def prova_bekraftelse(
    storage, tenant_id: str, data: dict[str, Any], *, nu: datetime
) -> tuple[dict[str, Any], dict[str, Any], datetime, datetime, str] | None:
    """Håller bekräftelsen? Regel a (vi bekräftar prospektets exakta tid) eller
    b (vår tid ligger inom prospektets fönster). Prövas före utskicket, så att
    kalenderfilen aldrig går ut för en tid som inte går att bekräfta, och
    igen efter. None när något inte stämmer."""
    bekrafta = data.get("bekrafta") or {}
    mote = await storage.get_mote(tenant_id, str(data.get("mote_id") or ""))
    if mote is None or mote["lage"] in ("avbokad", "genomford", "uteblev"):
        return None
    tid = next(
        (t for t in await storage.list_motestider(tenant_id, str(mote["id"]))
         if str(t["id"]) == str(bekrafta.get("tid_id"))),
        None,
    )
    start, slut = _som_tid(bekrafta.get("start")), _som_tid(bekrafta.get("slut"))
    if tid is None or tid["riktning"] != "prospektet" or tid["lage"] not in ("oppen", "vald") or not start or not slut:
        return None
    if start <= nu:
        return None
    t_start, t_slut = _som_tid(tid["start_at"]), _som_tid(tid["slut_at"])
    if tid["slag"] == "exakt" and ur_inbjudans_uttryck(tid.get("uttryck")):
        # Regel c: vi tackar ja till prospektets inbjudan, med dess egen tid.
        if start == t_start and slut == t_slut:
            return mote, tid, start, slut, "prospektets_inbjudan"
        return None
    if tid["slag"] == "exakt" and start == t_start:
        return mote, tid, start, slut, "exakt_tid"
    if tid["slag"] == "fonster" and t_start <= start and slut <= t_slut:
        return mote, tid, start, slut, "fonster"
    return None


async def vid_utskick(
    storage, tenant_id: str, *, thread: dict[str, Any], message: dict[str, Any], nu: datetime
) -> dict[str, Any] | None:
    """Ett mejl med mötesdata har gått ut (steg 7 och 8). Våra förslag sparas
    först nu, och en bekräftelse av prospektets tid gör mötet bekräftat.
    Kastar aldrig: utskicket har redan gått."""
    data = message.get("mote_data") or {}
    if not data:
        return None
    try:
        mote = await storage.get_mote(tenant_id, str(data.get("mote_id") or ""))
        if mote is None:
            return None
        if data.get("forslag"):
            for f in data["forslag"]:
                await storage.skapa_motestid(
                    tenant_id, mote_id=str(mote["id"]), riktning="vi", start_at=_som_tid(f["start"]),
                    slut_at=_som_tid(f["slut"]), slag="exakt", meddelande_id=str(message["id"]),
                )
            await konversation.logga(
                storage, tenant_id, prospect_id=thread.get("prospect_id"), thread_id=str(thread["id"]),
                typ="mote_forslag",
                detalj={"mote_id": str(mote["id"]), "riktning": "vi", "antal": len(data["forslag"]),
                        "tider": [f["start"] for f in data["forslag"]]},
            )
            return mote
        if data.get("bekrafta"):
            provat = await prova_bekraftelse(storage, tenant_id, data, nu=nu)
            if provat is None:
                return None
            mote, tid, start, slut, satt = provat
            await storage.satt_motestid_lage(tenant_id, str(tid["id"]), lage="vald")
            inbjudan = ur_inbjudans_uttryck(tid.get("uttryck")) if satt == "prospektets_inbjudan" else None
            return await _bekrafta(
                storage, tenant_id, mote=mote, start=start, slut=slut, satt=satt, meddelande_id=str(message["id"]),
                ical_uid=inbjudan[0] if inbjudan else None,
            )
    except Exception:  # noqa: BLE001
        logger.exception("Mötet för utskicket %s gick inte att registrera", message.get("id"))
    return None


async def kalenderfil_for_utskick(
    storage, tenant_id: str, *, message: dict[str, Any], arrangor_epost: str, arrangor_namn: str, nu: datetime
):
    """Kalenderfilen till ett mejl med mötesdata. None när mejlet inte är en
    bekräftelse; False när bekräftelsen inte längre håller (då ska mejlet inte
    gå ut med sitt löfte om en inbjudan)."""
    from .send_provider import Bilaga

    data = message.get("mote_data") or {}
    if data.get("kalender"):
        # Ett möte som redan är bekräftat (prospektet tackade ja till vår tid):
        # bekräftelsen bär kalenderfilen med mötets egen tid.
        mote = await storage.get_mote(tenant_id, str(data.get("mote_id") or ""))
        start = _som_tid((mote or {}).get("start_at"))
        slut = _som_tid((mote or {}).get("slut_at"))
        if mote is None or mote["lage"] not in BOKADE or start is None or slut is None or start <= nu:
            return False
    elif data.get("bekrafta"):
        provat = await prova_bekraftelse(storage, tenant_id, data, nu=nu)
        if provat is None:
            return False
        mote, tid, start, slut, satt = provat
        if satt == "prospektets_inbjudan":
            # Regel c: vårt ja till prospektets egen inbjudan, inte en ny.
            uid, sekvens = ur_inbjudans_uttryck(tid.get("uttryck")) or ("", 0)
            if not uid or not mote.get("deltagare_epost") or not arrangor_epost:
                return False
            return Bilaga(
                filnamn="svar.ics", mimetyp="text/calendar", metod="REPLY",
                innehall=bygg_ics_svar(
                    uid=uid, sekvens=sekvens, start=start, slut=slut, arrangor_epost=mote["deltagare_epost"],
                    deltagare_epost=arrangor_epost, deltagare_namn=arrangor_namn, nu=nu,
                ),
            )
    else:
        return None
    if not mote.get("deltagare_epost") or not arrangor_epost:
        return False
    prospekt = await storage.get_prospect(tenant_id, str(mote["prospect_id"])) or {}
    tenant = await storage.get_tenant(tenant_id) or {}
    kund = tenant.get("company_name") or tenant.get("name") or ""
    innehall = bygg_ics(
        uid=mote.get("ical_uid") or f"mote-{mote['id']}@snajp.se",
        start=start, slut=slut, tidszon=mote.get("tidszon") or "Europe/Stockholm",
        sammanfattning=" och ".join(x for x in (kund, prospekt.get("company_name") or "") if x) or "Möte",
        arrangor_epost=arrangor_epost, arrangor_namn=arrangor_namn,
        deltagare_epost=mote["deltagare_epost"], deltagare_namn=mote.get("deltagare_namn"),
        plats=mote.get("plats"),
        # Samma räkning som _bekrafta: en ny tid för ett bokat möte räknar upp.
        sekvens=int(mote.get("ical_sekvens") or 0)
        + (1 if not data.get("kalender") and (mote["lage"] in BOKADE or mote["lage"] == "ombokas") else 0),
        nu=nu,
    )
    return Bilaga(filnamn="mote.ics", innehall=innehall, mimetyp="text/calendar", metod="REQUEST")


# -- Händelsen i värdens kalender (del F) ------------------------------------------
#
# Händelsen skapas, flyttas och ställs in av kalender/utskick.py (INV-MOTE-001).
# Mötet skrivs fortfarande bara här (INV-MOTE-002): utskick.py och avläsningen
# lämnar sitt utfall hit.


async def tid_for_utskick(
    storage, tenant_id: str, *, message: dict[str, Any], nu: datetime
) -> tuple[dict[str, Any], datetime, datetime] | None:
    """Mötet och tiden ett mejl med mötesdata bekräftar, prövat som för
    kalenderfilen: ett redan bekräftat möte (`kalender`) eller prospektets tid
    som bekräftelsen godtar (`bekrafta`). None när bekräftelsen inte håller."""
    data = message.get("mote_data") or {}
    if data.get("kalender"):
        mote = await storage.get_mote(tenant_id, str(data.get("mote_id") or ""))
        start, slut = _som_tid((mote or {}).get("start_at")), _som_tid((mote or {}).get("slut_at"))
        if mote is None or mote["lage"] not in BOKADE or start is None or slut is None or start <= nu:
            return None
        return mote, start, slut
    if data.get("bekrafta"):
        provat = await prova_bekraftelse(storage, tenant_id, data, nu=nu)
        if provat is None:
            return None
        mote, _tid, start, slut, _satt = provat
        return mote, start, slut
    return None


async def registrera_kalenderhandelse(
    storage,
    tenant_id: str,
    mote_id: str,
    *,
    leverantor: str,
    extern_id: str,
    vard_user_id: str,
    lank: str | None,
) -> dict[str, Any] | None:
    """Händelsen i värdens kalender på mötet: leverantören, händelsens id,
    värden och länken (i `plats`). Ett bekräftat möte blir `inbjuden`."""
    mote = await storage.get_mote(tenant_id, mote_id)
    if mote is None:
        return None
    falt: dict[str, Any] = {"extern_leverantor": leverantor, "extern_id": extern_id, "vard_user_id": vard_user_id}
    if lank:
        falt["plats"] = lank
    if mote["lage"] == "bekraftad":
        falt["lage"] = "inbjuden"
    return await storage.uppdatera_mote(tenant_id, mote_id, falt=falt)


async def form_for_automatik(storage, tenant_id: str, mote: dict[str, Any], installningar: dict[str, Any]) -> dict[str, Any]:
    """Formen när Iris bokar själv (del G1 punkt 4): den klassningen läst ur
    tråden, annars arbetsytans förval. Skriver bara ett möte vars form är
    oklar. Mötet skrivs här, i den här modulen (INV-MOTE-002)."""
    if mote.get("form") not in (None, "", "oklar"):
        return mote
    return await storage.uppdatera_mote(
        tenant_id, str(mote["id"]), falt={"form": installningar.get("form") or STANDARD_INSTALLNINGAR["form"]}
    ) or mote


async def vid_kalenderandring(storage, tenant_id: str, mote: dict[str, Any], handelse: Any) -> list[str]:
    """Det avläsningen sett i värdens kalender (del F steg 8): en borttagen
    händelse avbokar mötet, en flyttad ger mötet den nya tiden, prospektets ja
    gör det `accepterad` och ett nej gör att tiden behöver bokas om. Returnerar
    det som ändrades. Läser bara Snajps egen händelse, aldrig något annat i
    kalendern."""
    andrat: list[str] = []
    if mote["lage"] in ("avbokad", "genomford", "uteblev"):
        return andrat
    tradid = str(mote.get("thread_id") or "") or None

    async def logga(detalj: dict[str, Any]) -> None:
        await konversation.logga(
            storage, tenant_id, prospect_id=str(mote["prospect_id"]), thread_id=tradid, typ="mote_andrat",
            detalj={"mote_id": str(mote["id"]), "kalla": "kalender", **detalj},
        )

    if handelse.borttagen:
        await storage.uppdatera_mote(tenant_id, str(mote["id"]), falt={"lage": "avbokad"})
        await logga({"lage": "avbokad"})
        return ["avbokad"]
    falt: dict[str, Any] = {}
    start, slut = handelse.start, handelse.slut
    if start and slut and (start != _som_tid(mote.get("start_at")) or slut != _som_tid(mote.get("slut_at"))):
        falt.update(start_at=start, slut_at=slut, ical_sekvens=int(mote.get("ical_sekvens") or 0) + 1)
        andrat.append("flyttad")
    if handelse.deltagarsvar == "accepterad" and mote["lage"] == "inbjuden":
        falt["lage"] = "accepterad"
        andrat.append("accepterad")
    elif handelse.deltagarsvar == "avbojd" and mote["lage"] in ("inbjuden", "accepterad"):
        falt["lage"] = "ombokas"
        andrat.append("avbojd")
    if handelse.lank and handelse.lank != mote.get("plats") and mote.get("form") in ("teams", "meet", "oklar"):
        falt["plats"] = handelse.lank
    if falt:
        await storage.uppdatera_mote(tenant_id, str(mote["id"]), falt=falt)
    if andrat:
        await logga({
            "lage": falt.get("lage", mote["lage"]), "andrat": andrat,
            **({"ny_start": start.isoformat()} if "flyttad" in andrat else {}),
        })
    return andrat


async def _avbokning_i_kalendern(storage, tenant_id: str, mote: dict[str, Any]) -> None:
    """Ett avbokat möte med en händelse i värdens kalender: ställ in den, genom
    sändkön och dess spärrar (kalender/utskick.py). Kastar aldrig."""
    if not mote.get("extern_id"):
        return
    try:
        from ..kalender import utskick as kalenderutskick

        await kalenderutskick.koa_installning(storage, tenant_id, mote)
    except Exception:  # noqa: BLE001 — avbokningen i Snajp står ändå
        logger.exception("Avbokningen i kalendern kunde inte köas för möte %s", mote.get("id"))


async def i_arbetsytans_zon(storage, tenant_id: str, tid: datetime | None) -> datetime | None:
    """En tid utan zon från ett formulär läses i arbetsytans tidszon, som
    fältet säger ("Tiden är svensk tid"). Att räkna om i webbläsaren skulle ge
    fel tid för den som sitter i en annan zon."""
    if tid is None or tid.tzinfo is not None:
        return tid
    return tid.replace(tzinfo=zon(installningar_ur(await storage.get_agent_settings(tenant_id, agent_type="leads"))))


async def bekrafta_manuellt(
    storage,
    tenant_id: str,
    *,
    thread: dict[str, Any],
    start: datetime | None,
    slut: datetime | None = None,
) -> dict[str, Any]:
    """En människa sätter Möte bokat (Samtal eller stegbytet). Med tid blir
    mötet bekräftat på sättet `manuell`; utan tid får det läget `utan_tid`.
    Tiden prövas inte mot framtiden: en människa kan registrera ett möte som
    redan hållits."""
    mote = await mote_for_trad(storage, tenant_id, thread)
    if start is None:
        if mote["lage"] in BOKADE:
            return mote
        return await storage.uppdatera_mote(
            tenant_id, str(mote["id"]), falt={"lage": "utan_tid", "bekraftat_genom": "manuell"}
        ) or mote
    installningar = installningar_ur(await storage.get_agent_settings(tenant_id, agent_type="leads"))
    slut = slut or start + timedelta(minutes=installningar["langd_minuter"])
    return await _bekrafta(
        storage, tenant_id, mote=mote, start=start, slut=slut, satt="manuell", meddelande_id=None, kalla="manuell"
    )
