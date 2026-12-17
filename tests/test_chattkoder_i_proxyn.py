"""Den anonyma chattens proxyvägar: varje avvisning bär en kod (2026-12-01).

Chatten översätter koden till sin egen text (lib/snajp/chattbesked.ts). Utan
kod visades proxyns text som den var: en rad med svenska och engelska ihop vid
nekat ursprung, och ett slumpat fel i stället för "bilden är för stor".
Vägarna går inte att köra i ett enhetstest, så testet läser dem som text, som
INV-SEC-010 gör.
"""

from __future__ import annotations

import re
from pathlib import Path

ROT = Path(__file__).resolve().parents[1]
CHATT = ROT / "app" / "api" / "snajp-support" / "chat" / "route.ts"
JOBB = ROT / "app" / "api" / "snajp-support" / "jobs" / "[jobId]" / "route.ts"

#: Ett svar med status 403, 413, 422 eller 429: allt mellan `Response.json(` och statusen.
_AVVISNING = re.compile(r"Response\.json\((?P<kropp>.*?)\{\s*status:\s*(?P<status>403|413|422|429)", re.S)


def _avvisningar(fil: Path) -> list[tuple[str, str]]:
    return [(m.group("status"), m.group("kropp")) for m in _AVVISNING.finditer(fil.read_text(encoding="utf-8"))]


def test_varje_avvisning_i_chattvagen_bar_en_kod():
    avvisningar = _avvisningar(CHATT)
    assert len(avvisningar) == 5, avvisningar
    vantat = {"403": "kunde_inte_starta", "422": "kunde_inte_starta", "413": "for_stor", "429": "tak_timme"}
    for status, kropp in avvisningar:
        assert f'kod: "{vantat[status]}"' in kropp, f"{status}: {kropp.strip()}"


def test_skursparren_for_pollningen_bar_en_kod():
    assert [("429", True)] == [(s, 'kod: "tak_timme"' in k) for s, k in _avvisningar(JOBB)]


def test_ingen_text_bar_tva_sprak_i_samma_rad():
    text = CHATT.read_text(encoding="utf-8")
    assert "The chat could not start" not in text
    assert 'KUNDE_INTE_STARTA =\n  "Chatten kunde inte starta. Ladda om sidan och försök igen.";' in text


def test_varje_stopp_i_proxyn_loggas():
    """Proxyns stopp (skurspärr, främmande ursprung, för stor kropp) når aldrig
    backendens larm. Varje avvisning ska därför skriva en loggrad med sitt slag."""
    # Chattvägens sjätte stopp (2026-12-16): en kropp som inte är ett JSON-objekt
    # avvisas i webben i stället för att skickas orörd till backenden.
    for fil, antal in ((CHATT, 6), (JOBB, 1)):
        text = fil.read_text(encoding="utf-8")
        assert text.count("loggaStopp(") == antal, f"{fil.name}: {text.count('loggaStopp(')} loggade stopp, väntat {antal}"
