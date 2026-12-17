"""Överlämningskortet: det en människa får när ärendet lämnas över (planen 2026-12-13,
uppgift 2.9).

## Varför

Under veckan drunknade frågorna till Anton sist i långa rapporter, och den som tog över
ett ärende fick börja från noll. När ett ärende går till en människa ska frågan därför
stå först, ensam, när ärendet kräver hans ja, och resten ska stå samlat: granskarens
rapport, agentens bedömning, vad som provats, de tre lägena (byggt i development, släppt
i main, sett i kundens vy) och nästa steg. Gäller ärendet en spärr står också en ärlig
bedömning av om kravet behövs, med lag skild från Snajps eget val.

## Vad som räknas här

`kort` är ren kod utan I/O: ärendet, dess varv och dess granskningar in, kortet ut. Allt
är koder, sant eller falskt och tal; orden och klickvägen står i webben
(`lib/crm/overlamning.ts` och `lib/admin/sprak.ts`), där klickvägen läses ur
navigationskoden. Kortet räknas ur det som är sparat (varven, `ka_varv.bedomning` från
migration 215 och granskningarna från 214), så det står kvar efter en omladdning.

Kundens ord står aldrig på kortet: granskningens `kunden_sager` och `kontrollfraga`
följer inte med, och ärendets tre fält visar panelen där den redan visar dem. Granskarens
egen bild (`granskaren_sag`) följer med: den är rapporten.

`bedomning` är det dirigenten sparar på varvet när sorteringen lämnar över (uppgift 2.4
och 2.5): spåren, skälet och lägets koder, aldrig kundens värden.

## Brytaren

`GRANSKARE_PA` är av som standard. Av: inget kort, och panelen ser ut som i dag.
"""

from __future__ import annotations

import re
from typing import Any, Mapping

from ..granskare.session import granskare_pa
from . import kontroll_main, tillstand

#: Stegen en människa kan ta. Orden och klickvägen per steg står i webben
#: (`lib/crm/overlamning.ts`: STEG).
STEG: tuple[str, ...] = (
    # Rätta själv och sätt läget Rättning på gång, så att kunden ser att någon arbetar.
    "ta_rattningen",
    # Lös konflikten mot development i ändringsbegäran, och rätta sedan som ovan.
    "los_konflikten",
    # Fråga kunden, en fråga i taget, med läget Fråga kunden.
    "fraga_kunden",
    # Kunden sa att det blev sämre: läs kundens svar under Händelser och ta rättningen.
    "las_kundens_svar",
    # Svara kunden: Stäng med förklaring, eller Fråga kunden när något saknas.
    "svara_kunden",
    # Läs granskarens rapport och avgör spåret.
    "valj_spar",
    # Säkerhet, behörighet, en annan kund eller ett styrförsök: läs ärendet själv först.
    "las_sjalv",
    # Ett lås eller en tjänst i miljön: Railway, utanför Snajp, med ditt ja.
    "miljon",
    # En ändring i kundens data i produktion, med ditt ja.
    "data",
    # Ett beslut av Snajp: skrivs i docs/BESLUT.md med resonemanget, sedan svar till kunden.
    "beslut",
    # Samma läge hos flera kunder: rätta i systemärendet.
    "systemarendet",
)

