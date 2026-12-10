"""Sidfoten som koden bygger måste passera de spärrar koden själv dömer med.

Testets hela poäng är kopplingen: `utskicksfot.bygg_fot` SKRIVER texten,
`send_guard` DÖMER den, och de två filerna delar inte en rad kod. Går
formuleringarna isär — någon "förbättrar" en mening, eller lägger till ett
krav i `_ART14_KRAV` — blockeras varje utskick i produktion utan att något
annat test märker det. Här märks det.
"""

from datetime import datetime, timezone

import pytest

from app.leads.send_guard import (
    BLOCKERA,
    SKICKA,
    Avsandare,
    Leveransutfall,
    TenantHistorik,
    Utskick,
    check_send_guard,
)
from app.leads.utskicksfot import avregistreringslank, bygg_fot, byt_fot, har_fot, med_fot, ny_token

AVSANDARE = Avsandare(
    foretagsnamn="Livrustning Sverige AB",
    orgnr="556824-9022",
    postadress="Storgatan 1, 411 38 Göteborg",
)

FOT = bygg_fot(
    foretagsnamn=AVSANDARE.foretagsnamn,
    orgnr=AVSANDARE.orgnr,
    postadress=AVSANDARE.postadress,
    lank=avregistreringslank("https://snajp.se", "a" * 32),
    kontakt_epost="dataskydd@livrustning.se",
    policy_url="https://livrustning.example/integritetspolicy",
)


def _historik(**overrides) -> TenantHistorik:
    bas = dict(
        skickade_totalt=50,
        skickade_idag=0,
        tenant_alder_dagar=400,
        storsta_dagsvolym=100,
        leverans=Leveransutfall(skickade=0, studsade=0, klagomal=0),
        senaste_kontakt_med_foretaget=None,
        suppressions=frozenset(),
        tidigare_kontaktade=frozenset(),
        egna_kunder=frozenset(),
    )
    bas.update(overrides)
    return TenantHistorik(**bas)


def _dom(brodtext: str, *, personlig: bool):
    # Tisdag 10:00 svensk tid — inom regel 5:s fönster, så domen handlar om
    # innehållet och inte om klockan.
    nu = datetime(2026, 8, 25, 8, 0, tzinfo=timezone.utc)
    return check_send_guard(
        avsandare=AVSANDARE,
        utskick=Utskick(
            mottagare="anna.svensson@exempel.se" if personlig else "info@exempel.se",
            amne="En fråga",
            brodtext=brodtext,
            foretagsnyckel="exempel.se",
            personlig_adress=personlig,
        ),
        historik=_historik(),
        nu=nu,
    )


@pytest.mark.parametrize("personlig", [True, False])
def test_mejl_med_foten_slapps_igenom(personlig):
    beslut = _dom("Hej,\n\nEtt kort och relevant erbjudande.\n\n" + FOT, personlig=personlig)
    assert beslut.atgard == SKICKA, beslut.skal


def test_mejl_utan_foten_blockeras():
    beslut = _dom("Hej,\n\nEtt kort och relevant erbjudande.", personlig=False)
    assert beslut.atgard != SKICKA
    assert beslut.regel in ("1_avsandaridentifikation", "2_avregistrering")


def test_foten_ar_idempotent():
    en_gang = med_fot("Hej.", fot=FOT)
    assert med_fot(en_gang, fot=FOT) == en_gang
    assert har_fot(en_gang)
    assert not har_fot("Hej.")


def test_byt_fot_byter_en_foraldrad_fot():
    """En fot byggd när kundregistret var ofyllt (utan policyrad) ska bytas
    när registret fyllts — med_fot lät den stå kvar, och regel 2 blockerade
    65 köposter i main för evigt (2026-10-20)."""
    gammal = bygg_fot(
        foretagsnamn=AVSANDARE.foretagsnamn,
        orgnr="",
        postadress="",
        lank=avregistreringslank("https://snajp.se", "a" * 32),
    )
    utkast = med_fot("Hej,\n\nEtt kort erbjudande.", fot=gammal)
    assert "integritetspolicy" not in utkast

    ny = byt_fot(utkast, fot=FOT)
    assert "https://livrustning.example/integritetspolicy" in ny
    assert ny.count("\n--\n") == 1  # EN fot, inte två
    assert ny.startswith("Hej,\n\nEtt kort erbjudande.")
    # Idempotent: samma underlag ger samma text.
    assert byt_fot(ny, fot=FOT) == ny


