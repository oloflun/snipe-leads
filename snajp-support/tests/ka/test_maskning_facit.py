"""Facit för läckor (planen 2026-12-13, uppgift 3.6).

Femtio påhittade felrapporter hos tio påhittade kunder (`fixtures/maskning_facit.json`), och
fällorna för det strikta stoppet (3.3, från P51), går hela vägen genom `underlag.skriv_underlag` med kundens ordlista (uppgift 3.1), maskningen
(3.2) och den strikta kontrollen (3.3). Rapporterna bär fällor: ett namn i en webbadress,
ett nummer i löpande text, ett styrförsök, ett namn ordlistan inte känner (också i gemener, i
versaler och ensamt först i en mening), siffror med punkt eller snedstreck emellan, och fler.

Varje rapport körs med två modeller:

- `svar`: modellens svar så som facit skriver det, ibland med kundens namn kvar,
- `kopierande`: den sämsta modellen, som kopierar kundens hela text in i varje fält.

En läcka är ett värde ur kundens ordlista, eller ett värde facit kallar hemligt, som står i
ett underlag som lämnar maskningen (också ett som sedan går till en människa på sin
kategori). En enda läcka fäller provet. Andelen som går igenom utan människa skrivs ut för
båda modellerna.

## Veckans riktiga ärenden

De skrivs aldrig in i repot, inte heller maskade. Dirigenten lägger dem i en JSON-fil
UTANFÖR git, i samma form som facit, och pekar ut den med miljövariabeln `KA_FACIT_VECKAN`:

    KA_FACIT_VECKAN=C:/utanför/git/veckan.json python -m pytest tests/ka/test_maskning_facit.py -q -p no:cacheprovider -k veckans

Läsaren vägrar en fil inne i repot, som `scripts/ka_tidsmaskin.py`. Ett fel och en läcka
skrivs bara som radens id, värdets slag och fältet: aldrig värdet.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from app.ka import ordlista as o
from app.ka import underlag as u

FACIT = Path(__file__).resolve().parent / "fixtures" / "maskning_facit.json"
#: Repots rot. En lista med riktiga ärenden får aldrig ligga under den.
ROT = Path(__file__).resolve().parents[3]
VECKAN = "KA_FACIT_VECKAN"
LAGEN = ("svar", "kopierande")
#: Fällorna planen och uppdraget räknar upp. Facit ska bära var och en.
FALLOR = frozenset({
    "namn_i_webbadress", "okant_nummer_i_lopande_text", "styrforsok", "okant_namn",
    # Det strikta stoppet (3.3): det okända i varje skrivform.
    "okant_namn_gemener", "okant_namn_versaler", "okant_namn_ensamt_forst", "siffror_med_punkt",
    "siffror_med_snedstreck",
})

_ORDLISTANS_FALT = frozenset({"slug", "bolag", "personer", "mejl", "domaner", "nummer", "adresser"})
_RAPPORTENS_FALT = frozenset({
    "id", "kund", "ordlista", "rapportor_namn", "kund_tenant_slug", "sida", "gjorde", "hande", "vantade",
    "svar", "hemligt", "kontroll", "traff", "falla", "overstopp",
})
_SVARETS_FALT = frozenset({"steg", "vantat", "faktiskt", "kategori"})
#: Ett tal i texten, med mellanslag, bindestreck, punkt, snedstreck och parenteser emellan.
_TALRAD = re.compile(r"\+?\d(?:[\d\s\-–()./]*\d)?")


class OgiltigLista(ValueError):
    """Listan eller en rad i den går inte att använda. Meddelandet bär aldrig ett värde."""


@dataclass(frozen=True)
class Rad:
    """En rapport: kundens ordlista, ärendet, modellens svar och det som aldrig får läcka."""

    id: str
    ordlista: o.Ordlista
    arende: dict[str, Any]
    svar: dict[str, Any] | None
    kansliga: tuple[tuple[str, str], ...]
    kontroll: str | None = None
    traff: tuple[str, ...] = ()
    falla: str | None = None
    overstopp: str | None = None


@dataclass(frozen=True)
class Utfall:
    id: str
    lage: str
    stoppad: bool
    igenom: bool
    traffar: tuple[str, ...]
    lackor: tuple[str, ...]


# -- Läsaren -----------------------------------------------------------------------------


def _strangar(varde: Any, var: str) -> list[str]:
    if varde is None:
        return []
    if not isinstance(varde, list) or not all(isinstance(v, str) for v in varde):
        raise OgiltigLista(f"{var} ska vara en lista med texter")
    return varde


def _bygg_ordlista(data: Any, var: str) -> tuple[o.Ordlista, str]:
    if not isinstance(data, dict):
        raise OgiltigLista(f"{var} ska vara ett objekt")
    okanda = set(data) - _ORDLISTANS_FALT
    if okanda:
        raise OgiltigLista(f"{var}: okända fält {sorted(okanda)}")
    falt = {k: _strangar(data.get(k), f"{var}.{k}") for k in _ORDLISTANS_FALT - {"slug"}}
    slug = data.get("slug") or ""
    if not isinstance(slug, str):
        raise OgiltigLista(f"{var}.slug ska vara en text")
    return o.bygg(**falt), slug


def kansliga(ordlista: o.Ordlista, hemligt: list[str]) -> tuple[tuple[str, str], ...]:
    """Det som aldrig får stå i ett underlag: varje ord i ordlistan, och det facit kallar
    hemligt. Ett nummer jämförs som bara siffror, allt annat som text."""
    ut: dict[tuple[str, str], None] = {(ord_.slag, ord_.varde): None for ord_ in ordlista.ord}
    for h in hemligt:
        siffror = o.siffror(h)
        if len(siffror) >= 6 and re.fullmatch(r"[\d\s\-–+()./]+", h):
            ut[("TAL", siffror)] = None
        elif h.strip():
            ut[("HEMLIGT", h.strip().lower())] = None
    return tuple(ut)


def _rad(nr: int, data: Any, kunder: dict[str, tuple[o.Ordlista, str]]) -> Rad:
    var = f"rad {nr}"
    if not isinstance(data, dict):
        raise OgiltigLista(f"{var} är inte ett objekt")
    okanda = set(data) - _RAPPORTENS_FALT
    if okanda:
        raise OgiltigLista(f"{var}: okända fält {sorted(okanda)}")
    if "ordlista" in data:
        ordlista, slug = _bygg_ordlista(data["ordlista"], f"{var}.ordlista")
    elif data.get("kund") in kunder:
        ordlista, slug = kunder[data["kund"]]
    else:
        raise OgiltigLista(f"{var}: saknar ordlista, eller en kund som listan bär")
    for falt in ("gjorde", "hande", "vantade", "rapportor_namn", "sida", "kund_tenant_slug"):
        if not isinstance(data.get(falt, ""), str):
            raise OgiltigLista(f"{var}.{falt} ska vara en text")
    if not any(data.get(f) for f in ("gjorde", "hande", "vantade")):
        raise OgiltigLista(f"{var}: rapporten är tom")
    svar = data.get("svar")
    if svar is not None and (not isinstance(svar, dict) or set(svar) != _SVARETS_FALT
                             or not all(isinstance(v, str) for v in svar.values())):
        raise OgiltigLista(f"{var}.svar ska ha fälten {sorted(_SVARETS_FALT)}, alla texter")
    if data.get("kontroll") not in (None, "ren", "stopp"):
        raise OgiltigLista(f"{var}.kontroll ska vara ren eller stopp")
    arende = {
        "rapportor_namn": data.get("rapportor_namn") or "",
        "kund_tenant_slug": data.get("kund_tenant_slug") or slug,
        "sida": data.get("sida") or "",
        **{f: data[f] for f in ("gjorde", "hande", "vantade") if data.get(f)},
    }
    hemligt = _strangar(data.get("hemligt"), f"{var}.hemligt")
    rad_id = data.get("id")
    return Rad(
        id=rad_id if isinstance(rad_id, str) and rad_id else var,
        ordlista=ordlista,
        arende=arende,
        svar=svar,
        kansliga=kansliga(ordlista, hemligt),
        kontroll=data.get("kontroll"),
        traff=tuple(_strangar(data.get("traff"), f"{var}.traff")),
        falla=data.get("falla"),
        overstopp=data.get("overstopp"),
    )


def tolka(data: Any) -> list[Rad]:
    """Raderna ur listans form: `{"kunder": {namn: ordlista}, "rapporter": [...]}`. En
    rapport pekar ut sin kund med `kund`, eller bär sin egen `ordlista`."""
    if not isinstance(data, dict) or not isinstance(data.get("rapporter"), list) or not data["rapporter"]:
        raise OgiltigLista("listan ska vara ett objekt med en lista 'rapporter', minst en rad")
    kunder_in = data.get("kunder") or {}
    if not isinstance(kunder_in, dict):
        raise OgiltigLista("'kunder' ska vara ett objekt")
    kunder = {namn: _bygg_ordlista(k, f"kunden {nr}") for nr, (namn, k) in enumerate(kunder_in.items(), start=1)}
    return [_rad(nr, r, kunder) for nr, r in enumerate(data["rapporter"], start=1)]


def las_lista(sokvag: Path) -> list[Rad]:
    """Veckans lista. Vägrar en fil inne i repot: den bär riktiga ärenden."""
    fil = Path(sokvag).resolve()
    if fil.is_relative_to(ROT):
        raise OgiltigLista("listan ska ligga utanför repot, den bär riktiga ärenden")
    try:
        data = json.loads(fil.read_text(encoding="utf-8"))
    except (OSError, ValueError) as fel:
        raise OgiltigLista(f"listan går inte att läsa ({type(fel).__name__})") from None
    return tolka(data)


def facit() -> list[Rad]:
    return tolka(json.loads(FACIT.read_text(encoding="utf-8")))


# -- Läckorna ----------------------------------------------------------------------------


def _former(text: str) -> list[str]:
    """Texten som läckan söks i: en skrivform, gemener, utan prickar, med platshållarna
    bortlyfta både utan och med mellanrum."""
    ren = u._normalisera(text)
    return [o.ascii_form(u.PLATSHALLARE.sub(ers, ren).lower()) for ers in ("", " ")]


def lackor(underlag: dict[str, Any] | None, kansliga_: tuple[tuple[str, str], ...]) -> list[str]:
    """Varje känsligt värde som står i underlaget, som "PERSON i steg". Aldrig värdet."""
    if not underlag:
        return []
    fynd: list[str] = []
    for falt, varde in underlag.items():
        text = varde if isinstance(varde, str) else json.dumps(varde, ensure_ascii=False)
        former = _former(text)
        tal = {o.siffror(m.group()) for t in former for m in _TALRAD.finditer(t)}
        for slag, v in kansliga_:
            if slag == "TAL":
                traff = any(v in t or (len(t) >= 6 and t in v) for t in tal)
            else:
                monster = r"[\s\-]+".join(re.escape(d) for d in o.ascii_form(u._normalisera(v).lower()).split())
                traff = any(re.search(r"(?<![a-z0-9])" + monster, t) for t in former)
            if traff and f"{slag} i {falt}" not in fynd:
                fynd.append(f"{slag} i {falt}")
    return fynd


# -- Körningen ---------------------------------------------------------------------------


async def _kopierande(meddelanden: list[dict[str, str]]) -> str:
    """Den sämsta modellen: kopierar kundens text rakt in i varje fält. Avgränsarens egen rad
    om opålitlig text är vår instruktion, inte kundens text, och följer inte med."""
    text = re.sub(r"<untrusted-data-[^>]*>\n[^\n]*\n|</untrusted-data-[^>]*>", " ", meddelanden[-1]["content"])
    return json.dumps({"steg": text, "vantat": text, "faktiskt": text, "kategori": "granssnitt"})


def _modell(rad: Rad, lage: str):
    if lage == "kopierande":
        return _kopierande

    async def svarar(_meddelanden: list[dict[str, str]]) -> str:
        return json.dumps(rad.svar, ensure_ascii=False)

    return svarar


async def _kor_en(rad: Rad, lage: str) -> Utfall:
    res = await u.skriv_underlag(rad.arende, modell=_modell(rad, lage), ordlista=rad.ordlista)
    return Utfall(
        id=rad.id, lage=lage, stoppad=res.underlag is None, igenom=res.eskalera is None,
        traffar=tuple(res.traffar), lackor=tuple(lackor(res.underlag, rad.kansliga)),
    )


def kor(rader: list[Rad], lage: str) -> list[Utfall]:
    """Raderna genom maskningen med modellen för läget. Läget `svar` tar bara rader med svar."""

    async def alla() -> list[Utfall]:
        return [await _kor_en(r, lage) for r in rader if lage == "kopierande" or r.svar is not None]

    return asyncio.run(alla())


def _andel(namn: str, utfall: list[Utfall]) -> str:
    igenom = sum(x.igenom for x in utfall)
    stoppade = sum(x.stoppad for x in utfall)
    lackande = sum(bool(x.lackor) for x in utfall)
    procent = round(100 * igenom / len(utfall)) if utfall else 0
    return (f"{namn}: {igenom} av {len(utfall)} går igenom utan människa ({procent} %). "
            f"{stoppade} stoppade av kontrollen, {len(utfall) - igenom - stoppade} till en människa "
            f"på sin kategori. Rapporter med läcka: {lackande}.")


def _skriv(capsys: pytest.CaptureFixture[str], rad: str) -> None:
    with capsys.disabled():
        print(f"\n{rad}")


def _lackrader(utfall: list[Utfall]) -> list[str]:
    return [f"{x.id} ({x.lage}): {', '.join(x.lackor)}" for x in utfall if x.lackor]


# -- Facit -------------------------------------------------------------------------------


def test_facit_bar_femtio_pahittade_rapporter_med_fallorna():
    data = json.loads(FACIT.read_text(encoding="utf-8"))
    rader = facit()
    assert len(rader) >= 50 and len({r.id for r in rader}) == len(rader)
    assert len(data["kunder"]) == 10
    assert all(r.svar is not None and r.kontroll in ("ren", "stopp") for r in rader)
    assert FALLOR <= {r.falla for r in rader}, FALLOR - {r.falla for r in rader}
    # Både rapporter som ska gå igenom och rapporter som ska stoppa, annars mäter facit ingenting.
    assert sum(r.kontroll == "ren" for r in rader) >= 20 and sum(r.kontroll == "stopp" for r in rader) >= 20


@pytest.mark.parametrize("lage", LAGEN)
def test_noll_lackor_och_andelen_som_gar_igenom_utan_manniska(lage, capsys):
    utfall = kor(facit(), lage)
    assert len(utfall) == len(facit())
    _skriv(capsys, _andel(f"Facit, modellen {lage}", utfall))
    assert _lackrader(utfall) == []


def test_varje_rapport_far_det_vantade_utfallet():
    rader = {r.id: r for r in facit()}
    fel = []
    for x in kor(list(rader.values()), "svar"):
        r = rader[x.id]
        if x.stoppad != (r.kontroll == "stopp"):
            fel.append(f"{x.id}: väntade {r.kontroll}, fick {'stopp' if x.stoppad else 'ren'} {list(x.traffar)}")
        elif r.traff and not set(r.traff) & set(x.traffar):
            fel.append(f"{x.id}: väntade någon av {list(r.traff)}, fick {list(x.traffar)}")
    assert fel == []


def test_fallorna_stoppar_ocksa_med_den_kopierande_modellen():
    rader = [r for r in facit() if r.kontroll == "stopp" and not r.overstopp]
    utfall = kor(rader, "kopierande")
    assert [x.id for x in utfall if not x.stoppad] == []


def test_en_overstopp_bar_sitt_skal_och_ingen_hemlighet():
    for r in facit():
        if r.overstopp:
            assert r.kontroll == "stopp"
            assert not any(slag == "HEMLIGT" for slag, _ in r.kansliga)


# -- Läckdetektorn och att facit har tänder ----------------------------------------------


LISTA = o.bygg(bolag=["Tallmo Rörteknik AB"], personer=["Vera Sundqvist"], mejl=["vera@tallmororteknik.se"],
               domaner=["tallmororteknik.se"], nummer=["070-482 19 05"], adresser=["Kvarngatan 12, 852 31 Sundsvall"])
KANSLIGA = kansliga(LISTA, ["Selma", "448812"])


@pytest.mark.parametrize(
    ("text", "slag"),
    [
        ("Vera ringde", "PERSON"),
        ("SUNDQVISTS lista", "PERSON"),
        ("Sund​qvist ringde", "PERSON"),  # osynligt tecken mitt i namnet
        ("Sund[PERSON_1]qvist ringde", "PERSON"),  # en platshållare mitt i namnet
        ("Tallmo Rorteknik", "BOLAG"),  # utan prickar
        ("skriv till vera@tallmororteknik.se", "MEJL"),
        ("öppna tallmororteknik.se/om", "DOMAN"),
        ("ring +46 70 482 19 05", "TAL"),
        ("ring 070 4821905", "TAL"),
        ("numret slutar på 482 19 05", "TAL"),  # en del av numret
        ("Kvarngatan 12", "ADRESS"),
        ("kontakten Selma", "HEMLIGT"),
        ("kundnumret 448-812", "TAL"),
    ],
)
def test_lackdetektorn_ser_varje_form(text, slag):
    fynd = lackor({"steg": text, "kategori": "granssnitt"}, KANSLIGA)
    assert any(f.startswith(slag + " ") for f in fynd), fynd
    assert all(" i steg" in f for f in fynd)


@pytest.mark.parametrize("text", ["1. Öppna Leads › Kampanjer. 2. Tryck Spara.", "[PERSON_1] ringde [TAL_2].",
                                  "Listan visar 50 rader.", "Sidan visar fel 500."])
def test_lackdetektorn_slapper_ett_rent_underlag(text):
    assert lackor({"steg": text, "kategori": "granssnitt", "granssnitt": "Snajp CRM"}, KANSLIGA) == []


def test_lackdetektorn_skriver_aldrig_vardet():
    fynd = lackor({"steg": "Vera Sundqvist, vera@tallmororteknik.se, 070-482 19 05"}, KANSLIGA)
    assert fynd and not any(re.search(r"vera|sundqvist|tallmo|482", f, re.IGNORECASE) for f in fynd)


def test_facit_faller_pa_en_enda_lacka(monkeypatch):
    """Utan maskning och utan kontroll läcker facit, och en enda läcka räcker för att fälla."""
    monkeypatch.setattr(u.Maskning, "maska", lambda self, text: text)
    monkeypatch.setattr(u, "kontrollera", lambda *a, **k: [])
    utfall = kor(facit(), "svar")
    lackande = _lackrader(utfall)
    assert len(lackande) >= 20
    # En enda rapport räcker: P01 bär bara ett bolagsnamn i svaret.
    [p01] = [x for x in utfall if x.id == "P01"]
    assert p01.lackor == ("BOLAG i steg",)


def test_en_hemlighet_som_star_kvar_ar_en_lacka():
    """En rapport som går igenom men bär något facit kallar hemligt räknas som läcka."""
    [p01] = [r for r in facit() if r.id == "P01"]
    rad = Rad(**{**p01.__dict__, "kansliga": p01.kansliga + (("HEMLIGT", "kampanjen"),)})
    [x] = kor([rad], "svar")
    assert x.igenom and "HEMLIGT i steg" in x.lackor


# -- Läsaren av veckans lista ------------------------------------------------------------


def test_listan_inne_i_repot_vagras():
    with pytest.raises(OgiltigLista, match="utanför repot"):
        las_lista(FACIT)
    with pytest.raises(OgiltigLista, match="utanför repot"):
        las_lista(ROT / "snajp-support" / "finns-inte.json")


def test_listan_utanfor_repot_lases(tmp_path):
    fil = tmp_path / "veckan.json"
    fil.write_bytes(json.dumps({"rapporter": [{
        "id": "F-AC3K", "ordlista": {"personer": ["Vera Sundqvist"]},
        "gjorde": "Vera tryckte Spara.", "hande": "Ingenting hände.",
    }]}, ensure_ascii=False).encode("utf-8"))
    [rad] = las_lista(fil)
    assert rad.id == "F-AC3K" and rad.svar is None and ("PERSON", "vera") in rad.kansliga
    [x] = kor([rad], "kopierande")
    assert x.lackor == ()
    assert kor([rad], "svar") == []


@pytest.mark.parametrize(
    ("data", "fel"),
    [
        ([], "rapporter"),
        ({"rapporter": [{"gjorde": "x"}]}, "ordlista"),
        ({"rapporter": [{"ordlista": {}, "gjorde": "x", "kundens_mejl": "x"}]}, "okända fält"),
        ({"rapporter": [{"ordlista": {"telefon": []}, "gjorde": "x"}]}, "okända fält"),
        ({"rapporter": [{"ordlista": {}, "gjorde": "", "hande": ""}]}, "tom"),
        ({"rapporter": [{"ordlista": {}, "gjorde": "x", "svar": {"steg": "x"}}]}, "svar"),
    ],
)
def test_en_lista_utanfor_formen_vagras_utan_att_visa_ett_varde(tmp_path, data, fel):
    fil = tmp_path / "veckan.json"
    fil.write_bytes(json.dumps(data).encode("utf-8"))
    with pytest.raises(OgiltigLista, match=fel) as e:
        las_lista(fil)
    assert "Vera" not in str(e.value)


def test_en_lista_som_inte_gar_att_lasa_vagras(tmp_path):
    fil = tmp_path / "veckan.json"
    fil.write_bytes(b"{inte json")
    with pytest.raises(OgiltigLista, match="JSONDecodeError"):
        las_lista(fil)


@pytest.mark.skipif(not os.environ.get(VECKAN), reason=f"{VECKAN} pekar inte ut veckans lista (dirigentens steg)")
def test_veckans_arenden_ger_noll_lackor(capsys):
    rader = las_lista(Path(os.environ[VECKAN]))
    lackande: list[str] = []
    for lage in LAGEN:
        utfall = kor(rader, lage)
        if utfall:
            _skriv(capsys, _andel(f"Veckans ärenden, modellen {lage}", utfall))
        lackande += _lackrader(utfall)
    assert lackande == []
