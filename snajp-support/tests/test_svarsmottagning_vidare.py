"""Mejl till en Snajp-adress utan kod skickas inte vidare från vem som helst
(orkestratörens beslut 2026-12-05 på granskningen av P2, prov test_05 fall c).

Förut skickade Snajp vidare allt som kom till en kunds Snajp-adress, till den
vidare-adress kontot själv angett (utan bekräftelse): vem som helst kunde få
Snajp att skicka godtycklig text till en adress som inte är kontots. Nu går
mejlet vidare bara när avsändaren är en adress kunden har mejlat (en tråd till
just den adressen finns), och högst VIDARE_DYGNSTAK gånger per kund och dygn.
Annat sparas inte som svar, skickas inte vidare och räknas i en händelse utan
avsändare och innehåll.
"""

from __future__ import annotations

import pytest

from app.email_pipeline import svarsmottagning
from app.storage.memory import MemoryStorage
from tests.test_svarsmottagning import (  # noqa: F401 — fixturerna används
    A, B, DOMAN, _mejl, _mottagningen_pa, _Sandare, _tva_kunder, anyio_backend, hanterade,
)


@pytest.mark.anyio
async def test_en_okand_avsandare_far_inte_mejlet_vidaresant(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    await _tva_kunder(storage)
    mejl = _mejl([f"andra-bolaget@{DOMAN}"], fran="angripare@angripare.test", amne="Ditt konto stängs", text="Logga in här")
    utfall = await svarsmottagning.ta_emot(storage, mejl, provider=sandare)
    assert utfall["slag"] == "okand_avsandare" and utfall["tenant_id"] == B and utfall["vidare"] is False
    assert sandare.sent == [] and storage.emails == {} and hanterade == []
    handelser = [e for e in storage.platform_events if e["source"] == "svarsmottagning" and e["tenant_id"] == B]
    assert handelser, "nekningen räknas"
    for e in handelser:
        assert "angripare" not in e["message"] and "Logga in" not in e["message"] and "konto" not in e["message"]


@pytest.mark.anyio
async def test_en_annan_kunds_kontakt_far_inte_mejlet_vidaresant(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    await _tva_kunder(storage)
    # vd@verkstaden.test är kund A:s kontakt, inte kund B:s.
    utfall = await svarsmottagning.ta_emot(storage, _mejl([f"andra-bolaget@{DOMAN}"]), provider=sandare)
    assert utfall["slag"] == "okand_avsandare" and sandare.sent == []


@pytest.mark.anyio
async def test_kundens_egen_kontakt_far_mejlet_vidaresant(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    await _tva_kunder(storage)
    mejl = _mejl([f"andra-bolaget@{DOMAN}"], fran="VD@Bageriet.test")
    utfall = await svarsmottagning.ta_emot(storage, mejl, provider=sandare)
    assert utfall == {"slag": "vidare", "tenant_id": B, "thread_id": None, "vidare": True}
    assert [s["to"] for s in sandare.sent] == ["agare@andra.test"]


@pytest.mark.anyio
async def test_vidaresandningen_har_ett_tak_per_kund_och_dygn(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    await _tva_kunder(storage)
    utfall = []
    for i in range(svarsmottagning.VIDARE_DYGNSTAK + 1):
        mejl = _mejl([f"andra-bolaget@{DOMAN}"], fran="vd@bageriet.test", mid=f"<{i}@bageriet.test>")
        utfall.append((await svarsmottagning.ta_emot(storage, mejl, provider=sandare))["slag"])
    assert utfall[:-1] == ["vidare"] * svarsmottagning.VIDARE_DYGNSTAK
    assert utfall[-1] == "vidare_tak"
    assert len(sandare.sent) == svarsmottagning.VIDARE_DYGNSTAK
    # Taket är per kund: kund A:s kontakt kommer fram till kund A.
    a = await svarsmottagning.ta_emot(storage, _mejl([f"exempelbolaget@{DOMAN}"]), provider=sandare)
    assert a["slag"] == "vidare"


# -- Andra rättningsrundan (2026-12-06): From-raden går att förfalska -------------------------------
#
# Kontrollen ovan läser From-raden. Prospektens adresser är ofta publika
# (info@, kontakt@), så den som gissar ett av kundens prospekt kunde ändå få
# Snajp att skicka godtycklig text till kundens vidare-adress. Beslut: mejlet
# skickas vidare bara när mottagarserverns Authentication-Results (den översta,
# som servern själv satt) bär dmarc=pass eller spf=pass för From-domänen.
# Annars skickas det inte vidare, sparas inte som svar och räknas i loggen med
# skäl.


def _med(autentisering: list[str], fran: str = "vd@bageriet.test"):
    mejl = _mejl([f"andra-bolaget@{DOMAN}"], fran=fran, styrkt=False)
    mejl.autentisering = autentisering
    return mejl


@pytest.mark.anyio
@pytest.mark.parametrize("autentisering", [
    [],
    ["mx.svar.test; spf=fail smtp.mailfrom=bageriet.test; dmarc=fail header.from=bageriet.test"],
    ["mx.svar.test; spf=softfail smtp.mailfrom=bageriet.test"],
    ["mx.svar.test; dmarc=pass header.from=angripare.test"],
    ["mx.svar.test; spf=pass smtp.mailfrom=angripare.test"],
    ["mx.svar.test; spf=pass (domain of x@bageriet.test) smtp.mailfrom=angripare.test"],
    ["mx.svar.test; none"],
    # En förfalskad rad längre ner räknas inte: bara den översta är mottagarserverns egen.
    ["mx.svar.test; dmarc=fail header.from=bageriet.test", "mx.svar.test; dmarc=pass header.from=bageriet.test"],
    ["dmarc=pass header.from=bageriet.test"],
], ids=["saknas", "fail", "softfail", "dmarc-annan-doman", "spf-annan-doman", "kommentar-lurar-inte",
        "none", "forfalskad-langre-ner", "utan-authserv-id"])
async def test_ett_mejl_som_inte_gar_att_styrka_skickas_inte_vidare(hanterade, autentisering):
    storage, sandare = MemoryStorage(), _Sandare()
    await _tva_kunder(storage)
    utfall = await svarsmottagning.ta_emot(storage, _med(autentisering), provider=sandare)
    assert utfall["slag"] == "ej_styrkt" and utfall["tenant_id"] == B and utfall["vidare"] is False
    assert sandare.sent == [] and storage.emails == {} and hanterade == []
    handelser = [e["message"] for e in storage.platform_events if e["source"] == "svarsmottagning" and e["tenant_id"] == B]
    assert any("DMARC" in m and "SPF" in m for m in handelser), handelser
    assert not any("bageriet" in m for m in handelser)


@pytest.mark.anyio
@pytest.mark.parametrize("autentisering", [
    ["mx.svar.test; dmarc=pass (p=REJECT) header.from=bageriet.test"],
    ["mx.svar.test; spf=pass smtp.mailfrom=vd@bageriet.test"],
    ["mx.svar.test; spf=pass smtp.mailfrom=studs.bageriet.test"],
    ["mx.svar.test;\r\n\tdkim=pass header.i=@bageriet.test;\r\n\tDMARC=Pass header.from=Bageriet.TEST"],
], ids=["dmarc", "spf-adress", "spf-underdoman", "vikt-och-versaler"])
async def test_ett_styrkt_mejl_fran_kundens_kontakt_skickas_vidare(hanterade, autentisering):
    storage, sandare = MemoryStorage(), _Sandare()
    await _tva_kunder(storage)
    utfall = await svarsmottagning.ta_emot(storage, _med(autentisering), provider=sandare)
    assert utfall["slag"] == "vidare" and [s["to"] for s in sandare.sent] == ["agare@andra.test"]


def test_hamtningen_laser_authentication_results_i_ordning():
    from app.email_pipeline.connectors import imap

    ra = b"\r\n".join([
        b"Authentication-Results: mx.svar.test; dmarc=pass header.from=bageriet.test",
        b"Authentication-Results: falsk.test; dmarc=fail",
        b"From: vd@bageriet.test", b"To: andra-bolaget@utskick.test", b"Subject: Hej", b"", b"Text", b"",
    ])
    mejl = imap._las_meddelande([(b"1 (FLAGS () BODY[] {1}", ra)], b"1")
    assert mejl.autentisering == ["mx.svar.test; dmarc=pass header.from=bageriet.test", "falsk.test; dmarc=fail"]
