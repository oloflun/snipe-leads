"""Tonen och klassningen i Iris svar (app/leads/svarston.py, Sebbe 2026-12-13).

Filtret prövas med avsiktligt dåliga utkast: det gamla svaret som var skälet
till ombyggnaden, och ett fel i taget i ett annars bra svar."""

from __future__ import annotations

from datetime import date

import pytest

from app.leads import svarston
from app.leads.signatur import halsning_i
from app.leads.svarston import Krav, avgor, granska, med_fraga, tilltal_for

#: Fredag 11 december 2026. Tisdagen veckan efter är den 15:e.
IDAG = date(2026, 12, 11)
TISDAG = date(2026, 12, 15)
BRA = (
    "Hej Anna,\n\nKul att höra! Jag tänker att vi bokar in ett möte under nästa vecka, "
    "hur ser det ut för dig på tisdag?"
)


def _krav(**falt) -> Krav:
    return Krav(**{"dagar": (TISDAG,), "idag": IDAG, **falt})


def _fynd(text: str, **falt) -> str:
    return svarston.fyndtext(granska(text, _krav(**falt)))


def test_sebbes_exempel_gar_igenom_utan_anmarkning():
    assert granska(BRA, _krav()) == []


def test_det_gamla_utkastet_underkanns():
    gammalt = (
        "Hej Alm,\n\nDet låter fint att det kan vara intressant. Vi tar gärna ett möte.\n\n"
        "Här är några tider som passar oss:\n- måndag 14 december kl. 10.00–10.30 (svensk tid)\n"
        "- tisdag 15 december kl. 14.00–14.30 (svensk tid)\n\nSvara med den tid som passar er.\n\nVänliga hälsningar,"
    )
    fynd = granska(gammalt, _krav())
    assert any(f.hart for f in fynd) and len(fynd) >= 4
    text = svarston.fyndtext(fynd)
    for bit in ("listor", "Här är några tider", "Svara med den tid"):
        assert bit in text


@pytest.mark.parametrize("fras", [
    "Hoppas detta mail finner dig väl.", "Jag vill ta tillfället i akt att höra av mig.",
    "Tack för ditt intresse för vår tjänst.", "Vi ser fram emot ett fortsatt samarbete.",
    "Jag vill gärna passa på att säga hej.", "Som tidigare nämnts är det enkelt.",
    "Jag bara kollar in.", "Det här är bara en snabb påminnelse.", "Jag ville bara följa upp.",
])
def test_mallfraserna_fangas(fras):
    assert "standardfras" in _fynd(f"Hej Anna,\n\n{fras} Hur ser det ut för dig på tisdag nästa vecka?")


@pytest.mark.parametrize(("text", "bit"), [
    ("Hej [namn],\n\nSka vi ses nästa vecka?", "platshållar"),
    ("Hej Anna,\n\n**Kul!** Ska vi ses nästa vecka?", "löpande text"),
    ("Hej Anna,\n\nKul! Ska vi ses på torsdag nästa vecka?", "veckodag"),
    ("Hej Anna,\n\nKul! Passar tisdag nästa vecka kl. 10.00?", "klockslag"),
    ("Hej Anna,\n\nKul! Ska vi ses i mars?", "månad"),
    ("Hej Anna,\n\nKul! Passar tisdag? Eller vill du hellre ringas? Vad säger du?", "fråg"),
])
def test_ett_fel_i_taget_fangas(text, bit):
    assert bit in _fynd(text).lower()


def test_for_langt_svar_fangas():
    assert "ord" in _fynd("Hej Anna,\n\n" + "Det här är en mening till som inte behövs. " * 15 + "Ska vi ses?")


