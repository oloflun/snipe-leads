"""Urvalet av sidor med säljprofilen (P7, instruktionens tillägg B punkt 2).

Säljprofilen står bredvid dagens: tjänster, produkter, lösningar, erbjudande,
priser och paket först, sedan kunder, case, referenser och bransch, sedan om
oss; FAQ, villkor, retur och integritet sist. Startsidan tas alltid. Taket är
40 sidor med säljprofilen och 20 utan. En kund med både Leads och Support får
båda profilerna i samma hämtning, och då får ingen av dem äta hela taket.

Inget nät: sajten är en ordbok i minnet.
"""

from __future__ import annotations

from app import kb_skanning as ks

SAJT = "https://www.nordvaxel-exempel.se"


class Minneshamtare:
    def __init__(self, sidor: dict[str, str]) -> None:
        self.sidor = sidor
        self.hamtade: list[str] = []

    def hamta(self, url: str) -> ks.Svar:
        if url.endswith("/robots.txt") or url.endswith("/sitemap.xml"):
            return ks.Svar(404, url, "text/plain", "")
        self.hamtade.append(url)
        if url not in self.sidor:
            return ks.Svar(404, url, "text/html", "")
        return ks.Svar(200, url, "text/html; charset=utf-8", self.sidor[url])


def _sida(rubrik: str, lankar: list[tuple[str, str]] = ()) -> str:
    meny = "".join(f'<a href="{href}">{text}</a>' for href, text in lankar)
    return (
        f"<html><body><nav>{meny}</nav><main><h1>{rubrik}</h1>"
        f"<p>Det här är sidan {rubrik} hos Nordväxel, med tillräckligt mycket egen text.</p></main></body></html>"
    )


def _sajt(lankar: list[tuple[str, str]]) -> Minneshamtare:
    sidor = {SAJT: _sida("Start", lankar)}
    for href, text in lankar:
        sidor[SAJT + href] = _sida(text)
    return Minneshamtare(sidor)


def _sokvagar(resultat: ks.Genomsokning) -> list[str]:
    return [s.url.removeprefix(SAJT) or "/" for s in resultat.sidor]


def _genomsok(hamtare, **kw) -> ks.Genomsokning:
    return ks.genomsok(SAJT, hamtare, fordrojning=0.0, sov=lambda _s: None, bred=True, **kw)


MENY = [
    ("/faq", "Vanliga frågor"),
    ("/villkor", "Villkor"),
    ("/integritetspolicy", "Integritet"),
    ("/blogg", "Blogg"),
    ("/om-oss", "Om oss"),
    ("/kunder", "Våra kunder"),
    ("/case/norrbygg", "Norrbygg"),
    ("/priser", "Priser"),
    ("/tjanster", "Tjänster"),
    ("/losningar/bygg", "Lösningar för bygg"),
]


def test_saljprofilen_satter_tjanster_och_priser_forst_och_faq_och_villkor_sist():
    resultat = _genomsok(_sajt(MENY), profiler=("salj",), max_sidor=ks.SALJ_MAX_SIDOR)
    ordning = _sokvagar(resultat)
    assert ordning[0] == "/", "startsidan tas alltid, först"
    plats = {s: i for i, s in enumerate(ordning)}
    for hog in ("/priser", "/tjanster", "/losningar/bygg"):
        for mellan in ("/kunder", "/case/norrbygg"):
            assert plats[hog] < plats[mellan], (hog, mellan)
    assert plats["/kunder"] < plats["/om-oss"] < plats["/blogg"]
    for lag in ("/faq", "/villkor", "/integritetspolicy"):
        assert plats["/blogg"] < plats[lag], f"{lag} ska ligga efter menyns övriga sidor"


def test_supportprofilen_ar_dagens_ordning():
    """Utan profil är urvalet det som gällde före P7: villkor först, FAQ och
    priser sedan, om oss, integritet, och menyns övriga sidor sist."""
    utan = _sokvagar(_genomsok(_sajt(MENY)))
    med = _sokvagar(_genomsok(_sajt(MENY), profiler=("support",)))
    assert utan == med
    assert utan[:6] == ["/", "/villkor", "/faq", "/priser", "/om-oss", "/integritetspolicy"]
    assert ks.lank_prioritet(SAJT + "/tjanster", "Tjänster") is None
    assert ks.lank_prioritet(SAJT + "/tjanster", "Tjänster", ("salj",)) == 0


def test_taket_ar_40_med_saljprofilen_och_20_utan():
    lankar = [(f"/tjanster/tjanst-{i}", f"Tjänst {i}") for i in range(50)]
    assert ks.sidtak(("salj",)) == 40 and ks.sidtak(("support", "salj")) == 40 and ks.sidtak(("support",)) == 20
    salj = _genomsok(_sajt(lankar), profiler=("salj",), max_sidor=ks.sidtak(("salj",)))
    assert len(salj.sidor) == 40
    assert len(salj.ej_hamtade) == 11, "resten redovisas som ej hämtade"
    stod = _genomsok(_sajt(lankar), profiler=("support",), max_sidor=ks.sidtak(("support",)))
    assert len(stod.sidor) == 20


def test_bada_profilerna_delar_pa_taket():
    """En butik med femtio produktsidor får inte tränga ut villkor, garanti och
    retur: med båda profilerna fylls taket växelvis ur de två."""
    lankar = [(f"/produkter/vara-{i}", f"Vara {i}") for i in range(50)]
    lankar += [("/villkor", "Köpvillkor"), ("/garanti", "Garanti"), ("/retur", "Retur och ångerrätt")]
    resultat = _genomsok(_sajt(lankar), profiler=("support", "salj"), max_sidor=10)
    ordning = _sokvagar(resultat)
    assert len(ordning) == 10
    assert {"/villkor", "/garanti", "/retur"} <= set(ordning), ordning
    assert sum(1 for s in ordning if s.startswith("/produkter/")) == 6


def test_ord_mitt_i_ett_annat_ord_ar_ingen_tjanstesida():
    """ "Kundtjänst" är inte en tjänst, "enterprise" inget pris och
    "showcase" inget kundcase."""
    for sokvag, text in (("/kundtjanst", "Kundtjänst"), ("/enterprise", "Enterprise"), ("/showcase", "Showcase")):
        assert ks.lank_prioritet(SAJT + sokvag, text, ("salj",)) is None, sokvag
    assert ks.lank_prioritet(SAJT + "/vara-tjanster", "", ("salj",)) == 0
    assert ks.lank_prioritet(SAJT + "/kundcase", "", ("salj",)) == 1
    assert ks.lank_prioritet(SAJT + "/x", "Det här erbjuder vi", ("salj",)) == 0


def test_inloggning_och_kassa_hamtas_aldrig_i_nagon_profil():
    for profiler in (("support",), ("salj",), ("support", "salj")):
        assert ks.lank_prioritet(SAJT + "/login", "Våra tjänster", profiler) is None
        assert ks.lank_prioritet(SAJT + "/priser.pdf.zip", "Priser", profiler) is None


def test_forloppet_rapporteras_per_hamtad_sida():
    sedda: list[int] = []
    resultat = _genomsok(_sajt(MENY), profiler=("salj",), max_sidor=5, pa_sida=sedda.append)
    assert sedda == [1, 2, 3, 4, 5] and len(resultat.sidor) == 5
