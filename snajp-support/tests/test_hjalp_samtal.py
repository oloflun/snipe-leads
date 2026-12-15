"""Samtalsreglerna i hjälpagentens instruktion (app/tenants/hjalp_samtal.py).

Planen för den autonoma supportagenten, fas 7: arbetssättet ur supportskillen (steg 4 och 8 och
fällorna) blir text i hjälpagentens instruktion, och kontrollen av ett svar blir kod som
hjälpagentens facit (scripts/hjalp_sokprov.py --samtal) kör. Här hålls tre saker:

  * Hjälpens agent får reglerna och kontrollfrågorna ordagrant, och ingen annan kunds agent får dem.
  * Orden på skärmen som frågorna citerar står i källan, och vägarna i dem står i funktionsgrafen.
  * Kontrollen av ett svar fäller varje regelbrott för sig, och släpper ett svar som håller.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from app.config import get_settings
from app.storage.memory import MemoryStorage
from app.tenants import egen_kb, hjalp_funktionsgraf, hjalp_samtal, snajp_hjalp

ROT = Path(__file__).resolve().parents[2]
F = hjalp_samtal.KONTROLLFRAGOR


@pytest.fixture
def anyio_backend():
    return "asyncio"


# --- Instruktionen -------------------------------------------------------------
def test_blocket_bar_reglerna_och_varje_kontrollfraga_ordagrant():
    block = hjalp_samtal.samtalsblock()
    assert block.startswith("SÅ FÖR DU SAMTALET")
    for fraga in F.values():
        assert fraga in block
    # Veckans fyra frågor, och frågan om oron vid en fråga om loggar, åtkomst och personuppgifter.
    assert set(F) == {"google", "var_texten", "sidofaltet", "inkorgen", "oro"}
    for regel in ("ensam och först", "En fråga i taget", "säker gissning", "utan att säga emot",
                  "utan ursäkter", "var det gäller", "hela klickvägen", "förbedömning", "valet är kundens",
                  "vad kunden oroar sig för"):
        assert regel in block, regel
    # Gissningen gäller vad kunden menar, aldrig fakta: overlayen support-conversation.md förbjuder
    # en gissning som låter säker om något som inte står i kunskapsbasen.
    assert "aldrig fakta" in block


def test_vagarna_i_blocket_star_i_funktionsgrafen():
    assert hjalp_funktionsgraf.okanda_vagar(hjalp_samtal.samtalsblock()) == []


def test_skarmens_ord_i_kontrollfragorna_star_i_kallan():
    """Frågan om inkorgen citerar raden i inkorgslistan. Byter raden ord ska frågan bytas samtidigt."""
    kalla = (ROT / "components/crm/app/installningar/InkorgarSektion.tsx").read_text(encoding="utf-8")
    assert "Inloggad med ${" in kalla and '"Google"' in kalla and "kan skicka från adressen" in kalla
    assert "Inloggad med Google" in F["inkorgen"] and "kan skicka från adressen" in F["inkorgen"]
    # Googles egna sidor står inte i vår källa, men artikeln om Gmail beskriver samma två.
    gmail = next(a for a in snajp_hjalp.KB_ARTICLES if a["title"].startswith("Snajp CRM: koppla Gmail"))
    assert "app-lösenord" in gmail["content"] and "inte är verifierad" in gmail["content"]


async def _prompt(storage, tenant_id, message, **extra) -> str:
    from app.agent.support_agent import run_support_agent
    from tests.agent.test_support_eskalering import _LLM

    llm = _LLM()
    with patch("app.agent.step_runner.get_llm_client", return_value=llm), patch(
        "app.agent.support_agent.classify_cancellation_risk", new=AsyncMock(return_value=(0.0, 0.0))
    ):
        await run_support_agent(
            storage, tenant_id, message=message, subject="", channel="web",
            customer_email="00000000-0000-4000-8000-000000000003@kund.snajp.se", customer_name="Kim",
            attachments=[], **extra,
        )
    return "\n".join(t for texter in llm.user_by_skill.values() for t in texter)


@pytest.mark.anyio
async def test_hjalpens_agent_far_reglerna_och_ingen_annan_kunds_agent():
    storage = MemoryStorage()
    await snajp_hjalp.seed_hjalp(storage)
    hjalp = await egen_kb.kund_med_slug(storage, get_settings().hjalp_tenant_slug)
    prompt = await _prompt(storage, hjalp["id"], "Gmail nekar lösenordet", sida="/dashboard/installningar/mejl")
    assert hjalp_samtal.samtalsblock() in prompt
    # Reglerna står efter raden om var kunden står, så att "läget" i reglerna redan är läst.
    assert prompt.index("VAR KUNDEN STÅR") < prompt.index("SÅ FÖR DU SAMTALET")

    annan = await storage.create_tenant(slug="kund-med-egen-chatt-2", name="Kunden AB", kraver_avtal=False)
    await storage.add_kb_article(annan["id"], title="Öppettider", content="Vi har öppet vardagar 9 till 17.",
                                 category="ovrigt", embedding=None)
    prompt = await _prompt(storage, annan["id"], "När har ni öppet?", sida="/dashboard/installningar/mejl")
    assert "SÅ FÖR DU SAMTALET" not in prompt and F["sidofaltet"] not in prompt


# --- Kontrollen av ett svar ----------------------------------------------------
def test_ett_svar_som_haller_slapps():
    svar = f"{F['var_texten']} Utkastet visar mejlet så som det går ut."
    assert hjalp_samtal.svarsfel(svar, kontrollfraga="var_texten") == []
    assert hjalp_samtal.svarsfel("Tryck Inställningar i sidofältet och sedan Mejl under Företaget.", haver=True) == []


@pytest.mark.parametrize(
    ("svar", "flaggor", "kod"),
    [
        # Kontrollfrågan står sist, eller inte alls.
        (f"Utkastet visar mejlet så som det går ut. {F['var_texten']}", {"kontrollfraga": "var_texten"},
         "fraga_inte_forst"),
        ("Utkastet visar mejlet så som det går ut.", {"kontrollfraga": "var_texten"}, "fraga_inte_forst"),
        ("Foten byts i utkasten. Vill du att jag visar hur?", {}, "fraga_inte_forst"),
        (f"{F['sidofaltet']} Och vilken sida står du på?", {"kontrollfraga": "sidofaltet"}, "flera_fragor"),
        ("Tyvärr går mejlen inte ut just nu.", {}, "ursakt"),
        ("Vi ber om ursäkt för besväret.", {}, "ursakt"),
        ("Bolaget fick 4 poäng i förbedömningen.", {}, "intern_bedomning"),
        ("Webbplatsbedömningen satte bolaget som dålig.", {}, "intern_bedomning"),
        ("Det stämmer inte, inkorgarna finns kvar.", {}, "sager_emot"),
        ("Du har missförstått hur kön fungerar.", {}, "sager_emot"),
        ("Jag lovar att det är rättat i morgon, ute i Snajp.", {}, "lofte"),
        ("Felet är rättat.", {}, "var_det_galler_saknas"),
        ("Inställningar › Synk står längst ned.", {}, "vag_utanfor_grafen"),
        ("Det beror på att policylänken saknas. Tryck Inställningar i sidofältet.", {"haver": True},
         "klickvag_inte_forst"),
        ("Menar du raden om avregistrering?", {"gissning": True}, "gissning_fragas"),
        ("Avregistreringslänken står längst ned.", {"gissning": True}, "gissning_inte_sagd"),
        ("Vi avråder från det. Valet är ert.", {"onskemal": True}, "invandning"),
        ("Skriv en egen fot under Inställningar › Mejl › Signatur.", {"onskemal": True}, "valet_inte_kundens"),
    ],
)
def test_varje_regelbrott_falls_for_sig(svar, flaggor, kod):
    assert kod in hjalp_samtal.svarsfel(svar, **flaggor)


def test_ett_rattat_fel_far_namnas_med_var_det_galler():
    assert hjalp_samtal.svarsfel("Ett av felen är rättat, inte släppt än.") == []
    assert hjalp_samtal.svarsfel("Felet är rättat och ute i Snajp.") == []


def test_skarmens_etiketter_med_fragetecken_raknas_inte_som_fragor():
    svar = "Valet är ert. Skälen står under Varför behövs det här? i kortet Foten under signaturen."
    assert hjalp_samtal.svarsfel(svar, onskemal=True) == []


def test_en_okand_kontrollfraga_ar_ett_fel_i_facit():
    with pytest.raises(KeyError):
        hjalp_samtal.svarsfel("Vad ser du?", kontrollfraga="finns_inte")
