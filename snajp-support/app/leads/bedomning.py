"""Bedömningen av ett researchat bolag — räknad i KOD ur modellens utslag.

## Varför modellen inte får avgöra själv

Uppmätt 2026-09-29 hos Alunix: modellens fria `qualified` fällde en
tvåmansbyrå för "Juristbyråer är inte en del av målgruppen" — ett skäl som
inte stod någonstans i kundens profil. Modellen får därför bara ge ett utslag
PER kriterium i Iris-profilen (ja/nej/okänt, med belägg), och koden här
avgör nivå, poäng och kvalificering (INV-LEADS-PROFIL-001).

## Varför ett utslag utan verifierat belägg blir "okänt"

Ett ja eller nej ska gå att peka på: ett ordagrant citat ur det skrapade
materialet eller ur de mätta webbsignalerna. Ett citat som inte finns där är
en gissning, och en gissning får varken fälla eller lyfta ett bolag.

## Varför motiveringen aldrig kan bli tom

Den är det kunden köper (INV-LEADS-SCORE-001). Tom modellmotivering → koden
skriver den ur utslagen.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from .geo import _prefix_ur_postnr, malomradets_serier
from .malgruppsgrind import flaggtext
from .profil import KOMMUNER, PRODUKTMATCH, produktmatch_text
from .scoring import MISS, OKAND, TRAFF
from .webbrevision import webbniva

UTSLAG = {"ja": TRAFF, "nej": MISS, "okänt": OKAND, "okant": OKAND}
_VARDE = {TRAFF: 1.0, OKAND: 0.5, MISS: 0.0}

#: Poängtak för ett fällt bolag — samma tanke som kvalificeringsgrindens
#: TAK_ICP_FIT: modellens övriga bedömning kan vara riktig, men ett fällt
#: bolag ska aldrig sorteras över ett som kvalificerar.
TAK_FALLD = 30
#: Lägsta poäng för A-nivå (alla måste-kriterier ja krävs dessutom).
A_GRANS = 70

#: "uppfyller inte", "inte uppfyller", "uppfylls inte", "does not meet".
_SAGER_NEJ = re.compile(
    r"\buppfyll\w*\s+(?:\w+\s+){0,2}?inte\b|\binte\s+(?:\w+\s+){0,2}?uppfyll|"
    r"\b(?:does|do)\s+not\s+(?:meet|fulfil|satisfy)",
    re.IGNORECASE,
)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").casefold()).strip(" .\"'”“")


def verifierade_belagg(belagg: object, korpus: str) -> list[dict[str, str]]:
    """Beläggen vars citat faktiskt står i materialet (normaliserat)."""
    k = _norm(korpus)
    ut: list[dict[str, str]] = []
    for b in belagg if isinstance(belagg, list) else []:
        if not isinstance(b, dict):
            continue
        citat = str(b.get("citat") or "").strip()
        if len(_norm(citat)) >= 4 and _norm(citat) in k:
            ut.append({"url": str(b.get("url") or "")[:500], "citat": citat[:300]})
    return ut


#: Riktningen på ett webbkriterium. "Företag med gamla hemsidor" vill ha en
#: dålig sajt; "har en modern webbshop" en bra. Okänd riktning = koden avgör
#: inte, modellens citerade utslag gäller som förut.
_VILL_HA_DALIG = re.compile(
    r"gaml|föråldr|dålig|långsam|omodern|utan |ingen |saknar|äldre|old|outdated|slow|poor|bad", re.I
)
_INGEN_SAJT_INGAR = re.compile(r"(ingen|utan|saknar)\s+(hem)?sid|(ingen|utan|saknar)\s+webb|no\s+website", re.I)
_VILL_HA_BRA = re.compile(r"modern|snabb|ny |nya |professionell|fast|new ", re.I)


def webbutslag(kriterium: str, rev: dict[str, Any] | None, *, utan_webbplats: bool = False) -> tuple[str, str] | None:
    """(utfall, motivering) för ett webbkriterium ur webbrevisionen, eller
    None när koden inte kan avgöra (ingen revision eller okänd riktning).

    Avgörs i kod för att samma citat inte ska kunna styrka båda hållen: före
    2026-10-05 räckte raden "Ingen webbplats hittades" som belägg både för ja
    (100 poäng) och nej (fälld)."""
    if not rev or (rev.get("modernitet") is None and not rev.get("saknas") and not rev.get("svarar_inte")
                   and not rev.get("platshallare")):
        return None
    if _VILL_HA_DALIG.search(kriterium):
        vill_dalig = True
    elif _VILL_HA_BRA.search(kriterium):
        vill_dalig = False
    else:
        return None
    if rev.get("saknas"):
        # Profilens utan_webbplats, eller kriteriet självt ("gammal eller
        # ingen hemsida"), avgör i kod. Förut var det en mening i prompten
        # som låg inuti det opålitliga omslaget och därför kunde ignoreras.
        if vill_dalig and (utan_webbplats or _INGEN_SAJT_INGAR.search(kriterium)):
            return TRAFF, "Bolaget saknar webbplats, och kundens målgrupp tar med bolag utan sajt."
        return MISS, "Bolaget saknar webbplats."
    if rev.get("svarar_inte") and rev.get("modernitet") is None:
        # Vicht (facit 2026-10-04): en sajt som inte svarar är en dålig sajt.
        return (TRAFF if vill_dalig else MISS), "Webbplatsen svarade inte när den mättes."
    if rev.get("platshallare") and rev.get("modernitet") is None:
        return (TRAFF if vill_dalig else MISS), f"Webbplatsen är ingen riktig sajt ({rev['platshallare']})."
    # Fyra nivåer och inget gränsfall (Antons facit 2026-10-08). Gränserna
    # bor i webbrevision.webbniva och ingen annanstans.
    niva = webbniva(rev)
    m = int(rev["modernitet"])
    brister = "; ".join(rev.get("brister") or [])
    if niva == "okand":
        return OKAND, f"Startsidan skymdes av en ruta och kunde inte bedömas (modernitet {m} av 10)."
    if niva in ("akut", "dalig"):
        text = f"Startsidan bedöms som föråldrad (modernitet {m} av 10)." + (f" Brister: {brister}." if brister else "")
        if rev.get("katalog"):
            text = "Bolagets enda webbnärvaro är en katalogsida. " + text
    else:
        text = f"Startsidan bedöms som modern och professionell (modernitet {m} av 10)."
    return (TRAFF if (niva in ("akut", "dalig")) == vill_dalig else MISS), text


def _rad(nyckel: str, etikett: str, vikt: int, utfall: str, motivering: str, *, hart: bool,
         belagg: list[dict[str, str]] | None = None) -> dict[str, Any]:
    return {
        "nyckel": nyckel,
        "etikett": etikett,
        "vikt": vikt,
        "utfall": utfall,
        "motivering": motivering,
        "hart": hart,
        "belagg": belagg or [],
    }


def _ort_rad(profil: dict[str, Any], fynd: dict[str, Any], kand: dict[str, Any]) -> dict[str, Any] | None:
    kommuner = profil.get("kommuner") or []
    if not kommuner and not profil.get("omraden"):
        return None
    postnr = fynd.get("postnummer") or kand.get("postnr")
    ort = str(fynd.get("ort") or kand.get("ort") or "").strip()
    valda = [KOMMUNER[k.casefold()] for k in kommuner if k.casefold() in KOMMUNER]
    prefix = _prefix_ur_postnr(postnr)
    # Områden utan kända postnummer (Luleå, "Resten av Norrland") följer med
    # i etiketten, och ett postnummer utanför de kända kommunerna är då
    # OKÄNT, inte en miss: det kan ligga i ett av dem (forfilter.py, samma
    # vakt; development 2026-10-08).
    omraden = [o for o in profil.get("omraden") or [] if o]
    etikett = "Ligger i " + " eller ".join([*kommuner, *omraden])
    if prefix is not None:
        serier = malomradets_serier(valda, omraden)
        if serier is None:
            # Ett område utan kända postnummer: inne i de kända är en träff,
            # utanför dem okänt (det kan ligga i det oöversatta området).
            if any(k.innehaller_prefix(prefix) for k in valda):
                return _rad("ort", etikett, 2, TRAFF, f"Postnummer {postnr} ligger i målområdet.", hart=True)
            return _rad("ort", etikett, 2, OKAND,
                        f"Om postnummer {postnr} ligger i {', '.join(omraden)} kunde inte avgöras.", hart=True)
        inne = any(lag <= prefix <= hog for lag, hog in serier)
        return _rad("ort", etikett, 2, TRAFF if inne else MISS,
                    f"Postnummer {postnr} {'ligger' if inne else 'ligger inte'} i målområdet.", hart=True)
    if ort:
        if ort.casefold() in {k.namn.casefold() for k in valda}:
            return _rad("ort", etikett, 2, TRAFF, f"Orten {ort} ligger i målområdet.", hart=True)
        if any(ort.casefold() == o.casefold() for o in omraden):
            return _rad("ort", etikett, 2, TRAFF, f"Orten {ort} ligger i målområdet.", hart=True)
        if ort.casefold() in KOMMUNER and not omraden:
            return _rad("ort", etikett, 2, MISS, f"Orten {ort} ligger utanför målområdet.", hart=True)
        # En ort vi inte känner igen fäller inte: stadsdelar heter annat än
        # kommunen (Västra Frölunda är Göteborg).
        return _rad("ort", etikett, 2, OKAND, f"Orten {ort} kunde inte knytas till en kommun.", hart=True)
    return _rad("ort", etikett, 2, OKAND, "Adressen framgick inte av källmaterialet.", hart=True)


def _storlek_rad(profil: dict[str, Any], fynd: dict[str, Any], kand: dict[str, Any],
                 rev: dict[str, Any] | None = None) -> dict[str, Any] | None:
    lo, hi = profil.get("anstallda_min"), profil.get("anstallda_max")
    if lo is None and hi is None:
        return None
    etikett = f"Storlek {lo if lo is not None else '—'}–{hi if hi is not None else '—'} anställda"
    if hi is not None and (rev or {}).get("internationell"):
        # Ostia (Antons granskning 2026-10-04): den svenska enheten har en
        # anställd i registret, men bolaget är internationellt. Ett tak på
        # antalet anställda betyder att kunden söker små, lokala bolag.
        return _rad("storlek", etikett, 1, MISS,
                    "Webbplatsen visar en internationell verksamhet; den svenska enhetens "
                    "anställda speglar inte bolagets storlek.", hart=True)
    antal = fynd.get("antal_anstallda")
    # Prospektradens tal kommer ur registret: en sökträffs påstådda storlek
    # följer aldrig med till raden (api/leads.py, _skapa_prospekt_ur_kandidat).
    kalla = "källmaterialet"
    if antal is None:
        antal = kand.get("anstallda")
        kalla = "registret"
    try:
        antal = int(antal) if antal is not None and not isinstance(antal, bool) else None
    except (TypeError, ValueError):
        antal = None
    if antal is None:
        return _rad("storlek", etikett, 1, OKAND, "Antalet anställda framgick inte.", hart=True)
    inne = (lo is None or antal >= lo) and (hi is None or antal <= hi)
    return _rad("storlek", etikett, 1, TRAFF if inne else MISS,
                f"{antal} anställda enligt {kalla}.", hart=True)


def _produktmatch_rad(profil: dict[str, Any], b: dict[str, Any], korpus: str,
                      kriterierader: list[dict[str, Any]], produkt_vald: bool | None) -> dict[str, Any]:
    """Kan bolaget köpa det kunden säljer? Bara ett belagt ja räcker.

    Sebbes krav 2026-10-06: ett lead som kunden inte kan sälja sin produkt
    till är inget lead. Okänt är här inte neutralt. Förut blev ett bolag en B
    när profilen saknade kriterier och modellen inte kunde visa någonting,
    och ett bolag där researchen svarat "ingen av kundens produkter passar"
    levererades ändå.

    `produkt_vald`: None när kunden saknar produktlista, annars om researchen
    valde en av produkterna. Ett webbkriterium som koden avgjort som träff
    räknar som belägg: profilens webbkriterier ÄR kundens egen beskrivning av
    vem som behöver produkten ("företag med gamla hemsidor" hos en webbyrå),
    och betyget är mätt."""
    etikett = produktmatch_text(profil)
    if profil.get("malgruppsgrind"):
        return _behovstyp_rad(etikett, b, korpus)
    if produkt_vald is False:
        return _rad(PRODUKTMATCH, etikett, 3, MISS, "Ingen av kundens produkter passar bolaget.", hart=True)
    utfall = UTSLAG.get(str(b.get("utslag") or "").casefold(), OKAND)
    belagg = verifierade_belagg(b.get("belagg"), korpus)
    resonemang = str(b.get("resonemang") or "").strip()
    if utfall == TRAFF and belagg:
        return _rad(PRODUKTMATCH, etikett, 3, TRAFF, resonemang or "Källmaterialet visar behovet.",
                    hart=True, belagg=belagg)
    webbtraff = next((r for r in kriterierader if r["hart"] and r["utfall"] == TRAFF and r.get("webbkod")), None)
    if webbtraff:
        return _rad(PRODUKTMATCH, etikett, 3, TRAFF, f"{webbtraff['etikett']}: {webbtraff['motivering']}",
                    hart=True, belagg=webbtraff["belagg"])
    if utfall == MISS and belagg:
        motivering = resonemang or "Källmaterialet visar att bolaget inte behöver produkten."
    elif utfall == TRAFF:
        motivering = "Behovet påstods men kunde inte beläggas med ett citat ur källmaterialet."
    else:
        motivering = "Källmaterialet visar inget behov av det kunden säljer."
    return _rad(PRODUKTMATCH, etikett, 3, MISS, motivering, hart=True, belagg=belagg)


def _kortnamn(produkt: str) -> str:
    return produkt.split(",")[0].split("(")[0].strip().casefold()


def bunden_produkt(k: dict[str, Any], produkter: Sequence[str]) -> str | None:
    """Produkten ett kriterium är bundet till ("… för Supportagenten"), eller
    None när kriteriet gäller alla produkter."""
    text = str(k.get("text") or "").casefold()
    for p in produkter:
        kort = _kortnamn(p)
        if kort and re.search(rf"\bför\s+{re.escape(kort)}\b", text):
            return p
    return None


def bunden_till_annan_produkt(k: dict[str, Any], produkt: str | None, produkter: Sequence[str]) -> str | None:
    """Kriteriets produkt när den är en annan än den researchen valde. None
    när kriteriet gäller alla produkter, gäller den valda, eller när ingen
    produkt är vald."""
    if not produkt or len(produkter) < 2:
        return None
    bunden = bunden_produkt(k, produkter)
    return bunden if bunden and _kortnamn(bunden) != _kortnamn(produkt) else None


def produkt_ur_kriterierna(
    profil: dict[str, Any], fynd: dict[str, Any], produkter: Sequence[str], korpus: str
) -> str | None:
    """Produkten vars bundna kriterium bolaget uppfyller med belagt citat, när
    researchen inte valde någon produkt själv. Snajps omkörning 2026-10-12:
    Fiskebäck fick "säljer till andra företag (B2B) för Iris" som träff med
    citat, men produkt null, och föll på produktmatchningen."""
    utslag = {str(b.get("kriterie_id")): b for b in fynd.get("bedomningar") or [] if isinstance(b, dict)}
    for k in profil.get("kriterier") or []:
        p = bunden_produkt(k, produkter)
        b = utslag.get(str(k.get("id")), {})
        if p and str(b.get("utslag") or "").casefold() == "ja" and verifierade_belagg(b.get("belagg"), korpus):
            return p
    return None


#: Behovstyperna under målgruppsgrinden (Sebbe 2026-12-15) och hur de skrivs.
BEHOVSTYPER = {"forsaljning": "Försäljning", "kundhantering": "Kundhantering"}
INGEN_BEHOVSSIGNAL = "ingen behovssignal"

# Hur modellen faktiskt skriver behovstypen. Första hela körningen med grinden
# (development 2026-12-15) fällde 17 av 29 bolag med ett belagt "ja" på kp för
# att typen inte stod exakt "forsaljning": den kom som "försäljning", med andra
# ord eller inte alls. Typen läses därför tåligt, och saknas den härleds den ur
# modellens egen mening och citaten. Hittas ingen typ fälls bolaget som förut.
_TYPORD = (
    ("kundhantering", ("kundhanter", "kundtjanst", "kundservice", "kundsupport", "support", "arende", "bokning",
                       "bestallning", "hyresgast", "medlem", "aterkommande kundkontakt")),
    ("forsaljning", ("forsalj", "salj", "kundtillvaxt", "nya kunder", "nya uppdrag", "skaffa kunder",
                     "skaffa nya", "nykund", "offert", "uppdrag")),
)


def _utan_accent(text: str) -> str:
    return (text or "").casefold().translate(str.maketrans("åäöéü", "aaoeu"))


def behovstyp_ur(b: dict[str, Any]) -> str | None:
    """Behovstypen i modellens utslag för kp, eller None. Först fältet (under
    de namn modellen använt), sedan modellens mening och citaten."""
    falt = _utan_accent(str(b.get("behov_typ") or b.get("behovstyp") or b.get("behov") or "").strip())
    falt = falt.replace("-", "").replace("_", "").replace(" ", "")
    if falt in BEHOVSTYPER:
        return falt
    for typ, ord_ in _TYPORD:
        if falt and any(o.replace(" ", "") in falt for o in ord_):
            return typ
    citat = " ".join(str((x or {}).get("citat") or "") for x in (b.get("belagg") or []) if isinstance(x, dict))
    text = _utan_accent(f"{b.get('resonemang') or ''} {citat}")
    for typ, ord_ in _TYPORD:
        if any(o in text for o in ord_):
            return typ
    return None


def _behovstyp_rad(etikett: str, b: dict[str, Any], korpus: str) -> dict[str, Any]:
    """kp under målgruppsgrinden: ett belagt ja OCH en behovstyp, annars "ingen
    behovssignal". Produktvalet fäller inte här (behovet avgör, som behovskravet)."""
    typ = behovstyp_ur(b) or ""
    utfall = UTSLAG.get(str(b.get("utslag") or "").casefold(), OKAND)
    belagg = verifierade_belagg(b.get("belagg"), korpus)
    resonemang = str(b.get("resonemang") or "").strip()
    if utfall == TRAFF and belagg and typ in BEHOVSTYPER:
        rad = _rad(PRODUKTMATCH, etikett, 3, TRAFF, resonemang or f"{BEHOVSTYPER[typ]}.", hart=True, belagg=belagg)
        rad["behov_typ"] = typ
        return rad
    if utfall == TRAFF and not belagg:
        skal = f"{INGEN_BEHOVSSIGNAL}: signalen kunde inte beläggas med ett citat ur källmaterialet"
    elif utfall == TRAFF:
        skal = f"{INGEN_BEHOVSSIGNAL}: behovet angavs inte som försäljning eller kundhantering"
    elif utfall == MISS and belagg and resonemang:
        skal = f"{INGEN_BEHOVSSIGNAL}: {resonemang}"
    else:
        skal = f"{INGEN_BEHOVSSIGNAL} i källmaterialet"
    return _rad(PRODUKTMATCH, etikett, 3, MISS, skal, hart=True, belagg=belagg)


