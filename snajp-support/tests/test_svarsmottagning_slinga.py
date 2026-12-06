"""Slingskyddet i svarsmottagningen (granskningen av P2 2026-12-05, småsak).

Kopian Snajp skickar till kundens vidare-adress kan komma tillbaka till
svarsbrevlådan: en vidarebefordringsregel hos kunden, eller ett svara-alla.
Den blev då ett nytt svar i tråden och en ny kopia, och så vidare. Nu stoppas
Snajps egna mejl, och mejl från Snajps egna domäner, före allt annat: inget
sparas, inget skickas vidare, och mejlet raderas ur brevlådan.

Ingen brevlåda rörs.
"""

from __future__ import annotations

import pytest

from app.email_pipeline import svarsmottagning
from app.storage.memory import MemoryStorage
from tests.test_svarsmottagning import (  # noqa: F401 — fixturerna används
    A, DOMAN, SVARSDOMAN, _mejl, _mejlen, _mottagningen_pa, _Sandare, _tva_kunder, hanterade,
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_kopian_som_kommer_tillbaka_blir_varken_svar_eller_ny_kopia(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    a, _ = await _tva_kunder(storage)
    forsta = await svarsmottagning.ta_emot(storage, _mejl([f"{a['kod']}@{SVARSDOMAN}"]), provider=sandare)
    assert forsta["slag"] == "svar" and len(sandare.sent) == 1
    (kopia,) = sandare.sent
    fore = len(_mejlen(storage, A))

    # Kunden har en regel som skickar allt vidare till Snajp-adressen.
    tillbaka = _mejl([f"{a['kod']}@{SVARSDOMAN}"], fran="agare@exempel.test", amne=kopia["subject"], text=kopia["body"])
    utfall = await svarsmottagning.ta_emot(storage, tillbaka, provider=sandare)

    assert utfall["slag"] == "slinga"
    assert len(sandare.sent) == 1, "Ingen ny kopia."
    assert len(_mejlen(storage, A)) == fore, "Inget nytt svar i tråden."


# -- Andra rättningsrundan (2026-12-06): Snajps märke, inte From-raden -------------------------------
#
# Slingskyddet läste From-raden: ett mejl med förfalskad From på avsändar- eller
# svarsdomänen räknades som slinga. Nu känns Snajps kopior igen på Snajps eget
# huvud (X-Snajp-Notis) eller på kopians Message-ID-märke i In-Reply-To och
# References (ett autosvar på kopian bär det), och på kopians text som förut.


@pytest.mark.anyio
async def test_from_pa_snajps_egna_domaner_ar_ingen_slinga_utan_marke(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    a, _ = await _tva_kunder(storage)
    for fran in (f"andra-bolaget@{DOMAN}", f"x@{SVARSDOMAN}"):
        utfall = await svarsmottagning.ta_emot(storage, _mejl([f"{a['kod']}@{SVARSDOMAN}"], fran=fran), provider=sandare)
        assert utfall["slag"] != "slinga", fran


@pytest.mark.anyio
async def test_ett_mejl_med_snajps_marke_ar_en_slinga(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    a, _ = await _tva_kunder(storage)
    mejl = _mejl([f"{a['kod']}@{SVARSDOMAN}"], fran="agare@exempel.test", amne="Automatiskt svar", text="Jag är på semester.")
    mejl.snajp_markt = True
    utfall = await svarsmottagning.ta_emot(storage, mejl, provider=sandare)
    assert utfall["slag"] == "slinga" and sandare.sent == [] and _mejlen(storage, A) == []


@pytest.mark.anyio
async def test_kopian_bar_huvudet_och_ett_markt_message_id(hanterade):
    storage, sandare = MemoryStorage(), _Sandare()
    a, _ = await _tva_kunder(storage)
    await svarsmottagning.ta_emot(storage, _mejl([f"{a['kod']}@{SVARSDOMAN}"]), provider=sandare)
    (kopia,) = sandare.sent
    huvuden = kopia["headers"]
    assert huvuden["X-Snajp-Notis"] == "svar"
    assert huvuden["Message-ID"].startswith(f"<{svarsmottagning.KOPIEMARKE}") and huvuden["Message-ID"].endswith(f"@{SVARSDOMAN}>")


@pytest.mark.parametrize(("huvud", "markt"), [
    (b"X-Snajp-Notis: svar", True),
    (b"In-Reply-To: <snajp-kopia-abc123@svar.utskick.test>", True),
    (b"References: <a@b.test> <snajp-kopia-abc123@svar.utskick.test>", True),
    (b"In-Reply-To: <vanligt@bolaget.test>", False),
    (b"X-Annat: snajp-kopia-", False),
])
def test_hamtningen_kanner_igen_snajps_marke(huvud, markt):
    from app.email_pipeline.connectors import imap

    ra = bytes([13, 10]).join([huvud, b"From: x@bolaget.test", b"To: y@svar.utskick.test", b"Subject: Sv", b"", b"Text", b""])
    assert imap._las_meddelande([(b"1 (FLAGS () BODY[] {1}", ra)], b"1").snajp_markt is markt


def test_markets_text_ar_samma_i_hamtningen_och_mottagningen():
    from app.email_pipeline.connectors import imap

    assert imap.KOPIEMARKE == svarsmottagning.KOPIEMARKE
