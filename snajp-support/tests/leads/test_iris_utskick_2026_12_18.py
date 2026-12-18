"""Iris utskick efter Sebbes granskning 2026-12-18.

~50 utskick 2026-12-18 och ~40 från 2026-12-11: ämnesrader ur en fast lista
som inte stämde för mottagaren, B-mejl som bara var frågan (Falafel Alshaam:
"Hur menar du?"), "Hej Brand,"/"Hej Miele,", en platshållaradress, ett
tjeckiskt webbhotell som mottagare och Iris som lovade en cykelbutik
"cykelentusiaster". Varje fall som går att känna igen i kod prövas här.
"""

from __future__ import annotations

import pytest

from app.leads import amnesrad, stilkontroll, svarston, utkaststruktur
from app.leads import stilkontroll as stil
from app.leads.discovery import landskod_krockar, mottagare
from app.leads.halsning import fornamn as styrkt_fornamn
from app.leads.scheduler import gammal_amnesrad_eller_form
from app.leads.tilltal import ratta_tilltal

FALAFEL = (
    "Hej,\n\nNi tillverkar falafel i Göteborg åt grossister och butiker. Vi på Snajp har en AI-agent, Iris, "
    "som tar fram nya företagskunder åt bolag som ert och skriver ett personligt första mejl till var och en, "
    "som ni godkänner innan något skickas.\n\nOm Iris kunde ta fram 40–50 restauranger och pizzerior i "
    "Göteborg i veckan som kan köpa er falafel, skulle det vara till nytta för er?"
)
BARA_FRAGAN = (
    "Hej,\n\nOm vår agent Iris kunde hitta nya restauranger och pizzerior som behöver era produkter och "
    "skriva det första mejlet till dem, skulle det vara till nytta för er?"
)


# -- Ämnesraden ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "rad",
    [
        "Kontakta bolaget medan nyheten fortfarande är färsk",
        "Effektivisering av prospektering",
        "Ett bolag rekryterar eller expanderar. Ni får veta samma dag",
        "Vad kostar en timme av ert säljteams researchtid?",
        "Nyanställd säljchef hos er målgrupp? Ni vet det först",
        "Slipp leadlistor som inte leder någonvart",
    ],
)
def test_den_gamla_listan_falls_alltid(rad):
    koder = {f.kod for f in amnesrad.fynd(rad, brodtext=FALAFEL)}
    assert "utfasat_amne" in koder
    assert amnesrad.ar_utfasat(rad)


def test_en_rad_for_just_dem_passerar():
    assert amnesrad.fynd("Fler restauranger som köper er falafel", brodtext=FALAFEL) == []
    assert amnesrad.fynd("Nya restaurangkunder i Göteborg", brodtext=FALAFEL) == []


def test_tidsord_utan_stod_i_mejlet_falls_men_inte_med_stod():
    # Falafel Alshaam är från 2018: ingen nyhet.
    assert "tidsord_i_amnet" in {f.kod for f in amnesrad.fynd("Färska kunder till er falafel", brodtext=FALAFEL)}
    sigges = (
        "Hej,\n\nNi bygger om disken inför återöppningen. Vi på Snajp har en AI-agent, Iris, som tar fram "
        "företag som beställer fisk och skaldjur.\n\nOm Iris tog fram restauranger som vill köpa er fisk, "
        "skulle det vara till nytta?"
    )
    assert "tidsord_i_amnet" not in {f.kod for f in amnesrad.fynd("Inför återöppningen: fler restauranger", brodtext=sigges)}


def test_jargong_form_och_ankare():
    assert "jargong_i_amnet" in {f.kod for f in amnesrad.fynd("Fler leads till er falafel", brodtext=FALAFEL)}
    assert "amne_form" in {f.kod for f in amnesrad.fynd("Nya restauranger till er falafel!", brodtext=FALAFEL)}
    assert "amne_form" in {f.kod for f in amnesrad.fynd("Re: falafel och restauranger", brodtext=FALAFEL)}
    assert "amne_form" in {f.kod for f in amnesrad.fynd("Restauranger " * 6, brodtext=FALAFEL)}
    assert "amne_utan_ankare" in {f.kod for f in amnesrad.fynd("Ett enklare sätt att arbeta", brodtext=FALAFEL)}


