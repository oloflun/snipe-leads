"""Lagringen av säljfakta ur webbplatsen (P7, migration 191), i minnet.

Samma beteende mot Postgres prövas i tests/db/test_kb_saljfakta_db.py (CI).
Det som låses här: artikeln bär slag, produkt, belägg och ursprung; ett
förslag som ersätter en artikel skriver över den på samma id och bara om
artikeln själv kom från webbplatsen; hämtningens rad bär profiler, tillagda
adresser, förlopp och utfall; och kunderna ser aldrig varandras rader.
"""

from __future__ import annotations

import pytest

from app.storage.memory import MemoryStorage

A = "tenant-p7-a"
B = "tenant-p7-b"
SIDA = "https://www.nordvaxel-exempel.se/tjanster"
BELAGG = [{"text": "Mobil växel för företag.", "citat": "Vi levererar mobil växel till företag i hela Norrland."}]


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _artikel(storage, tenant=A, **kw):
    falt = dict(
        title="Mobil växel: Vad ni säljer",
        content="- Mobil växel för företag.",
        category="salj",
        source_url=SIDA,
        slag="erbjudande",
        produkt="Mobil växel",
        belagg=BELAGG,
        ursprung="webbplats",
    )
    falt.update(kw)
    return await storage.add_kb_article(tenant, **falt)


@pytest.mark.anyio
async def test_artikeln_bar_slag_produkt_belagg_och_ursprung():
    storage = MemoryStorage()
    skapad = await _artikel(storage)
    assert skapad["slag"] == "erbjudande" and skapad["produkt"] == "Mobil växel"
    assert skapad["ursprung"] == "webbplats"
    [rad] = await storage.list_kb(A)
    assert rad["slag"] == "erbjudande"
    assert rad["produkt"] == "Mobil växel"
    assert rad["belagg"] == BELAGG
    assert rad["ursprung"] == "webbplats"
    assert rad["uppdaterad_at"] is None


@pytest.mark.anyio
async def test_en_vanlig_artikel_saknar_falten():
    storage = MemoryStorage()
    await storage.add_kb_article(A, title="Retur", content="Retur inom trettio dagar.", category="retur_reklamation")
    [rad] = await storage.list_kb(A)
    assert rad["slag"] is None and rad["produkt"] is None and rad["belagg"] is None and rad["ursprung"] is None


@pytest.mark.anyio
async def test_okant_slag_och_okant_ursprung_vagras_som_i_databasen():
    storage = MemoryStorage()
    with pytest.raises(ValueError):
        await _artikel(storage, slag="rykte")
    with pytest.raises(ValueError):
        await _artikel(storage, ursprung="gissning")
    assert await storage.list_kb(A) == []


@pytest.mark.anyio
async def test_hamtningens_rad_bar_profiler_adresser_forlopp_och_utfall():
    storage = MemoryStorage()
    rad = await storage.skapa_kb_skanning(
        A, webbplats="https://www.nordvaxel-exempel.se", startad_av="kund",
        profiler=["support", "salj"], adresser=[SIDA],
    )
    assert rad["profiler"] == ["support", "salj"] and rad["adresser"] == [SIDA]
    assert rad["forlopp"] is None and rad["utfall"] is None

    await storage.satt_kb_skanning_forlopp(A, rad["id"], {"steg": "hamtar", "sidor": 3, "sidtak": 40})
    assert (await storage.senaste_kb_skanning(A))["forlopp"] == {"steg": "hamtar", "sidor": 3, "sidtak": 40}

    # Förloppet för en annan kunds rad skrivs aldrig.
    await storage.satt_kb_skanning_forlopp(B, rad["id"], {"steg": "klar"})
    assert (await storage.senaste_kb_skanning(A))["forlopp"]["steg"] == "hamtar"

    await storage.avsluta_kb_skanning(
        A, rad["id"], status="klar", sidor=4, lasbara_sidor=4, forslag=2, utfall={"fakta": {"godkanda": 5}}
    )
    klar = await storage.senaste_kb_skanning(A)
    assert klar["status"] == "klar" and klar["utfall"] == {"fakta": {"godkanda": 5}}

    await storage.skapa_kb_skanning(A, webbplats="https://www.nordvaxel-exempel.se", startad_av="kund")
    rader = await storage.list_kb_skanningar(A)
    assert [r["status"] for r in rader] == ["pagar", "klar"], "nyast först"
    assert await storage.list_kb_skanningar(B) == []
    assert len(await storage.list_kb_skanningar(A, limit=1)) == 1


@pytest.mark.anyio
async def test_forslaget_bar_slag_produkt_belagg_och_blir_en_artikel_fran_forslag():
    storage = MemoryStorage()
    skanning = await storage.skapa_kb_skanning(A, webbplats="https://www.nordvaxel-exempel.se", startad_av="kund")
    await storage.add_kb_forslag(A, skanning["id"], [{
        "title": "Mobil växel: Bevis", "content": "- Norrbygg bytte växel på en vecka.", "category": "salj",
        "source_url": SIDA, "confidence": 0.8, "varningar": [],
        "slag": "bevis", "produkt": "Mobil växel",
        "belagg": [{"text": "Norrbygg bytte växel på en vecka.", "citat": "Norrbygg bytte växel på en vecka."}],
    }])
    [forslag] = await storage.list_kb_forslag(A, status="vantar")
    assert forslag["slag"] == "bevis" and forslag["produkt"] == "Mobil växel"
    assert forslag["belagg"][0]["citat"].startswith("Norrbygg")
    assert forslag["ersatter_artikel_id"] is None

    artikel = await storage.lagg_till_kb_forslag(A, forslag["id"], embedding=None)
    assert artikel["slag"] == "bevis" and artikel["ursprung"] == "forslag"
    [rad] = await storage.list_kb(A)
    assert rad["belagg"] == forslag["belagg"] and rad["produkt"] == "Mobil växel"


