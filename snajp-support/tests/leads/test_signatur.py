"""Mejlsignaturen (app/leads/signatur.py): textblocket som köas och granskas,
HTML-renderingen med logotypen, och köningsvägen som lägger på den."""

import pytest

from app.agent.leads_context import OutreachContext
from app.agent.leads_tools import _queue_outreach_draft_impl
from app.leads.signatur import (
    bygg_html,
    bygg_signaturtext,
    dela_utkast,
    med_aktuell_signatur,
    med_signatur,
    normalisera,
    sla_ihop,
)
from app.storage.memory import MemoryStorage

TENANT = "tenant-a"

SIG = {
    "namn": "Sebastian Bergman",
    "titel": "Snajp Support | AI för leads och kundtjänst",
    "telefon": "+46 70 360 05 64",
    "epost": "snajpsupport@gmail.com",
    "ort": "Umeå & Göteborg",
    "webb": "www.snajp.se",
    "bolag": "Snajp AB",
    "logotyp_url": "https://web.example/epost/snajp-logga.png",
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


# -- normalisera ------------------------------------------------------------


def test_normalisera_slappar_igenom_komplett_signatur():
    sig = normalisera(SIG)
    assert sig is not None
    assert sig["namn"] == "Sebastian Bergman"
    assert sig["logotyp_url"] == SIG["logotyp_url"]


@pytest.mark.parametrize(
    "val",
    [
        None,
        "en sträng",
        {},
        {"titel": "Utan namn"},
        {**SIG, "aktiv": False},
    ],
)
def test_normalisera_ger_none_utan_anvandbar_signatur(val):
    assert normalisera(val) is None


def test_normalisera_tappar_logotyp_som_inte_ar_https():
    sig = normalisera({**SIG, "logotyp_url": "http://web.example/logga.png"})
    assert sig is not None
    assert "logotyp_url" not in sig


def test_normalisera_sanerar_radbrytningar_i_falt():
    # En radbrytning i ett fält hade förskjutit blocket bygg_html letar efter.
    sig = normalisera({**SIG, "titel": "Rad ett\nRad två"})
    assert sig["titel"] == "Rad ett Rad två"


# -- textblocket ------------------------------------------------------------


def test_bygg_signaturtext_tre_grupper_med_blankrad():
    assert bygg_signaturtext(normalisera(SIG)) == (
        "Sebastian Bergman\n"
        "Snajp Support | AI för leads och kundtjänst\n"
        "+46 70 360 05 64\n"
        "snajpsupport@gmail.com\n"
        "\n"
        "Umeå & Göteborg\n"
        "www.snajp.se\n"
        "\n"
        "Snajp AB"
    )


def test_med_signatur_laggs_pa_efter_blankrad_och_ar_idempotent():
    sig = normalisera(SIG)
    en_gang = med_signatur("Hej!\nEn idé till er.", sig)
    assert en_gang.endswith("En idé till er.\n\n" + bygg_signaturtext(sig))
    assert med_signatur(en_gang, sig) == en_gang


def test_med_signatur_fullbordar_hangande_halsningsfras():
    # Samma defekt som leads_agent.sign_off lagar: "Med vänliga hälsningar,"
    # utan namn. Signaturens namnrad ska stå DIREKT under frasen.
    resultat = med_signatur("Hej!\n\nMed vänliga hälsningar,", normalisera(SIG))
    assert "Med vänliga hälsningar,\nSebastian Bergman\n" in resultat


def test_med_signatur_ersatter_ensam_namnrad():
    # sign_off kan redan ha satt dit ett namn — det ska inte stå kvar två
    # rader ovanför signaturens egen namnrad.
    resultat = med_signatur("Hej!\n\nMed vänliga hälsningar,\nSebastian", normalisera(SIG))
    assert resultat.count("Sebastian") == 1
    assert "Med vänliga hälsningar,\nSebastian Bergman\n" in resultat


# -- HTML-delen -------------------------------------------------------------


def test_bygg_html_bar_logotypen_och_escapar_brodtexten():
    sig = normalisera(SIG)
    brodtext = med_signatur("Hej!\n\nVi bygger <AI> för er.", sig)
    html = bygg_html(brodtext, sig)
    assert f'<img src="{SIG["logotyp_url"]}"' in html
    assert "&lt;AI&gt;" in html and "<AI>" not in html
    # Textblockets rader finns kvar som synlig HTML-text.
    assert "Sebastian Bergman" in html
    assert "Umeå &amp; Göteborg" in html


def test_bygg_html_utan_blocket_har_loggan_men_ingen_ny_text():
    # Sebbe 2026-10-09: loggan ska med i varje mejl. Ett utkast utan
    # signaturblocket (äldre, eller signaturen ändrad efter köningen) får
    # loggan men ingen text som inte granskats: inget namn, ingen titel.
    sig = normalisera(SIG)
    html = bygg_html("Hej! En text utan signatur.", sig)
    assert "<img" in html
    assert "En text utan signatur." in html
    assert sig["namn"] not in html.split("alt=")[0]


def test_bygg_html_utan_blocket_lagger_loggan_fore_foten():
    sig = normalisera(SIG)
    html = bygg_html("Hej!\n\n--\nBolaget AB, org.nr 556000-0000", sig)
    assert html.index("<img") < html.index("556000-0000")


def test_bygg_html_utan_logotyp_och_block_ar_bara_texten():
    sig = normalisera({k: v for k, v in SIG.items() if k != "logotyp_url"})
    html = bygg_html("Hej! En text utan signatur.", sig)
    assert "<img" not in html


def test_bygg_html_signaturen_star_fore_den_lagstadgade_foten():
    sig = normalisera(SIG)
    brodtext = med_signatur("Hej!", sig) + "\n\n--\nBolaget AB, org.nr 556000-0000"
    html = bygg_html(brodtext, sig)
    assert html.index("<img") < html.index("556000-0000")


# -- köningsvägen -----------------------------------------------------------


@pytest.mark.anyio
async def test_queue_outreach_draft_lagger_pa_signaturen_fore_foten():
    storage = MemoryStorage()
    storage.agent_settings[(TENANT, "leads")] = {"signatur": dict(SIG)}
    ctx = OutreachContext(
        storage=storage, tenant_id=TENANT, thread_id="thread-1", prospect_email="p@example.se"
    )

    await _queue_outreach_draft_impl(
        ctx,
        subject="En idé till er",
        body="Hej! Vi hjälper er spara tid.\n\nMed vänliga hälsningar,",
        language_state="sv",
        humanizer_variant="snajp:humanizer-svenska",
    )

    body = storage.outreach_messages[TENANT][0]["body"]
    assert "Med vänliga hälsningar,\nSebastian Bergman\n" in body
    assert "Snajp AB" in body


@pytest.mark.anyio
async def test_queue_outreach_draft_utan_signatur_lamnar_brodtexten_ifred():
    storage = MemoryStorage()
    ctx = OutreachContext(
        storage=storage, tenant_id=TENANT, thread_id="thread-1", prospect_email="p@example.se"
    )

    await _queue_outreach_draft_impl(
        ctx,
        subject="En idé till er",
        body="Hej! Vi hjälper er spara tid.",
        language_state="sv",
        humanizer_variant="snajp:humanizer-svenska",
    )

    assert "Sebastian" not in storage.outreach_messages[TENANT][0]["body"]


# -- granskningsvyns delning (brödtext / svans) ------------------------------

FOT = "--\nBolaget AB, org.nr 556000-0000\n\nVill du inte få fler mejl från oss: https://x.se/avregistrera/abc"


def test_dela_utkast_skiljer_brodtext_fran_signatur_och_fot():
    sig = normalisera(SIG)
    body = med_signatur("Hej!\n\nMed vänliga hälsningar,", sig) + "\n\n" + FOT
    brodtext, svans = dela_utkast(body, sig)
    assert brodtext == "Hej!\n\nMed vänliga hälsningar,"
    assert svans.startswith("Sebastian Bergman\n") and svans.endswith("abc")
    assert sla_ihop(brodtext, svans, sig) == body


@pytest.mark.parametrize(
    "brodtext, vantat",
    [
        ("Hej!\n\nHör av dig.", "Hör av dig.\n\nVänliga hälsningar,\nSebastian Bergman\n"),
        ("Hej!\n\nHör av dig.\n\nVänliga hälsningar", "Vänliga hälsningar\nSebastian Bergman\n"),
        ("Hej!\n\nHör av dig.\n\nMvh", "Mvh\nSebastian Bergman\n"),
    ],
)
def test_med_signatur_lagger_pa_halsningsfras_bara_nar_den_saknas(brodtext, vantat):
    resultat = med_signatur(brodtext, normalisera(SIG), halsning="Vänliga hälsningar,")
    assert vantat in resultat
    assert resultat.count("hälsningar") <= 1


def test_dela_utkast_utan_signatur_tar_bara_foten():
    brodtext, svans = dela_utkast("Hej!\n\n" + FOT, None)
    assert brodtext == "Hej!"
    assert svans == FOT


def test_dela_utkast_utan_svans_lamnar_texten():
    assert dela_utkast("Hej!\n", normalisera(SIG)) == ("Hej!", "")


def test_sla_ihop_efter_omskrivning_behaller_signatur_och_fot():
    """Förbättra skrev om brödtexten och avslutade själv med förnamnet —
    signaturens namnrad tar över raden, och logga + fot står kvar."""
    sig = normalisera(SIG)
    _, svans = dela_utkast(med_signatur("Hej!", sig) + "\n\n" + FOT, sig)
    ihop = sla_ihop("Hej igen, kort fråga.\n\nVänliga hälsningar,\nSebastian", svans, sig)
    assert ihop.startswith("Hej igen, kort fråga.\n\nVänliga hälsningar,\nSebastian Bergman\n")
    assert ihop.endswith(FOT)
    assert "<img" in bygg_html(ihop, sig)


def test_med_aktuell_signatur_byter_foraldrad_och_ar_idempotent():
    """Sebbe 2026-10-12: utkast köade med "Snajp AB" gick ut med gamla
    blocket som rå text. Sändvägen byter det mot den aktuella signaturen,
    foten står kvar, och ett andra pass ändrar ingenting."""
    gammal = normalisera(SIG)
    ny_sig = normalisera({**SIG, "bolag": "Snajp Sverige"})
    body = med_signatur("Hej!\n\nVänliga hälsningar,", gammal) + "\n\n" + FOT
    ny = med_aktuell_signatur(body, ny_sig, halsning="Vänliga hälsningar,")
    assert "Snajp Sverige" in ny
    assert "Snajp AB" not in ny
    assert ny.endswith(FOT)
    assert med_aktuell_signatur(ny, ny_sig, halsning="Vänliga hälsningar,") == ny
    # Utan signatur eller utan body: oförändrat, aldrig ett undantag.
    assert med_aktuell_signatur(body, None) == body
    assert med_aktuell_signatur("", ny_sig, halsning="Vänliga hälsningar,")


def test_bygg_html_byter_foraldrat_block_mot_den_aktuella_signaturen():
    """Mottagaren ska aldrig se gamla blocket som rå text med loggan ensam
    längst ner (skärmbilderna 2026-10-12): står ett föråldrat block i texten
    renderas den aktuella signaturen i dess ställe, med loggan mellan
    kontaktraderna och orten och foten i grått efteråt."""
    gammal = normalisera(SIG)
    ny_sig = normalisera({**SIG, "bolag": "Snajp Sverige"})
    body = med_signatur("Hej!\n\nVänliga hälsningar,", gammal) + "\n\n" + FOT
    html = bygg_html(body, ny_sig)
    assert "Snajp Sverige" in html
    assert "Snajp AB" not in html
    assert "font-weight:bold" in html and "Sebastian Bergman" in html
    # Loggan sitter i signaturblocket, inte ensam sist: bild före ort,
    # kontaktraderna före bilden.
    assert html.index("snajpsupport@gmail.com") < html.index("<img") < html.index("Umeå")
    # Foten står kvar efter blocket, finstilt och grå, med länktext i
    # stället för rå adress (2026-11-23).
    assert html.index("<img") < html.index("556000-0000")
    assert "font-size:11px" in html
    assert '<a href="https://x.se/avregistrera/abc"' in html and ">https://x.se/avregistrera" not in html


def test_titelbyte_ger_inte_tva_signaturer():
    """2026-11-23: titeln byttes till "Grundare & VD" och adressen till
    sebastian@snajp.se. Persongruppen stämmer då inte längre med blocket i de
    köade utkasten; det ska ändå kännas igen (på namnraden) och bytas, inte
    stå kvar som rå text med en andra signatur efter sig."""
    gammal = normalisera(SIG)
    ny = normalisera({
        "namn": "Sebastian Bergman", "titel": "Grundare & VD",
        "verksamhet": "Snajp | AI för leads och kundtjänst", "telefon": "+46 70 360 05 64",
        "epost": "sebastian@snajp.se", "ort": "Umeå & Göteborg", "webb": "www.snajp.se",
        "logotyp_url": SIG["logotyp_url"],
    })
    body = med_signatur("Hej Per,\n\nEn idé om era kundfrågor.\n\nVänliga hälsningar,", gammal) + "\n\n" + FOT

    text = med_aktuell_signatur(body, ny, halsning="Vänliga hälsningar,")
    assert text.count("Sebastian Bergman") == 1
    assert "Grundare & VD\nSnajp | AI för leads och kundtjänst\n+46 70 360 05 64\nsebastian@snajp.se" in text
    assert "snajpsupport@gmail.com" not in text and "Snajp AB" not in text
    assert text.endswith(FOT) and text.startswith("Hej Per,\n\nEn idé om era kundfrågor.")
    assert med_aktuell_signatur(text, ny, halsning="Vänliga hälsningar,") == text  # idempotent

    # HTML-delen ur den GAMLA texten visar också bara den nya signaturen.
    html = bygg_html(body, ny)
    assert "snajpsupport@gmail.com" not in html
    assert html.count(">Sebastian Bergman<") == 1  # (namnet står också i loggans alt-text)
    # Namn och titel i fetstil, verksamhetsraden under, e-posten som länk.
    assert '<div style="margin:0;font-weight:bold;">Grundare &amp; VD</div>' in html
    assert 'href="mailto:sebastian@snajp.se"' in html
    assert html.index("Grundare") < html.index("Snajp | AI") < html.index("<img") < html.index("Umeå")


def test_ett_namn_ensamt_sist_ar_inget_foraldrat_block():
    """Modellens egen avslutning ("Vänliga hälsningar,\\nSebastian Bergman")
    är inte ett signaturblock: brödtexten delas inte där."""
    sig = normalisera(SIG)
    body = "Hej!\n\nEn idé.\n\nVänliga hälsningar,\nSebastian Bergman"
    assert dela_utkast(body, sig) == (body, "")


def test_bygg_html_foraldrat_block_utan_fot_klipps_vid_textslutet():
    gammal = normalisera(SIG)
    ny_sig = normalisera({**SIG, "bolag": "Snajp Sverige"})
    html = bygg_html(med_signatur("Hej!", gammal), ny_sig)
    assert "Snajp Sverige" in html and "Snajp AB" not in html


def test_arbetsytans_namn_efter_halsningen_ger_inte_dubbel_avslutning():
    """sign_off satte "Snajp" efter modellens hälsningsfras, och signaturen
    fick en hälsningsfras till: "Vänliga hälsningar,\nSnajp\n\nVänliga
    hälsningar,\nSebastian Bergman" (4 av 6 utkast, development 2026-10-09)."""
    ut = med_signatur("Hej,\n\nText.\n\nVänliga hälsningar,\nSnajp", SIG, halsning="Vänliga hälsningar,")
    assert ut.count("Vänliga hälsningar") == 1
    assert ut.endswith(bygg_signaturtext(SIG))
    assert "\nSnajp\n" not in ut.split("Sebastian Bergman")[0]
    # En vanlig mening sist rörs inte.
    ut2 = med_signatur("Hej,\n\nVänliga hälsningar,\nHör av dig.", SIG, halsning="Vänliga hälsningar,")
    assert "Hör av dig." in ut2


# -- Fot utan avgränsare (main 2026-11-23) ------------------------------------
#
# Utkast köade i oktober 2026 bär foten utan raden "--". Det gamla blocket
# kändes då inte igen (långa rader efter det), och den nya signaturen lades
# EFTER foten medan den gamla stod kvar: 3 av 4 891 köade utkast i main.

_GAMMALT_BLOCK = (
    "Sebastian Bergman\nSnajp Support | AI för leads och kundtjänst\n+46 70 360 05 64\n"
    "snajpsupport@gmail.com\n\nUmeå & Göteborg\nwww.snajp.se\n\nSnajp Sverige"
)
_FOT_UTAN_AVGRANSARE = (
    "Du får det här mejlet därför att din adress är hämtad ur offentliga företagsuppgifter och vi "
    "bedömer att erbjudandet är relevant för din verksamhet.\n"
    "Snajp är personuppgiftsansvarig för dina uppgifter. Du har rätt att invända mot behandlingen.\n\n"
    "Vill du inte få fler mejl från oss: https://www.snajp.se/avregistrera/0123456789abcdef0123456789abcdef"
)
_NY_SIG = {
    "namn": "Sebastian Bergman", "titel": "Grundare & VD", "verksamhet": "Snajp | AI för leads och kundtjänst",
    "telefon": "+46 70 360 05 64", "epost": "sebastian@snajp.se", "ort": "Umeå & Göteborg", "webb": "www.snajp.se",
    "logotyp_url": "https://www.snajp.se/epost/snajp-logga.png",
}


def test_foraldrad_signatur_fore_fot_utan_avgransare_byts_pa_plats():
    sig = normalisera(_NY_SIG)
    body = f"Hej,\n\nEn fråga.\n\nVänliga hälsningar,\n{_GAMMALT_BLOCK}\n\n{_FOT_UTAN_AVGRANSARE}"
    ny = med_aktuell_signatur(body, sig, halsning="Vänliga hälsningar,")
    assert ny.count("Sebastian Bergman") == 1
    assert ny.count(bygg_signaturtext(sig)) == 1
    assert "Snajp Support |" not in ny and "snajpsupport@gmail.com" not in ny and "Snajp Sverige" not in ny
    # Signaturen står före foten, och foten är kvar ord för ord.
    assert ny.index("Grundare & VD") < ny.index("Du får det här mejlet")
    assert ny.endswith(_FOT_UTAN_AVGRANSARE)
    assert ny.count("Vänliga hälsningar") == 1
    assert med_aktuell_signatur(ny, sig, halsning="Vänliga hälsningar,") == ny  # idempotent


def test_bygg_html_foraldrat_block_fore_fot_utan_avgransare():
    sig = normalisera(_NY_SIG)
    body = f"Hej,\n\nEn fråga.\n\nVänliga hälsningar,\n{_GAMMALT_BLOCK}\n\n{_FOT_UTAN_AVGRANSARE}"
    html = bygg_html(body, sig)
    assert "snajp-logga.png" in html and "Grundare &amp; VD" in html
    assert "Snajp Support |" not in html and "snajpsupport@gmail.com" not in html
    assert html.index("<img") < html.index("Du får det här mejlet")


def test_namn_foljt_av_lopande_text_ar_inget_signaturblock():
    """Ett namn på egen rad följt av korta rader och sedan löpande text som
    inte är en fot är brödtext: inget byts och inget delas."""
    sig = normalisera(_NY_SIG)
    lang = "Det här är en lång mening i brödtexten som går långt över nittio tecken och som inte har med någon fot att göra."
    body = f"Hej,\n\nSebastian Bergman\nhär igen.\nKort rad.\n{lang}"
    assert dela_utkast(body, sig) == (body, "")


def test_dubbel_fot_gammal_utan_avgransare_och_ny_efter_ger_en_signatur():
    """De tre utkasten i main: gammalt block, gammal fot utan "--" och sedan
    en ny fot efter "--". Blocket byts, den gamla foten går med det och den
    nya foten står kvar."""
    sig = normalisera(_NY_SIG)
    ny_fot = "--\nSnajp\nAvregistrera dig: https://www.snajp.se/avregistrera/0123456789abcdef0123456789abcdef"
    body = (
        f"Hej,\n\nEn fråga.\n\nVänliga hälsningar,\n{_GAMMALT_BLOCK}\n\n{_FOT_UTAN_AVGRANSARE}\n\n{ny_fot}"
    )
    ny = med_aktuell_signatur(body, sig, halsning="Vänliga hälsningar,")
    assert ny.count("Sebastian Bergman") == 1 and ny.count(bygg_signaturtext(sig)) == 1
    assert "Snajp Support |" not in ny and "snajpsupport@gmail.com" not in ny
    assert "Du får det här mejlet" not in ny  # den gamla foten gick med blocket
    assert ny.endswith(ny_fot)
    html = bygg_html(body, sig)
    assert "snajp-logga.png" in html and "Snajp Support |" not in html


# -- P3: avregistreringsraden i HTML-delen ----------------------------------


def test_avregistreringsfragan_ar_hela_lanken_utan_klicka_har():
    """Anton 2026-12-10: som i Snajps eget mejl. Hela frågan är länken, utan
    frågetecken och utan "Klicka här"; textdelen behåller raden ordagrant."""
    from app.leads.signatur import _fot_html

    html = _fot_html("--\nBolaget AB\nVill du inte få fler mejl från oss? Klicka här: https://snajp.se/a/abcdefghijklmnop")
    assert '<a href="https://snajp.se/a/abcdefghijklmnop" style="color:#8a8a8a;">Vill du inte få fler mejl från oss</a>' in html
    assert "Klicka här" not in html and "oss?" not in html


def test_jagformen_ar_hela_lanken():
    from app.leads.signatur import _fot_html

    html = _fot_html("--\nVill du inte få fler mejl från mig? Klicka här: https://snajp.se/a/abcdefghijklmnop")
    assert ">Vill du inte få fler mejl från mig</a>" in html


def test_engelska_fragan_ar_hela_lanken():
    from app.leads.signatur import _fot_html

    html = _fot_html("--\nDon't want more emails from us? Click here: https://snajp.se/a/abcdefghijklmnop")
    assert ">Don&#x27;t want more emails from us</a>" in html and "Click here" not in html


def test_orgnr_blir_ingen_lank_i_mejlprogrammen():
    """Buddy 2026-12-10: "org.nr" lästes som en webbadress (.nr) och blev blå.
    Ett nollbrett mellanslag efter punkten i HTML-delen; textdelen orörd."""
    from app.leads.signatur import _fot_html

    html = _fot_html("--\nBuddy AB, org.nr 556679-8848\nVill du inte få fler mejl från mig? Klicka här: https://snajp.se/a/abcdefghijklmnop")
    assert "Buddy AB, org.&#8203;nr 556679-8848" in html
    assert "org.nr" not in html


def test_policyraden_ar_fortfarande_en_lank_pa_hela_raden():
    from app.leads.signatur import _fot_html

    html = _fot_html("--\nSå behandlar Bolaget AB personuppgifter: https://bolaget.example/policy")
    assert '>Så behandlar Bolaget AB personuppgifter</a>' in html


def test_ett_foraldrat_block_fore_den_nya_korta_foten_kanns_igen():
    """`_SER_UT_SOM_FOT` känner igen den nya raden, så att ett gammalt block
    före en fot utan avgränsare byts som förut."""
    from app.leads import signatur

    assert signatur._SER_UT_SOM_FOT.search("Vill du inte få fler mejl från oss? Klicka här: https://snajp.se/a/abcdefghijklmnop")
    assert signatur._SER_UT_SOM_FOT.search("Click here: https://snajp.se/a/abcdefghijklmnop")
