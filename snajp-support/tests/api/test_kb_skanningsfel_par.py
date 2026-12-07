"""Meningarna som sparas i `skanning.fel` har sitt engelska par i det
befintliga gränssnittet (P7, rättning 2.8 och 2.9 efter granskningen
2026-12-05).

Läser bara filer: ingen databas, inget nät, ingen modell.
"""

from __future__ import annotations

from app.api import kb as kb_api


def test_varje_sparat_skal_har_sitt_engelska_par_i_granssnittet():
    """Meningen i `skanning.fel` visas av det befintliga gränssnittet
    (components/settings/WebbplatsForslag.tsx, `skanningsfel`), som slår upp
    det engelska paret på den svenska meningen. En ny mening i backenden utan
    par där visas på svenska i det engelska gränssnittet (INV-COPY-001 ser det
    inte: meningen kommer ur ett svar). Rättning 2.8 lade till fyra meningar,
    och migration 192 en."""
    import re
    from pathlib import Path

    rot = Path(__file__).resolve().parents[3]
    vy = (rot / "components" / "settings" / "WebbplatsForslag.tsx").read_text(encoding="utf-8")
    kalla = (rot / "snajp-support" / "app" / "api" / "kb.py").read_text(encoding="utf-8")
    migration = (rot / "db" / "migrations" / "20261206110000_192_kb_en_hamtning_i_taget.sql").read_text(encoding="utf-8")

    meningar = {sv for _, sv in (kb_api.FEL_UTKAST, kb_api.FEL_AVBRUTEN, kb_api.FEL_TIDEN_UTE, kb_api.FEL_OMSTART, kb_api.FEL_START)}
    # Nejen på starten som sparas: `await neka("kod", "svensk mening", ...)`.
    sparade = re.findall(r'await neka\(\s*"[a-z_]+",\s*"([^"]+)"', kalla)
    assert len(sparade) >= 4, sparade
    meningar |= set(sparade)
    meningar |= set(re.findall(r"fel = '([^']+)'", migration))
    assert len(meningar) >= 10
    saknas = sorted(m for m in meningar if f'sv: "{m}"' not in vy)
    assert not saknas, f"Saknar engelskt par i SKANNINGSFEL: {saknas}"