def _forsta_mening(text: str) -> str:
    m = re.match(r"(.+?[.!?])(\s|$)", (text or "").strip())
    return (m.group(1) if m else (text or "").strip())[:240]


def _kort_kalla(url: str) -> str:
    m = re.match(r"https?://(?:www\.)?([^/?#]+)(/[^?#]*)?", url or "")
    if not m:
        return url or "källmaterialet"
    vag = (m.group(2) or "").rstrip("/")
    return m.group(1) + (vag if vag and len(vag) <= 40 else "")


def behovsmotivering(kp: dict[str, Any]) -> str | None:
    """Motiveringen under målgruppsgrinden, skriven i KOD ur kp-raden: behovet,
    signalen (ordagrant citat) och källan. None när den inte går att skriva, och
    då kvalificeras bolaget inte (D i Sebbes beställning 2026-12-15)."""
    typ = kp.get("behov_typ")
    belagg = (kp.get("belagg") or [None])[0]
    if kp.get("utfall") != TRAFF or typ not in BEHOVSTYPER or not belagg:
        return None
    citat = str(belagg.get("citat") or "").strip().strip("\"”“")
    skal = _forsta_mening(str(kp.get("motivering") or ""))
    rad = f"{BEHOVSTYPER[typ]}: {skal}" if skal and skal.casefold() != BEHOVSTYPER[typ].casefold() + "." else BEHOVSTYPER[typ] + "."
    if not rad.endswith((".", "!", "?")):
        rad += "."
    return f"{rad} Signal: ”{citat[:200]}” ({_kort_kalla(str(belagg.get('url') or ''))})."