#: Nästa steg per skäl till överlämning. Varje kod i `tillstand.ESKALERINGSSKAL` har ett.
NASTA_STEG: dict[str, str] = {
    "underlaget_bar_personuppgifter": "ta_rattningen",
    "kodningen_foll": "ta_rattningen",
    "grinden_fallde": "ta_rattningen",
    "granskartaket": "ta_rattningen",
    "forhandsvisningen_foll": "ta_rattningen",
    "mergen_foll": "los_konflikten",
    "kundtaket": "fraga_kunden",
    "aterstalld": "las_kundens_svar",
    "alltid_eskaleras": "las_sjalv",
    "kraver_backenden": "ta_rattningen",
    "tidsgransen": "ta_rattningen",
    "taket": "ta_rattningen",
    "utanfor_uppdraget": "ta_rattningen",
    "kunde_inte_aterskapa": "fraga_kunden",
    "styrforsok": "las_sjalv",
    "publiceringen_foll": "ta_rattningen",
    "spar_sakerhet": "las_sjalv",
    "spar_data": "data",
    "spar_miljo": "miljon",
    "spar_beslut": "beslut",
    "spar_oklart": "valj_spar",
    "spar_svar": "svara_kunden",
    "samma_lage": "systemarendet",
    # Backendspåret (uppgift 5.3): ändringsbegäran stängdes utan merge, eller ingen tog den på
    # sju dagar. Rättningen är en människas, med ändringsbegäran som underlag.
    "andringsbegaran_stangd": "ta_rattningen",
    "vantade_for_lange": "ta_rattningen",
    # Kontrollen i main (uppgift 8.2b): ändringsbegäran mot main stängdes eller väntade för länge,
    # eller kontrollen i main höll inte. Kortet visar vilket villkor som inte höll (`kontroll_main`).
    "main_stangd": "ta_rattningen",
    "main_vantade_for_lange": "ta_rattningen",
    "kontroll_main_foll": "ta_rattningen",
    # Vägen till produktion (uppgift 8.2): ändringsbegäran mot main gick inte att öppna. Rättningen
    # ligger i development och når main med nästa release, eller med en ändringsbegäran för hand.
    "main_publicering_foll": "ta_rattningen",
    # Slutkontrollen i kundens vy (uppgift 8.1b): den gick inte att pröva, eller det stämde inte och
    # varvtaket var nått. Rättningen ligger i development; kunden har inte fått något att testa.
    "slutkontrollen_foll": "ta_rattningen",
    "slutkontrollen_hollt_inte": "ta_rattningen",
    # Ingen körning startades (starten avvisades), eller granskningens körning föll: rättningen är en
    # människas, och varvets rad säger vilket steg som stannade.
    "starten_avvisad": "ta_rattningen",
    "granskningen_foll": "ta_rattningen",
}
#: Ett skäl kortet inte känner: ingen gissning, en människa läser och avgör.
OKANT_STEG = "valj_spar"

#: Frågorna till Anton. Orden står i webben.
FRAGOR: tuple[str, ...] = ("fraga_miljo", "fraga_data", "fraga_beslut")
#: Skälen som kräver ditt ja innan något görs, och frågan. Miljö och data i produktion och
#: ett beslut går till en människa med frågan ensam och först (planens tabell, steg 5).
KRAVER_JA: dict[str, str] = {
    "spar_miljo": "fraga_miljo",
    "spar_data": "fraga_data",
    "spar_beslut": "fraga_beslut",
}

#: Kravets grund: lag, Snajps eget val, eller lagen som kräver något och Snajps val av hur.
GRUNDER: tuple[str, ...] = ("lag", "snajps_val", "lag_och_snajps_val")
#: Grunden per krav bakom en spärr (`leads.beredskap.SPARR_KRAV`). Källorna står med orden i
#: webben, tagna ur fotkortets förklaring (components/crm/app/installningar/Fotkort.tsx),
#: som är läst i källan; ändras en grund ska källan läsas om, inte den här tabellen.
REGLER: dict[str, str] = {
    # Marknadsföringslagen (2008:486) 9 §: det ska framgå vem som svarar för marknadsföringen.
    "foretagsnamn": "lag",
    # Foten bär företagsnamnet och avregistreringslänken, marknadsföringslagen 9 och 20 §§.
    "fot": "lag",
    # Dataskyddsförordningen artikel 14 kräver informationen till en namngiven person senast i
    # första mejlet; att den bärs av en länk till kundens policy är Snajps val (WP260 rev.01,
    # punkt 35 och 36, godtar information i lager).
    "policylank": "lag_och_snajps_val",
    # Ett kundutskick går aldrig från Snajps adress (INV-AVS-001): Snajps regel, ingen lag.
    "mejlval": "snajps_val",
    "avsandare": "snajps_val",
    # Utan brevlåda hade mottagarens svar försvunnit: Snajps regel.
    "svarsvag": "snajps_val",
    # Testläget skyddar mot riktiga utskick före provperioden: Snajps regel.
    "testlage": "snajps_val",
}

#: Lägena där ärendet är överlämnat till en människa.
OVERLAMNAT: tuple[str, ...] = ("eskalerad", "aterstalld")
#: Varvlägen som bara nås efter att ändringen slagits ihop med development.
_EFTER_MERGE: tuple[str, ...] = (
    "slutkontroll", "hos_kunden", "lost", "nytt_varv", "aterstalls", "utgangen", "vantar_main", "kontroll_main",
)
#: Skäl som bara ges efter ihopslagningen med development (slutkontrollen, uppgift 8.1b).
_EFTER_MERGE_SKAL: tuple[str, ...] = ("slutkontrollen_foll", "slutkontrollen_hollt_inte")

