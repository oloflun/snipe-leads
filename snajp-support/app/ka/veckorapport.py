"""Veckorapporten (planen 2026-12-13, uppgift 6.6). Ren kod utom `hamta`, som bara läser.

Vad veckan gav, per spår: hur många ärenden den kodande agenten löste utan en människa, tiden,
varven, kostnaden och skälen till att en människa tog över. Bredvid står räknaren (uppgift 5.4:
backendändringar och kunskapsfiler som slagits ihop utan att en människa ändrat dem) och kedjans
facit (uppgift 6.5). Rapporten lämnas ut av `scripts/ka_veckorapport.py`. Den har ingen yta i
adminen: agentens lägesrad där bär en månads tal på en rad, och en tabell per spår hade blivit
en ny panel ovanpå den.

## Inga kundord

Repot är publikt och rapporten kan klistras in var som helst. Den bär bara koder, tal, datum och
ärendenummer: inget ur underlaget, utslagens texter, ändringens rubrik, kundens namn eller
ärendets id. Varje kod väljs ur kodens egna listor (spåren i `spar.SPAR`, skälen i
`tillstand.ESKALERINGSSKAL` och `lardomar.LARDOMSLAGEN`); ett värde i fel form följer aldrig med,
eller blir `okant`. `bygg` kör `kontrollera` på sin egen rapport innan den lämnas ut, så att en
framtida ändring som för in en fri text fäller i stället för att läcka.

## Vad som räknas

Ett ärende är med när något av dess varv var igång under veckan (skapat före veckans slut och
ändrat efter dess början). Utfallet är det ärendet hade vid veckans slut, ur det sista varvet:

* `losta`: sista varvet slutade i `lost`, kunden sa att det var löst. En backendändring slås
  alltid ihop av en människa (uppgift 5.3); hur ofta hon gjorde det utan att ändra något står i
  räknaren;
* `till_manniska`: sista varvet slutade hos en människa (`lardomar.LARDOMSLAGEN`), med skälet
  som en kod (`lardomar.skal_for`) och ärendenumret ur protokollet;
* `utgangna`: kunden svarade inte på sju dagar;
* `pagar`: allt annat, också ett varv som ändrades efter veckans slut (dess läge vid veckans
  slut är okänt).

Andelen lösta räknas av de avgjorda (lösta, till en människa och utgångna), i hela procent.
Tiden går från första varvets start till sista varvets slut, i minuter, för de avgjorda. Varv
och kostnad räknas över ärendets varv som skapats före veckans slut.

Spåret är ärendets, ur agentens första bedömning (den låsta, uppgift 6.2): ett spår som alltid
går till en människa först, sedan backenden (också när grinden prövade ändringen med backendens
profil), sedan rättningen, annars bedömningens första spår. Utan bedömning gick ärendet direkt
till den kodande agenten som en rättning.

Skuggläget (uppgift 6.1) publicerar aldrig och kan inte lösa något. Dess ärenden står för sig:
hur ofta granskaren sa ja, hur många som gick till en människa och med vilket skäl.

## Mätningen (uppgift 8.5)

Under `matning` står `matning.mat`: andel lösta utan människa, tid från anmälan till löst,
kostnad per ärende och läckor, för kundens ärenden och appens kraschrapporter (uppgift 8.4) var
för sig. Tiden räknas från ärendets skapande och kräver ärendena (`arenden`, som `hamta` läser);
utan dem står den tom.
"""

from __future__ import annotations

import re
import statistics
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Iterable, Mapping
from zoneinfo import ZoneInfo

from ..granskare import spar
from ..storage.base import ARENDENUMMER_ALFABET
from . import lardomar as protokollet
from . import matning, raknaren, tillstand
from .tillstand import _tid, ar_skugga

_SVERIGE = ZoneInfo("Europe/Stockholm")

#: Skälen en överlämning kan ha: eskaleringens koder, lägena där en människa tar över och `okant`.
SKALEN: frozenset[str] = frozenset(tillstand.ESKALERINGSSKAL) | frozenset(protokollet.LARDOMSLAGEN) | {"okant"}

