"""scripts/publik_bas_url.py vägrar en adress som inte är en ren origin (granskningen 2026-12-06, småsak).

Sedan P3 godtar regel 2 (send_guard.har_avregistreringslank) bara länken
`<publik_bas_url>/a/<kod>`, och List-Unsubscribe byggs av samma adress. Med en
sökväg i PUBLIC_BASE_URL (`https://x.se/app`) hade varje kallmejl stoppats av
regel 2. Skriptet som byter adressen prövar det innan något skrivs.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROT = Path(__file__).resolve().parents[1]
SKRIPT = ROT / "scripts"


def _ladda():
    sys.path.insert(0, str(SKRIPT))
    spec = importlib.util.spec_from_file_location("publik_bas_url", SKRIPT / "publik_bas_url.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_ren_origin_godtas():
    m = _ladda()
    for url in ("https://www.snajp.se", "https://www.snajp.se/", "https://web-development-6c85.up.railway.app"):
        assert m.origin_fel(url) is None, url


def test_sokvag_fraga_och_http_vagras():
    m = _ladda()
    for url in (
        "https://www.snajp.se/app",
        "https://www.snajp.se/app/",
        "https://www.snajp.se?x=1",
        "https://www.snajp.se#a",
        "http://www.snajp.se",
        "https://",
        "www.snajp.se",
    ):
        assert m.origin_fel(url), url