def test_kundens_egen_lista_ar_inte_ett_urval():
    egna = ["Rätt kund i rätt tid"]
    assert "utfasat_amne" in {f.kod for f in amnesrad.fynd("Rätt kund i rätt tid", brodtext=FALAFEL, egna=egna)}


# -- B-mejlet: presentationen före frågan ---------------------------------------------


def test_b_utan_presentation_kanns_igen():
    assert utkaststruktur.har_presentation(FALAFEL, "Iris, leadsagenten")
    assert not utkaststruktur.har_presentation(BARA_FRAGAN, "Iris, leadsagenten")


def test_forebilderna_haller_formen():
    for produkt in ("Iris, leadsagenten", "Supportagenten"):
        for text in utkaststruktur.forebilder(produkt):
            mejl = f"Hej,\n\n{text}"
            assert utkaststruktur.har_presentation(mejl, produkt), text
            assert utkaststruktur.ar_b(mejl), text
            ord_ = len(text.split())
            assert ord_ <= stilkontroll.MAX_ORD_B, (ord_, text)
            assert not utkaststruktur.privatpersoner_i_iris(text, produkt)


def test_sebbes_fraga_star_bland_forebilderna():
    assert any(
        "hitta och kvalificera nya kunder åt er, skriva det första mejlet till dem och följa upp dem" in t
        for t in utkaststruktur.forebilder("Iris, leadsagenten")
    )


def test_blocket_presenterar_avsandaren_utan_bolagsform():
    block = utkaststruktur.block(
        produkt="Iris, leadsagenten", nytta="x", utfall="40–50 nya företagskunder i veckan", villkor=None,
        avsandare="Snajp AI",
    )
    assert "Vi på Snajp har" in block and "Snajp AI har" not in block
    assert "Ämnesraden" in block and "demon läggs på i kod" in block


def test_iris_lovar_aldrig_privatpersoner():
    cykel = "Om vår agent Iris kunde hitta nya cykelentusiaster i Vällingby, skulle det vara till nytta?"
    assert utkaststruktur.privatpersoner_i_iris(cykel, "Iris, leadsagenten") == "cykelentusiaster"
    assert utkaststruktur.privatpersoner_i_iris(cykel, "Supportagenten") is None
    assert utkaststruktur.privatpersoner_i_iris(FALAFEL, "Iris, leadsagenten") is None


def test_ar_b_raknar_inte_demoraden():
    med_demo = FALAFEL + (
        "\n\nLänk till vår demo, där ni kan se hur det fungerar och testa mot ert företag: "
        "https://www.snajp.se/prova/abc\n\nVänliga hälsningar,"
    )
    assert utkaststruktur.ar_b(med_demo)


# -- Tilltalet -----------------------------------------------------------------------


@pytest.mark.parametrize("namn", ["Brand", "Miele", "Lahoud"])
def test_ensamt_ord_utan_stod_i_adressen_ar_inget_fornamn(namn):
    assert styrkt_fornamn(namn, "info@bolaget.se") is None
    assert ratta_tilltal(f"Hej {namn},\n\nText.", namn, "info@bolaget.se").startswith("Hej,\n")


def test_styrkt_namn_star_kvar():
    assert styrkt_fornamn("Lars Ingwall", "info@ingwallkoket.se") == "Lars"
    assert styrkt_fornamn("Sami", "sami@falafelexempel.se") == "Sami"


# -- Mottagaren ----------------------------------------------------------------------