@pytest.mark.anyio
async def test_ett_forslag_som_ersatter_skriver_over_artikeln_pa_samma_id():
    storage = MemoryStorage()
    gammal = await _artikel(storage)
    skanning = await storage.skapa_kb_skanning(A, webbplats="https://www.nordvaxel-exempel.se", startad_av="kund")
    await storage.add_kb_forslag(A, skanning["id"], [{
        "title": "Mobil växel: Vad ni säljer", "content": "- Mobil växel och fast telefoni för företag.",
        "category": "salj", "source_url": SIDA, "confidence": 0.8, "varningar": [],
        "slag": "erbjudande", "produkt": "Mobil växel",
        "belagg": [{"text": "Mobil växel och fast telefoni för företag.",
                    "citat": "Vi levererar mobil växel och fast telefoni till företag."}],
        "ersatter_artikel_id": gammal["id"],
    }])
    [forslag] = await storage.list_kb_forslag(A, status="vantar")
    assert forslag["ersatter_artikel_id"] == str(gammal["id"])

    artikel = await storage.lagg_till_kb_forslag(A, forslag["id"], embedding=None)
    assert str(artikel["id"]) == str(gammal["id"]), "artikeln byts på plats, den blir inte en till"
    [rad] = await storage.list_kb(A)
    assert rad["content"] == "- Mobil växel och fast telefoni för företag."
    assert rad["ursprung"] == "forslag" and rad["uppdaterad_at"]
    assert rad["belagg"][0]["citat"].endswith("till företag.")
    assert await storage.list_kb_forslag(A, status="vantar") == []


@pytest.mark.anyio
async def test_kundens_egen_artikel_skrivs_aldrig_over():
    """Ett förslag som pekar på en artikel kunden skrivit själv (inget
    ursprung) blir en NY artikel: skanningen ändrar aldrig kundens egna."""
    storage = MemoryStorage()
    egen = await storage.add_kb_article(A, title="Vad vi säljer", content="Kundens egen text.", category="salj")
    skanning = await storage.skapa_kb_skanning(A, webbplats="https://www.nordvaxel-exempel.se", startad_av="kund")
    await storage.add_kb_forslag(A, skanning["id"], [{
        "title": "Mobil växel: Vad ni säljer", "content": "- Från webbplatsen.", "category": "salj",
        "source_url": SIDA, "confidence": 0.8, "varningar": [], "slag": "erbjudande", "produkt": None,
        "belagg": [], "ersatter_artikel_id": egen["id"],
    }])
    [forslag] = await storage.list_kb_forslag(A, status="vantar")
    artikel = await storage.lagg_till_kb_forslag(A, forslag["id"], embedding=None)
    assert str(artikel["id"]) != str(egen["id"])
    texter = sorted(r["content"] for r in await storage.list_kb(A))
    assert texter == ["- Från webbplatsen.", "Kundens egen text."]


@pytest.mark.anyio
async def test_en_borttagen_artikel_gor_forslaget_till_en_ny():
    storage = MemoryStorage()
    gammal = await _artikel(storage)
    skanning = await storage.skapa_kb_skanning(A, webbplats="https://www.nordvaxel-exempel.se", startad_av="kund")
    await storage.add_kb_forslag(A, skanning["id"], [{
        "title": "Mobil växel: Vad ni säljer", "content": "- Ny text.", "category": "salj", "source_url": SIDA,
        "confidence": 0.8, "varningar": [], "slag": "erbjudande", "produkt": "Mobil växel", "belagg": [],
        "ersatter_artikel_id": gammal["id"],
    }])
    await storage.delete_kb_article(A, gammal["id"])
    [forslag] = await storage.list_kb_forslag(A, status="vantar")
    artikel = await storage.lagg_till_kb_forslag(A, forslag["id"], embedding=None)
    assert artikel is not None
    assert [r["content"] for r in await storage.list_kb(A)] == ["- Ny text."]


@pytest.mark.anyio
async def test_en_annan_kunds_artikel_kan_aldrig_ersattas():
    storage = MemoryStorage()
    andras = await _artikel(storage, tenant=B)
    skanning = await storage.skapa_kb_skanning(A, webbplats="https://www.nordvaxel-exempel.se", startad_av="kund")
    await storage.add_kb_forslag(A, skanning["id"], [{
        "title": "Mobil växel: Vad ni säljer", "content": "- A:s text.", "category": "salj", "source_url": SIDA,
        "confidence": 0.8, "varningar": [], "slag": "erbjudande", "produkt": "Mobil växel", "belagg": [],
        "ersatter_artikel_id": andras["id"],
    }])
    [forslag] = await storage.list_kb_forslag(A, status="vantar")
    await storage.lagg_till_kb_forslag(A, forslag["id"], embedding=None)
    [b_rad] = await storage.list_kb(B)
    assert b_rad["content"] == "- Mobil växel för företag.", "B:s artikel är orörd"
    assert [r["content"] for r in await storage.list_kb(A)] == ["- A:s text."]
