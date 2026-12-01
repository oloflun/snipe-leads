"""Sitemapen i webbplatsskanningen (app/kb_skanning.py, 2026-12-01).

Förut hittade genomsökningen bara det som var länkat från startsidan. En sida
två klick in (ett enskilt paket, en policy i en undermeny) lästes aldrig.
Sitemapen är sajtens egen lista över sina sidor, och läses nu först.
Inga nätanrop.
"""

from __future__ import annotations

import pytest

from app import kb_skanning as ks

SAJT = "https://www.exempelkund.se"


def _html(text: str, lankar: str = "") -> str:
    return f"<html><body><nav>{lankar}</nav><main><h1>{text}</h1><p>{text} " * 3 + "</p></main></body></html>"


def _sitemap(*adresser: str) -> str:
    return "<?xml version='1.0'?><urlset>" + "".join(f"<url><loc>{a}</loc></url>" for a in adresser) + "</urlset>"


class Hamtare:
    """Sidor ur en ordbok. robots.txt och sitemap.xml svarar 404 om de inte finns med."""

    def __init__(self, sidor: dict[str, str], *, trasiga: tuple[str, ...] = ()) -> None:
        self.sidor = sidor
        self.trasiga = trasiga
        self.hamtade: list[str] = []

    def hamta(self, url: str) -> ks.Svar:
        self.hamtade.append(url)
        if url in self.trasiga:
            raise ks.HamtningsFel("anslutningen bröts")
        if url not in self.sidor:
            return ks.Svar(404, url, "text/plain", "")
        typ = "application/xml" if url.endswith(".xml") else "text/plain" if url.endswith(".txt") else "text/html"
        return ks.Svar(200, url, typ, self.sidor[url])


def _sok(hamtare: Hamtare, **kw) -> ks.Genomsokning:
    return ks.genomsok(SAJT, hamtare, fordrojning=0, sov=lambda _: None, **kw)


def _sidor(resultat: ks.Genomsokning) -> list[str]:
    return [s.url.replace(SAJT, "") or "/" for s in resultat.sidor]


def test_en_villkorssida_som_bara_star_i_sitemapen_hittas():
    """Den viktigaste sidan för en supportagent ligger ofta i sidfoten på en
    undersida. Står den i sitemapen hämtas den, också i den smala skanningen."""
    villkor = SAJT + "/kopvillkor"
    assert ks.lank_prioritet(villkor) is not None, "testet förutsätter att adressen är prioriterad"
    hamtare = Hamtare({
        SAJT: _html("Välkommen till oss"),
        SAJT + "/sitemap.xml": _sitemap(SAJT, villkor),
        villkor: _html("Köpvillkor: fjorton dagars ångerrätt"),
    })

    resultat = _sok(hamtare)

    assert "/kopvillkor" in _sidor(resultat)
    assert resultat.sitemap_adresser == 2


def test_smal_skanning_tar_inte_sitemapens_ovriga_sidor_men_bred_gor_det():
    paket = SAJT + "/paket/kontor"
    assert ks.lank_prioritet(paket) is None, "testet förutsätter en adress utan prioriterat ord"
    sidor = {
        SAJT: _html("Startsida", '<a href="/om-oss-sidan">Vi som jobbar här</a>'),
        SAJT + "/sitemap.xml": _sitemap(paket),
        paket: _html("Kontorspaketet med väggskåp"),
        SAJT + "/om-oss-sidan": _html("Vi som jobbar här"),
    }

    assert "/paket/kontor" not in _sidor(_sok(Hamtare(dict(sidor))))

    brett = _sidor(_sok(Hamtare(dict(sidor)), bred=True))
    assert "/paket/kontor" in brett
    # Menyn är det sajten själv lyfter fram: den går före sitemapens övriga sidor.
    assert brett.index("/om-oss-sidan") < brett.index("/paket/kontor")


def test_sitemapen_som_robots_pekar_ut_anvands():
    egen = SAJT + "/kartor/sidor.xml"
    villkor = SAJT + "/kopvillkor"
    hamtare = Hamtare({
        SAJT + "/robots.txt": f"User-agent: *\nAllow: /\nSitemap: {egen}\n",
        SAJT: _html("Startsida"),
        egen: _sitemap(villkor),
        villkor: _html("Köpvillkor"),
    })

    resultat = _sok(hamtare)

    assert "/kopvillkor" in _sidor(resultat)
    assert egen in hamtare.hamtade
    assert SAJT + "/sitemap.xml" not in hamtare.hamtade


