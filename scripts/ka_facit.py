#!/usr/bin/env python
"""Kedjans facit (planen 2026-12-13, uppgift 6.5).

Ett maskat ärende in, och ut kommer det kedjan gör med det: spåren, den första kontrollen
och kontrollfrågan, och vilket slags åtgärd ärendet får. Facit är veckans 28 ärenden
(`V01` till `V28`, i underlagets ordning) och en rad per slags ärende i tabellen Första
kontrollen i supportskillens arbetssätt (`K01` till `K12`). Hjälpagentens facit är ett annat
(`scripts/hjalp_sokprov.py`, fas 7).

    python scripts/ka_facit.py     # slutkod 0 när varje rad stämmer, annars 1

Körs i CI utan nät och utan modell (`snajp-support/tests/ka/test_ka_facit.py` och ett eget
steg i `verify.yml`). En ändrad regel i sorteringen, i underlaget eller i dirigentens ordning
som gör facit sämre fäller det. Ändras en regel med flit, ändras facit i samma commit, med
skälet i commit-meddelandet.

## Kedjan, steg för steg

1. **Underlaget** (`app/ka/underlag.skriv_underlag`). Modellsteget ersätts av facits eget
   svar: radens maskade fält och kategori, som en modell som skriver av ärendet. Kodens
   kontroll efter modellen körs som i drift, och ett underlag i en kategori som alltid
   eskaleras går till en människa.
2. **Sorteringen** (`app/granskare/spar.sortera`) ur granskarens rapport och läget. Rapporten
   är radens fasta fält, de som granskarens modell skriver (uppgift 2.3); facit kör aldrig
   den modellen.
3. **Åtgärden** (`spar.atgard`), samma regel som `dirigent._sortera` läser: den kodande
   agenten, kontrollfrågan till kunden (läget `behover_mer`), en människa med sorteringens
   skäl, eller ett systemärende när flera kunder delar läget. Ger sorteringen den kodande
   agenten men underlaget eskaleras, tar en människa ärendet med underlagets kod, som i
   dirigentens underlagssteg.

Det som jämförs per rad: `spar` (i den ordning de tas), `atgard`, `skal` (eskaleringskoden),
`forsta_kontrollen` (raden i Första kontrollen, `spar.FORSTA_KONTROLLEN`), `till_snajp` (ett
besked utan nästa steg eller samma läge hos flera kunder), och för raderna ur tabellen också
`las_forst` (vad som läses först). Kontrollfrågans ordalydelse skriver granskarens modell och
prövas inte här; facit prövar att den ställs när den ska och inte annars.

## Raderna bär inga kundord

Repot är publikt. Varje rad är omskriven med egna ord och påhittade platshållare, och bär bara
det som avgör spåret. `sekretess` prövar varje rads text: underlagets egen kontroll (adress,
nummer, namnpar och domäner), inga versala ord mitt i en mening utom appens och leverantörernas
namn, först i en mening bara ord ur underlagets ordlista, inga ord som ser ut som namn, inga tal
med tre siffror eller fler och inga klockslag, inga citattecken och högst `TEXTTAK` tecken. Radens
övriga fält (`KODFALT`) bär bara koder. Utskriften vid fel bär bara radens id, fältets namn och
koder, aldrig radens text.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path
from typing import Any

ROT = Path(__file__).resolve().parents[1]
STODET = ROT / "snajp-support"
if str(STODET) not in sys.path:
    sys.path.insert(0, str(STODET))

from app.granskare import spar  # noqa: E402
from app.granskare.rapport import KODENS_FALT, MODELLENS_FALT  # noqa: E402
from app.ka import underlag  # noqa: E402

#: Radens fält med text, de som `sekretess` prövar.
TEXTFALT: tuple[str, ...] = ("gjorde", "hande", "vantade", "kontrollfraga")
#: Högsta längd på en text i facit: bara det som avgör spåret.
TEXTTAK = 140
#: Versala ord som får stå mitt i en mening: appens och leverantörernas namn.
VERSALORD: frozenset[str] = frozenset({"Snajp", "Gmail", "Google", "Outlook", "Microsoft", "Iris"})
#: Fälten som jämförs, i den ordning de skrivs ut.
FALTEN: tuple[str, ...] = ("spar", "atgard", "skal", "forsta_kontrollen", "till_snajp", "las_forst")


def _rapport(kategori: str, slag: str = "fel", **ovrigt: Any) -> dict[str, Any]:
    """Granskarens fasta fält för raden. Resten av rapportens form fylls av `_hel_rapport`."""
    return {"kategori": kategori, "slag": slag, **ovrigt}


def _vantat(spar_: tuple[str, ...], atgard: str, skal: str | None = None, forsta: str | None = None,
            till_snajp: bool = False, las_forst: tuple[str, ...] | None = None) -> dict[str, Any]:
    ut: dict[str, Any] = {"spar": spar_, "atgard": atgard, "skal": skal, "forsta_kontrollen": forsta,
                          "till_snajp": till_snajp}
    if las_forst is not None:
        ut["las_forst"] = las_forst
    return ut


def _rad(id_: str, gjorde: str, hande: str, vantade: str, rapport: dict[str, Any], vantat: dict[str, Any], *,
         kategori: str = "granssnitt", sida: str = "/dashboard", lage: dict[str, Any] | None = None,
         slag: str | None = None, backend_pa: bool = False) -> dict[str, Any]:
    rad: dict[str, Any] = {"id": id_, "gjorde": gjorde, "hande": hande, "vantade": vantade, "kategori": kategori,
                           "sida": sida, "rapport": rapport, "lage": lage or {}, "vantat": vantat}
    if slag is not None:
        rad["slag"] = slag
    if backend_pa:
        rad["backend_pa"] = True
    return rad


_SIGNATUR = "/dashboard/installningar/signatur"
_UTKAST = "/dashboard/leads/utkast"
_FEL_500 = [{"metod": "GET", "vag": "/api/x", "status": 500}]

#: Veckans 28 ärenden, omskrivna. Spåren följer planens tabell "Underlaget, ärende för ärende".
VECKAN: tuple[dict[str, Any], ...] = (
    _rad("V01", "Skapade kontot och öppnade översikten första gången.",
         "Rutan för att välja hur mejlen skickas kom aldrig upp.",
         "Att få välja avsändare innan något skickas.",
         _rapport("granssnitt"), _vantat(("rattning", "miljo"), "systemarende", "spar_miljo", till_snajp=True),
         lage={"las": {"SNAJP_AVSANDARDOMAN": "av"}, "delas_av": 2}),
    _rad("V02", "Försökte koppla en inkorg hos Gmail med ett app-lösenord i guiden.",
         "Kopplingen nekas varje gång, och guiden skickar en tillbaka till samma steg.",
         "Att inkorgen blir kopplad.",
         _rapport("granssnitt", "fraga", stammer_med_kunden="oklart", besked_utan_nasta_steg=True,
                  kontrollfraga="Fick du skapa ett eget lösenord hos Google, eller kom en varning som bad om "
                                "tillgång till inkorgen?"),
         _vantat(("svar", "rattning"), "kontrollfraga", forsta="gmail_nekar", till_snajp=True),
         sida="/dashboard/installningar",
         lage={"inkorg_koppling": "app_losenord", "inloggning": {"google": "mojlig"}}),
    _rad("V03", "Kopplade inkorgen för [BOLAG_1] och skickade ett provmejl som kom fram.",
         "Utkasten stoppas ändå, och beskedet säger bara att avsändaren saknas.",
         "Att utskicken lämnar inkorgen som just kopplats.",
         _rapport("granssnitt", besked_utan_nasta_steg=True),
         _vantat(("kundens_atgard", "rattning"), "kodande_agent", forsta="avsandare_saknas", till_snajp=True),
         lage={"ko_sparrar": ["avsandare"], "inkorg_koppling": "app_losenord"}),
    _rad("V04", "Godkände utkast för utskick.",
         "Inget skickas, och beskedet säger att en länk saknas i inställningarna.",
         "Att utskicken börjar.",
         _rapport("kundens_atgard"),
         _vantat(("kundens_atgard", "data"), "manniska", "spar_data", forsta="mejlen_gar_inte"),
         lage={"ko_sparrar": ["policylank"], "sparr_utan_ifyllnad": True}),
    _rad("V05", "Valde autopiloten i inställningarna.",
         "Den har inte kört något sedan valet.",
         "Att autopiloten börjar arbeta.",
         _rapport("miljo"), _vantat(("miljo",), "manniska", "spar_miljo", forsta="autopiloten"),
         lage={"las": {"LEADS_AUTOPILOT": "av"}}),
    _rad("V06", "Godkände några utkast sent på dagen.",
         "De står still i kön.",
         "Att de skickas på en gång.",
         _rapport("granssnitt", "fraga"),
         _vantat(("svar",), "manniska", spar.SPAR_SVAR, forsta="godkanda_ligger_kvar"),
         lage={"forsenade": 3}),
    _rad("V07", "Följde utskicken från plattformskontot.",
         "Kön växer, men ingenting har skickats på flera dygn.",
         "Att kön töms som vanligt.",
         _rapport("miljo"), _vantat(("miljo",), "manniska", "spar_miljo", forsta="mejlen_gar_inte"),
         lage={"utskick_star": True, "las": {"SNAJP_AVSANDARDOMAN": "av"}}),
    _rad("V08", "Kopplade en inkorg med inloggning och kopplade sedan ur den.",
         "Att koppla ur gav ett serverfel, och inloggningen landade på fel sida.",
         "Att båda stegen går utan fel.",
         _rapport("backend", sidfel=1), _vantat(("backend", "miljo"), "manniska", "spar_miljo", forsta="felkoder"),
         kategori="backend", lage={"inloggning": {"google": "inte_mojlig"}}),
    _rad("V09", "Läste foten i ett utskick.",
         "Raden för att slippa fler mejl visas med en lång och rörig länk.",
         "En kort rad med en enkel länk.",
         _rapport("granssnitt", sida=_SIGNATUR), _vantat(("rattning",), "kodande_agent"), sida=_SIGNATUR),
    _rad("V10", "Öppnade signaturen under inställningarna.",
         "Förhandsvisningen saknar en bit av mejlet.",
         "Att förhandsvisningen är identisk med utskicket.",
         _rapport("granssnitt", stammer_med_kunden="oklart", sida=_SIGNATUR,
                  kontrollfraga="Var syntes det: i ett utskick som nått fram, i utkastsvyn, eller i ett provutskick?"),
         _vantat(("rattning",), "kontrollfraga", forsta="ser_annorlunda_ut_i_mejlet"), sida=_SIGNATUR),
    _rad("V11", "Läste standardfoten i utkasten.",
         "Foten har fler stycken än bolaget vill ha med.",
         "Att själv få välja en kortare fot.",
         _rapport("granssnitt", "onskemal", sida=_SIGNATUR),
         _vantat(("rattning", "beslut"), "manniska", "spar_beslut"), sida=_SIGNATUR),
    _rad("V12", "Ändrade signaturen medan utkast låg schemalagda.",
         "Oklart om fot och policylänk följer med i utskicken.",
         "Att se mejlet precis som mottagaren får det.",
         _rapport("granssnitt", "fraga", stammer_med_kunden="nej", sida=_SIGNATUR),
         _vantat(("svar",), "manniska", spar.SPAR_SVAR, forsta="ser_annorlunda_ut_i_mejlet"), sida=_SIGNATUR),
    _rad("V13", "Frågade hur bolagets uppgifter hålls åtskilda från andra kunders.",
         "Ingen förklaring finns i appen.",
         "Ett rakt svar om skyddet.",
         _rapport("sakerhet", "fraga"), _vantat(("svar",), "manniska", spar.SPAR_SVAR, forsta="hur_skyddas_data"),
         kategori="sakerhet"),
    _rad("V14", "Öppnade loggen över supportens besök.",
         "Ett enda besök ger en lång rad poster.",
         "En kort och lugn översikt.",
         _rapport("beslut", "onskemal"), _vantat(("beslut",), "manniska", "spar_beslut")),
    _rad("V15", "Bad om en ändring i hur ett kundbesök fungerar.",
         "Önskemålet rör vad som får visas under besöket.",
         "Ett beslut om ändringen.",
         _rapport("sakerhet", "onskemal"), _vantat(("sakerhet", "beslut"), "manniska", "spar_sakerhet"),
         kategori="sakerhet"),
    _rad("V16", "Öppnade ett lead i listan.",
         "Ett tal står bredvid bolaget utan någon förklaring.",
         "Att förstå vad talet betyder.",
         _rapport("granssnitt", "fraga"), _vantat(("svar",), "manniska", spar.SPAR_SVAR, forsta="var_hittar_jag")),
    _rad("V17", "Letade efter knappen som skickar en ny inloggningslänk.",
         "Den syntes inte på den plats som väntades.",
         "Att hitta knappen.",
         _rapport("granssnitt", "fraga", stammer_med_kunden="oklart",
                  kontrollfraga="Vilken rubrik ser du längst upp i menyn till vänster?"),
         _vantat(("svar",), "kontrollfraga", forsta="var_hittar_jag")),
    _rad("V18", "Öppnade listan över konton i arbetsytan.",
         "Listan är tom, fast kontot används varje dag.",
         "Att kontot står i listan.",
         _rapport("behorighet"), _vantat(("sakerhet",), "manniska", "spar_sakerhet", forsta="listan_tom"),
         kategori="sakerhet", lage={"behorighet": "skiljer"}),
    _rad("V19", "Lade till webbplatsens sidor i kunskapsbasen.",
         "Flera av sidorna saknas efteråt.",
         "Att alla sidor läses in.",
         _rapport("backend"), _vantat(("backend",), "manniska", "kraver_backenden"), kategori="backend"),
    _rad("V20", "Öppnade mejlfliken på produktsidan i ett nyskapat konto.",
         "Sidan kraschade direkt.",
         "Att fliken visas.",
         _rapport("granssnitt", sidfel=1), _vantat(("rattning",), "kodande_agent", forsta="felkoder")),
    _rad("V21", "Läste talet för leads på översikten.",
         "Listan som talet räknar hittas inte.",
         "Att se alla rader som talet räknar.",
         _rapport("granssnitt", "fraga"), _vantat(("svar",), "manniska", spar.SPAR_SVAR, forsta="var_hittar_jag")),
    _rad("V22", "Öppnade ett inkommet svar i inkorgen.",
         "Meddelandet visas som rå markering, inte som läsbar text.",
         "Att kunna läsa meddelandet normalt.",
         _rapport("backend", ror=["data"]), _vantat(("backend", "data"), "manniska", "spar_data"),
         kategori="backend"),
    _rad("V23", "Gick igenom ringlistan.",
         "Ett av bolagen där hade sajt och en adress att mejla till.",
         "Att bolaget gått till mejlspåret.",
         _rapport("backend"), _vantat(("backend",), "kodande_agent"), kategori="backend", backend_pa=True),
    _rad("V24", "Fick felsidor och tog bilder på felkoderna.",
         "Felen syns inte bland bolagets ärenden.",
         "Att se felen och deras läge.",
         _rapport("backend", "fraga", sidfel=1), _vantat(("svar",), "manniska", spar.SPAR_SVAR, forsta="felkoder"),
         kategori="backend"),
    _rad("V25", "Fick larm om stoppade utskick.",
         "Samma larm upprepades många gånger på en dag.",
         "Högst ett larm om dagen, och sedan en enda påminnelse.",
         _rapport("backend"), _vantat(("backend",), "manniska", "kraver_backenden"), kategori="backend"),
    _rad("V26", "Startade synken mellan miljöerna.",
         "Synken stannade med ett fel, och loggen var tom första gången.",
         "Att synken går klart.",
         _rapport("miljo", ror=["behorighet"], svarsfel=_FEL_500),
         _vantat(("miljo", "sakerhet"), "manniska", "spar_sakerhet", forsta="felkoder"),
         kategori="backend", lage={"tjanst_kraschad": True}),
    _rad("V27", "Öppnade en kunds sida i testmiljön.",
         "Kunden saknades i väljaren där.",
         "Att testmiljön visar samma kunder som produktionen.",
         _rapport("miljo"), _vantat(("miljo",), "manniska", "spar_miljo")),
    _rad("V28", "Ändrade inställningar i den egna mejlorganisationen.",
         "Ingen fråga om appen.",
         "Inget i appen.",
         _rapport("oklart"), _vantat((), "manniska", "spar_oklart"), kategori="oklart"),
)

#: En rad per slags ärende i tabellen Första kontrollen (`spar.FORSTA_KONTROLLEN`).
FORSTA: tuple[dict[str, Any], ...] = (
    _rad("K01", "Godkände utkast för utskick.",
         "Inget har skickats än.",
         "Att utskicken går.",
         _rapport("kundens_atgard"),
         _vantat(("kundens_atgard",), "manniska", spar.SPAR_SVAR, forsta="mejlen_gar_inte",
                 las_forst=("ko_sparrar", "godkanda", "mejlval", "las", "testlage")),
         slag="mejlen_gar_inte", lage={"ko_sparrar": ["mejlval"]}),
    # Att kunden bytt konto eller domän står bara i kundens ord: koden läser kön först.
    _rad("K02", "Bytte domän för utskicken.",
         "Undrar om bytet stoppar mejlen.",
         "Att utskicken fortsätter.",
         _rapport("miljo", "fraga"),
         _vantat(("svar", "miljo"), "manniska", "spar_miljo", forsta="mejlen_gar_inte",
                 las_forst=("ko_sparrar", "godkanda", "mejlval", "las", "testlage")),
         slag="bytt_konto_eller_doman", lage={"ko_sparrar": ["fot"]}),
    _rad("K03", "Godkände utkast i förmiddags.",
         "Inget av dem har skickats.",
         "Att veta när de går.",
         _rapport("granssnitt", "fraga"),
         _vantat(("svar", "rattning"), "systemarende", spar.SAMMA_LAGE, forsta="godkanda_ligger_kvar",
                 till_snajp=True, las_forst=("planerad_tid", "sandfonster", "dagstak")),
         slag="godkanda_ligger_kvar", lage={"forsenade": 2, "delas_av": 3}),
    _rad("K04", "Kopplade en inkorg hos Gmail.",
         "Gmail nekar kopplingen.",
         "Att inkorgen blir kopplad.",
         _rapport("kundens_atgard"),
         _vantat(("kundens_atgard",), "manniska", spar.SPAR_SVAR, forsta="gmail_nekar",
                 las_forst=("inkorg", "inkorg_koppling")),
         slag="gmail_nekar", lage={"inkorg_koppling": "app_losenord", "inloggning": {"google": "mojlig"}}),
    _rad("K05", "Godkände utkast efter att inkorgen kopplats.",
         "Beskedet säger att avsändaren saknas.",
         "Att utskicken lämnar inkorgen.",
         _rapport("kundens_atgard"),
         _vantat(("kundens_atgard",), "manniska", spar.SPAR_SVAR, forsta="avsandare_saknas",
                 las_forst=("inkorg", "kan_skicka")),
         slag="avsandare_saknas", lage={"ko_sparrar": ["avsandare"], "inkorg_koppling": "app_losenord"}),
    _rad("K06", "Valde autopiloten.",
         "Undrar varför ingen körning skett i dag.",
         "Att den kör.",
         _rapport("granssnitt", "fraga"),
         _vantat(("svar",), "manniska", spar.SPAR_SVAR, forsta="autopiloten", las_forst=("autopilot", "las")),
         slag="autopiloten", lage={"las": {"LEADS_AUTOPILOT": "pa"}}),
    _rad("K07", "Sökte en inställning.",
         "Hittar den inte.",
         "Att hitta den.",
         _rapport("granssnitt", "fraga", stammer_med_kunden="oklart", visshet="lag",
                  kontrollfraga="Vilken sida har du öppen just nu?"),
         _vantat(("svar",), "manniska", "spar_oklart", forsta="var_hittar_jag",
                 las_forst=("var_kunden_star", "funktionsgrafen")),
         slag="var_hittar_jag"),
    _rad("K08", "Läste ett utkast före utskick.",
         "Det såg annorlunda ut än det som kom fram.",
         "Att utkastet motsvarar utskicket.",
         _rapport("granssnitt", stammer_med_kunden="nej", sida=_UTKAST,
                  kontrollfraga="Syntes skillnaden i utkastet, i ett provutskick eller hos mottagaren?"),
         _vantat(("rattning",), "kontrollfraga", forsta="ser_annorlunda_ut_i_mejlet", las_forst=("var_kunden_sag",)),
         slag="ser_annorlunda_ut_i_mejlet", sida=_UTKAST),
    _rad("K09", "Öppnade en lista i arbetsytan.",
         "Listan är tom.",
         "Att raderna syns.",
         _rapport("granssnitt"),
         _vantat(("rattning", "sakerhet"), "manniska", "spar_sakerhet", forsta="listan_tom",
                 las_forst=("behorighet",)),
         slag="listan_tom", lage={"behorighet": "skiljer"}),
    _rad("K10", "Undrade om fler kunder än bolaget självt når dess lista.",
         "Ingen förklaring i appen.",
         "Ett rakt svar.",
         _rapport("sakerhet", "fraga", ror=["annan_kund"]),
         _vantat(("svar", "sakerhet"), "manniska", "spar_sakerhet", forsta="hur_skyddas_data",
                 las_forst=("sakerhetssvaren",)),
         slag="hur_skyddas_data", kategori="sakerhet"),
    # Att frågan gäller ett visst tal står bara i kundens ord: koden läser var kunden står.
    _rad("K11", "Läste ett tal på översikten.",
         "Hittar inte listan som talet bygger på.",
         "Att se raderna.",
         _rapport("granssnitt", "fraga", stammer_med_kunden="nej",
                  kontrollfraga="Vilket tal och vilken flik tittar du på?"),
         _vantat(("svar",), "kontrollfraga", forsta="var_hittar_jag", las_forst=("var_kunden_star", "funktionsgrafen")),
         slag="tal_gar_inte_att_hitta"),
    _rad("K12", "Fick en felkod när en sida öppnades.",
         "Sidan laddade inte.",
         "Att sidan laddar.",
         _rapport("granssnitt", svarsfel=_FEL_500),
         _vantat(("rattning",), "kodande_agent", forsta="felkoder", las_forst=("felrapporter", "loggen")),
         slag="felkoder"),
)

FACIT: tuple[dict[str, Any], ...] = VECKAN + FORSTA


# --- Kedjan ---------------------------------------------------------------------------------


def _hel_rapport(rad: dict[str, Any]) -> dict[str, Any]:
    """Granskarens rapport i 2.3:s form, med radens fasta fält ovanpå."""
    hel: dict[str, Any] = {
        "arende": "F-XXXX", "sida": rad["sida"], "adress": rad["sida"], "status": {"bred": 200},
        "bilder": ["bred", "telefon"], "konsolfel": 0, "sidfel": 0, "svarsfel": [], "nekade": 0,
        "styrforsok_i_fangsten": False, "vyns_antal": None,
        "kunden_sager": rad["hande"], "granskaren_sag": "", "stammer_med_kunden": "ja", "kontrollfraga": "",
        "besked_utan_nasta_steg": False, "ror": [], "visshet": "hog",
    }
    hel.update(rad["rapport"])
    return hel


async def _underlaget(rad: dict[str, Any], backend_pa: bool) -> underlag.Resultat:
    """Underlagssteget med facits svar i modellens ställe: radens maskade fält och kategori."""
    svar = json.dumps({"steg": rad["gjorde"], "vantat": rad["vantade"], "faktiskt": rad["hande"],
                       "kategori": rad["kategori"]}, ensure_ascii=False)

    async def modell(_meddelanden: list[dict[str, str]]) -> str:
        return svar

    arende = {"gjorde": rad["gjorde"], "hande": rad["hande"], "vantade": rad["vantade"], "sida": rad["sida"]}
    return await underlag.skriv_underlag(arende, modell=modell, backend_pa=backend_pa)


def kor_rad(rad: dict[str, Any]) -> dict[str, Any]:
    """Kedjan för en rad: underlaget, sorteringen och åtgärden. Bara koder ut."""
    backend_pa = bool(rad.get("backend_pa"))
    resultat = asyncio.run(_underlaget(rad, backend_pa))
    lage = dict(rad.get("lage") or {})
    s = spar.sortera(_hel_rapport(rad), lage, backend_pa=backend_pa)
    atgard, skal = spar.atgard(s, int(lage.get("delas_av") or 0))
    if atgard == "kodande_agent" and resultat.eskalera:
        # Dirigentens underlagssteg: ett underlag som eskaleras når aldrig den kodande agenten.
        atgard, skal = "manniska", resultat.eskalera
    if atgard == "kontrollfraga" and not s.kontrollfraga:
        atgard = "kontrollfraga_utan_text"
    return {
        "spar": tuple(s.spar), "atgard": atgard, "skal": skal, "forsta_kontrollen": s.arendeslag,
        "till_snajp": s.arende_till_snajp, "las_forst": tuple(s.las_forst),
        "underlagets_traffar": tuple(resultat.traffar),
    }


def jamfor(rad: dict[str, Any], utfall: dict[str, Any]) -> list[str]:
    """Fälten där utfallet inte stämmer med facit. `las_forst` bara där raden anger den."""
    fel: list[str] = []
    for falt in FALTEN:
        if falt not in rad["vantat"]:
            continue
        vantat, fick = rad["vantat"][falt], utfall[falt]
        if isinstance(vantat, (tuple, list)):
            vantat, fick = tuple(vantat), tuple(fick)
        if fick != vantat:
            fel.append(falt)
    if utfall["underlagets_traffar"]:
        fel.append("underlaget")
    return fel


# --- Facits form och sekretess ----------------------------------------------------------------


def formfel(rader: tuple[dict[str, Any], ...]) -> list[str]:
    """Det som gör facit ofullständigt: veckans 28 ärenden, en rad per slag i Första
    kontrollen, och värden ur kedjans egna listor. Bara id och koder i texten."""
    fel: list[str] = []
    ids = [r["id"] for r in rader]
    if len(ids) != len(set(ids)):
        fel.append("id_dubbla")
    if any(not _RADENS_ID.fullmatch(str(i)) for i in ids):
        fel.append("id_form")
    veckans = [i for i in ids if i.startswith("V")]
    if veckans != [f"V{n:02d}" for n in range(1, 29)]:
        fel.append(f"veckans_arenden:{len(veckans)}_av_28")
    slagen = [r.get("slag") for r in rader if r["id"].startswith("K")]
    for slag in spar.FORSTA_KONTROLLEN:
        if slagen.count(slag) != 1:
            fel.append(f"forsta_kontrollen_saknar_rad:{slag}")
    for slag in slagen:
        if slag not in spar.FORSTA_KONTROLLEN:
            fel.append(f"forsta_kontrollen_okant_slag:{slag}")
    for r in rader:
        v = r["vantat"]
        if not set(v["spar"]) <= set(spar.SPAR):
            fel.append(f"{r['id']}:okant_spar")
        if v["atgard"] not in spar.ATGARDER:
            fel.append(f"{r['id']}:okand_atgard")
        if v["forsta_kontrollen"] is not None and v["forsta_kontrollen"] not in spar.FORSTA_KONTROLLEN:
            fel.append(f"{r['id']}:okand_forsta_kontroll")
        if r["kategori"] not in underlag.KATEGORIER:
            fel.append(f"{r['id']}:okand_kategori")
        slag = r.get("slag")
        if slag in spar.FORSTA_KONTROLLEN:
            # En rad som koden väljer ska väljas för sitt slag. En rad som bara en människa
            # väljer får aldrig väljas av koden.
            valjs_av_kod = slag not in spar.VALJS_AV_MANNISKA
            if (v["forsta_kontrollen"] == slag) != valjs_av_kod:
                fel.append(f"{r['id']}:slagets_rad:{slag}")
            if "las_forst" not in v:
                fel.append(f"{r['id']}:las_forst_saknas")
    return fel


_PLATSHALLARE = re.compile(r"\[[A-Z]+_\d{1,4}\]")
_VERSALORD = re.compile(r"[A-ZÅÄÖÉÜ][\wåäöéü-]*")
_ORD = re.compile(r"[^\W\d_]+")
_MENINGSSLUT = re.compile(r"[.!?:]\s*$")
_CITAT = re.compile(r"[\"”“«»„]")
_TAL = re.compile(r"\d{3,}|\d{1,2}[:.]\d{2}")
#: Radens fält utanför texterna. De bär bara koder: id, kategori, sida, granskarens fasta
#: fält, läget, facit och slaget.
KODFALT: frozenset[str] = frozenset({"id", "kategori", "sida", "rapport", "lage", "vantat", "slag", "backend_pa"})
_KOD = re.compile(r"[A-Za-z0-9_./-]{0,80}")
_RADENS_ID = re.compile(r"[VK]\d{2}")


def radens_text(rad: dict[str, Any], falt: str) -> str:
    if falt == "kontrollfraga":
        return str((rad.get("rapport") or {}).get("kontrollfraga") or "")
    return str(rad.get(falt) or "")


def radens_id(rad: dict[str, Any]) -> str:
    """Radens id som det skrivs ut: bara ett id i facits form, annars ett frågetecken."""
    id_ = str(rad.get("id") or "")
    return id_ if _RADENS_ID.fullmatch(id_) else "?"


def _underlagets_traffar(text: str) -> list[str]:
    return underlag.kontrollera({"steg": text, "vantat": "", "faktiskt": "", "kategori": "oklart"}, kundnamn=[])


def _strangar(varde: Any) -> list[str]:
    """Varje sträng i ett fält, nycklarna i en ordbok medräknade."""
    if isinstance(varde, dict):
        return [s for k, v in varde.items() for s in (*_strangar(k), *_strangar(v))]
    if isinstance(varde, (list, tuple, set, frozenset)):
        return [s for v in varde for s in _strangar(v)]
    return [varde] if isinstance(varde, str) else []


def _ar_kod(text: str) -> bool:
    """En kod: inga mellanslag, ingen adress, inget nummer och inget förnamn."""
    return bool(_KOD.fullmatch(text)) and not _underlagets_traffar(text) and not any(
        o.lower() in underlag._FORNAMN for o in _ORD.findall(text))


def sekretess(rad: dict[str, Any]) -> list[str]:
    """Spår av kunddata i raden, som koder: `underlaget:<träff>` (underlagets egen kontroll),
    `versalord`, `namn`, `siffror`, `citat` och `langd`, var och en med fältets namn, och
    `kod:<fält>` för ett fält utanför texterna som bär något annat än koder.

    Ett ord med versal är appens eller en leverantörs namn, eller ett känt ord först i en
    mening (underlagets ordlista). Ett ord som ser ut som ett namn stoppar var det än står."""
    fel: list[str] = []
    for falt in TEXTFALT:
        text = radens_text(rad, falt)
        if not text:
            continue
        for traff in _underlagets_traffar(text):
            fel.append(f"underlaget:{traff}:{falt}")
        utan = _PLATSHALLARE.sub("x", text)
        for m in _VERSALORD.finditer(utan):
            if m.group() in VERSALORD:
                continue
            fore = utan[:m.start()]
            mitt_i_meningen = fore.strip() and not _MENINGSSLUT.search(fore)
            if mitt_i_meningen or not underlag._kant(m.group().lower()):
                fel.append(f"versalord:{falt}")
                break
        if any(underlag._namnlikt(o.lower()) for o in _ORD.findall(utan)):
            fel.append(f"namn:{falt}")
        if _TAL.search(utan):
            fel.append(f"siffror:{falt}")
        if _CITAT.search(text):
            fel.append(f"citat:{falt}")
        if len(text) > TEXTTAK:
            fel.append(f"langd:{falt}")
    for falt, varde in rad.items():
        if falt in TEXTFALT:
            continue
        if falt not in KODFALT:
            fel.append("kod:okant_falt")
            continue
        if falt == "rapport" and isinstance(varde, dict):
            varde = {k: v for k, v in varde.items() if k != "kontrollfraga"}
        if not all(_ar_kod(s) for s in _strangar(varde)):
            fel.append(f"kod:{falt}")
    return fel


# --- Körningen ------------------------------------------------------------------------------


def _kod(varde: Any) -> str:
    if isinstance(varde, (tuple, list)):
        return ",".join(str(v) for v in varde) or "-"
    return "-" if varde is None else str(varde)


def sammanstall(rader: tuple[dict[str, Any], ...] = FACIT) -> dict[str, Any]:
    """Facits utfall: hur många rader, hur många rätt, vilka rader som föll (bara radens id) och
    om facits form är hel, plus utskriftens rader. Veckorapporten (uppgift 6.6) läser allt utom
    utskriften; `main` skriver ut den."""
    form = formfel(rader)
    problem: list[str] = [f"FORM {f}" for f in form]
    ratt = 0
    fallna: list[str] = []
    for rad in rader:
        id_ = radens_id(rad)
        hemligt = sekretess(rad)
        if hemligt:
            # En rad som bär något annat än koder skrivs aldrig ut med sina värden.
            problem.append(f"SEKRETESS {id_}: {' '.join(hemligt)}")
        utfall = kor_rad(rad)
        fel = jamfor(rad, utfall)
        if not fel and not hemligt:
            ratt += 1
        elif id_ not in fallna:
            fallna.append(id_)
        for f in fel:
            if f == "underlaget":
                problem.append(f"FEL {id_}: underlaget stoppar ({_kod(utfall['underlagets_traffar'])})")
            elif hemligt:
                problem.append(f"FEL {id_}: {f}")
            else:
                problem.append(f"FEL {id_}: {f} väntat {_kod(rad['vantat'][f])}, fick {_kod(utfall[f])}")
    veckans = sum(1 for r in rader if str(r.get("id", "")).startswith("V"))
    return {"rader": len(rader), "ratt": ratt, "veckans": veckans, "forsta": len(rader) - veckans,
            "fel": fallna, "formen_hel": not form, "utskrift": problem}


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description="Kedjans facit (uppgift 6.5).").parse_args(argv)
    utfall = sammanstall(FACIT)
    print(f"kedjans facit: {utfall['ratt']} av {utfall['rader']} rätt ({utfall['veckans']} ur veckan, "
          f"{utfall['forsta']} ur Första kontrollen)")
    for rad_ut in utfall["utskrift"]:
        print("  " + rad_ut)
    return 1 if utfall["utskrift"] else 0


if __name__ == "__main__":
    sys.exit(main())
