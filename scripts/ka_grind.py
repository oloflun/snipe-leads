#!/usr/bin/env python
"""Grinden för den kodande agentens ändringar: kommandoraden.

Reglerna bor i `snajp-support/app/ka/grind.py`, så att api-tjänstens avbild bär dem och dirigenten
kan pröva ändringen i drift. Det här skriptet är ett tunt omslag med samma kommandorad som förut:

    python scripts/ka_grind.py --diff andring.diff --arende arende.txt \\
        [--commits commitrader.txt] [--text pr.txt] [--profil backend --rot bas/] [--kunskap] [--json]

Slutkod 0 = godkänd, 1 = fälld, 2 = fel i anropet. Allt annat står i modulen.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

GRINDENS_FIL = Path(__file__).resolve().parents[1] / "snajp-support" / "app" / "ka" / "grind.py"
#: Modulens namn när den läses in här: dataklasserna slår upp sin modul under namnet.
_NAMN = "ka_grindens_regler"


def _grinden() -> ModuleType:
    """Grindens modul, läst ur filen utan appens paket (som läser inställningarna)."""
    if _NAMN in sys.modules:
        return sys.modules[_NAMN]
    spec = importlib.util.spec_from_file_location(_NAMN, GRINDENS_FIL)
    if spec is None or spec.loader is None:
        raise ImportError(f"Grinden saknas: {GRINDENS_FIL}")
    modul = importlib.util.module_from_spec(spec)
    sys.modules[_NAMN] = modul
    spec.loader.exec_module(modul)
    return modul


grind = _grinden()
main = grind.main
prova = grind.prova
prova_kunskap = grind.prova_kunskap

if __name__ == "__main__":
    sys.exit(main())
