"""Autosvar i kod, före klassningen (Anton 2026-12-04).

Antons ord: "Se även till att autosvar som dessa slutar klassas som riktiga
konversationer". Bilden visade bolag vars helpdesk (Zendesk, Freshdesk)
svarat med en kvittens: "##- Please type your reply above this line -##",
"We have received your inquiry and will respond to you as soon as possible",
"Tack för ditt mail! Vi gör vårt bästa för att svara". Alla stod som Svarat
i Konversationer, och uppföljningarna till dem var stoppade för gott.

Två skäl till att det avgörs i kod och inte bara av modellen:

* Svaret sparades och satte `last_inbound_at` innan modellen sagt något, så
  också ett svar modellen kallade autosvar blev en konversation.
* Kvittenserna är maskintext med fasta fraser. En regel är billigare,
  stabilare och går att pröva i ett test.

Bara början av mejlet läses, och aldrig citatet: ett mänskligt svar kan
citera en kvittens längre ned. Fraserna är valda så att ett mänskligt "tack för ditt mejl, jag ska
kika på det" inte träffar.
"""

from __future__ import annotations

import html
import re

#: Så mycket av mejlet som läses. Kvittensen står alltid överst.
LASLANGD = 1500

_MONSTER: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (skal, re.compile(monster, re.IGNORECASE))
    for skal, monster in (
        # Helpdeskarnas svarsrad (Zendesk, Freshdesk, Help Scout …).
        ("helpdeskens svarsrad", r"#+\s*-?\s*(please\s+)?(type|write)\s+your\s+reply\s+above\s+this\s+line"),
        ("helpdeskens svarsrad", r"#+\s*-?\s*skriv\s+ditt\s+svar\s+ovanf[öo]r\s+denna\s+rad"),
        ("helpdeskens svarsrad", r"(reply|svara)\s+(above|ovanf[öo]r)\s+(this|denna)\s+(line|rad)"),
        # Kvittenser.
        ("kvittens", r"\bwe(?:'ve|\s+have)\s+received\s+your\s+(inquiry|enquiry|request|message|e-?mail|ticket)"),
        ("kvittens", r"\byour\s+(request|ticket|inquiry|enquiry)\s+(has\s+been|was)\s+(received|created|registered)"),
        ("kvittens", r"\bwe\s+will\s+get\s+back\s+to\s+you\s+within\s+\d+\s+(working|business)?\s*(day|hour)"),
        ("kvittens", r"\bvi\s+har\s+(tagit\s+emot|mottagit)\s+(ditt|din|er)\s+(mejl|mail|e-?post|meddelande|f[öo]rfr[åa]gan|[äa]rende)"),
        ("kvittens", r"\b(ditt|ert)\s+[äa]rende\s+har\s+(registrerats|skapats|tagits\s+emot)"),
        ("kvittens", r"\btack\s+f[öo]r\s+ditt\s+(mejl|mail|meddelande)!?\s+vi\s+g[öo]r\s+v[åa]rt\s+b[äa]sta"),
        ("kvittens", r"\bvi\s+[åa]terkommer\s+(till\s+dig\s+)?(s[åa]\s+snart\s+(vi\s+kan|som\s+m[öo]jligt)|inom\s+\d+)"),
        # Frånvaro.
        ("frånvaro", r"\b(out\s+of\s+(the\s+)?office|automatic\s+reply|auto-?reply|autoreply)\b"),
        ("frånvaro", r"\b(automatiskt\s+svar|autosvar|fr[åa]nvaromeddelande)\b"),
        ("frånvaro", r"\bjag\s+[äa]r\s+(fr[åa]nvarande|p[åa]\s+semester|ledig|tj[äa]nstledig|f[öo]r[äa]ldraledig)\b"),
        ("frånvaro", r"\bi\s+am\s+(currently\s+)?(out\s+of|away\s+from)\s+(the\s+)?office\b"),
        # Maskinens egen märkning.
        ("maskintext", r"\b(this\s+is\s+an\s+automated|detta\s+[äa]r\s+ett\s+automatiskt)\b"),
    )
)

#: Där citatet av vårt mejl börjar. Allt därefter är inte avsändarens text.
_CITAT = re.compile(
    r"^\s*(>|-{2,}\s*(original|ursprungligt)|(fr[åa]n|from)\s*:|on\s.{0,120}\swrote:|den\s.{0,120}\sskrev:)",
    re.IGNORECASE | re.MULTILINE,
)
_TAGG = re.compile(r"<[^>]+>")
_BLANK = re.compile(r"\s+")


def _ren_text(body: str) -> str:
    """HTML-taggar bort och entiteter avkodade: kvittenserna kommer ofta som
    rå HTML i textdelen (bilden: `<p style=...>Hello,</p>`)."""
    text = html.unescape(_TAGG.sub(" ", body or ""))
    return _BLANK.sub(" ", text).strip()


def skal_for_autosvar(body: str, *, automatutskick: bool = False) -> str | None:
    """Skälet till att mejlet är ett autosvar, eller None för ett riktigt svar.

    `automatutskick` är headergrinden (imap.ar_automatutskick). Svarsvägen för
    leads skickar den INTE: grinden räknar X-Auto-Response-Suppress, som
    Outlook sätter också på mänskliga mejl, och ett riktigt svar som döljs som
    autosvar är värre än ett autosvar som syns."""
    if automatutskick:
        return "headers från ett automatiskt utskick"
    egen = body or ""
    citat = _CITAT.search(egen)
    if citat:
        egen = egen[: citat.start()]
    text = _ren_text(egen)[:LASLANGD]
    for skal, monster in _MONSTER:
        if monster.search(text):
            return skal
    return None


def ar_autosvar(body: str, *, automatutskick: bool = False) -> bool:
    return skal_for_autosvar(body, automatutskick=automatutskick) is not None