@pytest.mark.parametrize(("klass", "modell", "body", "typ", "manniska", "utkast"), [
    ("positivt", {}, "Ja, det låter intressant!", "intresserad", False, True),
    ("fraga", {}, "Vad kostar det för tolv användare?", "pris", True, True),
    ("fraga", {"mejltyp": "vilka_ar_ni", "tar_upp_juridik": True}, "Hur fick ni min adress?", "vilka_ar_ni", False, True),
    ("fraga", {"mejltyp": "fel_person"}, "Jag har slutat med inköp.", "fel_person", False, True),
    ("aterkom", {}, "Hör av er efter nyår.", "inte_nu", False, True),
    ("negativt", {}, "Nej tack.", "nej", False, True),
    ("avregistrering", {}, "Ta bort mig från listan.", "avregistrering", False, False),
    ("autosvar", {}, "Jag är på semester.", "autosvar", False, False),
    ("fraga", {}, "Kan vi få rabatt?", "forhandling", True, False),
    ("negativt", {}, "Sluta spamma, annars anmäler jag er.", "klagomal", True, False),
    ("fraga", {}, "Skicka ert personuppgiftsbiträdesavtal.", "juridik", True, False),
    ("okand", {}, "Hmm.", "oklart", True, True),
])
def test_varje_mejltyp(klass, modell, body, typ, manniska, utkast):
    b = avgor(modell, klass, body, {"juridik": True, "prisfragor": True})
    assert (b.mejltyp, b.behover_manniska, b.skriv_utkast) == (typ, manniska, utkast)
    assert bool(b.skal) is manniska


def test_klagomal_och_forhandling_gar_fore_kundens_regler():
    av = {"prisfragor": False, "juridik": False, "negativt_svar": False}
    assert avgor({}, "fraga", "Kan ni gå ner i pris?", av).skriv_utkast is False
    assert avgor({}, "negativt", "Jag polisanmäler detta.", av).skriv_utkast is False


def test_vart_citerade_mejl_avgor_inte_typen():
    body = "Ja gärna!\n\nDen 12 nov. 2026 skrev Kim <kim@x.test>:\n> Vill du ha rabatt? Läs om personuppgifter."
    assert avgor({}, "positivt", body, {"juridik": True}).mejltyp == "intresserad"


def test_tilltalet_speglar_och_kunden_kan_lasa_det():
    spegla = svarston.normalisera(None)
    assert tilltal_for(spegla, "Hej! Låter bra, hör av dig.") == "du"
    assert tilltal_for(spegla, "God dag. Vi önskar att Ni återkommer med mer information.") == "ni"
    assert tilltal_for(svarston.normalisera({"tilltal": "du"}), "Vi ber Er återkomma, om Ni kan.") == "du"
    assert svarston.normalisera({"ton": "pirat"}) == svarston.STANDARD


def test_avslutningen_foljer_traden():
    val = {"svarston": {"avslutning": "mvh"}}
    svar = {"last_inbound_at": "2026-12-10", "outbound_sent_count": 1}
    assert halsning_i(val, svar) == "Mvh,"
    assert halsning_i(val, {"outbound_sent_count": 1}) == "Mvh,"
    assert halsning_i({}, svar) == "Hälsningar,"
    assert halsning_i(val, {**svar, "language_state": "en_confirmed"}) == "Best,"
    # Det första mejlet behåller sin egen (INV-LEADS-UTKAST-002).
    assert halsning_i(val, {"outbound_sent_count": 0}) != "Mvh,"


def test_en_tid_ersatter_fragan_eller_laggs_sist():
    assert med_fraga("Kul! Passar tisdag?", "Passar onsdag kl. 9.00?") == "Kul! Passar onsdag kl. 9.00?"
    assert med_fraga("Kul! Passar onsdag kl. 9.00?", "Passar fredag?") == "Kul! Passar fredag?"
    assert med_fraga("Kul att höra.", "Passar fredag?") == "Kul att höra.\n\nPassar fredag?"


@pytest.mark.parametrize(("text", "falt", "bit"), [
    ("Hej Danne,\n\nKul att höra! Hur ser det ut för dig på tisdag nästa vecka?", {"mote": True}, "vad tiden gäller"),
    ("Hej Danne,\n\nVad passar dig bäst för ett möte, i början eller slutet av veckan?",
     {"mote": True, "nasta_vecka": True}, "vilken vecka"),
])
def test_forslaget_sager_vad_tiden_galler_och_vilken_vecka(text, falt, bit):
    """Provet i development 2026-12-14: de två svagaste förslagen."""
    assert bit in _fynd(text, **falt)


def test_motets_langd_ar_kundens_installning():
    """Provet 2026-12-14: "20 minuter räcker" kom ur ett exempel, mötet var 30."""
    text = "Hej Danne,\n\nJag visar det gärna live, {} minuter räcker. Passar tisdag nästa vecka?"
    assert "fel möteslängd" in _fynd(text.format(20), minuter=30)
    assert granska(text.format(30), _krav(minuter=30)) == []
    assert granska(text.format(20), _krav(minuter=30, deras_text="Har 20 minuter på tisdag.")) == []


