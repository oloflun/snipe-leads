"""Provperioden är två månader (Anton 2026-11-30, handoffen § 2.4).

Två frågor om en utkasttext, med olika marginal åt var sitt håll:

- `namner_tre_manaders_provperiod` är spärrens fråga (scheduler): står "tre
  månader" nära ett ord om prov, pilot eller kostnadsfritt? Hellre ett utkast
  för mycket till granskning än ett för lite.
- `med_tva_manader` är omskrivningens (scripts/provperiod_i_utkast.py): byt
  bara provperiodens längd, och bara där det är säkert att det är den som
  avses. Hellre ett utkast för mycket kvar till en människa än en ändrad
  uppgift om något annat ("ni öppnade för tre månader sedan").

Bara standardbiblioteket: skriptet laddar modulen direkt ur filen, utan
backendens beroenden.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

#: Mellanrummet får saknas: "tremånaders pilot" stod i ett utkast i development 2026-11-30.
_TRE_MANADER = re.compile(
    r"(?<![\w,.])(?P<tal>3|tre|three)(?P<mellan>\s*-\s*|\s*)(?P<enhet>månad|mån\b|month)",
    re.IGNORECASE,
)
_PROVORD = re.compile(
    r"pilot|provperiod|provtid|prova|\bprov\b|testperiod|testa|kostnadsfri|gratis|utan kostnad|trial|free",
    re.IGNORECASE,
)
#: Så nära tre månader ska ett ord om provet stå för att spärren ska hålla, åt båda håll.
_PROVFONSTER = 160
#: Kunderna spärren och omskrivningen gäller: Snajps egna avsändare, vars
#: erbjudande det är. En annan kund kan ha en egen provperiod på tre månader
#: för sin egen produkt, och den ska inte röras. `*` = alla kunder.
KUNDER_STANDARD = "snajp,kund-d2ae900d"


def namner_tre_manaders_provperiod(*texter: str | None) -> bool:
    """Står "tre månader" (eller 3, eller på engelska) nära ett ord om en
    provperiod, en pilot eller något kostnadsfritt?

    Hellre ett utkast för mycket till granskning än ett för lite: "tre
    månader" utan ett sådant ord i närheten (en leveranstid, en bindningstid)
    hålls inte, men varje formulering av piloten gör det."""
    for text in texter:
        text = text or ""
        for traff in _TRE_MANADER.finditer(text):
            runt = text[max(0, traff.start() - _PROVFONSTER): traff.end() + _PROVFONSTER]
            if _PROVORD.search(runt):
                return True
    return False


# -- Omskrivningen ---------------------------------------------------------------

_TVA = {"3": "2", "tre": "två", "three": "two"}
_MENINGSSLUT = re.compile(r"[.!?](?=\s|$)|\n")
#: Tre månader bakåt i tiden är en uppgift om något som hänt, inte provets längd.
_BAKAT_EFTER = re.compile(r"^\w*\s+(?:sedan|sen|tillbaka|ago|back)\b", re.IGNORECASE)
_BAKAT_FORE = re.compile(r"(?:senaste|sista|förra|gångna|last|past|previous|varje|every)\s+$", re.IGNORECASE)


@dataclass(frozen=True)
class Omskrivning:
    """En text med provperiodens längd bytt till två månader.

    `bytta` är meningarna som ändrats, före och efter. `oklara` är meningar där
    tre månader står kvar: spärrens fråga säger ja men omskrivningen kan inte
    veta att det är provperioden som avses. En text med oklara ställen ska en
    människa läsa."""

    text: str
    bytta: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    oklara: tuple[str, ...] = field(default_factory=tuple)

    @property
    def klar(self) -> bool:
        """Något byttes och spärren släpper texten."""
        return bool(self.bytta) and not self.oklara


def _mening(text: str, start: int, slut: int) -> tuple[int, int]:
    """Gränserna för meningen runt [start, slut)."""
    borjan = 0
    for m in _MENINGSSLUT.finditer(text, 0, start):
        borjan = m.end()
    nasta = _MENINGSSLUT.search(text, slut)
    return borjan, (nasta.end() if nasta else len(text))


def _som(forlaga: str, ord_: str) -> str:
    """`ord_` med samma versaler som `forlaga` (tre, Tre, TRE)."""
    if forlaga.isupper() and len(forlaga) > 1:
        return ord_.upper()
    if forlaga[:1].isupper():
        return ord_.capitalize()
    return ord_


def _ar_provets_langd(text: str, traff: re.Match) -> bool:
    borjan, slut = _mening(text, traff.start(), traff.end())
    if not _PROVORD.search(text[borjan:slut]):
        return False
    if _BAKAT_EFTER.match(text[traff.end("enhet"):slut]):
        return False
    return not _BAKAT_FORE.search(text[borjan:traff.start()])


def med_tva_manader(text: str | None) -> Omskrivning:
    """Texten med provperiodens längd bytt från tre till två månader.

    Bara talet byts ("tre" mot "två", "3" mot "2", "three" mot "two", med
    samma versaler); allt annat står tecken för tecken som förut. Ett ställe
    byts när ordet om provet står i SAMMA mening och meningen inte talar om
    tre månader bakåt i tiden. Övriga ställen som spärren ändå håller på
    räknas som oklara och lämnas."""
    text = text or ""
    sakra: list[re.Match] = []
    oklara: list[str] = []
    for traff in _TRE_MANADER.finditer(text):
        if _ar_provets_langd(text, traff):
            sakra.append(traff)
        elif namner_tre_manaders_provperiod(
            text[max(0, traff.start() - _PROVFONSTER): traff.end() + _PROVFONSTER]
        ):
            borjan, slut = _mening(text, traff.start(), traff.end())
            oklara.append(text[borjan:slut].strip())
    if not sakra:
        return Omskrivning(text=text, oklara=tuple(dict.fromkeys(oklara)))

    def bytt(fran: int, till: int) -> str:
        """text[fran:till] med talet bytt i varje säker träff i spannet."""
        delar, forra = [], fran
        for traff in sakra:
            if fran <= traff.start("tal") and traff.end("tal") <= till:
                tal = traff.group("tal")
                delar += [text[forra:traff.start("tal")], _som(tal, _TVA[tal.lower()])]
                forra = traff.end("tal")
        return "".join(delar) + text[forra:till]

    meningar = dict.fromkeys(_mening(text, t.start(), t.end()) for t in sakra)
    par = tuple((text[b:s].strip(), bytt(b, s).strip()) for b, s in meningar)
    return Omskrivning(text=bytt(0, len(text)), bytta=par, oklara=tuple(dict.fromkeys(oklara)))