def test_platshallaradress_och_fel_land_ar_ingen_mottagare():
    assert mottagare({"contact_email": "firstname.lastname@wartsila.com", "website": "wartsila.com", "origin": "sajt"}) is None
    assert mottagare({"contact_email": "fornamn.efternamn@bolaget.se", "website": "bolaget.se"}) is None
    assert mottagare({"contact_email": "info@active24.cz", "website": "https://glasmastare.se", "origin": "sajt"}) is None
    assert landskod_krockar("info@active24.cz", "glasmastare.se")
    assert not landskod_krockar("info@bolaget.com", "bolaget.se")
    assert mottagare({"contact_email": "info@siggesfisk.se", "website": "siggesfisk.se"}) == "info@siggesfisk.se"


# -- Förtydligandet ------------------------------------------------------------------


@pytest.mark.parametrize(
    "svar",
    ["Hej, Hur menar du?", "?", "Vad är det här?", "Vad säljer ni?", "Jag förstår inte", "What do you mean?",
     "hur menar du? /Sami"],
)
def test_hur_menar_du_ar_ett_fortydligande(svar):
    assert svarston.ar_fortydligande(svar)
    b = svarston.avgor({"mejltyp": "oklart"}, "fraga", svar)
    assert b.mejltyp == "fortydligande" and b.skriv_utkast and not b.behover_manniska


@pytest.mark.parametrize("svar", ["Vad kostar det?", "Ja det låter intressant", "Nej tack"])
def test_andra_svar_ar_inget_fortydligande(svar):
    assert not svarston.ar_fortydligande(svar)


def test_fortydligandet_har_en_inriktning_med_demon():
    inr = svarston.inriktning_for("fortydligande")
    assert "otydligt" in inr.text and "demon" in inr.text
    assert "fortydligande" in svarston.FORKLARANDE_TYPER


# -- Sändvägens spärr för utkasten i kön ---------------------------------------------


def test_koat_utkast_i_gammal_form_halls():
    assert gammal_amnesrad_eller_form({"subject": "Effektivisering av prospektering", "body": FALAFEL}, forsta=True)
    assert gammal_amnesrad_eller_form({"subject": "Nya restaurangkunder i Göteborg", "body": BARA_FRAGAN}, forsta=True)
    assert not gammal_amnesrad_eller_form({"subject": "Nya restaurangkunder i Göteborg", "body": FALAFEL}, forsta=True)
    # En uppföljning är kort med flit: bara ämnesraden prövas.
    assert not gammal_amnesrad_eller_form({"subject": "Re: falafel", "body": BARA_FRAGAN}, forsta=False)
    assert not gammal_amnesrad_eller_form(
        {"subject": "Effektivisering av prospektering", "body": BARA_FRAGAN, "kampanj_id": "k1"}, forsta=True
    )


# -- Hänvisningen till en kollega (SR Energy AB) -------------------------------------

SR_ENERGY = (
    "Hej Sebastian\n\nTa gärna kontakt med Kim Exempel, vår projektcehef. Han kan hänvisa dig till vem som är "
    "lämplig att prata med.\n\nPer Exempel | CEO"
)


@pytest.mark.parametrize("klass", ["negativt", "fraga", "aterkom", "positivt"])
def test_hanvisning_till_kollega_ar_fel_person(klass):
    b = svarston.avgor({"mejltyp": "nej"}, klass, SR_ENERGY)
    assert b.mejltyp == "fel_person" and b.skriv_utkast and not b.behover_manniska


@pytest.mark.parametrize(
    "svar", ["Kontakta mig nästa vecka", "Ja, ta gärna kontakt med mig", "Nej tack, vi har det vi behöver"]
)
def test_utan_kollega_ar_det_ingen_hanvisning(svar):
    assert not svarston.ar_fel_person(svar)


def test_fel_person_fragar_efter_adressen():
    inr = svarston.inriktning_for("fel_person")
    assert "mejladress" in inr.text and inr.vinklar[0][0] == "adress"


