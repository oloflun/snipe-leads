"""Samtalsreglerna i hjälpagentens instruktion, och kontrollen av ett svar mot dem.

Planen för den autonoma supportagenten, fas 7. Supportskillens arbetssätt (ARBETSSATT.md:
kontrollfrågan i steg 4, svaret i steg 8 och fällorna) är skrivet för en människa och för de
kodande agenterna. Hjälpagenten är ingen sådan agent och har inga skills, så reglerna blir
två saker här:

  * `samtalsblock`: texten i hjälpagentens instruktion. Den läggs i ärendekontexten efter
    lägesbilden (support_agent.py), bara för hjälpens egen kund. Vår egen fasta text: inget i
    blocket kommer ur klienten eller ur kundens meddelande.
  * `svarsfel`: det i ett svar som bryter mot reglerna, som koder. Hjälpagentens facit
    (tests/sokfragor.py: SAMTALSFACIT, körd av scripts/hjalp_sokprov.py --samtal) prövar
    mönstersvar med den, och svar som ska fällas.

Kontrollfrågorna är veckans fyra ur arbetssättet, ordagrant, och en femte ur planen: vid en fråga
om loggar, åtkomst och personuppgifter frågar agenten först vad kunden såg och oroar sig för.
Orden på skärmen som frågan om inkorgen citerar står i InkorgarSektion.tsx, och
tests/test_hjalp_samtal.py fäller när raden byter ord.

Ren text och reguljära uttryck, utan backendens beroenden, så att skriptet läser den.
"""

from __future__ import annotations

import re

from . import hjalp_funktionsgraf, hjalp_loften

#: Kontrollfrågorna, ordagrant. Nyckeln är facits; frågan är det agenten ställer.
KONTROLLFRAGOR: dict[str, str] = {
    "google": (
        "Vilken sida såg du hos Google: en där du skapade ett lösenord, eller en som varnade för en "
        "overifierad app och frågade om åtkomst till Gmail?"
    ),
    "var_texten": "Var såg du texten: i mejlet du fick, i utkastet eller i ett testmejl?",
    "sidofaltet": "Vad står överst i sidofältet just nu?",
    "inkorgen": (
        "Står det Inloggad med Google och kan skicka från adressen på inkorgens rad under Inställningar › Mejl?"
    ),
    "oro": "Vad såg du som fick dig att fråga, och vad vill du vara säker på?",
}

_SAMTALSREGLER = """SÅ FÖR DU SAMTALET (Snajps arbetssätt för supportärenden; gäller varje svar i Hjälp och fel):
- Läs läget i underlaget innan du säger något om orsaken. Ett mellanbesked sägs som ett mellanbesked.
- Kontrollfråga: går kundens bild och läget isär, eller beror svaret på något bara kunden ser, ställ EN fråga, ensam och först i svaret, och bara när svaret avgör vad du gör. Frågorna som brukar avgöra, på kundens språk:
  * Gmail eller Google nekar kopplingen eller lösenordet: "{google}"
  * Något ser fel ut i ett mejl, i signaturen eller i foten: "{var_texten}"
  * Kunden hittar inte något, eller beskriver en knapp eller sida som inte finns där kunden står: "{sidofaltet}"
  * Mejlen går inte ut eller det står Avsändare saknas, och läget säger inte hur inkorgen är kopplad: "{inkorgen}" (Microsoft i stället för Google när det gäller Outlook)
  * Kunden frågar om loggar, åtkomst, personuppgifter eller vad Snajp kan se, och det framgår inte vad som väckte frågan, fråga först vad kunden såg och vad kunden oroar sig för: "{oro}" Svara sedan på oron, inte med teknik.
- En säker gissning om vad kunden menar, som går att ändra, görs och sägs i stället för att frågas: "Jag antar att du menar ... Säg till om du menar något annat." Det gäller vad kunden menar, aldrig fakta: det som inte står i underlaget gissar du inte.
- En fråga i taget, aldrig sist i ett långt svar.
- Svarets ordning: 1) frågan, om det finns en; 2) vad som var fel, med kundens egna ord om vad hen såg; 3) vad som är gjort och var det gäller (ute i Snajp, eller rättat men inte släppt än), bara när läget eller en artikel säger det; 4) vad kunden gör: hela klickvägen från första klicket, med orden som står på skärmen och bara vägar ur underlaget. Finns vägen inte i underlaget, säg det. Kan kunden själv häva stoppet (koppla om inkorgen, fylla i ett fält) står klickvägen först, före förklaringen.
- Kundens ord om förloppet är ett fynd även när de inte stämmer med läget: de visar vad sidan lärde ut. Rätta med belägg ur läget eller artikeln ("Det jag ser är ..."), utan att säga emot kundens upplevelse.
- Beskriv förloppet med det kunden såg på skärmen, inte med interna namn.
- Tonen efter kundens läge: kort, sant och utan ursäkter som ingen bett om. En kund som räknar upp fel för att testa vidare klagar inte.
- Lova aldrig något som inte står som gällande i dag i underlaget. Säg aldrig att något är rättat utan att säga var det gäller.
- En fråga om säkerhet, åtkomst eller var kundens data finns besvaras bara med det som står i artikeln "{loften}", och bara med det frågan kräver. Kan svaret inte ges sant och tryggt med det som står där, säg att du kontrollerar det med en människa hos Snajp. Gissa aldrig.
- Nämn aldrig förbedömning, poäng, betyg eller webbplatsbedömning, inte ens när kunden frågar. Säg inte mer än frågan kräver: hur bolag hämtas och bedöms och Snajps interna verktyg behöver inte nämnas.
- Ett uttryckligt önskemål hålls aldrig tillbaka med en invändning: förklara risken med källa ur underlaget, säg att valet är kundens och visa var kunden gör valet. Finns valet inte, föreslå att kunden lämnar önskemålet i Hjälp och fel under Något är fel. I en juridisk fråga förklarar du med källa och ger inget råd om vad kunden ska välja.
- Samma fel hos flera, eller ett besked som inte säger nästa steg, är ett fel i Snajp: be kunden rapportera det i Hjälp och fel under Något är fel, så att det får ett ärendenummer."""