def bedom(
    profil: dict[str, Any],
    fynd: dict[str, Any],
    *,
    korpus: str,
    kandidat: dict[str, Any] | None = None,
    webbrevision: dict[str, Any] | None = None,
    har_underlag: bool = True,
    produkt_vald: bool | None = None,
    produkt: str | None = None,
    produkter: Sequence[str] = (),
    malgrupp: Any = None,
) -> dict[str, Any]:
    """Modellens utslag + hårda fakta → nivå, poäng, rader och motivering.

    `produkt`/`produkter`: den produkt researchen valde och kundens produkt-
    lista. Ett kriterium bundet till en annan produkt ("… för Supportagenten")
    gäller inte det här leadet (Snajps omkörning 2026-10-12: profilen
    kompilerades till tre produktbundna måste-kriterier, och ett byggbolag
    skulle då både sälja B2B för Iris, ha privatkunder för Supportagenten
    och samla kvitton för Kvittohanteraren).

    `korpus` = skrapat material + mätta webbsignaler; beläggen verifieras mot
    den. Returnerar fälten som sparas på prospektraden plus de bakåt-
    kompatibla `qualified`/`icp_fit`/`disqualifiers` som resten av kedjan
    (eskalering, utkastgrind) redan läser.

    `har_underlag=False`: inget källmaterial gick att hämta. Bolaget bedöms
    då inte alls: nivå C med skälet utskrivet, oavsett vad modellen svarade.
    Provkörningen 2026-10-05 gav poäng 100 och nivå A till tre påhittade bolag
    med motiveringen "det finns inget källmaterial"."""
    kand = kandidat or {}
    # Målgruppsgrinden (leads/malgruppsgrind.py) är profilens hårda uteslutning,
    # avgjord i kod på registerdata: ett fällt bolag bedöms inte vidare.
    if malgrupp is not None and malgrupp.fallt:
        skal = malgrupp.text() or "Målgrupp: utesluten."
        return {
            "niva": "C",
            "score_total": 0,
            "score_breakdown": [_rad("malgrupp", "Målgrupp", 1, MISS, skal, hart=True)],
            "motivering": skal,
            "qualified": False,
            "icp_fit": 0.0,
            "disqualifiers": [skal],
        }
    if not har_underlag:
        skal = "Inget källmaterial: bolagets sidor gick inte att hämta, så bolaget kunde inte bedömas."
        return {
            "niva": "C",
            "score_total": 0,
            "score_breakdown": [_rad("underlag", "Källmaterial", 1, MISS, skal, hart=True)],
            "motivering": skal,
            "qualified": False,
            "icp_fit": 0.0,
            "disqualifiers": [skal],
        }
    utslag_per_id: dict[str, dict[str, Any]] = {}
    for b in fynd.get("bedomningar") or []:
        if isinstance(b, dict) and b.get("kriterie_id"):
            utslag_per_id[str(b["kriterie_id"])] = b

    rader: list[dict[str, Any]] = []
    fallt: list[str] = []

    for rad in (_ort_rad(profil, fynd, kand), _storlek_rad(profil, fynd, kand, webbrevision)):
        if rad:
            rader.append(rad)
            if rad["utfall"] == MISS:
                fallt.append(f"{rad['etikett']}: {rad['motivering']}")

    for k in profil.get("kriterier") or []:
        b = utslag_per_id.get(k["id"], {})
        annan = bunden_till_annan_produkt(k, produkt, produkter)
        if annan:
            rader.append(_rad(k["id"], k["text"], 0, OKAND,
                              f"Gäller {annan}, inte {produkt} som mejlet handlar om.", hart=False))
            continue
        kod = (
            webbutslag(k["text"], webbrevision, utan_webbplats=bool(profil.get("utan_webbplats")))
            if k.get("belagg") == "webbsignal" else None
        )
        if kod:
            utfall, motivering = kod
            belagg = [{"url": str(kand.get("website") or ""), "citat": r} for r in (webbrevision or {}).get("rader") or []][:3]
            rader.append({**_rad(k["id"], k["text"], k["vikt"], utfall, motivering, hart=k["krav"] == "maste",
                                 belagg=belagg), "webbkod": True})
            if utfall == MISS:
                fallt.append(f"{k['text']}: {motivering}")
            continue
        utfall = UTSLAG.get(str(b.get("utslag") or "").casefold(), OKAND)
        belagg = verifierade_belagg(b.get("belagg"), korpus)
        if utfall != OKAND and not belagg:
            utfall = OKAND
            motivering = (str(b.get("resonemang") or "").strip() + " (Belägget kunde inte verifieras.)").strip()
        else:
            motivering = str(b.get("resonemang") or "").strip() or "Inget underlag i källmaterialet."
        rader.append(_rad(k["id"], k["text"], k["vikt"], utfall, motivering, hart=k["krav"] == "maste",
                          belagg=belagg))
        # Varje uttryckligt nej fäller, även på ett bör-kriterium, och ett
        # måste-kriterium utan belägg fäller också: ett lead ska uppfylla
        # kraven, inte bara inte motsäga dem (Antons krav 2026-10-06).
        if utfall == MISS:
            fallt.append(f"{k['text']}: {motivering}")
        elif utfall == OKAND and k["krav"] == "maste":
            fallt.append(f"{k['text']}: kravet kunde inte styrkas i källmaterialet")

    kp = _produktmatch_rad(profil, utslag_per_id.get(PRODUKTMATCH, {}), korpus, rader, produkt_vald)
    rader.append(kp)
    if kp["utfall"] != TRAFF:
        if profil.get("malgruppsgrind"):
            fallt.append(kp["motivering"])
        else:
            fallt.append(f"Ingen belagd koppling till det kunden säljer: {kp['motivering']}")

    # Okänd storlek eller okänt ägande (malgruppsgrind): fäller inte, men syns som
    # en egen rad med flaggan, och bolaget blir aldrig nivå A.
    flaggor = list(getattr(malgrupp, "flaggor", None) or [])
    if flaggor:
        text = flaggtext(flaggor)
        rad = _rad("malgrupp", "Storlek och ägande", 1, OKAND,
                   f"Okänt: {text}. Registret anger det inte, så det har inte kunnat prövas.", hart=False)
        rad["flagga"] = "okand_storlek_agande"
        rad["flaggor"] = flaggor
        rader.append(rad)

    for i, u in enumerate(profil.get("uteslut") or [], start=1):
        b = utslag_per_id.get(f"u{i}", {})
        belagg = verifierade_belagg(b.get("belagg"), korpus)
        # För en uteslutning betyder "ja" att bolaget ÄR det kunden inte vill nå.
        if str(b.get("utslag") or "").casefold() == "ja" and belagg:
            motivering = str(b.get("resonemang") or "").strip() or u["text"]
            rader.append(_rad(f"u{i}", f"Uteslut: {u['text']}", 1, MISS, motivering, hart=True, belagg=belagg))
            fallt.append(f"Uteslutet — {u['text']}: {motivering}")

    if not rader:
        # INV-LEADS-SCORE-001: aldrig en tom motivering — säg ärligt varför.
        rader.append(_rad("underlag", "Kundens profil", 1, OKAND,
                          "Profilen saknar kriterier att bedöma mot. Fyll i Affärskontext och målgrupp.",
                          hart=False))

    viktat = [(r["vikt"], _VARDE.get(r["utfall"], 0.5)) for r in rader if not r["nyckel"].startswith("u")]
    total = round(100 * sum(w * v for w, v in viktat) / sum(w for w, _ in viktat)) if viktat else 50

    maste = [r for r in rader if r["hart"] and not r["nyckel"].startswith("u") and r["nyckel"] not in ("ort", "storlek")]
    # Nivå A kräver minst ETT uppfyllt kriterium. Ett ja på en kriterierad är
    # alltid styrkt: modellens ja utan verifierat citat har redan blivit okänt
    # ovan, och webbkriterierna avgörs i kod. Utan kravet var `all([])` sant
    # för en profil utan kriterier, och ort plus storlek räckte till "Stark"
    # (provkörningen 2026-10-05).
    styrkt = any(
        r["utfall"] == TRAFF
        for r in rader
        if not r["nyckel"].startswith("u") and r["nyckel"] not in ("ort", "storlek", PRODUKTMATCH)
    )
    if not fallt and not styrkt and profil.get("kriterier"):
        fallt.append("Inget kriterium kunde styrkas: bolaget uppfyller inte kraven med belägg")
    if fallt:
        niva = "C"
        total = min(total, TAK_FALLD)
    elif styrkt and all(r["utfall"] == TRAFF for r in maste) and total >= A_GRANS and not flaggor:
        niva = "A"
    else:
        niva = "B"

    motivering = str(fynd.get("motivering") or fynd.get("qualification_reasoning") or "").strip()
    if profil.get("malgruppsgrind") and niva != "C":
        # Under grinden skrivs motiveringen i kod (1–2 meningar: behov, signal,
        # källa). Går den inte att skriva kvalificeras bolaget inte.
        behovsrad = behovsmotivering(kp)
        if behovsrad is None:
            niva = "C"
            total = min(total, TAK_FALLD)
            fallt.append(f"{INGEN_BEHOVSSIGNAL}: motiveringen kunde inte skrivas ur belägget")
            motivering = ""
        else:
            motivering = behovsrad + (f" Flagga: {flaggtext(flaggor)}." if flaggor else "")
    elif niva != "C" and _SAGER_NEJ.search(motivering):
        # Modellens text säger att bolaget inte uppfyller kraven fast koden
        # godkände det: kunden ska aldrig läsa ett lead som motsäger sig självt.
        motivering = ""
    if not motivering:
        ja = [r["etikett"] for r in rader if r["utfall"] == TRAFF]
        okanda = [r["etikett"] for r in rader if r["utfall"] == OKAND]
        delar = []
        if fallt:
            delar.append("Bortvald: " + "; ".join(fallt[:2]) + ".")
        if ja:
            delar.append("Uppfyller: " + ", ".join(ja) + ".")
        if okanda:
            delar.append("Okänt: " + ", ".join(okanda) + ".")
        motivering = " ".join(delar) or "Källmaterialet räckte inte för någon bedömning."
    elif fallt and niva == "C" and not any(f.split(":")[0] in motivering for f in fallt):
        motivering = f"Bortvald: {fallt[0]}. {motivering}"

    # Textkvalitetslagret: motiveringen är kundtext (INV-LEADS-SCORE-001) —
    # putsa blanksteg och entydiga felstavningar innan den sparas. Kapningen
    # till 1200 görs EFTER putsningen så att gränsen gäller den text som visas.
    from ..textkvalitet import putsa as _putsa_text

    motivering, _ = _putsa_text(motivering)

    return {
        "niva": niva,
        "score_total": int(total),
        "score_breakdown": [{k: v for k, v in r.items() if k != "webbkod"} for r in rader],
        "motivering": motivering[:1200],
        "qualified": niva in ("A", "B"),
        "icp_fit": round(total / 100, 2),
        "disqualifiers": fallt,
    }