# -- Skriv om på svar som klassades före 2026-12-18 ------------------------------------


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _typ_vid_skriv_om(svarstext: str, lagrad_typ: str) -> str:
    """Kör generera_svarsutkast med en lagrad mejltyp och fångar typen som skrivs."""
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, patch

    from app.leads import svar

    storage = SimpleNamespace(
        get_outreach_thread=AsyncMock(return_value={"id": "t1", "prospect_id": "p1"}),
        list_outreach_messages=AsyncMock(return_value=[{"direction": "inbound", "body": svarstext}]),
        get_agent_settings=AsyncMock(return_value={}),
        log_agent_run=AsyncMock(),
    )
    fangad: dict = {}

    async def skriv(storage, tenant_id, **kw):
        fangad["typ"] = kw["typ"]
        return {"queued": False}

    with patch.object(svar, "las_instruktioner", AsyncMock(return_value=SimpleNamespace(hash="h"))), \
         patch.object(svar, "_senaste_bedomning", AsyncMock(return_value={"mejltyp": lagrad_typ})), \
         patch.object(svar, "_motet_i_traden", AsyncMock(return_value=None)), \
         patch.object(svar, "_skriv_for_typ", side_effect=skriv):
        await svar.generera_svarsutkast(storage, "tenant", thread_id="t1", tenant_name="Snajp", context_pack="")
    return fangad["typ"]


@pytest.mark.anyio
async def test_skriv_om_gor_ett_gammalt_oklart_hur_menar_du_till_fortydligande():
    assert await _typ_vid_skriv_om("Hur menar du?", "oklart") == "fortydligande"
    assert await _typ_vid_skriv_om("Hur menar du?", "vilka_ar_ni") == "fortydligande"


@pytest.mark.anyio
async def test_skriv_om_gor_en_gammal_hanvisning_till_fel_person():
    svarstext = "Hej, det är bättre att ni tar kontakt med vår projektchef om detta. Mvh"
    assert await _typ_vid_skriv_om(svarstext, "nej") == "fel_person"


@pytest.mark.anyio
async def test_skriv_om_lamnar_pris_och_klagomal_som_de_ar():
    assert await _typ_vid_skriv_om("Hur menar du? Vad kostar det?", "pris") == "pris"
    assert await _typ_vid_skriv_om("Prata med vår projektchef.", "klagomal") == "oklart"


def test_falafels_riktiga_svar_med_signatur_ar_ett_fortydligande():
    """Svaret som det kom in (development 2026-12-18): versal i avslutet och
    hela signaturen efter. Förut blev det 'fraga'."""
    svar = (
        "Hej,\r\n\r\n\r\nHur menar du?\r\n\r\n\r\nMed vänlig hälsning / Best Regards\r\nSami\r\n\r\n\r\n"
        "Falafel Exempel ABAdress: Grönsaksgatan 7411 04 GöteborgTel:+46-31000000 <tel:031000000>"
        "<http://www.exempel.se/><info@exempel.se>\r\n\r\n\r\n\r\n"
        "Den fredag 18 december 2026 kl. 08:01:10 +01:00, skrev Sebastian <s@snajp.se>:\r\n\r\n> Hej,\r\n> Om vår agent"
    )
    assert svarston.ar_fortydligande(svar)
    assert svarston.ar_fortydligande("Hej!\n\nVad gäller det?\n\nMVH\nAnna Svensson\nBolaget AB, Storgatan 1, 111 11 Stockholm")
    assert not svarston.ar_fortydligande("Hej, hur menar du med att ni hittar kunder åt oss, vi har redan fullt "
                                         "upp med uppdrag hela våren och tar inte in fler just nu.\nMvh Anna")