def test_byt_fot_ror_inte_en_naken_streckrad():
    """En "--"-rad i brödtexten utan avregistreringslänk är inte en fot och
    får inte klippas bort."""
    text = "Hej,\n\nFörst.\n\n--\nEtt citat utan länk."
    ny = byt_fot(text, fot=FOT)
    assert ny.startswith(text)
    assert har_fot(ny)


def test_token_ar_ogenomskinlig_och_unik():
    """P3: 16 tecken ur base32 (a–z, 2–7), 80 bitar, samma styrka som svarskoden."""
    import re

    koder = {ny_token() for _ in range(500)}
    assert len(koder) == 500
    assert all(re.fullmatch(r"[a-z2-7]{16}", k) for k in koder)


def test_lanken_ar_den_korta_adressen():
    """P3: `{PUBLIC_BASE_URL}/a/<kod>`. Guarden känner igen den på formen,
    inte på ordet avregistrera (test_guarden_och_foten_kanner_igen_samma_lankar)."""
    assert avregistreringslank("https://snajp.se/", "abcdefghijklmnop") == "https://snajp.se/a/abcdefghijklmnop"


def test_kort_fot_till_funktionsadress():
    """Sebbe 2026-10-24: till info@ och kontakt@ bara avsändare och
    avregistrering, inga GDPR-stycken (art. 14 gäller personuppgifter). Den
    korta foten klarar spärrarna; till en personlig adress gör den det inte."""
    kort = bygg_fot(
        foretagsnamn=AVSANDARE.foretagsnamn,
        orgnr=AVSANDARE.orgnr,
        postadress=AVSANDARE.postadress,
        lank=avregistreringslank("https://snajp.se", "a" * 32),
        policy_url="https://livrustning.example/integritetspolicy",
        personlig=False,
    )
    assert "personuppgiftsansvarig" not in kort and "hämtad" not in kort
    assert AVSANDARE.orgnr in kort and "Klicka här: https://snajp.se/a/" in kort
    # Policylänken står med också i den korta foten (Anton 2026-12-10).
    assert "personuppgifter: https://livrustning.example/integritetspolicy" in kort
    assert len(kort) < len(FOT) / 2
    text = "Hej,\n\nEtt kort och relevant erbjudande.\n\n" + kort
    assert _dom(text, personlig=False).atgard == SKICKA
    assert _dom(text, personlig=True).atgard == BLOCKERA


def test_fot_utan_orgnr_och_adress_har_namn_och_lank():
    """Antons beslut 2026-10-10: org.nr och postadress tas med när de finns."""
    from app.leads.utskicksfot import bygg_fot as _bygg

    fot = _bygg(foretagsnamn="Snajp AB", orgnr="", postadress="", lank="https://x.se/avregistrera/t")
    assert "Snajp AB" in fot and "org.nr" not in fot and "/avregistrera/t" in fot


# -- P3: raden och länken (planen 2026-12-04) ---------------------------------

NY_LANK = "https://snajp.se/a/abcdefghijklmnop"


def test_fotens_sista_rad_ar_fragan_med_lanken():
    assert FOT.splitlines()[-1] == "Vill du inte få fler mejl från oss? Klicka här: https://snajp.se/a/" + "a" * 32


def test_engelska_raden_nar_utkastet_ar_pa_engelska():
    fot = bygg_fot(
        foretagsnamn=AVSANDARE.foretagsnamn, orgnr=AVSANDARE.orgnr, postadress=AVSANDARE.postadress,
        lank=NY_LANK, policy_url="https://livrustning.example/integritetspolicy", sprak="en",
    )
    # Språket står i länken (granskningen 2026-12-06, S5): sidan /a/<kod>?l=en är engelsk.
    assert fot.splitlines()[-1] == f"Don't want more emails from us? Click here: {NY_LANK}?l=en"
    # Resten av foten är svensk: regel 4 läser de svenska nyckelorden.
    assert "personuppgiftsansvarig" in fot
    assert _dom("Hi,\n\nA short offer.\n\n" + fot, personlig=True).atgard == SKICKA