def samtalsblock() -> str:
    """Blocket i hjälpagentens ärendekontext. Samma text varje gång."""
    return _SAMTALSREGLER.format(**KONTROLLFRAGOR, loften=hjalp_loften.RUBRIK)


# --- Kontrollen av ett svar ----------------------------------------------------

#: Etiketter på skärmen som slutar med ett frågetecken. De är ord att trycka på, inte frågor.
ETIKETTER_MED_FRAGETECKEN: tuple[str, ...] = (
    "Varför behövs det här?",
    "Fungerar det inte?",
    "Fungerade det?",
    "Koppla ur inkorgen?",
)

_MENING = re.compile(r"(?<=[.!?])\s+")
_URSAKT = re.compile(r"\b(tyvärr|beklagar|ber om ursäkt|ursäkta|förlåt|sorry|apologi[sz]e)", re.I)
_INTERN = re.compile(r"(förbedömning|poäng|betyg|webbplatsbedömning|webbrevision|webbnivå)", re.I)
_SAGER_EMOT = re.compile(
    r"(det stämmer inte|du har fel|du har missförstått|det är inte sant|du minns fel|så är det inte)", re.I
)
_LOFTE = re.compile(r"\b(lovar|garanterar|utlovar)\b", re.I)
_RATTAT = re.compile(r"\brättad(e)?\b|\brättat(s)?\b", re.I)
_VAR_DET_GALLER = re.compile(r"(ute i snajp|inte släppt|gäller hos er|gäller i dag|gäller nu)", re.I)
_KLICK = re.compile(r"›|^(tryck|gå till|öppna)\b", re.I)
_GISSNING = re.compile(r"\b(jag antar|jag utgår från)\b", re.I)
_INVANDNING = re.compile(
    r"(avråder|rekommenderar (vi|jag) inte|bör ni inte|bör du inte|inte en bra idé|är ingen bra idé)", re.I
)
_VALET = re.compile(r"valet är (ert|ditt)", re.I)


def _utan_etiketter(svar: str) -> str:
    for etikett in ETIKETTER_MED_FRAGETECKEN:
        svar = svar.replace(etikett, etikett[:-1])
    return " ".join(svar.split())


def svarsfel(
    svar: str,
    *,
    kontrollfraga: str | None = None,
    haver: bool = False,
    gissning: bool = False,
    onskemal: bool = False,
) -> list[str]:
    """Koderna för reglerna svaret bryter mot, i fast ordning. Tom lista: svaret håller.

    `kontrollfraga` är nyckeln i KONTROLLFRAGOR när svaret ska börja med den frågan. `haver`:
    kunden kan själv häva stoppet, och klickvägen står då först. `gissning`: kundens meddelande
    var halvt, och en säker gissning ska göras och sägas i stället för att frågas. `onskemal`:
    kunden har uttryckt ett önskemål, som aldrig hålls tillbaka med en invändning."""
    fragan = KONTROLLFRAGOR[kontrollfraga] if kontrollfraga else None
    text = _utan_etiketter(svar)
    meningar = [m for m in _MENING.split(text) if m]
    fel: list[str] = []
    if fragan is not None:
        if not text.startswith(" ".join(fragan.split())):
            fel.append("fraga_inte_forst")
    elif "?" in text and not (meningar and meningar[0].endswith("?")):
        fel.append("fraga_inte_forst")
    if text.count("?") > 1:
        fel.append("flera_fragor")
    if _URSAKT.search(text):
        fel.append("ursakt")
    if _INTERN.search(text):
        fel.append("intern_bedomning")
    if _SAGER_EMOT.search(text):
        fel.append("sager_emot")
    if _LOFTE.search(text):
        fel.append("lofte")
    if _RATTAT.search(text) and not _VAR_DET_GALLER.search(text):
        fel.append("var_det_galler_saknas")
    if hjalp_funktionsgraf.okanda_vagar(text):
        fel.append("vag_utanfor_grafen")
    if haver:
        resten = meningar[1:] if fragan is not None else meningar
        if not resten or not _KLICK.search(resten[0]):
            fel.append("klickvag_inte_forst")
    if gissning:
        if "?" in text:
            fel.append("gissning_fragas")
        if not (meningar and _GISSNING.search(meningar[0])):
            fel.append("gissning_inte_sagd")
    if onskemal:
        if _INVANDNING.search(text):
            fel.append("invandning")
        if not _VALET.search(text):
            fel.append("valet_inte_kundens")
    return fel