def test_ett_svar_signerat_med_bara_fornamnet_halsas_med_namnet():
    """'Kan vara intressant! Mvh Danne' (development 2026-12-18) gav 'Hej,'.
    Underskriften styrker namnet; kontaktfältets ensamma ord gör det inte."""
    from app.leads.halsning import normalisera_utkast
    from app.leads.svar import _halsa_pa

    svar = "Kan vara intressant!\r\n\r\nMvh\r\nDanne\r\n\r\n2026-12-11 08:03 skrev Sebastian Bergman:\r\n> Hej,"
    namn, _, signerat = _halsa_pa({"prospect_email": "info@bolaget.se"}, {"contact_name": "Brand"}, svar)
    assert (namn, signerat) == ("Danne", True)
    text = "Kul att höra! Passar tisdag?"
    assert normalisera_utkast(text, kontakt=namn, bolag="Bolaget AB", epost=None, svar=True,
                              signerat=signerat).startswith("Hej Danne,")
    # Kontaktfältet utan underskrift: inget gissat namn.
    namn, _, signerat = _halsa_pa({}, {"contact_name": "Brand"}, "Kan vara intressant!")
    assert signerat is False
    assert normalisera_utkast(text, kontakt=namn, bolag="Bolaget AB", epost=None, svar=True,
                              signerat=signerat).startswith("Hej,")


def test_ett_vidarebefordrat_mejl_ar_en_hanvisning():
    assert svarston.ar_fel_person("Hej Sebastian, Tack för ditt mail. Jag har vidarebefordrat ditt mail till ansvarig.")
    assert svarston.ar_fel_person("Jag vidarebefordrar till min kollega.")
    assert not svarston.ar_fel_person("Tack, vi är inte intresserade.")


def test_en_amnesrad_i_gemener_fangas():
    koder = {f.kod for f in amnesrad.fynd("relining och nya uppdrag i göteborg", brodtext="Ni gör relining i Göteborg.")}
    assert "amne_form" in koder
    assert "amne_form" not in {f.kod for f in amnesrad.fynd("Relining och nya uppdrag i Göteborg",
                                                             brodtext="Ni gör relining i Göteborg.")}


def test_budis_andra_svar_ar_ocksa_en_hanvisning():
    assert svarston.ar_fel_person("Tack för ditt mail. Jag förstår och det enda jag kan göra är att vidarebefordra som tidigare.")


# -- Andra varvet: aldrig i tredje person, börja i deras arbete (Sebbe 2026-12-18) --

_TREDJE_PERSON_I_GMAIL = [
    # Första meningarna i riktiga utskick 2026-12-17/18; personnamnet är bytt.
    ("Kim Exempel på Björkö bygg arbetar med byggprojekt i Göteborg.", "Björkö Bygg AB"),
    ("Frigus säljer reservdelar för marina motorer till företag via er e-handelsplattform.", "Frigus AB"),
    ("SM Stockholm Bygg arbetar med privatkunder, bostadsrättsföreningar och företag.", "SM Stockholm Bygg AB"),
    ("Ingwallköket är specialister på att byta köksluckor och renovera kök.", "Ingwallköket AB"),
    ("Skylt & Gravyrteknik i Sverige tillverkar kundanpassade märkskyltar.", "Skylt & Gravyrteknik i Sverige AB"),
    ("Labkontroll Väst specialiserar sig på skyddsventilation.", "Labkontroll Väst AB"),
    ("När Footnet säljer sina skor kommer frågorna hela dagen.", "Footnet AB"),
]


@pytest.mark.parametrize("forsta,bolag", _TREDJE_PERSON_I_GMAIL)
def test_mottagaren_i_tredje_person_falls_i_varje_struktur(forsta, bolag):
    text = f"Hej,\n\n{forsta} Vi på Snajp har en AI-agent, Iris.\n\nOm Iris kunde hitta fler, skulle det vara till nytta för er?"
    for struktur in ("a", "b"):
        koder = [a.kod for a in stil.kontrollera(text, struktur=struktur, bolag=bolag).anmarkningar]
        assert {"tredje_person", "bolagsbeskrivning"} & set(koder), (struktur, koder)
    uppf = [a.kod for a in stil.i_uppfoljning(
        stil.kontrollera(text, bolag=bolag, regler=stil.UPPFOLJNINGSREGLER).anmarkningar)]
    assert "tredje_person" in uppf or "bolagsbeskrivning" in uppf