def demo() -> None:
    profil = {
        "kommuner": ["Göteborg", "Mölndal"],
        "anstallda_min": 1,
        "anstallda_max": 49,
        "kriterier": [{"id": "k1", "text": "Gammal eller ingen hemsida", "krav": "maste", "vikt": 3}],
        "uteslut": [{"text": "bemanningsföretag"}],
    }
    korpus = "Välkommen till Åbergs. © 2014 Åbergs AB. Besöksadress: Sisjövägen 1, 421 32 Västra Frölunda"
    behov = {"kriterie_id": PRODUKTMATCH, "utslag": "ja", "resonemang": "Sajten är från 2014.",
             "belagg": [{"url": "u", "citat": "© 2014 Åbergs AB"}]}
    bra = bedom(profil, {"postnummer": "421 32", "antal_anstallda": 2, "bedomningar": [
        {"kriterie_id": "k1", "utslag": "ja", "resonemang": "Copyright 2014.", "belagg": [{"url": "u", "citat": "© 2014 Åbergs AB"}]},
        behov,
    ]}, korpus=korpus)
    assert bra["niva"] == "A" and bra["qualified"] and bra["motivering"], bra
    # Påhittat citat: utslaget räknas som okänt — och ett måste-krav utan
    # belägg är inte uppfyllt, så bolaget blir inget lead.
    gissat = bedom(profil, {"postnummer": "421 32", "bedomningar": [
        {"kriterie_id": "k1", "utslag": "nej", "resonemang": "Modern sajt.", "belagg": [{"citat": "byggd 2025"}]}
    ]}, korpus=korpus)
    assert gissat["niva"] == "C" and not gissat["qualified"], gissat
    # Ett nej på ett bör-kriterium fäller också; ett okänt bör ger B.
    bor = {**profil, "kriterier": [*profil["kriterier"], {"id": "k2", "text": "Har webbshop", "krav": "bor", "vikt": 1}]}
    ja_k1 = {"kriterie_id": "k1", "utslag": "ja", "resonemang": "Copyright 2014.", "belagg": [{"url": "u", "citat": "© 2014 Åbergs AB"}]}
    nej_bor = bedom(bor, {"postnummer": "421 32", "bedomningar": [
        ja_k1, {"kriterie_id": "k2", "utslag": "nej", "resonemang": "Ingen shop.", "belagg": [{"citat": "Välkommen till Åbergs"}]}
    ]}, korpus=korpus)
    assert nej_bor["niva"] == "C" and not nej_bor["qualified"], nej_bor
    okand_bor = bedom(bor, {"postnummer": "421 32", "motivering": "Bolaget uppfyller inte alla kriterier.",
                            "bedomningar": [ja_k1, behov]}, korpus=korpus)
    assert okand_bor["qualified"] and "inte" not in okand_bor["motivering"], okand_bor
    # Produktmatchningen (2026-10-06): utan ett belagt behov av det kunden
    # säljer blir bolaget inget lead, och inte heller när ingen av kundens
    # produkter passar — även om kriterierna är uppfyllda.
    utan_behov = bedom(profil, {"postnummer": "421 32", "bedomningar": [ja_k1]}, korpus=korpus)
    assert utan_behov["niva"] == "C" and not utan_behov["qualified"], utan_behov
    ingen_produkt = bedom(profil, {"postnummer": "421 32", "bedomningar": [ja_k1, behov]}, korpus=korpus,
                          produkt_vald=False)
    assert ingen_produkt["niva"] == "C", ingen_produkt
    utan_kriterier = bedom({}, {"bedomningar": []}, korpus=korpus)
    assert utan_kriterier["niva"] == "C", utan_kriterier
    stort = bedom(profil, {"antal_anstallda": 700, "bedomningar": []}, korpus=korpus)
    assert stort["niva"] == "C" and stort["score_total"] <= TAK_FALLD and stort["disqualifiers"]
    print("bedomning: ok")


if __name__ == "__main__":
    demo()