def test_sitemapindex_foljs_men_bara_ett_par_filer():
    villkor = SAJT + "/kopvillkor"
    delar = [SAJT + f"/sitemap-{n}.xml" for n in range(1, 8)]
    index = "<sitemapindex>" + "".join(f"<sitemap><loc>{d}</loc></sitemap>" for d in delar) + "</sitemapindex>"
    sidor = {SAJT: _html("Startsida"), SAJT + "/sitemap.xml": index, villkor: _html("Köpvillkor")}
    sidor[delar[0]] = _sitemap(villkor)
    for d in delar[1:]:
        sidor[d] = _sitemap(SAJT + "/kopvillkor-extra")
    hamtare = Hamtare(sidor)

    resultat = _sok(hamtare)

    assert "/kopvillkor" in _sidor(resultat)
    lasta = [u for u in hamtare.hamtade if u.endswith(".xml")]
    assert len(lasta) == ks.MAX_SITEMAP_FILER, lasta


def test_adresser_pa_andra_domaner_och_robotssparrade_sidor_hamtas_inte():
    sparrad = SAJT + "/kopvillkor-internt"
    hamtare = Hamtare({
        SAJT + "/robots.txt": "User-agent: *\nDisallow: /kopvillkor-internt\n",
        SAJT: _html("Startsida"),
        SAJT + "/sitemap.xml": _sitemap("https://elak.example/kopvillkor", sparrad, SAJT + "/kopvillkor"),
        SAJT + "/kopvillkor": _html("Köpvillkor"),
        sparrad: _html("Ska inte läsas"),
    })

    resultat = _sok(hamtare)

    assert not [u for u in hamtare.hamtade if "elak.example" in u]
    assert sparrad not in hamtare.hamtade
    assert sparrad in resultat.blockerade
    assert "/kopvillkor" in _sidor(resultat)
    # Bara adresserna på sajtens egen domän räknas.
    assert resultat.sitemap_adresser == 2


def test_utan_sitemap_gar_skanningen_som_forut():
    hamtare = Hamtare({SAJT: _html("Startsida", '<a href="/kopvillkor">Köpvillkor</a>'),
                       SAJT + "/kopvillkor": _html("Köpvillkor")})
    resultat = _sok(hamtare)
    assert _sidor(resultat) == ["/", "/kopvillkor"]
    assert resultat.sitemap_adresser == 0 and resultat.fel == []


def test_en_sitemap_som_inte_gar_att_hamta_faller_inte_skanningen():
    hamtare = Hamtare({SAJT: _html("Startsida")}, trasiga=(SAJT + "/sitemap.xml",))
    resultat = _sok(hamtare)
    assert _sidor(resultat) == ["/"] and resultat.sitemap_adresser == 0


def test_stangd_robots_stoppar_ocksa_sitemapen():
    """Går robots.txt inte att läsa är allt förbjudet (RFC 9309). Då hämtas
    inte heller sitemapen."""
    hamtare = Hamtare({SAJT: _html("Startsida"), SAJT + "/sitemap.xml": _sitemap(SAJT + "/kopvillkor")},
                      trasiga=(SAJT + "/robots.txt",))
    resultat = _sok(hamtare)
    assert SAJT + "/sitemap.xml" not in hamtare.hamtade
    assert resultat.sidor == []


def test_en_jattelik_sitemap_kapas():
    adresser = [SAJT + f"/kopvillkor-{n}" for n in range(ks.MAX_SITEMAP_ADRESSER + 300)]
    hamtare = Hamtare({SAJT: _html("Startsida"), SAJT + "/sitemap.xml": _sitemap(*adresser)})
    resultat = _sok(hamtare, max_sidor=3)
    assert resultat.sitemap_adresser == ks.MAX_SITEMAP_ADRESSER
    assert len(resultat.sidor) <= 3


@pytest.mark.parametrize(
    "loc",
    ["<![CDATA[https://www.exempelkund.se/kopvillkor]]>", "\n   https://www.exempelkund.se/kopvillkor   \n"],
)
def test_cdata_och_blanksteg_i_loc_tolkas(loc):
    hamtare = Hamtare({SAJT: _html("Startsida"),
                       SAJT + "/sitemap.xml": f"<urlset><url><loc>{loc}</loc></url></urlset>",
                       SAJT + "/kopvillkor": _html("Köpvillkor")})
    assert "/kopvillkor" in _sidor(_sok(hamtare))


def test_samma_sida_i_sitemap_och_meny_hamtas_en_gang():
    hamtare = Hamtare({
        SAJT: _html("Startsida", '<a href="/kopvillkor">Köpvillkor</a>'),
        SAJT + "/sitemap.xml": _sitemap(SAJT + "/kopvillkor", "https://exempelkund.se/kopvillkor/"),
        SAJT + "/kopvillkor": _html("Köpvillkor"),
    })
    resultat = _sok(hamtare)
    assert _sidor(resultat).count("/kopvillkor") == 1