def test_mote_och_vecka_ar_rent():
    assert granska(BRA, _krav(mote=True, nasta_vecka=True)) == []
    visning = "Hej Danne,\n\nTack! Ska vi ta en kort visning nästa vecka?"
    assert granska(visning, _krav(mote=True, nasta_vecka=True)) == []


def test_prospektets_egen_tid_gar_fore_nasta_vecka():
    assert svarston.angav_egen_tid("Gärna, men tidigast i januari.")
    assert svarston.angav_egen_tid("Ja, på torsdag.") and svarston.angav_egen_tid("Om två veckor.")
    assert not svarston.angav_egen_tid("Kan vara intressant!")


def test_visningen_ar_enkel_och_beromer_inte_det_egna_erbjudandet():
    """Provet 2026-12-14: "Tack, det låter väl kul! Enklast är nog att jag visar live …"."""
    klumpig = "Hej Danne,\n\nTack, det låter väl kul! Enklast är nog att jag visar live. Passar tisdag nästa vecka?"
    assert "Det låter kul" in _fynd(klumpig, mote=True)
    bra = "Hej Danne,\n\nVad kul! Jag visar gärna hur det fungerar på en kort visning. Passar tisdag nästa vecka?"
    assert granska(bra, _krav(mote=True)) == []


@pytest.mark.parametrize("text", [
    "Vill du att jag skickar över vår digitala katalog?", "Vi har faktiskt ingen minimigräns.",
    "Vi jobbar med företag i alla storlekar.", "Det är kostnadsfritt.",
])
def test_loften_maste_sta_i_underlaget(text):
    """Provet 2026-12-14: invändningar fick en katalog och en gräns som ingen angett."""
    fynd = svarston.loften_utan_stod(f"Hej Mia,\n\n{text}", "Krukor och belysning till hotell med tio till tvåhundra anställda.")
    assert fynd and all(f.hart for f in fynd)


def test_ett_lofte_ur_underlaget_gar_igenom():
    text = "Hej Mia,\n\nGenomgången är kostnadsfri. Vill du ha katalogen?"
    assert svarston.loften_utan_stod(text, "Kostnadsfri genomgång av portalen. Katalog skickas på begäran.") == []


@pytest.mark.parametrize("text", [
    "Det tar ungefär en kvart att komma igång med agenten.", "Du behöver inte byta några system.",
    "Du godkänner förslagen i efterhand.", "Den kopplar upp sig på egen hand, så du slipper installera något.",
])
def test_uppfoljningens_loften_maste_sta_i_underlaget(text):
    """Provet 2026-12-14: modellen lånade overlayens exempel som om det gällde kunden."""
    fynd = svarston.loften_utan_stod(f"Hej Per,\n\n{text}", "Du godkänner varje mejl innan det skickas.")
    assert fynd and all(f.hart for f in fynd)
    assert svarston.loften_utan_stod(f"Hej Per,\n\n{text}", text) == []


def test_en_ort_ingen_angett_falls():
    text = "Hej Sara,\n\nSka jag visa hur Iris hittar företag i Göteborg? Vi finns i hela Sverige."
    fynd = svarston.namn_utan_stod(text, "Iris hittar nya kunder.")
    assert [f.hart for f in fynd] == [True] and "Göteborg" in fynd[0].text
    assert svarston.namn_utan_stod(text, "Iris hittar nya kunder. Kunden finns i Göteborg.") == []


def test_invandningen_varderas_inte():
    assert "Det låter klokt" in _fynd("Hej Olle,\n\nDet är fullt förståeligt att ni tvekar. Hur gör ni i dag?", dagar=None)
    assert _fynd("Hej Olle,\n\nSkönt att ni har något som funkar! Är det något ni saknar i det i dag?", dagar=None) == ""


# -- Säljförsöket efter ett första nej (Sebbe 2026-12-15) ----------------------------


