"""Hela flödet mot en sparad kopia av en sajt (P7, tillägg B punkt 10).

Sajten i `tests/fixtures/kb_saljsajt/` är skriven för testet: ett påhittat
telefonibolag med startsida, tjänstesida med flikar, prissida, kundcase, om
oss, vanliga frågor i utfällbara block och villkor. Flödet ska ge fakta i minst
fyra av sex slag, varje med ett citat som står i sidan, och inget faktum med en
påhittad siffra eller ett påhittat citat.

VAD TESTET MÄTER. Modellen är en stubbe som lämnar en fast lista: riktiga
uppgifter med citat ur sidorna, och bredvid dem påhittade. Testet visar alltså
att urvalet hämtar rätt sidor, att texten i dolda flikar och utfällbara block
läses, att kontrollen i kod släpper igenom det belagda och kasserar det
påhittade, och att fakta knyts till produkt och blir artiklar. Det säger
ingenting om hur träffsäker en riktig modell är: det går bara att mäta med
riktiga anrop, som inte görs härifrån.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

import pytest

from app import kb_skanning as ks
from app.config import SALJSLAG

SAJT = "https://www.nordvaxel-exempel.se"
FIXTURER = Path(__file__).parent / "fixtures" / "kb_saljsajt"
PRODUKTER = [{"namn": "Mobil växel", "nytta": "Hela företaget svarar i mobilen"}]


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _u(sokvag: str) -> str:
    return SAJT + sokvag


#: Det stubben lämnar. De första är belagda: citatet står på sidan som anges.
BELAGDA = [
    # Synlig flik.
    {"slag": "erbjudande", "produkt": "Mobil växel", "source_url": _u("/tjanster"),
     "text": "Med mobil växel svarar hela företaget i mobilen, på kontoret eller ute på bygget.",
     "citat": "Med mobil växel svarar hela företaget i mobilen."},
    # DOLD flik (hidden): finns i sidan fast den inte syns.
    {"slag": "erbjudande", "produkt": "Fast telefoni", "source_url": _u("/tjanster"),
     "text": "Fast telefoni ger bordstelefoner som kopplas till samma växel som mobilerna.",
     "citat": "Telefonerna kopplas till samma växel som mobilerna, så att ett samtal kan flyttas mellan dem."},
    {"slag": "erbjudande", "produkt": "Upphandling", "source_url": _u("/tjanster"),
     "text": "Vid en upphandling jämför Nordväxel de tre stora operatörerna och förhandlar avtalet.",
     "citat": "jämför de tre stora operatörerna och förhandlar avtalet"},
    {"slag": "malgrupp", "produkt": "Mobil växel", "source_url": _u("/tjanster"),
     "text": "Mobil växel passar företag med 3 till 50 anställda.",
     "citat": "Passar företag med 3 till 50 anställda"},
    # Hela företaget.
    {"slag": "malgrupp", "produkt": "", "source_url": _u(""),
     "text": "Nordväxel vänder sig till hantverkare, byggfirmor och andra mindre företag i Norrland.",
     "citat": "Vi hjälper hantverkare, byggfirmor och andra mindre företag i Norrland"},
    {"slag": "problem", "produkt": "", "source_url": _u(""),
     "text": "Samtal till kontoret blir obesvarade när alla är ute på bygget, och kunden ringer nästa firma.",
     "citat": "Samtal som kommer in till kontoret medan alla är ute på bygget blir obesvarade"},
    {"slag": "skillnad", "produkt": "Nordväxel", "source_url": _u("/om-oss"),
     "text": "Nordväxel säljer inga abonnemang och får ingen provision från operatörerna.",
     "citat": "Vi säljer inga abonnemang och får ingen provision från operatörerna."},
    # Priset står i citatet: tabellraden är en rad, så tjänsten och priset
    # ryms i samma citat (granskningen 2026-12-05, 1.1 och 2.10).
    {"slag": "pris", "produkt": "Mobil växel", "source_url": _u("/priser"),
     "text": "Mobil växel kostar 149 kr per användare.",
     "citat": "Mobil växel 149 kr per användare"},
    {"slag": "bevis", "produkt": "Mobil växel", "source_url": _u("/kundcase/norrbygg"),
     "text": "Norrbyggs telefonikostnad sjönk med 30 procent första året.",
     "citat": "Telefonikostnaden sjönk med 30 procent första året"},
    # Typografiska citattecken på sidan, raka i modellens citat.
    {"slag": "bevis", "produkt": "Mobil växel", "source_url": _u("/kundcase/norrbygg"),
     "text": "Norrbyggs kontorschef säger att de slapp tre växlar och fick en.",
     "citat": '"Vi slapp tre växlar och fick en. Nu svarar den som är ledig"'},
    {"slag": "bevis", "produkt": "", "source_url": _u("/kundcase"),
     "text": "Över 300 företag i Västerbotten och Norrbotten har bytt växel med Nordväxel.",
     "citat": "Över 300 företag i Västerbotten och Norrbotten har bytt växel med oss"},
    # Svaret i ett UTFÄLLBART block (hidden), under sin fråga.
    {"slag": "erbjudande", "produkt": "", "source_url": _u("/vanliga-fragor"),
     "text": "Kunden behåller sina nummer, och flytten tar normalt fem arbetsdagar.",
     "citat": "Vi flyttar numren åt er, och flytten tar normalt fem arbetsdagar."},
]

#: Och de påhittade, med skälet kontrollen ska ge.
PAHITTADE = [
    # Påhittad siffra: sidan säger 30 procent, inte 45.
    ({"slag": "bevis", "produkt": "Mobil växel", "source_url": _u("/kundcase/norrbygg"),
      "text": "Norrbyggs telefonikostnad sjönk med 45 procent första året.",
      "citat": "Telefonikostnaden sjönk med 30 procent första året"}, "siffror som inte står i citatet"),
    # En ANNAN tjänsts pris: 89 kr står på prissidan (Fast telefoni), men inte
    # i citatet. Före rättningen gick det igenom, eftersom talet prövades mot
    # hela sidan.
    ({"slag": "pris", "produkt": "Mobil växel", "source_url": _u("/priser"),
      "text": "Mobil växel kostar 89 kr per användare och månad.",
      "citat": "Mobil växel har ingen bindningstid och sägs upp en månad i taget."},
     "siffror som inte står i citatet"),
    # Ett citat över två tabellrader: slutet på Mobil växels rad och början på
    # nästa. Ihopfogat flyttar det innehållet till fel tjänst.
    ({"slag": "erbjudande", "produkt": "Fast telefoni", "source_url": _u("/priser"),
      "text": "I Fast telefoni ingår köer, hänvisning, öppettider och app.",
      "citat": "Köer, hänvisning, öppettider och app Fast telefoni"}, "citatet står inte på sidan"),
    # En länk som inte står i citatet: en instruktion på en sida får aldrig bli
    # en adress i ett mejl.
    ({"slag": "erbjudande", "produkt": "", "source_url": _u("/om-oss"),
      "text": "Boka en genomgång på www.evil-exempel.se så får ni gratis installation.",
      "citat": "Vi säljer inga abonnemang och får ingen provision från operatörerna."},
     "länk eller adress som inte står i citatet"),
    # Påhittat citat: meningen står ingenstans.
    ({"slag": "skillnad", "produkt": "", "source_url": _u("/om-oss"),
      "text": "Nordväxel är Norrlands mest omtyckta telefonibolag.",
      "citat": "Vi är Norrlands mest omtyckta telefonibolag enligt våra kunder"}, "citatet står inte på sidan"),
    # Citatet finns, men på en annan sida än den som anges.
    ({"slag": "bevis", "produkt": "", "source_url": _u("/om-oss"),
      "text": "Över 300 företag har bytt växel med Nordväxel.",
      "citat": "Över 300 företag i Västerbotten och Norrbotten har bytt växel med oss"}, "citatet står inte på sidan"),
    # Pris på en sida utan pris.
    ({"slag": "pris", "produkt": "", "source_url": _u("/om-oss"),
      "text": "Priset är lägre än hos operatörerna.",
      "citat": "Därför kan vi rekommendera det avtal som är bäst för er"}, "prisfaktum när sidan saknar pris"),
    # Texten i en dold kampanjruta (modal) läses inte, så citatet står inte i underlaget.
    ({"slag": "pris", "produkt": "", "source_url": _u("/tjanster"),
      "text": "Nya prenumeranter får rabatt första året.",
      "citat": "Tio procent rabatt första året för nya prenumeranter."}, "citatet står inte på sidan"),
    # En sida som aldrig hämtades (robots.txt förbjuder den).
    ({"slag": "erbjudande", "produkt": "", "source_url": _u("/login"),
      "text": "Kunderna loggar in för att ställa in växeln.",
      "citat": "Logga in för att ställa in er växel i appen"}, "källan är inte en av sidorna i underlaget"),
    # SANT MEN KASSERAT. Citatet står på tjänstesidan, men uppgiften handlar om
    # vad det kostar och tjänstesidan bär inget pris i kronor. Regeln "pris
    # kasseras när sidan saknar pris" (tillägg B punkt 5) gäller också ett
    # prisvillkor utan belopp. Det är med flit hellre en uppgift för lite.
    ({"slag": "pris", "produkt": "Upphandling", "source_url": _u("/tjanster"),
      "text": "Upphandlingen kostar ingenting om inget bättre avtal hittas.",
      "citat": "Ni betalar ingenting om vi inte hittar ett bättre avtal än det ni har."},
     "prisfaktum när sidan saknar pris"),
]


def _modell(mottagna: list[tuple[str, str]]):
    """Stubben: lämnar de uppgifter vars sida finns i anropets underlag (plus
    de påhittade, alltid). Ingen riktig modell anropas."""

    async def anropa(system: str, meddelande: str) -> str:
        mottagna.append((system, meddelande))
        i_underlaget = [f for f in BELAGDA if f"source={f['source_url']!r}" in meddelande]
        return json.dumps({"fakta": i_underlaget + [f for f, _ in PAHITTADE]}, ensure_ascii=False)

    return anropa


async def _skanna(**kw) -> tuple[dict, ks.SimuleradHamtare, list[tuple[str, str]]]:
    hamtare = ks.SimuleradHamtare(FIXTURER, SAJT)
    mottagna: list[tuple[str, str]] = []
    resultat = await ks.skanna(
        SAJT, "Nordväxel", _modell(mottagna), hamtare=hamtare, fordrojning=0.0,
        profiler=("salj",), produkter=PRODUKTER, **kw,
    )
    return resultat, hamtare, mottagna


def _ra_sidtext(url: str) -> str:
    """Den sparade sidans text, framtagen HÄR och inte av koden som testas:
    taggarna bort, entiteter avkodade, blanksteg hopdragna, gemener."""
    namn = url.removeprefix(SAJT).strip("/").replace("/", "__") or "index"
    ra = (FIXTURER / f"{namn}.html").read_text(encoding="utf-8")
    text = html.unescape(re.sub(r"<[^>]+>", " ", ra)).replace(" ", " ")
    text = text.replace("”", '"').replace("“", '"')
    return " ".join(text.split()).casefold()


@pytest.mark.anyio
async def test_urvalet_hamtar_tjanster_priser_och_kundcase_och_aldrig_inloggningen():
    resultat, hamtare, _ = await _skanna()
    lasta = [s["url"] for s in resultat["lasta_sidor"]]
    assert lasta[0] == SAJT
    for sokvag in ("/tjanster", "/priser", "/kundcase", "/kundcase/norrbygg", "/om-oss", "/vanliga-fragor", "/villkor"):
        assert _u(sokvag) in lasta, sokvag
    # Säljprofilen: tjänster och priser före om oss, FAQ och villkor sist.
    plats = {u: i for i, u in enumerate(lasta)}
    assert max(plats[_u("/tjanster")], plats[_u("/priser")]) < plats[_u("/om-oss")]
    assert plats[_u("/om-oss")] < min(plats[_u("/vanliga-fragor")], plats[_u("/villkor")])
    assert _u("/login") not in hamtare.hamtade, "robots.txt förbjuder /login"
    assert resultat["js"] == {
        "lage": "oppet", "behovde": [], "hamtade": [], "ej_hamtade": [], "anrop": 0, "misslyckade": 0,
    }


@pytest.mark.anyio
async def test_fakta_i_minst_fyra_av_sex_slag_och_varje_citat_star_i_sidan():
    resultat, _, _ = await _skanna()
    salj = resultat["salj"]
    belagg = [(a["slag"], a["produkt"], b) for a in salj["artiklar"] for b in a["belagg"]]
    assert salj["fakta"] == len(BELAGDA) == len(belagg)

    slag_med_fakta = {slag for slag, antal in salj["per_slag"].items() if antal}
    assert len(slag_med_fakta) >= 4, slag_med_fakta
    assert slag_med_fakta == set(SALJSLAG), "fixturen bär alla sex slagen"

    for _slag, _produkt, post in belagg:
        sidtext = _ra_sidtext(post["source_url"])
        citat = " ".join(post["citat"].replace("”", '"').split()).casefold()
        assert citat in sidtext, f"citatet står inte i den sparade sidan: {post['citat']!r}"
        # Inget tal i faktumet som inte står på sidan.
        assert ks.obelagda_siffror(post["text"], sidtext) == [], post["text"]


@pytest.mark.anyio
async def test_det_pahittade_kasseras_med_skal():
    resultat, _, _ = await _skanna()
    salj = resultat["salj"]
    kasserade = {(k["text"], k["skal"]) for k in salj["kasserade"]}
    assert kasserade == {(f["text"], skal) for f, skal in PAHITTADE}
    assert salj["kasserade_antal"] == len(PAHITTADE)
    godkanda = {b["text"] for a in salj["artiklar"] for b in a["belagg"]}
    assert not godkanda & {f["text"] for f, _ in PAHITTADE}
    assert "45" not in json.dumps(salj["artiklar"], ensure_ascii=False)


@pytest.mark.anyio
async def test_dolda_flikar_och_utfallbara_block_ar_lasta():
    """Två av de belagda uppgifterna står bara i dolt innehåll. Utan steg 3
    hade deras citat inte funnits i underlaget, och de hade kasserats."""
    _, _, mottagna = await _skanna()
    underlag = "\n".join(m for _s, m in mottagna)
    assert "Telefonerna kopplas till samma växel som mobilerna" in " ".join(underlag.split())  # dold flik
    assert "# Kan vi behålla våra nummer?" in underlag  # frågan i ett utfällbart block
    assert "flytten tar normalt fem arbetsdagar" in underlag  # och svaret under den
    assert "# Hur snabbt kommer vi igång?" in underlag  # <summary>
    assert "Tio procent rabatt" not in underlag and "Vi använder kakor" not in underlag
    assert "Meny" not in [rad.strip("# ") for rad in underlag.splitlines()]


@pytest.mark.anyio
async def test_fakta_knyts_till_produkt_och_blir_en_artikel_per_produkt_och_slag():
    resultat, _, _ = await _skanna()
    salj = resultat["salj"]
    artiklar = {a["title"]: a for a in salj["artiklar"]}
    assert set(artiklar) == {
        "Mobil växel: Vad ni säljer", "Mobil växel: För vem", "Mobil växel: Pris och villkor", "Mobil växel: Bevis",
        "Fast telefoni: Vad ni säljer", "Upphandling: Vad ni säljer",
        "Nordväxel: Vad ni säljer", "Nordväxel: För vem", "Nordväxel: Problemet det löser",
        "Nordväxel: Skillnad mot alternativen", "Nordväxel: Bevis",
    }
    bevis = artiklar["Mobil växel: Bevis"]
    assert bevis["category"] == "salj" and bevis["slag"] == "bevis" and bevis["produkt"] == "Mobil växel"
    assert bevis["content"] == (
        "- Norrbyggs telefonikostnad sjönk med 30 procent första året.\n"
        "- Norrbyggs kontorschef säger att de slapp tre växlar och fick en."
    )
    assert [b["source_url"] for b in bevis["belagg"]] == [_u("/kundcase/norrbygg")] * 2
    assert all(a["ersatter_artikel_id"] is None for a in salj["artiklar"])
    # Bolagets eget namn är ingen produkt: det gäller hela företaget.
    assert artiklar["Nordväxel: Skillnad mot alternativen"]["produkt"] is None
    # Tjänster som inte finns bland kundens produkter föreslås som nya.
    assert [(p["namn"], p["fakta"]) for p in salj["foreslagna_produkter"]] == [("Fast telefoni", 1), ("Upphandling", 1)]
    assert salj["foreslagna_produkter"][0]["beskrivning"].startswith("Fast telefoni ger bordstelefoner")
    # Utan supportprofilen skrivs inga supportutkast.
    assert resultat["artiklar"] == [] and resultat["profiler"] == ["salj"]


@pytest.mark.anyio
async def test_samma_sajt_en_gang_till_ger_inga_forslag_och_en_andrad_sida_ger_ett():
    forsta, _, _ = await _skanna()
    befintliga = [
        {**a, "id": f"artikel-{i}", "ursprung": "webbplats"} for i, a in enumerate(forsta["salj"]["artiklar"])
    ]
    andra, _, _ = await _skanna(befintliga=befintliga)
    assert andra["salj"]["artiklar"] == [] and andra["salj"]["foraldrade"] == []
    assert andra["salj"]["oforandrade"] == len(befintliga)

    # Kunden höjer priset: raden i tabellen säger 179 kr, inte 149.
    class AndradSajt(ks.SimuleradHamtare):
        def hamta(self, url: str) -> ks.Svar:
            svar = super().hamta(url)
            if url == _u("/priser"):
                assert "149&nbsp;kr per användare" in svar.text
                svar.text = svar.text.replace("149&nbsp;kr per användare", "179 kr per användare")
            return svar

    tredje = await ks.skanna(
        SAJT, "Nordväxel", _modell([]), hamtare=AndradSajt(FIXTURER, SAJT), fordrojning=0.0,
        profiler=("salj",), produkter=PRODUKTER, befintliga=befintliga,
    )
    salj = tredje["salj"]
    # Stubben lämnar samma lista som förut. Det gamla faktumet om priset har
    # inte längre sitt citat på sidan: det kasseras som nytt och faller bort som gammalt.
    assert [f["citat"] for f in salj["foraldrade"]] == ["Mobil växel 149 kr per användare"]
    assert salj["artiklar"] == [], "artikelns enda faktum föll bort: den redovisas, och ersätts inte med ingenting"
    assert salj["foraldrade"][0]["title"] == "Mobil växel: Pris och villkor"
    assert salj["oforandrade"] == len(befintliga) - 1


@pytest.mark.anyio
async def test_en_tillagd_sida_hamtas_ensam_och_utanfor_webbplatsen_nekas():
    hamtare = ks.SimuleradHamtare(FIXTURER, SAJT)
    resultat = await ks.skanna(
        SAJT, "Nordväxel", _modell([]), hamtare=hamtare, fordrojning=0.0, profiler=("salj",), produkter=PRODUKTER,
        adresser=[_u("/kundcase/norrbygg"), "https://www.annan-exempel.se/tjanster", _u("/login"), "ftp://x.se/a"],
        bara_adresser=True,
    )
    assert [s["url"] for s in resultat["lasta_sidor"]] == [_u("/kundcase/norrbygg")]
    assert _u("/tjanster") not in hamtare.hamtade and SAJT not in hamtare.hamtade, "ingen genomsökning"
    assert resultat["ej_lasta"]["blockerade"] == [_u("/login")]
    assert {(f["url"], f["orsak"]) for f in resultat["ej_lasta"]["fel"]} == {
        ("https://www.annan-exempel.se/tjanster", "adressen ligger inte på er webbplats"),
        ("ftp://x.se/a", "adressen går inte att läsa"),
    }
    assert {a["title"] for a in resultat["salj"]["artiklar"]} == {"Mobil växel: Bevis"}


@pytest.mark.anyio
async def test_sidornas_orsak_bar_en_stabil_kod_for_ytan():
    """Granskningen av gränssnitten 2026-12-06 (S5): `orsak` är en svensk mening och syntes som den
    stod i det engelska gränssnittet. Varje fel bär nu `orsak_kod` (och `http_status`, `till`), så att
    ytan skriver texten på båda språken. Meningen står kvar för äldre läsare och loggen."""

    class Sajt(ks.SimuleradHamtare):
        def hamta(self, url: str) -> ks.Svar:
            if url.endswith("/tom"):
                self.hamtade.append(url)
                return ks.Svar(200, url, "application/pdf", "%PDF")
            if url.endswith("/flyttad"):
                self.hamtade.append(url)
                return ks.Svar(200, "https://www.annan-exempel.se/", "text/html", "<p>x</p>")
            if url.endswith("/seg"):
                self.hamtade.append(url)
                raise ks.HamtningsFel("sidan tog för lång tid att hämta", kod="tog_for_lang_tid")
            return super().hamta(url)

    resultat = await ks.skanna(
        SAJT, "Nordväxel", _modell([]), hamtare=Sajt(FIXTURER, SAJT), fordrojning=0.0, profiler=("salj",), produkter=PRODUKTER,
        adresser=[_u("/finns-inte"), _u("/tom"), _u("/flyttad"), _u("/seg"), "https://www.annan-exempel.se/tjanster", "ftp://x.se/a"],
        bara_adresser=True,
    )
    koder = {f["url"]: (f["orsak_kod"], f.get("http_status"), f.get("till")) for f in resultat["ej_lasta"]["fel"]}
    assert koder == {
        _u("/finns-inte"): ("http", 404, None),
        _u("/tom"): ("inte_html", None, None),
        _u("/flyttad"): ("omdirigerad", None, "annan-exempel.se"),
        _u("/seg"): ("tog_for_lang_tid", None, None),
        "https://www.annan-exempel.se/tjanster": ("utanfor_sajten", None, None),
        "ftp://x.se/a": ("adress_olaslig", None, None),
    }
    assert all(f["orsak"] for f in resultat["ej_lasta"]["fel"]), "meningen står kvar"


def test_hamtningsfel_bar_sin_kod():
    assert ks.HamtningsFel("ConnectError").kod == "natfel"
    assert ks.HamtningsFel("adressen är inte publik", kod="inte_publik").kod == "inte_publik"