#: Utfallen för ett ärende i skarpt läge, och i skuggläget.
UTFALL: tuple[str, ...] = ("losta", "till_manniska", "utgangna", "pagar")
SKUGGANS_UTFALL: tuple[str, ...] = ("granskarens_ja", "till_manniska", "pagar")
#: Sista varvets läge -> ärendets utfall. Ett läge som inte står här betyder att ärendet pågår.
_UTFALL_AV_LAGE: dict[str, str] = {
    "lost": "losta", "utgangen": "utgangna", "skuggad": "granskarens_ja",
    **{lage: "till_manniska" for lage in protokollet.LARDOMSLAGEN if lage != "skuggad"},
}

_NUMMER = re.compile(rf"F-[{re.escape(ARENDENUMMER_ALFABET)}]{{4}}")
_FACITS_ID = re.compile(r"[VK]\d{2}")
_DATUM = re.compile(r"\d{4}-\d{2}-\d{2}")
_VECKA = re.compile(r"(\d{4})-W(\d{2})")

#: Rapportens egna nycklar. Därutöver får en nyckel bara vara ett spår eller ett skäl.
_NYCKLAR: frozenset[str] = frozenset({
    "vecka", "fran", "till", "arenden", "spar", "totalt", "skugga", "overlamningar", "raknaren", "facit",
    "losta", "till_manniska", "utgangna", "pagar", "andel_losta", "tid_min", "median", "max", "varv", "summa",
    "granskarvarv", "kostnad_ore", "granskarens_ja", "skal", "antal", "backend", "kunskap", "ihopslagna",
    "utan_andring", "rader", "ratt", "fel", "formen_hel",
    # Mätningen (uppgift 8.5, `matning.mat`).
    "matning", *matning.GRUPPER, "avgjorda", "utan_manniska", "andel_utan_manniska", "tid_till_lost_min",
    "kostnad_per_arende_ore", "medel", "lackor",
})


# -- Veckan -------------------------------------------------------------------------------------


def _veckans_start(dag: date) -> datetime:
    """Måndagen i dagens vecka, midnatt i svensk tid, som tid i UTC."""
    mandag = dag - timedelta(days=dag.weekday())
    return datetime.combine(mandag, time(0), tzinfo=_SVERIGE).astimezone(timezone.utc)


def _vecka(sedan: datetime) -> str:
    ar, nr, _ = sedan.astimezone(_SVERIGE).date().isocalendar()
    return f"{ar}-W{nr:02d}"


def veckans_granser(nu: datetime) -> tuple[datetime, datetime, str]:
    """Förra hela veckan i svensk tid: (måndag 00.00, nästa måndag 00.00, "ÅÅÅÅ-Wvv"). Gränsen
    `till` hör till nästa vecka."""
    till = _veckans_start(_tid(nu).astimezone(_SVERIGE).date())
    sedan = _veckans_start((till.astimezone(_SVERIGE) - timedelta(days=1)).date())
    return sedan, till, _vecka(sedan)


def vecka_ur_text(text: str) -> tuple[datetime, datetime, str]:
    """En namngiven ISO-vecka, "2026-W49", som `veckans_granser`. Allt annat ger ValueError."""
    m = _VECKA.fullmatch(str(text).strip())
    if not m:
        raise ValueError("Veckan skrivs ÅÅÅÅ-Wvv, till exempel 2026-W49.")
    try:
        mandag = date.fromisocalendar(int(m.group(1)), int(m.group(2)), 1)
    except ValueError as fel:
        raise ValueError("Veckan finns inte.") from fel
    sedan = _veckans_start(mandag)
    till = _veckans_start(mandag + timedelta(days=7))
    return sedan, till, _vecka(sedan)


# -- Ärendet ------------------------------------------------------------------------------------


