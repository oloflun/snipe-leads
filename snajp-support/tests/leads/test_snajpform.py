"""Snajps egen form (Sebbe 2026-12-18, kväll; app/leads/utkaststruktur.py).

"Alla utskick som Iris gör framöver och som den har gjort ska ändras till
precis dessa du har gjort." Formen: "Vi har kollat på hur företag arbetar
inom [bransch]. Där behövs det [argument].", "När vi arbetar med er …" och
frågan om 15 minuter. Bara Snajps egna utskick; kundernas rörs inte. Ingången
hette först "hur ni arbetar mot kunder inom"; den byts i hälsningspasset.
"""

from __future__ import annotations

import uuid

import pytest

from app.config import SNAJP_TENANT_ID
from app.leads import stilkontroll, upplagg, utkaststruktur
from app.leads.scheduler import haller_fore_snajpform
from app.storage.memory import MemoryStorage

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


FOREBILDER = [
    (produkt, e)
    for slag, produkt in (("leads", "Iris"), ("support", "Supportagenten"))
    for e in utkaststruktur.SNAJP_FOREBILDER[slag]
]


def _mejl(brod: str, namn: str | None = "Niklas") -> str:
    return f"Hej {namn},\n\n{brod}" if namn else f"Hej,\n\n{brod}"


@pytest.mark.parametrize("produkt,brod", FOREBILDER)
def test_forebilderna_haller_formen_och_passerar_stilgrinden(produkt, brod):
    namn = "Niklas" if "Har du" in brod else None
    text = _mejl(brod, namn)
    assert utkaststruktur.ar_snajpform(text)
    assert utkaststruktur.snajpform_fynd(text, produkt) == []
    fynd = stilkontroll.kontrollera(text, struktur="b").anmarkningar
    assert fynd == [], [f.kod for f in fynd]


def test_du_till_personen_och_ni_om_bolaget_ar_formen_inte_ett_fel():
    brod = utkaststruktur.SNAJP_FOREBILDER["leads"][0]
    koder = {f.kod for f in stilkontroll.kontrollera(_mejl(brod), struktur="b").anmarkningar}
    assert "du_och_ni" not in koder and "b_konstaterande_ingang" not in koder
    # Ett vanligt B-mejl prövas som förut.
    vanligt = "Hej Niklas,\n\nVi har en AI-agent, Iris, som hittar kunder åt er och dig.\n\nVill du prova?"
    assert "du_och_ni" in {f.kod for f in stilkontroll.kontrollera(vanligt, struktur="b").anmarkningar}


def test_formens_delar_saknas_ger_fynd():
    fynd = utkaststruktur.snajpform_fynd(
        "Hej,\n\nNi levererar smide.\n\nIris hittar kunder.\n\nTitta på demon: https://www.snajp.se/demo",
        "Iris",
    )
    text = " ".join(fynd)
    assert "Vi har kollat" in text and "När vi arbetar med er" in text
    assert "15 minuter" in text and "länk" in text


def test_fragan_foljer_halsningen():
    brod = utkaststruktur.SNAJP_FOREBILDER["leads"][0]
    assert utkaststruktur.med_snajpfraga(_mejl(brod, None), namngiven_=False).endswith(
        utkaststruktur.SNAJP_FRAGA["ni"]
    )
    ni_brod = utkaststruktur.SNAJP_FOREBILDER["leads"][1]
    assert utkaststruktur.med_snajpfraga(_mejl(ni_brod), namngiven_=True).endswith(
        utkaststruktur.SNAJP_FRAGA["du"]
    )


def test_argumentet_lases_ur_mejlet():
    brod = utkaststruktur.SNAJP_FOREBILDER["support"][1]
    assert utkaststruktur.snajp_argument(brod).startswith("Där behövs det snabba svar till husägare")
    assert utkaststruktur.snajp_argument("Hej,\n\nNär ni bygger kan Iris hjälpa.") == ""


def test_samma_argument_som_ett_annat_mejl_ar_ett_fynd():
    a = ("Hej,\n\nVi har kollat på hur företag arbetar inom bygg. Där behövs det att man når beställare "
         "tidigt, innan entreprenörerna är bundna till andra avtal.\n\nNär vi arbetar med er hittar Iris, vår "
         "leadsagent, byggföretag.\n\nHar ni 15 minuter nästa vecka för en kort genomgång?")
    b = a.replace("inom bygg.", "inom mark och anläggning.").replace("beställare tidigt", "kommuner i tid")
    assert "samma_argument" in {f.kod for f in stilkontroll.mot_andra(a, [b])}
    egen = utkaststruktur.SNAJP_FOREBILDER["leads"][0]
    assert stilkontroll.mot_andra("Hej,\n\n" + egen, ["Hej,\n\n" + utkaststruktur.SNAJP_FOREBILDER["leads"][1]]) == []