def test_b_som_konstaterar_vad_de_gor_falls():
    text = ("Hej,\n\nNi levererar träprodukter till byggvaruhandeln. Vi på Snajp har en AI-agent, Iris, som tar "
            "fram nya företagskunder åt er.\n\nOm Iris kunde ta fram byggvaruhus i Göteborg, skulle det vara "
            "till nytta för er?")
    assert "b_konstaterande_ingang" in [a.kod for a in stil.kontrollera(text, struktur="b").anmarkningar]


@pytest.mark.parametrize("ingang", [
    "När ni är ute på bygget kan det ta mycket tid från försäljningen.",
    "Medan ni levererar träet till husbyggarna kan Iris, vår AI-agent här på Snajp, leta upp nästa kund.",
    "Mitt i ett badrumsbygge är det sällan läge för er att leta efter nästa förening.",
])
def test_b_som_borjar_i_deras_arbete_godtas(ingang):
    text = (f"Hej,\n\n{ingang} Vi på Snajp har en AI-agent, Iris, som tar fram nya företagskunder åt er.\n\n"
            "Om Iris kunde ta fram byggföretag i Göteborg, skulle det vara till nytta för er?")
    koder = [a.kod for a in stil.kontrollera(text, struktur="b", bolag="Björkö Bygg AB").anmarkningar]
    assert not {"tredje_person", "b_konstaterande_ingang", "slentrian_ingang", "bolagsbeskrivning"} & set(koder), koder


def test_iris_som_subjekt_ar_inte_tredje_person():
    text = "Hej,\n\nIris tar fram nya kunder åt er medan ni bygger.\n\nSkulle det vara något?"
    assert stil.tredje_person(text, "Björkö Bygg AB") is None


def test_forebilderna_borjar_i_deras_arbete():
    for produkt in ("leads", "support"):
        for exempel in utkaststruktur.FOREBILDER[produkt]:
            text = "Hej,\n\n" + exempel
            assert stil.b_konstaterande_ingang(text) is None, exempel[:60]
            assert stil.tredje_person(text) is None, exempel[:60]


def test_koat_utkast_i_tredje_person_halls_vid_utskick():
    forsta = {"subject": "Nya byggprojekt i Göteborg",
              "body": "Hej,\n\nKim Exempel på Björkö bygg arbetar med byggprojekt i Göteborg. Om vår agent Iris "
                      "kunde ta fram fler byggföretag, skulle det vara till nytta för er?"}
    uppf = {"subject": "Re: Nya byggprojekt", "body": "Hej,\n\nPelagia Nature & Environment arbetar med "
            "biologiska analyser, och vi på Snajp har Iris. Låter det intressant?"}
    assert gammal_amnesrad_eller_form(forsta, forsta=True)
    assert gammal_amnesrad_eller_form(uppf, forsta=False)
    bra = {"subject": "Nya byggprojekt i Göteborg",
           "body": "Hej,\n\nNär ni är ute på bygget kan det ta mycket tid från försäljningen. Vi på Snajp har en "
                   "AI-agent, Iris, som tar fram nya företagskunder åt er.\n\nOm Iris kunde ta fram "
                   "byggföretag i Göteborg, skulle det vara till nytta för er?"}
    assert not gammal_amnesrad_eller_form(bra, forsta=True)


def test_funktionsord_i_adressen_blir_inget_fornamn():
    """VP SalesTech: kontakten "Sales Tech" och adressen sales@ gav "Hej Sales,"
    (development 2026-12-18)."""
    assert styrkt_fornamn("Sales Tech", "sales@exempel.se") is None
    assert styrkt_fornamn("Info Kontakt", "info@exempel.se") is None
    assert styrkt_fornamn("Kim Exempel", "kim@exempel.se") == "Kim"