@pytest.mark.parametrize("personlig", [True, False])
def test_guarden_slapper_foten_med_den_nya_lanken(personlig):
    fot = bygg_fot(
        foretagsnamn=AVSANDARE.foretagsnamn, orgnr=AVSANDARE.orgnr, postadress=AVSANDARE.postadress,
        lank=NY_LANK, kontakt_epost="dataskydd@livrustning.se",
        policy_url="https://livrustning.example/integritetspolicy", personlig=personlig,
    )
    assert _dom("Hej,\n\nEtt kort erbjudande.\n\n" + fot, personlig=personlig).atgard == SKICKA


@pytest.mark.parametrize(
    "lank",
    [
        NY_LANK,
        "https://web-development.example/a/" + "0123456789abcdef" * 2,
        "https://snajp.se/avregistrera/" + "0123456789abcdef" * 2,
        "https://kund.example/unsubscribe?id=1",
    ],
)
def test_guarden_och_foten_kanner_igen_samma_lankar(lank):
    """Mönstren är dubblerade med flit (send_guard dömer, utskicksfot skriver)
    och ändras tillsammans. Gamla länkar i mejl som gått ut godtas som förut."""
    from app.leads import send_guard, utskicksfot

    text = f"Hej\n\n--\nKlicka här: {lank}"
    assert send_guard._OPT_OUT_MONSTER.search(text)
    assert utskicksfot.har_fot(text)


@pytest.mark.parametrize(
    "lank",
    [
        "https://snajp.se/a/kort",
        "https://snajp.se/a/abcdefghijklmnopq",
        "https://snajp.se/sv/a/abcdefghijklmnop",
        "https://snajp.se/b/abcdefghijklmnop",
        "https://snajp.se/a/ABCDEFGHIJKLMNOP",
    ],
)
def test_en_vanlig_lank_ar_ingen_avregistreringslank(lank):
    from app.leads import send_guard, utskicksfot

    text = f"Läs mer: {lank}"
    assert not send_guard._OPT_OUT_MONSTER.search(text)
    assert not utskicksfot.har_fot(text)


def test_byt_fot_byter_en_fot_med_den_gamla_raden():
    gammal = "Hej\n\n--\nBolaget AB\nAvregistrera dig: https://snajp.se/avregistrera/" + "a" * 32
    ny = byt_fot(gammal, fot=FOT)
    assert "Avregistrera dig" not in ny and ny.endswith(FOT)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.parametrize(("sprak", "rad"), [("sv", "Vill du inte få fler mejl från oss? Klicka här: "), ("en", "Don't want more emails from us? Click here: ")])
async def test_lagstadgad_fot_ger_raden_pa_utkastets_sprak(monkeypatch, sprak, rad):
    from app.agent.leads_tools import lagstadgad_fot
    from app.config import get_settings
    from app.storage.memory import MemoryStorage

    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.test")
    storage = MemoryStorage()
    storage.tenants["t1"] = {"id": "t1", "name": "Bolaget AB", "company_name": "Bolaget AB"}
    fot = await lagstadgad_fot(storage, "t1", "info@exempel.se", "Hej,\n\nEn rad.", sprak=sprak)
    sista = fot.splitlines()[-1]
    assert sista.startswith(rad + "https://snajp.test/a/")
    kod, _, fraga = sista.rsplit("/a/", 1)[1].partition("?")
    assert len(kod) == 16
    assert fraga == ("l=en" if sprak == "en" else "")


def test_varje_vag_som_lagger_pa_foten_lamnar_utkastets_sprak():
    """Köningen (leads_tools) och godkännandet (scheduler._fot_vid_godkannande)
    bygger foten; båda ska lämna språket, annars får ett engelskt utkast den
    svenska raden."""
    from pathlib import Path

    rot = Path(__file__).resolve().parents[2] / "app"
    verktyg = (rot / "agent" / "leads_tools.py").read_text(encoding="utf-8")
    # Spår D skickar också prospektets källa (sammanslagningen buddy/samlat).
    platt_v = " ".join(verktyg.split()).replace("( ", "(")
    assert "await _med_lagstadgad_fot(outreach, finalized_body, sprak=sprak," in platt_v
    schemalaggare = (rot / "leads" / "scheduler.py").read_text(encoding="utf-8")
    # Spår D lämnar också kontaktens källa och bryter anropet på flera rader
    # (sammanslagningen buddy/samlat): jämför utan radbrytningarna.
    platt = " ".join(schemalaggare.split()).replace("( ", "(")
    assert "lagstadgad_fot(storage, tenant_id, svarsadress.mottagare(thread), ny, sprak=sprak_h," in platt


