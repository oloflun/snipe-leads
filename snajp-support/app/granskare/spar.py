"""Sorteringen: ärendets spår avgörs av kod (planen 2026-12-13, uppgift 2.4).

## Vad som händer

Granskaren har skrivit en rapport om kundens sida (uppgift 2.3, `rapport.py`). Den här
modulen läser rapportens fasta fält och läget, och säger vilket spår ärendet går i och
vem som tar det. Ingen modell fattar beslutet: `sortera` är ren kod utan I/O. Dirigenten
(`dirigent._ta`) gör det sorteringen säger när `GRANSKARE_PA` är på.

## De åtta spåren

`svar`, `kundens_atgard`, `rattning` (gränssnittet), `backend` (fas 5), `miljo`, `data`,
`sakerhet` och `beslut`. Ett ärende kan gå i flera spår. Spåren `svar` och
`kundens_atgard` tas först: svaret och klickvägen som häver kundens stopp går före
utredningen (arbetssättets steg 5 och 8).

- Rapportens kategori ger grundspåret (`_KATEGORINS_SPAR`). En fråga är spåret `svar`,
  även en fråga om säkerhet (ur löftestabellen, och till en människa när svaret inte kan
  ges positivt med säkerhet, fas 7) och en juridisk fråga (källor och kundens eget val,
  aldrig ett råd). En fråga i en känslig kategori (`KANSLIGA_FRAGOR`: miljö, data,
  betalning, beslut), eller som rör en annan kunds data, får också kategorins spår och går
  därmed till en människa: svaret på den kräver Snajps läge eller beslut, inte bara text.
- Ett önskemål byggs som kundens eget val, men att bygga det är Snajps `beslut`.
- Det felet rör (`ror`): säkerhet, behörighet och en annan kunds data ger `sakerhet`,
  data ger `data`, betalning ger `beslut`.
- Ett besked som inte namnger nästa steg är ett produktfel och ger `rattning`. Samma
  felväg hos två kunder i gränssnittet gör det också.
- Läget (`LAGETS_FALT`) lägger till: ett lås som är av, en inloggning som inte går, utskick
  som står eller en kraschad tjänst ger `miljo`; en spärr kunden själv kan häva ger
  `kundens_atgard`; en spärr som inte fyllts i bakåt ger `data`; databasen och appen som
  skiljer sig åt ger `sakerhet` (en behörighet). Läget kan bara lägga till spår, aldrig ta
  bort ett.

## Vem som tar ärendet

Miljö, data, beslut och säkerhet går alltid till en människa. Det gör också allt som
`underlag.eskaleras_alltid` bär (säkerhet, behörighet, betalning, data, en annan kund och
oklart, och backend så länge backendspåret `KA_BACKEND_PA` är av). Med backendspåret på
(uppgift 5.1) når spåret backend den kodande agenten, med profilen `backend`. Ett oklart ärende, en
överlämning från granskaren, ett svar utanför formen och låg visshet går till en människa
med `spar_oklart`. Bara en rättning i gränssnittet som inget av det gäller når den kodande
agenten. Svaret och kundens åtgärd tas av den interna agenten i fas 7; tills den finns går
ett ärende som bara är det till en människa (`SPAR_SVAR`).

Ett besked utan nästa steg, eller samma läge hos två kunder, märks `arende_till_snajp`.
Dirigenten läser flaggan: beskedet blir ett systemärende per sida (`klass.beskedets_arende`)
och kunden ser dess nummer, och samma läge blir klassens systemärende. Går kundens bild och
det granskaren såg isär följer kontrollfrågan med, och dirigenten sätter då läget
`behover_mer` med frågan som meddelande.

## Första kontrollen

`FORSTA_KONTROLLEN` är tabellen "Första kontrollen per slags ärende" i supportskillens
arbetssätt: vad som läses först för varje slags ärende, som lägets fält i läsordning.
Slaget väljs ur rapporten och läget (`_arendeslag`). Två rader går inte att välja ur de
fasta fälten och väljs bara av en människa (`VALJS_AV_MANNISKA`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from ..ka.underlag import eskaleras_alltid as underlag_eskaleras_alltid
from .rapport import RAPPORTKATEGORIER, ROR, SLAG, STAMMER, VISSHET

#: De åtta spåren, i den ordning de räknas upp i planen.
SPAR: tuple[str, ...] = ("svar", "kundens_atgard", "rattning", "backend", "miljo", "data", "sakerhet", "beslut")
#: Spåren som alltid går till en människa, i den ordning skälet väljs.
TILL_MANNISKA: tuple[str, ...] = ("sakerhet", "data", "miljo", "beslut")
#: Spåren som tas först: svaret och hävningen av kundens stopp.
FORST: tuple[str, ...] = ("svar", "kundens_atgard")

#: Ett ärende som bara är svar eller kundens åtgärd, tills den interna agenten finns (fas 7).
SPAR_SVAR = "spar_svar"
#: Skälen till att en människa tar ärendet. Varje kod är en eskaleringskod
#: (`tillstand.ESKALERINGSSKAL`).
SKAL: tuple[str, ...] = (
    "spar_sakerhet", "spar_data", "spar_miljo", "spar_beslut", "kraver_backenden", "alltid_eskaleras",
    "spar_oklart", SPAR_SVAR,
)

#: Grundspåret per rapportkategori. `oklart` har inget spår och går till en människa.
_KATEGORINS_SPAR: dict[str, str] = {
    "granssnitt": "rattning",
    "backend": "backend",
    "sakerhet": "sakerhet",
    "behorighet": "sakerhet",
    "annan_kund": "sakerhet",
    "data": "data",
    "betalning": "beslut",
    "miljo": "miljo",
    "kundens_atgard": "kundens_atgard",
    "beslut": "beslut",
    "juridik": "svar",
}
#: Det felet rör, som spår.
_RORS_SPAR: dict[str, str] = {
    "sakerhet": "sakerhet", "behorighet": "sakerhet", "annan_kund": "sakerhet", "data": "data",
    "betalning": "beslut",
}
#: Kategorierna där en fråga också får kategorins spår, och alltså en människa: svaret
#: hänger på miljöns läge, kundens data, en betalning eller ett beslut hos Snajp. En fråga
#: om säkerhet är däremot bara spåret svar (löftestabellen, fas 7).
KANSLIGA_FRAGOR: frozenset[str] = frozenset({"miljo", "data", "betalning", "beslut"})

#: Lägets fält som sorteringen läser. Läget fylls av uppgift 2.5 (miljöns läge och klassen)
#: och bär bara uppräkningar, heltal och sant eller falskt:
#: - `las`: miljöns lås som rör ärendet, namn -> "av" eller "pa" (satt men inte driftsatt är av)
#: - `inloggning`: leverantör -> "mojlig" eller "inte_mojlig"
#: - `delas_av`: hur många kunder som har samma läge
#: - `ko_sparrar`: spärrarna på kundens köade mejl (`beredskap.SPARR_KRAV`:s krav)
#: - `sparr_utan_ifyllnad`: en spärr infördes utan att fyllas i bakåt för befintliga kunder
#: - `utskick_star`: sista utskicket är äldre än senaste releasen medan kön växer
#: - `tjanst_kraschad`: en tjänst står som kraschad
#: - `behorighet`: databasen mot appen, "skiljer" när raderna finns men vyn är tom
#: - `inkorg_koppling`: hur inkorgen är kopplad, till exempel "app_losenord"
#: - `forsenade`: köade mejl vars tid passerat (bara för Första kontrollen)
LAGETS_FALT: tuple[str, ...] = (
    "las", "inloggning", "delas_av", "ko_sparrar", "sparr_utan_ifyllnad", "utskick_star", "tjanst_kraschad",
    "behorighet", "inkorg_koppling", "forsenade",
)

#: Tabellen "Första kontrollen per slags ärende" i arbetssättet: vad som läses först.
FORSTA_KONTROLLEN: dict[str, tuple[str, ...]] = {
    # "Mejlen går inte iväg": är utkasten godkända, mejlval, spärrarnas skäl, autopilotens lås, testläge.
    "mejlen_gar_inte": ("ko_sparrar", "godkanda", "mejlval", "las", "testlage"),
    # "Vi bytte konto eller domän": kön först, sedan inkorgens rad och sänddomänens SPF och DKIM.
    "bytt_konto_eller_doman": ("ko_sparrar", "inkorg", "sanddoman"),
    # "Godkända mejl ligger kvar": planerad tid, sändfönster, dagstak.
    "godkanda_ligger_kvar": ("planerad_tid", "sandfonster", "dagstak"),
    # "Gmail nekar kopplingen": kopplingssättet på inkorgskortet.
    "gmail_nekar": ("inkorg", "inkorg_koppling"),
    # "Avsändare saknas": inkorgens rad, kan skicka eller inte.
    "avsandare_saknas": ("inkorg", "kan_skicka"),
    # "Autopiloten kör inte": vald i inställningarna, och låset i miljön.
    "autopiloten": ("autopilot", "las"),
    # "VAR hittar jag ...?": var kunden står, och vägen i navigationskoden.
    "var_hittar_jag": ("var_kunden_star", "funktionsgrafen"),
    # "Det ser inte ut så i mejlet": var kunden såg det.
    "ser_annorlunda_ut_i_mejlet": ("var_kunden_sag",),
    # "Listan är tom" eller "kontot är borta": databasen mot appen för samma kund.
    "listan_tom": ("behorighet",),
    # "Hur skyddas vår data?": säkerhetssvaren.
    "hur_skyddas_data": ("sakerhetssvaren",),
    # "Ett tal går inte att hitta": vad talet räknar och var raderna finns.
    "tal_gar_inte_att_hitta": ("talets_rader",),
    # "Felkoderna i bilderna": kundens felrapporter och loggen.
    "felkoder": ("felrapporter", "loggen"),
}

#: Raderna i `FORSTA_KONTROLLEN` som ingen regel väljer, och som därför bara en människa
#: väljer när hon läser kundens ord. Rapportens fält är fasta och bär aldrig kundens ord,
#: och läget bär bara det systemet har nu:
#: - `bytt_konto_eller_doman`: att kunden BYTT konto eller domän är en händelse i kundens
#:   berättelse. Läget visar hur inkorgen och kön ser ut i dag, inte vad den var förut, så en
#:   inkorg med fel är lika gärna ett lösenord som gått ut. Kön läses ändå först genom
#:   `mejlen_gar_inte` när den står.
#: - `tal_gar_inte_att_hitta`: att frågan gäller ett visst tal står bara i kundens ord. En
#:   fråga i gränssnittet väljer `var_hittar_jag`, som läser var kunden står först, och det
#:   är där även talets rader börjar.
VALJS_AV_MANNISKA: frozenset[str] = frozenset({"bytt_konto_eller_doman", "tal_gar_inte_att_hitta"})

#: Sidor där det kunden ser ska motsvara ett mejl: utkasten, mejlet och signaturen.
_MEJLETS_SIDOR: tuple[str, ...] = ("mejl", "utkast", "signatur")

#: Kundens läge i ärendet som `behover_mer` väntar på (`plattformsarenden.status`).
STAMMER_INTE: tuple[str, ...] = ("nej", "oklart")


@dataclass(frozen=True)
class Sortering:
    """Sorteringens utslag. Fasta värden, aldrig kundens ord, utom kontrollfrågan som
    granskaren skrev till kunden."""

    #: Spåren i den ordning de tas.
    spar: tuple[str, ...]
    #: En människa tar ärendet.
    manniska: bool
    #: Varför en människa tar det: en kod ur `SKAL`. None när ingen människa behövs.
    skal: str | None
    #: Rättningen får gå till den kodande agenten.
    kodande_agent: bool
    #: Svaret eller kundens åtgärd tas av den interna agenten (fas 7).
    intern_agent: bool
    #: Ett besked utan nästa steg, eller samma läge hos två kunder: ett ärende till Snajp.
    arende_till_snajp: bool
    #: Granskarens fråga till kunden när bilden och kundens ord går isär, annars None.
    kontrollfraga: str | None
    #: Raden i `FORSTA_KONTROLLEN`, eller None.
    arendeslag: str | None
    #: Vad som läses först, ur `FORSTA_KONTROLLEN`.
    las_forst: tuple[str, ...]
    #: Granskaren såg ett besked utan nästa steg: skälet till `arende_till_snajp` som blir
    #: beskedets systemärende (det andra skälet, samma läge, är lägets `delas_av`).
    besked_utan_nasta_steg: bool = False


#: Vad dirigenten gör med sorteringens utslag (`atgard`): ärendet går till den kodande
#: agenten, kontrollfrågan ställs till kunden (läget `behover_mer`), en människa tar det, eller
#: samma läge hos flera kunder blir ett systemärende som en människa tar.
ATGARDER: tuple[str, ...] = ("kodande_agent", "kontrollfraga", "manniska", "systemarende")
#: Eskaleringskoden när samma läge delas av flera kunder och sorteringen inte gav något skäl.
SAMMA_LAGE = "samma_lage"


def atgard(s: Sortering, delas_av: int = 0, *, har_fragat: bool = False) -> tuple[str, str | None]:
    """Vad dirigenten gör med sorteringens utslag, och eskaleringskoden när en människa tar
    ärendet (None annars). Ren kod och den enda regeln: `dirigent._sortera`, skuggläget och
    kedjans facit (`scripts/ka_facit.py`, uppgift 6.5) läser alla den.

    Ordningen: samma läge hos två kunder eller fler går först (ett systemärende, aldrig ett
    kundärende per kund). Sedan den kodande agenten när ingen kontrollfråga väntar, och
    kontrollfrågan när ingen människa behövs och frågan inte redan ställts (en gång per
    ärende). Resten tas av en människa, med sorteringens skäl eller `SPAR_SVAR` när ärendet
    bara är svar eller kundens åtgärd (tills den interna agenten finns, fas 7)."""
    if delas_av >= 2:
        return "systemarende", s.skal or SAMMA_LAGE
    if s.kodande_agent and not s.kontrollfraga:
        return "kodande_agent", None
    if not s.manniska and s.kontrollfraga and not har_fragat:
        return "kontrollfraga", None
    if s.kodande_agent:
        return "kodande_agent", None
    return "manniska", s.skal or SPAR_SVAR


def _oklar() -> Sortering:
    return Sortering((), True, "spar_oklart", False, False, False, None, None, ())


def _ar_rapport(rapport: Any) -> bool:
    """Bär rapporten modellens fasta fält med värden ur sina listor (2.3:s form)?"""
    if not isinstance(rapport, Mapping):
        return False
    ror = rapport.get("ror")
    return (
        rapport.get("kategori") in RAPPORTKATEGORIER
        and rapport.get("slag") in SLAG
        and rapport.get("visshet") in VISSHET
        and rapport.get("stammer_med_kunden") in STAMMER
        and isinstance(rapport.get("besked_utan_nasta_steg"), bool)
        and isinstance(ror, list) and all(isinstance(r, str) and r in ROR for r in ror)
    )


def _ordbok(varde: Any) -> dict[str, Any]:
    return dict(varde) if isinstance(varde, Mapping) else {}


def _lista(varde: Any) -> list[str]:
    return [str(x) for x in varde] if isinstance(varde, (list, tuple)) else []


def _heltal(varde: Any) -> int:
    return varde if isinstance(varde, int) and not isinstance(varde, bool) else 0


def _kundens_krav() -> frozenset[str]:
    """Spärrarnas krav som kunden själv kan åtgärda: de som har ett kundfält."""
    from ..leads.beredskap import SPARR_KRAV

    return frozenset(par.krav for par in SPARR_KRAV if par.falt)


def _miljon_hindrar(lage: dict[str, Any]) -> bool:
    return (
        any(v == "av" for v in _ordbok(lage.get("las")).values())
        or any(v == "inte_mojlig" for v in _ordbok(lage.get("inloggning")).values())
        or lage.get("utskick_star") is True
        or lage.get("tjanst_kraschad") is True
    )


def _arendeslag(rapport: Mapping[str, Any], lage: dict[str, Any]) -> str | None:
    """Raden i `FORSTA_KONTROLLEN` som ärendet hör till, ur rapporten och läget."""
    kategori, slag = rapport["kategori"], rapport["slag"]
    sparrar = _lista(lage.get("ko_sparrar"))
    if kategori == "sakerhet" and slag == "fraga":
        return "hur_skyddas_data"
    if kategori == "behorighet" or lage.get("behorighet") == "skiljer":
        return "listan_tom"
    if "avsandare" in sparrar:
        return "avsandare_saknas"
    if lage.get("inkorg_koppling") == "app_losenord":
        return "gmail_nekar"
    if "LEADS_AUTOPILOT" in _ordbok(lage.get("las")):
        return "autopiloten"
    if sparrar or lage.get("utskick_star") is True:
        return "mejlen_gar_inte"
    # Köade mejl vars tid passerat utan att någon spärr står på dem: planerad tid,
    # sändfönster och dagstak läses först.
    if _heltal(lage.get("forsenade")) > 0:
        return "godkanda_ligger_kvar"
    # Kundens bild och det granskaren ser går isär på en sida som ska motsvara ett mejl:
    # var kunden såg det (mejlet, utkastet eller ett testmejl) läses först.
    if rapport["stammer_med_kunden"] in STAMMER_INTE and any(
            o in str(rapport.get("sida") or "").lower() for o in _MEJLETS_SIDOR):
        return "ser_annorlunda_ut_i_mejlet"
    if slag == "fraga" and kategori == "granssnitt":
        return "var_hittar_jag"
    # Sidan visade fel eller anrop som föll (kodens fält ur fångsten): felrapporterna och loggen.
    if _heltal(rapport.get("sidfel")) > 0 or (isinstance(rapport.get("svarsfel"), list) and rapport["svarsfel"]):
        return "felkoder"
    return None


def sortera(rapport: Any, lage: Any = None, *, backend_pa: bool = False) -> Sortering:
    """Ärendets spår och vem som tar det, ur granskarens rapport och läget. Ren kod: samma
    in ger samma ut. En rapport utanför formen (eller en överlämning, None) är oklar och
    går till en människa. Läget i fel form läses som tomt.

    `backend_pa` (uppgift 5.1, `KA_BACKEND_PA`): spåret backend når den kodande agenten när
    inget annat skickar ärendet till en människa. Av (förvalet): backend går till en människa
    med `kraver_backenden`, som förut."""
    eskaleras_alltid = underlag_eskaleras_alltid(backend_pa)
    if not _ar_rapport(rapport):
        return _oklar()
    kategori, slag = rapport["kategori"], rapport["slag"]
    grund = _KATEGORINS_SPAR.get(kategori)
    if grund is None:  # oklart
        return _oklar()
    lage = _ordbok(lage)
    fraga = slag == "fraga" or kategori == "juridik"
    ror: list[str] = [] if fraga else list(rapport["ror"])

    spar: set[str] = {"svar" if fraga else grund}
    if fraga and (kategori in KANSLIGA_FRAGOR):
        spar.add(grund)
    if fraga and (kategori == "annan_kund" or "annan_kund" in rapport["ror"]):
        spar.add("sakerhet")
    if slag == "onskemal":
        spar.add("beslut")
    spar.update(_RORS_SPAR[r] for r in ror)
    delas_av = _heltal(lage.get("delas_av"))
    if rapport["besked_utan_nasta_steg"] or (delas_av >= 2 and kategori == "granssnitt"):
        spar.add("rattning")
    if _miljon_hindrar(lage):
        spar.add("miljo")
    if set(_lista(lage.get("ko_sparrar"))) & _kundens_krav():
        spar.add("kundens_atgard")
    if lage.get("sparr_utan_ifyllnad") is True:
        spar.add("data")
    if lage.get("behorighet") == "skiljer":
        spar.add("sakerhet")
    ordnade = tuple(sorted(spar, key=lambda s: (s not in FORST, SPAR.index(s))))

    skal: str | None = None
    manniskans = [s for s in TILL_MANNISKA if s in spar]
    eskaleras = eskaleras_alltid & ({kategori} if not fraga else set()) | (eskaleras_alltid & set(ror))
    if manniskans:
        skal = f"spar_{manniskans[0]}"
    elif "backend" in spar and "backend" in eskaleras_alltid:
        skal = "kraver_backenden"
    elif eskaleras:
        skal = "alltid_eskaleras"
    elif rapport["visshet"] != "hog":
        skal = "spar_oklart"

    fragan = str(rapport.get("kontrollfraga") or "").strip()
    slaget = _arendeslag(rapport, lage)
    return Sortering(
        spar=ordnade,
        manniska=skal is not None,
        skal=skal,
        kodande_agent=skal is None and ("rattning" in spar or (backend_pa and "backend" in spar)),
        intern_agent=any(s in spar for s in FORST),
        arende_till_snajp=bool(rapport["besked_utan_nasta_steg"]) or delas_av >= 2,
        kontrollfraga=fragan if fragan and rapport["stammer_med_kunden"] in STAMMER_INTE else None,
        arendeslag=slaget,
        las_forst=FORSTA_KONTROLLEN[slaget] if slaget else (),
        besked_utan_nasta_steg=bool(rapport["besked_utan_nasta_steg"]),
    )