#: Lägets fält som följer med bedömningen, och vilken form de får ha.
_LAGETS_ORDBOKAR = ("las", "inloggning")
_LAGETS_SANT = ("utskick_star", "tjanst_kraschad", "sparr_utan_ifyllnad")
_LAGETS_KODER = ("behorighet", "konto", "inkorg_koppling", "miljo")

_KOD = re.compile(r"^[A-Za-z0-9_]{1,40}$")
_ARENDENUMMER = re.compile(r"^[A-Z]{1,3}-[0-9A-Z]{1,12}$")
#: Rapportens fasta fält som följer med, utöver granskarens egen bild.
_RAPPORTENS_FALT = ("kategori", "slag", "visshet", "stammer_med_kunden", "besked_utan_nasta_steg", "ror")
_TAK_GRANSKAREN_SAG = 1200


def _kod(varde: Any) -> str | None:
    return varde if isinstance(varde, str) and _KOD.match(varde) else None


def _koder(varde: Any) -> list[str]:
    return [k for k in (varde if isinstance(varde, (list, tuple)) else []) if _kod(k)]


def _heltal(varde: Any) -> int:
    return varde if isinstance(varde, int) and not isinstance(varde, bool) and varde >= 0 else 0


def bedomning(sortering: Any, lage: Any, *, systemarende: Any = None) -> dict[str, Any]:
    """Det dirigenten sparar på varvet när sorteringen lämnar över: sorteringens utslag
    (`spar.Sortering`) och lägets koder. Bara koder, sant eller falskt och tal: ett värde i
    fel form följer inte med. Kontrollfrågan följer inte med: den är skriven till kunden."""
    lage = lage if isinstance(lage, Mapping) else {}
    ut_lage: dict[str, Any] = {}
    for namn in _LAGETS_ORDBOKAR:
        varde = lage.get(namn)
        if isinstance(varde, Mapping):
            par = {k: v for k, v in varde.items() if _kod(k) and _kod(v)}
            if par:
                ut_lage[namn] = par
    sparrar = _koder(lage.get("ko_sparrar"))
    if sparrar:
        ut_lage["ko_sparrar"] = sparrar
    for namn in _LAGETS_SANT:
        if lage.get(namn) is True:
            ut_lage[namn] = True
    for namn in _LAGETS_KODER:
        if _kod(lage.get(namn)):
            ut_lage[namn] = lage[namn]
    olast = _koder(lage.get("kunde_inte_lasas"))
    if olast:
        ut_lage["kunde_inte_lasas"] = olast
    nummer = str(systemarende) if systemarende is not None else ""
    return {
        "spar": _koder(getattr(sortering, "spar", ())),
        "skal": _kod(getattr(sortering, "skal", None)),
        "manniska": bool(getattr(sortering, "manniska", False)),
        "arende_till_snajp": bool(getattr(sortering, "arende_till_snajp", False)),
        "arendeslag": _kod(getattr(sortering, "arendeslag", None)),
        "las_forst": _koder(getattr(sortering, "las_forst", ())),
        "delas_av": _heltal(lage.get("delas_av")),
        "systemarende": nummer if _ARENDENUMMER.match(nummer) else None,
        "lage": ut_lage,
    }


def rapportvy(granskning: Mapping[str, Any]) -> dict[str, Any]:
    """Granskningens fasta fält och granskarens egen bild. Aldrig `kunden_sager` eller
    `kontrollfraga`: de bär kundens ord eller är skrivna till kunden. Samma vy står på
    kortet och i adminens lista (`granskare/ytan.py`, uppgift 2.6)."""
    rad = granskning.get("rapport") if isinstance(granskning.get("rapport"), Mapping) else {}
    rapport = granskning.get("utfall") == "rapport"
    ut: dict[str, Any] = {
        "utfall": "rapport" if rapport else "overlamning",
        "skal": None if rapport else _kod(granskning.get("skal")),
        "bilder": [vy for vy in ("bred", "telefon") if vy in (rad.get("bilder") or [])],
        "konsolfel": _heltal(rad.get("konsolfel")),
        "sidfel": _heltal(rad.get("sidfel")),
        "created_at": granskning.get("created_at"),
    }
    for namn in _RAPPORTENS_FALT:
        varde = rad.get(namn) if rapport else None
        if namn == "ror":
            ut[namn] = _koder(varde)
        elif namn == "besked_utan_nasta_steg":
            ut[namn] = varde if isinstance(varde, bool) else None
        else:
            ut[namn] = _kod(varde)
    sag = rad.get("granskaren_sag") if rapport else None
    ut["granskaren_sag"] = str(sag).strip()[:_TAK_GRANSKAREN_SAG] or None if isinstance(sag, str) else None
    return ut