def arendets_spar(varv: Iterable[Mapping[str, Any]]) -> str:
    """Ärendets spår, ur agentens första bedömning (se modulens beskrivning)."""
    lista = sorted(varv, key=lambda v: int(v.get("varv") or 0))
    bedomning = next((v.get("bedomning") for v in lista if isinstance(v.get("bedomning"), Mapping)), None) or {}
    spaaren = [s for s in (bedomning.get("spar") or []) if isinstance(s, str) and s in spar.SPAR] \
        if isinstance(bedomning.get("spar"), list) else []
    for s in spar.TILL_MANNISKA:
        if s in spaaren:
            return s
    backend = any(isinstance(v.get("grind_utslag"), Mapping) and v["grind_utslag"].get("profil") == "backend"
                  for v in lista)
    if backend or "backend" in spaaren:
        return "backend"
    if "rattning" in spaaren or not spaaren:
        return "rattning"
    return spaaren[0]


def _overlamningens_kod(v: Mapping[str, Any]) -> str:
    """Skälet till att en människa tog varvet, som en kod ur `SKALEN`."""
    kod = protokollet.skal_for(v)
    return kod if kod in SKALEN else "okant"


def _var_igang(v: Mapping[str, Any], sedan: datetime, till: datetime) -> bool:
    start, slut = _tid(v.get("created_at")), _tid(v.get("updated_at"))
    return (start is None or start < till) and (slut is None or slut >= sedan)


def _utfall(varv: list[Mapping[str, Any]], till: datetime) -> tuple[str, Mapping[str, Any]]:
    """Ärendets utfall vid veckans slut, och sista varvet. `varv` är ordnade och skapade före `till`."""
    sista = varv[-1]
    slut = _tid(sista.get("updated_at"))
    if slut is None or slut >= till:
        return "pagar", sista
    return _UTFALL_AV_LAGE.get(str(sista.get("lage")), "pagar"), sista


