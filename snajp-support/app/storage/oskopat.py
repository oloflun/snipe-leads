"""Läsningarna utan kundens omfång (planen P10, steg 9; INV-SEC-016).

## Undantaget

Migration 029 gav rollen `snajp_app` läsrätt över ALLA kunder i åtta tabeller,
men bara när ingen kund är satt i anslutningen (`app.tenant_id` tom):
`agent_runs`, `ss_tickets`, `platform_events`, `ss_emails`, `send_queue`,
`outreach_threads`, `outreach_messages` och `prospects`. Varje kundvänd väg
sätter kunden (`PostgresStorage._scoped`), och då gäller radnivåskyddet som
vanligt. En läsning som tar en anslutning direkt ur poolen
(`self.pool.acquire()`) ser däremot alla kunders rader i de tabellerna.

Undantaget stängs inte i P10 (docs/plan-buddy/p10.md, Agentens val 5): varje
sådan läsning skulle behöva skrivas om till en databasfunktion med egna
rättigheter, och en miss ger noll rader utan fel, för alla kunder på en gång.

## Registret

I stället står varje metod som läser någon av de åtta tabellerna utan kund
här, med tabellerna, skälet och varje fil som anropar den.
`tests/invariants/test_inv_sec_029.py` läser `storage/postgres.py` och fäller:

- en ny oskopad läsning av tabellerna som inte står här,
- en rad här som inte längre motsvarar en oskopad läsning,
- ett anrop av metoden från en fil som inte står bland anroparna.

Det sista är poängen: en ny kundvänd väg som råkar anropa en adminläsning måste
skrivas in här med sitt skäl, och granskas då.
"""

from __future__ import annotations

#: Tabellerna som migration 029 öppnade för läsning utan kund.
TABELLER_029: tuple[str, ...] = (
    "agent_runs",
    "ss_tickets",
    "platform_events",
    "ss_emails",
    "send_queue",
    "outreach_threads",
    "outreach_messages",
    "prospects",
)

#: Metod i PostgresStorage → tabellerna den läser utan kund, skälet och anroparna
#: (filer under snajp-support/app).
OSKOPADE_LASNINGAR: dict[str, dict[str, object]] = {
    "list_tenants_with_stats": {
        "tabeller": ("agent_runs", "platform_events", "ss_tickets"),
        "skal": "Admin-översiktens kundlista: ärenden, körningar och fel per kund, över alla kunder.",
        "anropare": ("api/admin.py",),
    },
    "list_agent_runs_all": {
        "tabeller": ("agent_runs",),
        "skal": (
            "Adminytans körningar och spårvy, över alla kunder eller en vald. Tre anropare är inte "
            "adminvägar: insyn.py anropas bara från api/admin.py, men sparad_research.las nås från "
            "kundens väg i api/leads.py (utkastets underlag) och utkaststruktur.tidigare från "
            "leadsjobbet (V2-utkastet). Båda skickar alltid kundens egen tenant_id, och filtret "
            "sitter i frågan (`r.tenant_id = $1`), inte i radnivåskyddet. Se docs/plan-buddy/p10.md, "
            "steg 9."
        ),
        "anropare": ("api/admin.py", "agentcore/insyn.py", "leads/sparad_research.py", "leads/utkaststruktur.py"),
    },
    "get_agent_run": {
        "tabeller": ("agent_runs",),
        "skal": "Spårvyn för en körning i adminytan, oavsett kund.",
        "anropare": ("api/admin.py",),
    },
    "list_platform_events": {
        "tabeller": ("platform_events",),
        "skal": "Notiscentret i adminytan: händelser över alla kunder.",
        "anropare": ("api/admin.py",),
    },
}
