"""Ärendet som tillståndsmaskin (planen 2026-12-04, del L steg L4). Ren kod, ingen I/O.

Ett varv är ett försök: underlag → kodande agent → grinden → granskaren →
publiceringen → förhandsvisningen → ihopslagning med development → kundens återkoppling.

    underlag ──underlag_klart──▶ kodar ──andring_klar──▶ grind ──grind_godkand──▶ granskas
       │ underlag_traff            │ kodning_fel (*)       │ grind_falld            │ granskare_nej (högst två)
       ▼                           ▼                       ▼                        ▼
    eskalerad                  eskalerad               eskalerad          kodar / eskalerad
    granskas ──granskare_ja──▶ publiceras ──publicerad──▶ forhandsvisning
    granskas ──granskare_ja (varvet i skuggläget)──▶ skuggad
                                   │ publicering_fel, merge_fel (konflikt med development)
                                   ▼
                               eskalerad
    forhandsvisning ──forhandsvisning_klar──▶ merge ──ihopslagen──▶ hos_kunden
    forhandsvisning ──kraver_manniskans_merge──▶ vantar_manniska ──ihopslagen (av en människa)──▶ hos_kunden
                                                      │ andringsbegaran_stangd, sju dagar utan något
                                                      ▼
                                                  eskalerad
    merge / vantar_manniska ──ihopslagen_kontroll (GRANSKARE_PA på)──▶ slutkontroll
    slutkontroll ──slutkontroll_stammer──▶ hos_kunden
                 ──slutkontroll_stammer_inte──▶ nytt_varv (högst tre varv, sedan eskalerad)
                 ──slutkontroll_foll, 45 minuter──▶ eskalerad (slutkontrollen_foll)
    hos_kunden ──kund_lost──▶ lost (klart i development)
               ──kund_lost_main (KA_MAIN_PA på)──▶ vantar_main ──main_ihopslagen──▶ kontroll_main
                                                      │ main_stangd, main_publicering_fel, sju dagar
                                                      │                            │ main_kontroll_ja
                                                      ▼                            ▼
                                                  eskalerad                lost ("Ute i Snajp", i_main)
                                                                           │ main_kontroll_nej, 45 minuter
                                                                           ▼
                                                                       eskalerad (kontroll_main_foll)
               ──kund_inte_riktigt──▶ nytt_varv (högst tre varv hos kunden, sedan eskalerad)
               ──kund_samre──▶ aterstalls (ett återställningsvarv börjar i publiceras, utan agent)
               ──tidsgrans (sju dagar utan svar)──▶ utgangen
    varje läge som inte är ett slutläge ──stoppa──▶ stoppad
    varje läge som inte är ett slutläge ──starten_avvisad──▶ eskalerad (starten_avvisad)
    granskas ──granskning_fel──▶ eskalerad (granskningen_foll)
    varje aktivt läge utom hos_kunden ──lagets_tidsgrans──▶ eskalerad (tidsgransen; vantade_for_lange
                                                             i vantar_manniska)

(*) En kodning som dog utan kod får först `KODNINGSFORSOK` nya körningar i samma läge
(`skal_for_fallen_kodning`); en kod från agenten eskaleras direkt med `KODENS_SKAL`.

Ändringen publiceras först efter granskarens ja (planen 2026-12-13, uppgift 1.4): grinden
och granskaren prövar ändringsfilen hos köraren, och ingenting når det publika repot innan.

Varje läge har en tidsgräns (planen 2026-12-13, uppgift 1.2): en körning som dör tyst
(maskinen avbryts, nätfel) lämnar aldrig ärendet stående längre än `TIDSGRANSER`.

En ändring i backendens profil slås aldrig ihop av dirigenten (planen 2026-12-13, uppgift 5.3).
Ändringsbegäran öppnas och förhandsmiljön byggs som förut, och sedan väntar varvet i
`vantar_manniska` på att en människa slår ihop den (som då går vidare som en vanlig merge) eller
stänger den (en människa tar ärendet, `andringsbegaran_stangd`). Gränsen där är sju dagar, och
skälet är eget (`vantade_for_lange`): en människa som inte hunnit är ingen körning som dog, och
säkringen räknar bara `tidsgransen`.

Skuggläget (uppgift 6.1, `KA_SKUGGA`). Ett varv som skapats i skuggläget (`skugga` på varvet) går
samma väg till och med granskarens utslag, men granskarens ja leder till slutläget `skuggad` i
stället för publiceringen. Kundens status rörs aldrig av ett sådant varv (`KUNDSTATUS` är None
för `skuggad`, och dirigenten skriver ingen status för ett skuggat varv i något läge).

Kontrollen i main (uppgift 8.2b, `KA_MAIN_PA`, `kontroll_main.py`). Med brytaren av slutar
flödet i `lost` med kundens status `i_development`, som förut. Med den på går kundens ja i stället
till `vantar_main`: kunden ser `i_development` och förhandsmiljön rivs, och varvet väntar i sju
dagar på att en människa slår ihop ändringsbegäran mot main (`main_andringsbegaran`, uppgift 8.2).
Ihopslagen går varvet till `kontroll_main`, där granskaren ser kundens sida i main när versionen
är driftsatt där, och de fem villkoren prövas av kod. Först när alla håller slutar varvet i `lost`
med kundens status `i_main` ("Ute i Snajp"): det är enda vägen dit (`KUNDSTATUS_EFTER`). Stämmer
något inte, stängs ändringsbegäran mot main eller går tiden ut, tar en människa ärendet med
kortet, och kundens status står kvar i `i_development`. Gränserna har egna skäl, så att en
människa som inte hunnit eller en driftsättning som dröjer aldrig räknas mot säkringen.

Slutkontrollen i kundens vy (uppgift 8.1b, `granskare/slutkontroll.py`). Med `GRANSKARE_PA` på
går ihopslagningen (dirigentens händelse `ihopslagen_kontroll`) till `slutkontroll` i stället för
direkt till kunden. Granskaren öppnar samma sida i förhandsmiljön, med rättningen och kundens data,
och jämför med det kunden väntade sig och det som hände. Stämmer det går varvet till `hos_kunden`
och kunden får "Redo att testa". Stämmer det inte går ärendet tillbaka: ett nytt varv, som när
kunden svarar "inte riktigt", inom samma varvtak (`slutkontrollen_hollt_inte` när taket är nått).
Kunden ser Rättning pågår under tiden och får aldrig något att testa. Gick det inte att pröva
(fångsten föll, granskaren kunde inte avgöra, eller tiden gick ut) tar en människa ärendet med
`slutkontrollen_foll`, som inte räknas mot säkringen.

Varvtaken avgörs här, av kod: två underkännanden hos granskaren och tre varv hos
kunden, sedan eskalering. Ett återställningsvarv som slagits ihop slutar alltid i
`aterstalld`, som eskaleras till en människa.

`overgang` tar ett varv (en dict med minst `lage`, `varv`, `granskarvarv`, `slag`,
`updated_at`) och en händelse, och säger vad som ska hända. Den ändrar ingenting.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

#: Underkännanden hos granskaren inom ett varv, sedan eskalering.
GRANSKARTAK = 2
#: Varv hos kunden (försök som kunden får pröva), sedan eskalering.
KUNDTAK = 3
#: Utan kundens svar så länge rivs förhandsvisningen och ärendet stängs med besked.
SVARSTID = timedelta(days=7)

#: Ordningen (planen 2026-12-13, uppgift 1.4): ändringen publiceras först efter granskarens ja.
AKTIVA: tuple[str, ...] = (
    "underlag", "kodar", "grind", "granskas", "publiceras", "forhandsvisning", "merge", "vantar_manniska",
    # Slutkontrollen i kundens vy (uppgift 8.1b): efter ihopslagningen, bara med GRANSKARE_PA på.
    "slutkontroll",
    "hos_kunden",
    # Kontrollen i main (uppgift 8.2b): efter kundens ja, bara med KA_MAIN_PA på.
    "vantar_main", "kontroll_main",
)
#: Så länge en ändringsbegäran i backendens profil får vänta på en människas merge (uppgift 5.3).
MANNISKANS_TID = timedelta(days=7)
#: Så länge varvet väntar på att en människa slår ihop ändringsbegäran mot main (uppgift 8.2b).
MAINS_TID = timedelta(days=7)
SLUTLAGEN: tuple[str, ...] = (
    "lost", "nytt_varv", "aterstalls", "aterstalld", "eskalerad", "stoppad", "utgangen",
    # Skuggläget (uppgift 6.1): granskaren sa ja, och ingenting publicerades.
    "skuggad",
)
LAGEN: tuple[str, ...] = AKTIVA + SLUTLAGEN

#: Längsta tid ett varv får stå i läget innan det eskaleras med `tidsgransen`, räknat
#: från varvets `updated_at` (planen 2026-12-13, uppgift 1.2). `hos_kunden` väntar på en
#: människa och behåller sina sju dagar (`SVARSTID`), som stänger ärendet i stället.
TIDSGRANSER: dict[str, timedelta] = {
    "underlag": timedelta(minutes=15),
    "kodar": timedelta(minutes=90),
    "grind": timedelta(minutes=15),
    "granskas": timedelta(minutes=60),
    "publiceras": timedelta(minutes=45),
    "forhandsvisning": timedelta(minutes=45),
    "merge": timedelta(minutes=60),
    "vantar_manniska": MANNISKANS_TID,
    "vantar_main": MAINS_TID,
    # Driftsättningen i main och granskarens besök där (uppgift 8.2b).
    "kontroll_main": timedelta(minutes=45),
    # Granskarens besök i förhandsmiljön (uppgift 8.1b).
    "slutkontroll": timedelta(minutes=45),
}
#: Skälet när lägets gräns passeras, där det inte är `tidsgransen`. I `vantar_manniska` väntar
#: varvet på en människa, inte på en körning: det får inte räknas mot säkringen (uppgift 5.3).
TIDSGRANSENS_SKAL: dict[str, str] = {
    "vantar_manniska": "vantade_for_lange",
    # Uppgift 8.2b: mergen mot main är en människas tryck, och en driftsättning som dröjer är ingen
    # körning som dog. Ingen av dem räknas mot säkringen.
    "vantar_main": "main_vantade_for_lange",
    "kontroll_main": "kontroll_main_foll",
    # Uppgift 8.1b: ett besök som inte hann göras är ingen körning som dog.
    "slutkontroll": "slutkontrollen_foll",
}

HANDELSER: tuple[str, ...] = (
    "underlag_klart", "underlag_traff", "andring_klar", "kodning_fel", "grind_godkand", "grind_falld",
    "granskare_ja", "granskare_nej", "publicerad", "publicering_fel", "forhandsvisning_klar", "forhandsvisning_fel", "ihopslagen", "merge_fel",
    "kraver_manniskans_merge", "andringsbegaran_stangd",
    "kund_lost", "kund_inte_riktigt", "kund_samre", "tidsgrans", "lagets_tidsgrans", "stoppa",
    # Kontrollen i main (uppgift 8.2b).
    "kund_lost_main", "main_ihopslagen", "main_stangd", "main_kontroll_ja", "main_kontroll_nej",
    # Vägen till produktion (uppgift 8.2): ändringsbegäran mot main gick inte att öppna.
    "main_publicering_fel",
    # Slutkontrollen i kundens vy (uppgift 8.1b).
    "ihopslagen_kontroll", "slutkontroll_stammer", "slutkontroll_stammer_inte", "slutkontroll_foll",
    # GitHub avvisade ett startanrop (401, 403, 404, 422), och granskningens körning föll.
    "starten_avvisad", "granskning_fel",
)

#: Skälen som följer med en eskalering. Fasta koder, aldrig kundens text.
ESKALERINGSSKAL: tuple[str, ...] = (
    "underlaget_bar_personuppgifter", "kodningen_foll", "grinden_fallde", "granskartaket", "forhandsvisningen_foll",
    "mergen_foll", "kundtaket", "aterstalld", "alltid_eskaleras", "kraver_backenden", "tidsgransen",
    "taket", "utanfor_uppdraget", "kunde_inte_aterskapa", "styrforsok", "publiceringen_foll",
    # Sorteringen (uppgift 2.4, `granskare/spar.py`) lämnade ärendet till en människa.
    "spar_sakerhet", "spar_data", "spar_miljo", "spar_beslut", "spar_oklart", "spar_svar",
    # Samma läge hos flera kunder (uppgift 2.5, `granskare/klass.py`): ett systemärende, och
    # kundernas ärenden till en människa i stället för var sitt till den kodande agenten.
    "samma_lage",
    # Backendspåret (uppgift 5.3): en människa stängde ändringsbegäran utan att slå ihop den,
    # eller ingen slog ihop eller stängde den på sju dagar.
    "andringsbegaran_stangd", "vantade_for_lange",
    # Kontrollen i main (uppgift 8.2b): ändringsbegäran mot main stängdes utan merge, ingen slog
    # ihop den på sju dagar, eller kontrollen i main höll inte (eller hann inte göras).
    "main_stangd", "main_vantade_for_lange", "kontroll_main_foll",
    # Vägen till produktion (uppgift 8.2): publiceringen i main-läget föll, varvets fält räckte inte
    # för den, eller ändringsbegäran mot main var inte rättningen som slogs ihop i development.
    "main_publicering_foll",
    # Slutkontrollen i kundens vy (uppgift 8.1b): den gick inte att pröva (fångsten föll, granskaren
    # kunde inte avgöra, tiden gick ut), eller det stämde inte och varvtaket var nått.
    "slutkontrollen_foll", "slutkontrollen_hollt_inte",
    # GitHub avvisade ett startanrop med ett svar som inte går över av sig självt (fel nyckel, ingen
    # rätt, arbetsflödet saknas, indata som avvisas): ingen körning startades. Och granskningens
    # körning föll, eller lyckades utan ett utslag i fast form.
    "starten_avvisad", "granskningen_foll",
)

#: Nya körningar ett varv får efter en kodning som dog utan kod (maskinen avbröts, nätfel),
#: innan en människa tar över (planen 2026-12-13, uppgift 1.3).
KODNINGSFORSOK = 1

#: Eskaleringens skäl per kod från den kodande agenten (`motparter.KODNINGENS_KODER`). En
#: kod betyder att agenten själv avstod: den går direkt till en människa, utan nytt försök.
KODENS_SKAL: dict[str, str] = {
    "tak_steg": "taket",
    "tak_kostnad": "taket",
    "utanfor_uppdraget": "utanfor_uppdraget",
    "kraver_backenden": "kraver_backenden",
    "kunde_inte_aterskapa": "kunde_inte_aterskapa",
    "avbojde": "kodningen_foll",
    "styrforsok": "styrforsok",
}


class OgiltigOvergang(ValueError):
    """Händelsen hör inte till läget. Dirigenten loggar och gör ingenting."""


@dataclass(frozen=True)
class Overgang:
    #: Varvets nya läge.
    lage: str
    #: Fält att skriva på varvet utöver läget (t.ex. granskarvarv).
    falt: dict[str, Any] = field(default_factory=dict)
    #: Ett nytt varv ska skapas: (varvnummer, slag). Det nya varvet börjar i `underlag`
    #: för en rättning och i `publiceras` för en återställning (ingen agent, ingen kundtext).
    nytt_varv: tuple[int, str] | None = None
    #: Eskalera till plattformsadmin med den här koden.
    eskalera: str | None = None


def _tid(varde: Any) -> datetime | None:
    if isinstance(varde, datetime):
        return varde if varde.tzinfo else varde.replace(tzinfo=timezone.utc)
    if isinstance(varde, str):
        try:
            t = datetime.fromisoformat(varde)
        except ValueError:
            return None
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    return None


def ar_skugga(varv: dict[str, Any] | None) -> bool:
    """Skapades varvet i skuggläget (uppgift 6.1)? Bara ett uttryckligt sant räknas."""
    return isinstance(varv, dict) and varv.get("skugga") is True


def har_gatt_ut(varv: dict[str, Any], nu: datetime) -> bool:
    """Har varvet väntat på kundens svar i sju dagar?"""
    sedan = _tid(varv.get("updated_at"))
    return varv.get("lage") == "hos_kunden" and sedan is not None and nu - sedan >= SVARSTID


def har_passerat_tidsgrans(varv: dict[str, Any], nu: datetime) -> bool:
    """Har varvet stått i sitt läge längre än lägets tidsgräns? Falskt för `hos_kunden`,
    slutlägena och ett varv utan tid: där finns ingen gräns att pröva."""
    grans = TIDSGRANSER.get(str(varv.get("lage")))
    sedan = _tid(varv.get("updated_at"))
    return grans is not None and sedan is not None and nu - sedan >= grans


def skal_for_fallen_kodning(varv: dict[str, Any], kod: str | None) -> str | None:
    """Vad en fallen kodning leder till. None: ett försök till med en ny körning (bara utan
    kod och inom `KODNINGSFORSOK`). Annars skälet att eskalera med `kodning_fel`. En kod
    utanför kontraktet är aldrig ett skäl att försöka igen."""
    if kod is not None:
        return KODENS_SKAL.get(kod, "kodningen_foll")
    if int(varv.get("forsok") or 0) < KODNINGSFORSOK:
        return None
    return "kodningen_foll"


def overgang(varv: dict[str, Any], handelse: str) -> Overgang:
    """Nästa läge för varvet efter händelsen. Kastar OgiltigOvergang när den inte hör hit."""
    lage = varv.get("lage")
    if lage not in LAGEN:
        raise OgiltigOvergang(f"okänt läge {lage!r}")
    if handelse not in HANDELSER:
        raise OgiltigOvergang(f"okänd händelse {handelse!r}")
    if lage in SLUTLAGEN:
        raise OgiltigOvergang(f"{lage} är ett slutläge")
    nummer = int(varv.get("varv") or 1)
    slag = varv.get("slag") or "rattning"

    if handelse == "stoppa":
        return Overgang("stoppad")

    if handelse == "starten_avvisad":
        # Ingen körning startades, och ingen kommer: en människa, direkt och inte efter lägets gräns.
        return Overgang("eskalerad", eskalera="starten_avvisad")

    if handelse == "lagets_tidsgrans" and lage in TIDSGRANSER:
        return Overgang("eskalerad", eskalera=TIDSGRANSENS_SKAL.get(lage, "tidsgransen"))

    if (lage, handelse) == ("granskas", "granskare_ja") and ar_skugga(varv):
        # Skuggläget (uppgift 6.1): flödet slutar vid granskarens utslag.
        return Overgang("skuggad")

    tabell: dict[tuple[str, str], Overgang] = {
        ("underlag", "underlag_klart"): Overgang("kodar"),
        ("underlag", "underlag_traff"): Overgang("eskalerad", eskalera="underlaget_bar_personuppgifter"),
        ("kodar", "andring_klar"): Overgang("grind"),
        ("kodar", "kodning_fel"): Overgang("eskalerad", eskalera="kodningen_foll"),
        ("grind", "grind_godkand"): Overgang("granskas"),
        ("grind", "grind_falld"): Overgang("eskalerad", eskalera="grinden_fallde"),
        ("granskas", "granskning_fel"): Overgang("eskalerad", eskalera="granskningen_foll"),
        ("granskas", "granskare_ja"): Overgang("publiceras"),
        ("publiceras", "publicerad"): Overgang("forhandsvisning"),
        ("publiceras", "publicering_fel"): Overgang("eskalerad", eskalera="publiceringen_foll"),
        # Grenen utgår från main; en konflikt med development är en människas (uppgift 1.4).
        ("publiceras", "merge_fel"): Overgang("eskalerad", eskalera="mergen_foll"),
        ("forhandsvisning", "forhandsvisning_klar"): Overgang("merge"),
        ("forhandsvisning", "forhandsvisning_fel"): Overgang("eskalerad", eskalera="forhandsvisningen_foll"),
        ("merge", "merge_fel"): Overgang("eskalerad", eskalera="mergen_foll"),
        # Backendspåret (uppgift 5.3): ingen automatisk merge, en människa slår ihop eller stänger.
        ("forhandsvisning", "kraver_manniskans_merge"): Overgang("vantar_manniska"),
        ("vantar_manniska", "andringsbegaran_stangd"): Overgang("eskalerad", eskalera="andringsbegaran_stangd"),
        ("hos_kunden", "kund_lost"): Overgang("lost"),
        # Kontrollen i main (uppgift 8.2b): `lost` nås då bara genom kontrollen.
        ("hos_kunden", "kund_lost_main"): Overgang("vantar_main"),
        ("vantar_main", "main_ihopslagen"): Overgang("kontroll_main"),
        ("vantar_main", "main_stangd"): Overgang("eskalerad", eskalera="main_stangd"),
        ("vantar_main", "main_publicering_fel"): Overgang("eskalerad", eskalera="main_publicering_foll"),
        ("kontroll_main", "main_kontroll_ja"): Overgang("lost"),
        ("kontroll_main", "main_kontroll_nej"): Overgang("eskalerad", eskalera="kontroll_main_foll"),
        # Slutkontrollen i kundens vy (uppgift 8.1b): kunden får något att testa först när det stämmer.
        ("slutkontroll", "slutkontroll_stammer"): Overgang("hos_kunden"),
        ("slutkontroll", "slutkontroll_foll"): Overgang("eskalerad", eskalera="slutkontrollen_foll"),
        ("hos_kunden", "tidsgrans"): Overgang("utgangen"),
    }
    if (lage, handelse) in tabell:
        return tabell[(lage, handelse)]

    if (lage, handelse) == ("granskas", "granskare_nej"):
        antal = int(varv.get("granskarvarv") or 0) + 1
        if antal >= GRANSKARTAK:
            return Overgang("eskalerad", {"granskarvarv": antal}, eskalera="granskartaket")
        return Overgang("kodar", {"granskarvarv": antal})

    if handelse in ("ihopslagen", "ihopslagen_kontroll") and lage in ("merge", "vantar_manniska"):
        # En människas merge går vidare som en vanlig (uppgift 5.3). En återställning som slagits
        # ihop är slutet på flödet: en människa tar över. Med slutkontrollen (uppgift 8.1b) går en
        # rättning till granskaren innan kunden får något att testa.
        if slag == "aterstallning":
            return Overgang("aterstalld", eskalera="aterstalld")
        return Overgang("slutkontroll" if handelse == "ihopslagen_kontroll" else "hos_kunden")

    if (lage, handelse) == ("slutkontroll", "slutkontroll_stammer_inte"):
        # Tillbaka i stället för till kunden (uppgift 8.1b): ett nytt varv, inom samma tak som
        # kundens "inte riktigt".
        if nummer >= KUNDTAK:
            return Overgang("eskalerad", eskalera="slutkontrollen_hollt_inte")
        return Overgang("nytt_varv", nytt_varv=(nummer + 1, "rattning"))

    if lage == "hos_kunden" and handelse == "kund_inte_riktigt":
        if nummer >= KUNDTAK:
            return Overgang("eskalerad", eskalera="kundtaket")
        return Overgang("nytt_varv", nytt_varv=(nummer + 1, "rattning"))

    if lage == "hos_kunden" and handelse == "kund_samre":
        return Overgang("aterstalls", nytt_varv=(nummer + 1, "aterstallning"))

    raise OgiltigOvergang(f"{handelse} hör inte till läget {lage}")


def startlage(slag: str) -> str:
    """Läget ett nytt varv börjar i. En återställning kör ingen agent och behöver inget underlag
    ur kundens text: den publicerar förra varvets ändringsfil baklänges (uppgift 1.4)."""
    return "publiceras" if slag == "aterstallning" else "underlag"


#: Kundens läge i hjälprutans befintliga steg (plattformsarenden.status) per varvläge.
#: None = statusen ändras inte (t.ex. stoppad: en människa avgör nästa steg).
KUNDSTATUS: dict[str, str | None] = {
    "underlag": "undersoks",
    "kodar": "rattning_pagar",
    "grind": "rattning_pagar",
    "granskas": "rattning_pagar",
    "publiceras": "rattning_pagar",
    "forhandsvisning": "rattning_pagar",
    "merge": "rattning_pagar",
    # Kunden ser Rättning pågår medan ändringen väntar på en människa (uppgift 5.3).
    "vantar_manniska": "rattning_pagar",
    # Statusen står kvar (Rättning pågår) medan granskaren gör slutkontrollen (uppgift 8.1b).
    "slutkontroll": None,
    "hos_kunden": "redo_att_testa",
    # Kontrollen i main (uppgift 8.2b): kunden har sagt ja och rättningen ligger i development.
    "vantar_main": "i_development",
    # Statusen står kvar: kunden ser `i_development` tills kontrollen hållit.
    "kontroll_main": None,
    "lost": "i_development",
    "nytt_varv": "rattning_pagar",
    "aterstalls": "rattning_pagar",
    "aterstalld": "undersoks",
    "eskalerad": "undersoks",
    "stoppad": None,
    "utgangen": "stangd",
    # Skuggläget (uppgift 6.1): kundens status rörs inte.
    "skuggad": None,
}


#: Kundens status när den beror på varifrån varvet kom (uppgift 8.2b). `i_main` ("Ute i Snajp")
#: sätts bara när kontrollen i main hållit. En överlämning efter kundens ja lämnar kunden i
#: `i_development`: rättningen ligger där, och en människa tar resten.
KUNDSTATUS_EFTER: dict[tuple[str, str], str | None] = {
    ("kontroll_main", "lost"): "i_main",
    ("vantar_main", "eskalerad"): "i_development",
    ("kontroll_main", "eskalerad"): "i_development",
}


def kundstatus(fran: str, till: str) -> str | None:
    """Kundens status när varvet går från `fran` till `till`. None: statusen ändras inte."""
    if (fran, till) in KUNDSTATUS_EFTER:
        return KUNDSTATUS_EFTER[(fran, till)]
    return KUNDSTATUS[till]


def aktuellt(varv: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Ärendets senaste varv (högst nummer), eller None."""
    return max(varv, key=lambda v: int(v.get("varv") or 0)) if varv else None


def ar_stoppat(varv: list[dict[str, Any]]) -> bool:
    """Har en människa stoppat ärendet? Ett stoppat ärende tas aldrig igen av dirigenten."""
    return any(v.get("lage") == "stoppad" for v in varv)