def _minuter(fran: Any, till: Any) -> int | None:
    a, b = _tid(fran), _tid(till)
    if a is None or b is None or b < a:
        return None
    return int((b - a).total_seconds() // 60)


def _heltal(varde: Any) -> int:
    return varde if isinstance(varde, int) and not isinstance(varde, bool) and varde >= 0 else 0


# -- Rapporten ----------------------------------------------------------------------------------


def _tomt_spar() -> dict[str, Any]:
    return {"arenden": 0, "losta": 0, "till_manniska": 0, "utgangna": 0, "pagar": 0, "andel_losta": None,
            "tid_min": None, "varv": {"summa": 0, "max": 0}, "granskarvarv": 0, "kostnad_ore": 0}


def _lagg_till(rad: dict[str, Any], tider: list[int], *, utfall: str, varv: list[Mapping[str, Any]],
               tid: int | None) -> None:
    rad["arenden"] += 1
    rad[utfall] += 1
    rad["varv"]["summa"] += len(varv)
    rad["varv"]["max"] = max(rad["varv"]["max"], len(varv))
    rad["granskarvarv"] += sum(_heltal(v.get("granskarvarv")) for v in varv)
    rad["kostnad_ore"] += sum(_heltal(v.get("kostnad_ore")) for v in varv)
    if utfall != "pagar" and tid is not None:
        tider.append(tid)


def _avsluta(rad: dict[str, Any], tider: list[int]) -> dict[str, Any]:
    avgjorda = rad["losta"] + rad["till_manniska"] + rad["utgangna"]
    rad["andel_losta"] = round(100 * rad["losta"] / avgjorda) if avgjorda else None
    rad["tid_min"] = {"median": statistics.median_low(tider), "max": max(tider)} if tider else None
    return rad


def _facit(facit: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Facits tal och de fallna radernas id: aldrig utskriftens rader."""
    if not isinstance(facit, Mapping):
        return None
    fel = [str(i) for i in (facit.get("fel") or []) if isinstance(i, str) and _FACITS_ID.fullmatch(i)]
    return {"rader": _heltal(facit.get("rader")), "ratt": _heltal(facit.get("ratt")), "fel": fel,
            "formen_hel": facit.get("formen_hel") is True}


def bygg(
    varv: Iterable[Mapping[str, Any]], *, sedan: datetime, till: datetime,
    lardomar: Iterable[Mapping[str, Any]] = (), kunskapsvarv: Iterable[Mapping[str, Any]] = (),
    facit: Mapping[str, Any] | None = None, arenden: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Veckans rapport ur varven. `sedan` (med) till `till` (utan). `lardomar` ger ärendenumren
    (`list_ka_lardomar`), `kunskapsvarv` kunskapsfilerna som slagits ihop
    (`list_ka_varv_med_kunskap`), `facit` kedjans facit (`scripts/ka_facit.sammanstall`),
    `arenden` ärendena per id för mätningen (uppgift 8.5). Kontrollerad med `kontrollera` innan
    den lämnas ut."""
    sedan, till = _tid(sedan), _tid(till)
    if sedan is None or till is None or till <= sedan:
        raise ValueError("Veckans gränser saknas eller står i fel ordning.")
    alla = list(varv)
    per_arende: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for v in alla:
        per_arende[str(v.get("arende_id"))].append(v)

    nummer: dict[str, str] = {}
    for p in lardomar:
        n = p.get("nummer")
        if isinstance(n, str) and _NUMMER.fullmatch(n):
            nummer.setdefault(f"varv:{p.get('varv_id')}", n)
            nummer.setdefault(f"arende:{p.get('arende_id')}", n)

    per_spar: dict[str, dict[str, Any]] = {}
    tider: dict[str, list[int]] = defaultdict(list)
    totalt, totala_tider = _tomt_spar(), []
    skugga: dict[str, dict[str, Any]] = {}
    overlamningar: dict[str, dict[str, Any]] = {}

    for arende_id, lista in per_arende.items():
        lista = sorted((v for v in lista if (_tid(v.get("created_at")) or sedan) < till),
                       key=lambda v: int(v.get("varv") or 0))
        if not lista or not any(_var_igang(v, sedan, till) for v in lista):
            continue
        utfall, sista = _utfall(lista, till)
        sparet = arendets_spar(lista)
        if any(ar_skugga(dict(v)) for v in lista):
            rad = skugga.setdefault(sparet, {"arenden": 0, "granskarens_ja": 0, "till_manniska": 0, "pagar": 0,
                                             "skal": {}})
            utfall = utfall if utfall in SKUGGANS_UTFALL else "pagar"
            rad["arenden"] += 1
            rad[utfall] += 1
            if utfall == "till_manniska":
                kod = _overlamningens_kod(sista)
                rad["skal"][kod] = rad["skal"].get(kod, 0) + 1
            continue
        utfall = utfall if utfall in UTFALL else "pagar"
        tid = _minuter(lista[0].get("created_at"), sista.get("updated_at"))
        _lagg_till(per_spar.setdefault(sparet, _tomt_spar()), tider[sparet], utfall=utfall, varv=lista, tid=tid)
        _lagg_till(totalt, totala_tider, utfall=utfall, varv=lista, tid=tid)
        if utfall == "till_manniska":
            kod = _overlamningens_kod(sista)
            post = overlamningar.setdefault(kod, {"antal": 0, "arenden": []})
            post["antal"] += 1
            n = nummer.get(f"varv:{sista.get('id')}") or nummer.get(f"arende:{arende_id}")
            if n and n not in post["arenden"]:
                post["arenden"].append(n)

    till_med = till - timedelta(microseconds=1)
    rapport: dict[str, Any] = {
        "vecka": _vecka(sedan),
        "fran": sedan.astimezone(_SVERIGE).date().isoformat(),
        "till": till_med.astimezone(_SVERIGE).date().isoformat(),
        "arenden": totalt["arenden"],
        "spar": {s: _avsluta(per_spar[s], tider[s]) for s in spar.SPAR if s in per_spar},
        "totalt": _avsluta(totalt, totala_tider),
        "skugga": {s: skugga[s] for s in spar.SPAR if s in skugga},
        "overlamningar": {k: {"antal": overlamningar[k]["antal"], "arenden": sorted(overlamningar[k]["arenden"])}
                          for k in sorted(overlamningar)},
        "raknaren": {
            "backend": raknaren.backendens_ihopslagningar(alla, sedan=sedan, till=till_med),
            "kunskap": raknaren.kunskapens_ihopslagningar(list(kunskapsvarv), sedan=sedan, till=till_med),
        },
        "facit": _facit(facit),
        "matning": matning.mat(alla, arenden=arenden or {}, sedan=sedan, till=till),
    }
    kontrollera(rapport)
    return rapport


def kontrollera(rapport: Any) -> None:
    """Bär rapporten bara det den får? Nycklar ur rapportens egna, spåren och skälen; värden som
    heltal, sant och falskt, null, och texter som är en vecka, ett datum, ett ärendenummer eller
    ett id i facit. Allt annat, också ett flyttal, ger ValueError."""

    def varde(x: Any, var: str) -> None:
        if x is None or isinstance(x, bool) or (isinstance(x, int) and x >= 0):
            return
        if isinstance(x, str):
            if any(m.fullmatch(x) for m in (_VECKA, _DATUM, _NUMMER, _FACITS_ID)):
                return
            raise ValueError(f"Veckorapporten bär en text som inte är en kod ({var}).")
        if isinstance(x, list):
            for y in x:
                varde(y, var)
            return
        if isinstance(x, Mapping):
            for k, y in x.items():
                if not isinstance(k, str) or not (k in _NYCKLAR or k in spar.SPAR or k in SKALEN):
                    raise ValueError(f"Veckorapporten bär en okänd nyckel ({var}).")
                varde(y, k)
            return
        raise ValueError(f"Veckorapporten bär ett värde av fel slag ({var}).")

    if not isinstance(rapport, Mapping):
        raise ValueError("Veckorapporten är inget objekt.")
    varde(rapport, "rapporten")


async def hamta(storage: Any, *, sedan: datetime, till: datetime, facit: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Veckans rapport ur lagringen. Läser bara: varven som ändrats sedan veckans början, hela
    ärendenas varv, deras protokoll, kunskapsfilerna som slagits ihop och ärendena själva (för
    mätningens tid och grupp, uppgift 8.5)."""
    rorda = await storage.list_ka_varv_sedan(sedan=sedan)
    ider = sorted({str(v["arende_id"]) for v in rorda if _var_igang(v, _tid(sedan), _tid(till))})
    varv = await storage.list_ka_varv(arende_ids=ider) if ider else []
    protokoll = await storage.list_ka_lardomar(arende_ids=ider) if ider else []
    kunskap = await storage.list_ka_varv_med_kunskap(lagen=("ihopslagen",))
    arenden = {i: a for i in ider if (a := await storage.hamta_plattformsarende(i)) is not None}
    return bygg(varv, sedan=sedan, till=till, lardomar=protokoll, kunskapsvarv=kunskap, facit=facit,
                arenden=arenden)


# -- Som text, på svenska eller engelska ---------------------------------------------------------

_SPARENS_NAMN: dict[str, dict[str, str]] = {
    "svar": {"sv": "Svar", "en": "Answer"},
    "kundens_atgard": {"sv": "Kundens åtgärd", "en": "Customer action"},
    "rattning": {"sv": "Rättning", "en": "Fix"},
    "backend": {"sv": "Backend", "en": "Backend"},
    "miljo": {"sv": "Miljö", "en": "Environment"},
    "data": {"sv": "Data", "en": "Data"},
    "sakerhet": {"sv": "Säkerhet", "en": "Security"},
    "beslut": {"sv": "Beslut", "en": "Decision"},
}

_TEXT: dict[str, dict[str, str]] = {
    "rubrik": {"sv": "Veckorapport, kodande agenten, vecka {vecka} ({fran} till {till})",
               "en": "Weekly report, coding agent, week {vecka} ({fran} to {till})"},
    "arenden": {"sv": "Ärenden i veckan: {n}", "en": "Cases this week: {n}"},
    "inga": {"sv": "Inga ärenden i veckan.", "en": "No cases this week."},
    "rad": {"sv": "{namn}: {arenden} ärenden, {losta} lösta av agenten, {till_manniska} till en människa, "
                  "{utgangna} utan svar från kunden, {pagar} pågår. Andel lösta: {andel}.",
            "en": "{namn}: {arenden} cases, {losta} solved by the agent, {till_manniska} handed to a human, "
                  "{utgangna} with no reply from the customer, {pagar} in progress. Share solved: {andel}."},
    "tal": {"sv": "    Tid i minuter: median {median}, längst {max}. Varv: {varv} (högst {varv_max} i ett ärende), "
                  "granskarvarv: {granskarvarv}. Kostnad: {kostnad} kr.",
            "en": "    Time in minutes: median {median}, longest {max}. Rounds: {varv} (at most {varv_max} in one "
                  "case), review rounds: {granskarvarv}. Cost: SEK {kostnad}."},
    "totalt": {"sv": "Totalt", "en": "Total"},
    "skal": {"sv": "Skäl till överlämning:", "en": "Reasons for handover:"},
    "skugga": {"sv": "Skuggläget (inget publiceras):", "en": "Shadow mode (nothing is published):"},
    "skuggrad": {"sv": "{namn}: {arenden} ärenden, granskaren sa ja i {granskarens_ja}, {till_manniska} till en "
                       "människa, {pagar} pågår.",
                 "en": "{namn}: {arenden} cases, reviewer approved {granskarens_ja}, {till_manniska} handed to a "
                       "human, {pagar} in progress."},
    "raknaren": {"sv": "Räknaren: {b} backendändringar ihopslagna, {bo} av dem utan att en människa ändrat dem. "
                       "Kunskapsfiler: {k} ihopslagna, {ko} orörda.",
                 "en": "Counter: {b} backend changes merged, {bo} of them unchanged by a human. "
                       "Knowledge files: {k} merged, {ko} untouched."},
    "facit": {"sv": "Kedjans facit: {ratt} av {rader} rätt.", "en": "Chain answer key: {ratt} of {rader} correct."},
    "facit_fel": {"sv": " Föll: {fel}.", "en": " Failed: {fel}."},
    "facit_form": {"sv": " Facits form är inte hel.", "en": " The answer key is incomplete."},
    "facit_inget": {"sv": "Kedjans facit kördes inte.", "en": "The chain answer key was not run."},
    "matning": {"sv": "Mätningen:", "en": "Measurement:"},
    "matrad": {"sv": "{namn}: {arenden} ärenden, {avgjorda} avgjorda, {utan} lösta utan människa ({andel}). "
                     "Tid från anmälan till löst i minuter: median {median}, längst {max}. "
                     "Kostnad per ärende: median {kmedian} kr, medel {kmedel} kr.",
               "en": "{namn}: {arenden} cases, {avgjorda} settled, {utan} solved without a human ({andel}). "
                     "Time from report to solved in minutes: median {median}, longest {max}. "
                     "Cost per case: median SEK {kmedian}, mean SEK {kmedel}."},
    "lackor": {"sv": "Läckor: {n} (ska vara noll){nr}.", "en": "Leaks: {n} (should be zero){nr}."},
}

_GRUPPERNAS_NAMN: dict[str, dict[str, str]] = {
    "kund": {"sv": "Kundens ärenden", "en": "Customer cases"},
    "krasch": {"sv": "Appens kraschrapporter", "en": "App crash reports"},
    "totalt": {"sv": "Totalt", "en": "Total"},
}


def _kronor(ore: int, sprak: str) -> str:
    return f"{ore // 100}{',' if sprak == 'sv' else '.'}{ore % 100:02d}"


def som_text(rapport: Mapping[str, Any], sprak: str = "sv") -> str:
    """Rapporten som text att läsa eller klistra in, på svenska (`sv`) eller engelska (`en`). Bär
    bara rapportens egna värden och fasta texter."""
    if sprak not in ("sv", "en"):
        raise ValueError("Språket är sv eller en.")
    kontrollera(rapport)

    def t(nyckel: str, **kw: Any) -> str:
        return _TEXT[nyckel][sprak].format(**kw)

    def streck(x: Any) -> str:
        return "–" if x is None else str(x)

    def rader(namn: str, r: Mapping[str, Any]) -> list[str]:
        andel = "–" if r["andel_losta"] is None else f"{r['andel_losta']} %"
        tid = r["tid_min"] or {}
        return [
            t("rad", namn=namn, arenden=r["arenden"], losta=r["losta"], till_manniska=r["till_manniska"],
              utgangna=r["utgangna"], pagar=r["pagar"], andel=andel),
            t("tal", median=streck(tid.get("median")), max=streck(tid.get("max")), varv=r["varv"]["summa"],
              varv_max=r["varv"]["max"], granskarvarv=r["granskarvarv"], kostnad=_kronor(r["kostnad_ore"], sprak)),
        ]

    ut = [t("rubrik", vecka=rapport["vecka"], fran=rapport["fran"], till=rapport["till"]), ""]
    if not rapport["arenden"] and not rapport["skugga"]:
        ut.append(t("inga"))
    else:
        ut.append(t("arenden", n=rapport["arenden"]))
        for s, r in rapport["spar"].items():
            ut += rader(_SPARENS_NAMN[s][sprak], r)
        if rapport["spar"]:
            ut += rader(t("totalt"), rapport["totalt"])
    if rapport["overlamningar"]:
        ut += ["", t("skal")]
        for kod, post in rapport["overlamningar"].items():
            nr = f" ({', '.join(post['arenden'])})" if post["arenden"] else ""
            ut.append(f"  {kod}: {post['antal']}{nr}")
    if rapport["skugga"]:
        ut += ["", t("skugga")]
        for s, r in rapport["skugga"].items():
            ut.append(t("skuggrad", namn=_SPARENS_NAMN[s][sprak], **{k: r[k] for k in (
                "arenden", "granskarens_ja", "till_manniska", "pagar")}))
            ut += [f"  {kod}: {n}" for kod, n in sorted(r["skal"].items())]
    b, k = rapport["raknaren"]["backend"], rapport["raknaren"]["kunskap"]
    ut += ["", t("raknaren", b=b["ihopslagna"], bo=b["utan_andring"], k=k["ihopslagna"], ko=k["utan_andring"])]
    f = rapport["facit"]
    if f is None:
        ut.append(t("facit_inget"))
    else:
        rad = t("facit", ratt=f["ratt"], rader=f["rader"])
        if f["fel"]:
            rad += t("facit_fel", fel=", ".join(f["fel"]))
        if not f["formen_hel"]:
            rad += t("facit_form")
        ut.append(rad)
    m = rapport.get("matning")
    if m:
        ut += ["", t("matning")]
        for g in matning.GRUPPER:
            r = m[g]
            if g != "totalt" and not r["arenden"]:
                continue
            tid, kost = r["tid_till_lost_min"] or {}, r["kostnad_per_arende_ore"]
            ut.append("  " + t("matrad", namn=_GRUPPERNAS_NAMN[g][sprak], arenden=r["arenden"], avgjorda=r["avgjorda"],
                                utan=r["utan_manniska"],
                                andel="–" if r["andel_utan_manniska"] is None else f"{r['andel_utan_manniska']} %",
                                median=streck(tid.get("median")), max=streck(tid.get("max")),
                                kmedian="–" if kost is None else _kronor(kost["median"], sprak),
                                kmedel="–" if kost is None else _kronor(kost["medel"], sprak)))
        lack = m["lackor"]
        ut.append("  " + t("lackor", n=lack["antal"], nr=f": {', '.join(lack['arenden'])}" if lack["arenden"] else ""))
    return "\n".join(ut) + "\n"