def test_engelska_lanken_kanns_igen_av_guarden_foten_och_signaturen():
    """S5: `?l=en` efter koden. Guarden, foten (har_fot, byt_fot) och signaturens
    fotmönster känner igen länken som förut, och HTML-delen länkar hela frågan."""
    from app.leads import send_guard, signatur

    rad = f"Don't want more emails from us? Click here: {NY_LANK}?l=en"
    text = f"Hi\n\n--\nBolaget AB\n{rad}"
    assert send_guard._OPT_OUT_MONSTER.search(text)
    assert har_fot(text)
    assert byt_fot(text, fot=FOT).endswith(FOT) and "?l=en" not in byt_fot(text, fot=FOT)
    assert signatur._SER_UT_SOM_FOT.search(rad)
    html = signatur._fot_html(f"--\n{rad}")
    assert f'href="{NY_LANK}?l=en"' in html and ">Don&#x27;t want more emails from us</a>" in html


# -- Granskningen 2026-12-06, småsakerna i P3 ----------------------------------


def test_guarden_kraver_den_publika_adressens_vard_for_den_korta_lanken(monkeypatch):
    """Regel 2 godtog vilken länk som helst av formen `/a/<16 tecken>`, till exempel
    en artikel på medium.com. Den korta formen ska stå på `publik_bas_url`:s värd."""
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "publik_bas_url", "https://snajp.se")
    kod = "abcdefghijklmnop"
    framande = f"Hej!\n\nLäs artikeln: https://medium.com/a/{kod}\n\n--\nLivrustning Sverige AB"
    utfall = _dom(framande, personlig=False)
    assert (utfall.regel, utfall.orsak) == ("2_avregistrering", "avregistreringslank")
    egen = f"Hej!\n\n--\nLivrustning Sverige AB, org.nr 556824-9022\nStorgatan 1, 411 38 Göteborg\nKlicka här: https://SNAJP.se/a/{kod}"
    assert _dom(egen, personlig=False).atgard == SKICKA
    # Den gamla formen bär ordet och känns igen som förut, på vilken värd den än står.
    gammal = egen.replace(f"https://SNAJP.se/a/{kod}", "https://web.example/avregistrera/" + "a" * 32)
    assert _dom(gammal, personlig=False).atgard == SKICKA


def test_guarden_utan_publik_adress_godtar_formen(monkeypatch):
    """Utan inställningen finns ingen värd att jämföra med: formen räcker, som förut
    (lokalt och i testerna). I drift är adressen alltid satt (lagstadgad_fot kräver den)."""
    from app.config import get_settings
    from app.leads import send_guard

    monkeypatch.setattr(get_settings(), "publik_bas_url", "")
    assert send_guard.har_avregistreringslank("https://medium.com/a/abcdefghijklmnop")


def test_signaturens_fotmonster_ar_skiftlageskansligt_for_koden_som_guarden():
    from app.leads import send_guard, signatur

    lank = "https://firma.se/a/OmOssOchVaraTjan"  # 16 bokstäver, blandat skiftläge
    assert not signatur._SER_UT_SOM_FOT.search(lank)
    assert not send_guard._OPT_OUT_MONSTER.search(lank)
    assert signatur._SER_UT_SOM_FOT.search("https://firma.se/a/abcdefghijklmnop")


def test_jagform_ger_fran_mig_pa_bada_sprak():
    """Anton 2026-12-10 (Buddy): kundvalet fot_avsandare = "jag" ger "från mig"."""
    from app.leads.utskicksfot import FOT_JAG, jagform

    lank = avregistreringslank("https://snajp.se", "a" * 16)
    fot = bygg_fot(foretagsnamn="Buddy AB", orgnr="556679-8848", postadress="", lank=lank,
                   policy_url="https://buddy.example/policy", personlig=False, jag=True)
    assert "Vill du inte få fler mejl från mig? Klicka här: https://snajp.se/a/" in fot
    assert "från oss" not in fot
    assert "Don't want more emails from me? Click here:" in bygg_fot(
        foretagsnamn="Buddy AB", orgnr="", postadress="", lank=lank, personlig=False, sprak="en", jag=True)
    assert jagform({FOT_JAG: "jag"}) and not jagform({}) and not jagform(None) and not jagform({FOT_JAG: "vi"})
    # Standard är fortfarande "oss".
    assert "från oss?" in bygg_fot(foretagsnamn="Snajp", orgnr="", postadress="", lank=lank, personlig=False)