@pytest.mark.parametrize("typ", ["nej", "inte_nu"])
def test_forsta_nejet_far_ett_saljforsok_och_inget_tack(typ):
    inriktning = svarston.inriktning_for(typ)
    assert typ in svarston.SALJFORSOKSTYPER
    assert "Ge inte upp" in inriktning.text and "ett, och bara ett, säljförsök" in inriktning.text
    assert "effektivisera arbetet framåt" in inriktning.text and "15–20 minuter" in inriktning.text
    assert "Lycka till" not in inriktning.text and "sluta där" not in inriktning.text
    assert inriktning.fraga is None  # högst en fråga, som förebilden


def test_saljforsoket_far_plats_aven_nar_nejet_var_en_rad():
    block = svarston.tonblock(svarston.normalisera(None), tilltal="du", sprak="sv", ord_i_svaret=4, saljforsok=True)
    assert "tre till åtta korta meningar, högst 120 ord" in block
    vanligt = svarston.tonblock(svarston.normalisera(None), tilltal="du", sprak="sv", ord_i_svaret=4)
    assert "en till tre korta meningar" in vanligt


def test_invandningen_letar_problemet_i_stallet_for_att_slappa():
    text = svarston.inriktning_for("invandning").text
    assert "Ge inte upp" in text and "argumentera aldrig emot dem" in text
    assert {v for v, _ in svarston.inriktning_for("invandning").vinklar} == {"svar", "fraga"}


def test_avregistrering_och_klagomal_far_aldrig_ett_saljforsok():
    assert {"avregistrering", "klagomal"} <= svarston.UTAN_UTKAST
    assert not svarston.avgor({}, "avregistrering", "Ta bort mig från er lista.").skriv_utkast


# -- Provet på riktiga nej i development (2026-12-15) -------------------------------
# Sex utkast på riktiga nej visade tre fel: "Hej Best," ur "Best regards", namnet
# två gånger, och "fullt upp" till den som bara skrivit att behovet saknas.


def test_namnet_under_en_dubbel_avslutsfras_ar_personens():
    body = (
        "Hej Sebastian\n\nVi kör egna agenter i nuläget så intresset finns tyvärr inte.\n\n"
        "Med vänliga hälsningar/Best regards\n\nOscar Allemyr\nLageransvarig | Logisticsmanager"
    )
    assert svarston.undertecknat(body) == "Oscar Allemyr"


@pytest.mark.parametrize("body", ["Tack, men nej.\n\nBest regards", "Nej tack.\n\nMed vänliga hälsningar\nbest regards"])
def test_en_avslutsfras_blir_aldrig_ett_namn(body):
    assert svarston.undertecknat(body) is None


def test_vanliga_underskrifter_laser_fortfarande_namnet():
    assert svarston.undertecknat("Nej tack.\n\nMvh\n\nJonas Mollqvist\nIndustri AB") == "Jonas Mollqvist"
    assert svarston.undertecknat("Nej tack.\n/Olle") == "Olle"


SALJFORSOK_TEXT = (
    "Hej Fredrik,\n\nTack för ditt svar! Just när det är fullt upp brukar lösningen vara att effektivisera "
    "arbetet framåt. Ska jag visa hur det fungerar på 15–20 minuter på telefon?\n\nHälsningar,"
)


def test_fullt_upp_far_bara_sagas_till_den_som_skrivit_om_tid():
    utan_tid = Krav(fraga=None, dagar=None, max_ord=120, max_meningar=8,
                    kundens_ord="Det är inget vi har behov av i nuläget, så vi avstår.")
    fynd = [f for f in granska(SALJFORSOK_TEXT, utan_tid) if "fullt upp" in f.text]
    assert fynd and fynd[0].hart
    med_tid = Krav(fraga=None, dagar=None, max_ord=120, max_meningar=8,
                   kundens_ord="Tack men vi avstår detta, då vi redan har mycket att göra.")
    assert not [f for f in granska(SALJFORSOK_TEXT, med_tid) if "fullt upp" in f.text]


def test_tid_i_svaret_laser_bara_deras_egen_text():
    assert svarston.tid_i_svaret("I dagsläget har vi mer att göra än vad vi hinner med.")
    assert not svarston.tid_i_svaret("Inget behov just nu.\n\nFrån: Sebastian\nVi sparar tid åt er.")
    assert "säg aldrig att de har fullt upp" in svarston.inriktning_for("nej").text