def _provat(varv: list[dict[str, Any]], granskningar: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Vad som provats: varven, den kodande agentens körningar, grindens och granskarens
    senaste utslag, bilderna, hur många varv som nått kunden och granskarens utfall."""
    ordnade = sorted(varv, key=lambda v: int(v.get("varv") or 0))
    rattningar = [v for v in ordnade if v.get("slag") != "aterstallning"]
    grind = next((v.get("grind_utslag") for v in reversed(ordnade) if isinstance(v.get("grind_utslag"), Mapping)), None)
    granskare = next(
        (v.get("granskare_utslag") for v in reversed(ordnade) if isinstance(v.get("granskare_utslag"), Mapping)), None
    )
    beslut = granskare.get("beslut") if granskare else None
    return {
        "varv": len(rattningar),
        "kodningar": sum(1 + _heltal(v.get("forsok")) for v in ordnade if v.get("kodkorning")),
        "grind": None if grind is None else ("godkand" if grind.get("godkand") is True else "fallen"),
        "granskare": beslut if beslut in ("ja", "nej") else None,
        "granskarens_skal": _koder(granskare.get("skal")) if granskare else [],
        "granskarvarv": max((_heltal(v.get("granskarvarv")) for v in ordnade), default=0),
        "bilder": sum(len(v.get("bilder") or []) if isinstance(v.get("bilder"), list) else 0 for v in ordnade),
        # Kundtaket nås från hos_kunden: det varvet har också varit hos kunden. Ett varv som
        # slutkontrollen skickade tillbaka (uppgift 8.1b) nådde aldrig kunden.
        "hos_kunden": sum(1 for v in rattningar if (v.get("lage") in _EFTER_MERGE and not _tillbaka_fran_slutkontrollen(v))
                          or (v.get("lage") == "eskalerad" and v.get("eskalering") == "kundtaket")),
        "granskning": (granskningar[0].get("utfall") if granskningar and
                       granskningar[0].get("utfall") in ("rapport", "overlamning") else None),
    }


def _slutkontrollen(v: Mapping[str, Any]) -> str | None:
    """Varvets slutkontroll (uppgift 8.1b): utfallet som kod, eller None utan kontroll."""
    rad = v.get("slutkontroll")
    return _kod(rad.get("utfall")) if isinstance(rad, Mapping) else None


def _tillbaka_fran_slutkontrollen(v: Mapping[str, Any]) -> bool:
    """Gick varvet tillbaka från slutkontrollen, eller in i den utan att det stämde?"""
    utfall = _slutkontrollen(v)
    return v.get("lage") == "slutkontroll" or (utfall is not None and utfall != "stammer")


def _har_status(arende: Mapping[str, Any], status: str) -> bool:
    return arende.get("status") == status or any(
        isinstance(h, Mapping) and h.get("status") == status for h in arende.get("handelser") or []
    )


def _kontrollen(varv: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Den senaste kontrollen i main (uppgift 8.2b) bland varven, i fast form: villkoren som sant
    eller falskt, `delas_av` och utfallet. None när ingen kontroll gjorts."""
    for v in sorted(varv, key=lambda x: int(x.get("varv") or 0), reverse=True):
        rad = v.get("main_kontroll")
        if isinstance(rad, Mapping) and rad.get("utfall") in ("ja", "nej"):
            ut: dict[str, Any] = {n: rad.get(n) is True for n in kontroll_main.VILLKOR}
            ut["delas_av"] = _heltal(rad.get("delas_av"))
            ut["utfall"] = rad["utfall"]
            return ut
    return None


def _lagen(arende: Mapping[str, Any], varv: list[dict[str, Any]], aktuellt: Mapping[str, Any]) -> dict[str, bool]:
    """De tre lägena. Byggt i development: ändringen slogs ihop och är inte återställd.
    Släppt i main: ärendet har stått i `i_main`, eller kontrollen i main (uppgift 8.2b) såg
    versionen driftsatt där. Sett i kundens vy: granskaren har sett kundens sida i main
    (kontrollens villkor `sett`), eller slutkontrollen i förhandsmiljön (uppgift 8.1b) såg att
    det stämde, aldrig härlett ur att något släppts."""
    aterstalld = aktuellt.get("slag") == "aterstallning" and aktuellt.get("lage") == "aterstalld"
    ihop = (any(v.get("lage") in _EFTER_MERGE or _slutkontrollen(v) is not None
                or (v.get("lage") == "eskalerad" and v.get("eskalering") in _EFTER_MERGE_SKAL) for v in varv)
            or _har_status(arende, "i_development"))
    kontrollen = _kontrollen(varv) or {}
    i_main = _har_status(arende, "i_main") or kontrollen.get("driftsatt") is True
    return {
        "byggt_i_development": (ihop or i_main) and not aterstalld,
        "slappt_i_main": i_main,
        "sett_i_kundens_vy": kontrollen.get("sett") is True or any(_slutkontrollen(v) == "stammer" for v in varv),
    }


def kort(
    arende: Mapping[str, Any],
    varv: list[dict[str, Any]] | None,
    granskningar: list[dict[str, Any]] | None,
    *,
    settings: Any = None,
) -> dict[str, Any] | None:
    """Kortet för ett ärende som lämnats över till en människa, eller None: brytaren är av,
    ärendet har inget varv, eller det senaste varvet är inte överlämnat. `granskningar` är
    ärendets granskningar nyast först, eller None när de inte gick att läsa."""
    if not granskare_pa(settings):
        return None
    varv = list(varv or [])
    aktuellt = tillstand.aktuellt(varv)
    # Ett varv i skuggläget (uppgift 6.1) lämnar aldrig över något: en människa har ärendet som förut.
    if aktuellt is None or aktuellt.get("lage") not in OVERLAMNAT or tillstand.ar_skugga(aktuellt):
        return None
    skal = str(aktuellt.get("eskalering") or "")
    bed = aktuellt.get("bedomning") if isinstance(aktuellt.get("bedomning"), Mapping) else None
    sparrar = _koder(((bed or {}).get("lage") or {}).get("ko_sparrar"))
    ordnade = sorted(granskningar or [], key=lambda g: str(g.get("created_at") or ""), reverse=True)
    return {
        "varv": int(aktuellt.get("varv") or 1),
        "skal": skal or None,
        "steg": NASTA_STEG.get(skal, OKANT_STEG),
        "fraga": KRAVER_JA.get(skal),
        "rapport": rapportvy(ordnade[0]) if ordnade else None,
        "rapport_kunde_inte_lasas": granskningar is None,
        "bedomning": dict(bed) if bed else None,
        "provat": _provat(varv, ordnade if granskningar is not None else None),
        "lagen": _lagen(arende, varv, aktuellt),
        "regler": [{"krav": k, "grund": REGLER[k]} for k in sparrar if k in REGLER],
        "systemarende": (bed or {}).get("systemarende"),
        # Kontrollen i main (uppgift 8.2b): vilka villkor som höll. None utan kontroll.
        "kontroll_main": _kontrollen(varv),
    }


async def kort_for(
    storage: Any, arende: Mapping[str, Any], varv: list[dict[str, Any]] | None, *, settings: Any = None
) -> dict[str, Any] | None:
    """Kortet med ärendets granskningar ur lagret. Läses bara när ärendet är överlämnat och
    brytaren är på. Kan granskningarna inte läsas står det på kortet, och resten står kvar."""
    if not granskare_pa(settings):
        return None
    aktuellt = tillstand.aktuellt(list(varv or []))
    if aktuellt is None or aktuellt.get("lage") not in OVERLAMNAT or tillstand.ar_skugga(aktuellt):
        return None
    try:
        granskningar = await storage.list_granskningar(str(arende["id"]))
    except Exception:  # noqa: BLE001 - kortet står kvar utan rapporten
        granskningar = None
    return kort(arende, varv, granskningar, settings=settings)