@pytest.mark.parametrize("variant,ratt", [
    ("Där krävs det att man når", "Där behövs det att man når"),
    ("Där är det avgörande med snabba svar", "Där behövs det snabba svar"),
    ("Där är det viktigt att nå anläggningar", "Där behövs det att man når anläggningar"),
])
def test_varianter_av_argumentets_borjan_ratttas(variant, ratt):
    text = f"Hej,\n\nVi har kollat på hur företag arbetar inom bygg. {variant} i tid.\n\nHar ni 15 minuter nästa vecka för en kort genomgång?"
    assert ratt in utkaststruktur.med_snajpfraga(text, namngiven_=False)


def test_blocket_bar_ingen_pilot_demo_eller_lank():
    for produkt in ("Iris", "Supportagenten"):
        block = utkaststruktur.snajp_block(produkt=produkt, namngiven_=True)
        assert utkaststruktur.SNAJP_INGANG in block and utkaststruktur.SNAJP_FRAGA["du"] in block
        assert "http" not in block and "snajp.se" not in block


async def _kund(slug: str, tid: str | None = None) -> tuple[MemoryStorage, str]:
    storage = MemoryStorage()
    tid = tid or str(uuid.uuid4())
    storage.tenants[tid] = {"id": tid, "name": "Prov", "slug": slug}
    return storage, tid


async def _trad(storage, tid: str) -> dict:
    prospekt = await storage.create_prospect(tid, company_name="Bolag", contact_email="vd@exempel.se")
    return await storage.ensure_outreach_thread(tid, prospect_id=prospekt["id"])


@pytest.mark.parametrize("slug,tid", [("snajp", SNAJP_TENANT_ID), ("kund-d2ae900d", None)])
async def test_snajps_utskick_i_a_far_formen_men_b_ar_orord(slug, tid):
    storage, tid = await _kund(slug, tid)
    trad = await _trad(storage, tid)
    for onskat in (None, "a"):
        val = await upplagg.for_trad(storage, tid, trad, produktnamn="Iris", onskat=onskat)
        assert val.snajpform and val.upplagg.struktur == "a"
    val = await upplagg.for_trad(storage, tid, trad, produktnamn="Iris", onskat="b")
    assert not val.snajpform and val.upplagg.struktur == "b"


async def test_en_kunds_utskick_ror_formen_inte():
    storage, tid = await _kund("prov-kund")
    trad = await _trad(storage, tid)
    val = await upplagg.for_trad(storage, tid, trad, produktnamn="Iris", onskat="a")
    assert not val.snajpform and val.upplagg is upplagg.A


async def test_snajps_gamla_forsta_mejl_halls_men_inte_formen_eller_en_kund():
    storage, tid = await _kund("snajp", SNAJP_TENANT_ID)
    trad = await _trad(storage, tid)
    gammalt = {"thread_id": trad["id"], "body": "Hej,\n\nNär ni bygger kan Iris hitta kunder.\n\nVore det något?"}
    nytt = {"thread_id": trad["id"], "body": _mejl(utkaststruktur.SNAJP_FOREBILDER["support"][0], None)}
    assert await haller_fore_snajpform(storage, tid, gammalt)
    assert not await haller_fore_snajpform(storage, tid, nytt)
    assert not await haller_fore_snajpform(storage, tid, {**gammalt, "kampanj_id": "k"})
    # Ett B-mejl är inte A och hålls inte.
    await storage.satt_trad_struktur(tid, trad["id"], "b")
    assert not await haller_fore_snajpform(storage, tid, gammalt)

    kund, ktid = await _kund("prov-kund")
    ktrad = await _trad(kund, ktid)
    assert not await haller_fore_snajpform(kund, ktid, {**gammalt, "thread_id": ktrad["id"]})


def test_gamla_ingangen_byts_i_halsningspasset_och_halls_annars():
    from app.leads.halsning import normalisera_utkast

    gammal = ("Hej Niklas,\n\nVi har kollat på hur ni arbetar mot kunder inom bygg. Där behövs det att man når "
              "beställare tidigt.\n\nNär vi arbetar med er hittar Iris, vår leadsagent, byggföretag.\n\n"
              "Har du 15 minuter nästa vecka för en kort genomgång?")
    assert not utkaststruktur.ar_snajpform(gammal)
    ny = normalisera_utkast(gammal, kontakt="Niklas Berg", bolag="Bolag AB")
    assert "Vi har kollat på hur företag arbetar inom bygg. Där behövs det" in ny
    assert utkaststruktur.ar_snajpform(ny)
    assert normalisera_utkast(ny, kontakt="Niklas Berg", bolag="Bolag AB") == ny
    # En kunds text utan ingången rörs inte.
    assert utkaststruktur.ny_snajpingang("Hej,\n\nVi har kollat på er sajt.") == "Hej,\n\nVi har kollat på er sajt."


@pytest.mark.parametrize("arg", [
    "Där behövs det att ni når beställarna tidigt.",
    "Där behövs det att era kunder får svar direkt.",
])
def test_ni_och_era_i_forsta_stycket_ar_ett_fynd(arg):
    text = (f"Hej,\n\nVi har kollat på hur företag arbetar inom bygg. {arg}\n\nNär vi arbetar med er hittar "
            "Iris, vår leadsagent, byggföretag.\n\nHar ni 15 minuter nästa vecka för en kort genomgång?")
    assert any("inte om dem" in f for f in utkaststruktur.snajpform_fynd(text, "Iris"))
