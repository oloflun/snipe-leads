"""Rolltabellen (planen P11, docs/plan-buddy/p11.md).

Fyra roller hos kunden och vad var och en får göra. Samma tabell står i
webben (`lib/auth/roller.ts`, blocket mellan markörerna), och
`tests/test_roller.py` håller dem lika.

Rollen tvingas i backenden (`api/deps.py:require_tenant`): en skrivning hör
till en handling genom `SKRIVHANDLINGAR`, och rollen ska få den. Menyn döljer
bara det som ändå nekas.

Lagrade värden (`profiles.role`, `workspace_invites.role`): `owner`, `admin`,
`saljare`, `viewer`. `member` är dagens medlem, som kunde allt utom att bjuda
in, och läses som admin (frågan till Anton i p11.md). Ett okänt värde är en
läsare: hellre för lite än för mycket.
"""

from __future__ import annotations

ROLLER: tuple[str, ...] = ("agare", "admin", "saljare", "lasare")

#: Lagrat värde → roll.
LAGRAT: dict[str, str] = {
    "owner": "agare",
    "admin": "admin",
    "member": "admin",
    "saljare": "saljare",
    "viewer": "lasare",
}

#: Handling → rollerna som får den. Säljarens körrätt är valbar per
#: användare (`kor_iris` i insynen) och står därför inte här.
TABELL: dict[str, frozenset[str]] = {
    "betalning": frozenset({"agare"}),
    "team": frozenset({"agare", "admin"}),
    "mejl": frozenset({"agare", "admin"}),
    "foretag": frozenset({"agare", "admin"}),
    "produkter": frozenset({"agare", "admin"}),
    "kora_iris": frozenset({"agare", "admin"}),
    "arbeta": frozenset({"agare", "admin", "saljare"}),
    "ansvarig": frozenset({"agare", "admin"}),
}

HANDLINGAR: tuple[str, ...] = tuple(TABELL)


def roll_ur(lagrat: str | None) -> str:
    """Rollen för ett lagrat värde. Okänt, tomt eller None är en läsare."""
    return LAGRAT.get(lagrat or "", "lasare")


def far(roll: str, handling: str, *, kor_iris: bool = False) -> bool:
    """Får `roll` göra `handling`? En okänd handling får ingen."""
    if handling == "kora_iris" and roll == "saljare":
        return kor_iris
    return roll in TABELL.get(handling, frozenset())


#: Varje skrivväg (inte GET) och dess handling, som (mönster, handling) mot
#: "METOD /sökväg" med vägens mall (`{prospect_id}` och så vidare). Första
#: träffen gäller. `require_tenant` nekar en skrivning vars handling rollen
#: saknar, och en väg utan träff nekas för alla utom ägare och admin.
#: `tests/invariants/test_inv_sec_020.py` kräver en träff för varje skrivväg,
#: så en ny väg kan inte glömmas. Frågorna om bokföringen (företagsuppgifter)
#: och raderingen av leads står i docs/plan-buddy/p11.md.
SKRIVHANDLINGAR: tuple[tuple[str, str], ...] = (
    # Ansvarig för ett lead (P11).
    (r"^PUT /api/leads/prospects/\{prospect_id\}/ansvarig$", "ansvarig"),
    # Produkter, upplägg, test och erbjudanden (P6).
    (r"^\w+ /api/leads/(produkter|upplagg|tester)(/|$)", "produkter"),
    (r"^PUT /api/leads/erbjudanden$", "produkter"),
    # Kunskapsbasen och agentens instruktioner. Ett förslag till kunskapsbasen
    # är arbete; att besluta om det är kunskapsbasens.
    (r"^POST /api/kb/forslag$", "arbeta"),
    (r"^\w+ /api/kb(/|$)", "produkter"),
    (r"^POST /api/knowledge/v1/answers$", "arbeta"),
    (r"^\w+ /api/knowledge/v1/", "produkter"),
    (r"^POST /api/agent/feedback$", "arbeta"),
    (r"^\w+ /api/agent/(onskemal|forslag)/", "produkter"),
    # Mejlvägen: inkorgen, avsändardomänen (P2:s regel, ägare och admin).
    (r"^\w+ /api/inbox/mailboxes(/|$)", "mejl"),
    (r"^\w+ /api/sending-domain(/|$)", "mejl"),
    # Mejlvalet och avsändarna (P2): ägare och admin, som inkorgen och domänen.
    (r"^\w+ /api/mejl(/|$)", "mejl"),
    # Företagets inställningar, kopplingar, nycklar och bokföring.
    (r"^\w+ /api/(kanaler|integrationer|crm/nycklar)(/|$)", "foretag"),
    (r"^\w+ /api/(support/config|rules)$", "foretag"),
    (r"^POST /api/inbox/(ingest|mock)$", "foretag"),
    (r"^\w+ /api/(bookkeeping|kvitton)(/|$)", "foretag"),
    (r"^\w+ /api/leads/(config|soul|context-docs|autopilot/forslag|profil/tolka-om|onboarding/chat)$", "foretag"),
    (r"^POST /api/leads/prospects/radera$", "foretag"),
    # Kundens egna uppgifter i utskicken (P1): företagsnamn, org.nr, adress och
    # policylänk. Det är vem bolaget säger sig vara; p1.md fråga om rollen: P11
    # begränsar det till ägare och admin, som mejlvalet.
    (r"^\w+ /api/kunduppgifter(/|$)", "foretag"),
    # Supportåtkomsten ges bara av ägare och admin (p10.md, Roller; spår D).
    (r"^PUT /api/sakerhet/supportatkomst$", "foretag"),
    # CRM-API:t via webbens proxy (granskningen M1). Att häva en spärr
    # (Kontakta inte, en invändning), webhooks, anslutningar, synk och
    # affärsstegen är företagets; att lägga en spärr och arbeta med bolag,
    # personer, affärer, anteckningar, uppgifter och utfall är säljarens.
    (r"^DELETE /api/crm/v1/suppressions/", "foretag"),
    (r"^POST /api/crm/v1/suppressions/import$", "foretag"),
    (r"^\w+ /api/crm/v1/(webhooks|connections|sync|deal-stages)(/|$)", "foretag"),
    (r"^\w+ /api/crm/v1/", "arbeta"),
    # Köra Iris: körningar, research, import, listor och kampanjer.
    (r"^POST /api/leads/runs/", "kora_iris"),
    (r"^POST /api/leads/research/step$", "kora_iris"),
    (r"^POST /api/leads/korningar/\{job_id\}/utkast/skriv$", "kora_iris"),
    (r"^POST /api/leads/korningar/\{job_id\}/\{atgard\}$", "kora_iris"),
    (r"^POST /api/leads/prospects/(processa-om|exempel)$", "kora_iris"),
    # Det som lägger ett utkastjobb kräver körrätt, som processa-om
    # (granskningen av samlingsgrenen, S2): efterkontrollens Gör till lead
    # och Skapa utkast på ett bolag. Fångaren arbeta nedan är säljarens eget
    # arbete och startar aldrig utkastkedjan.
    (r"^POST /api/leads/prospects/\{[^/]+\}/gor-till-lead$", "kora_iris"),
    (r"^POST /api/leads/outreach/draft$", "kora_iris"),
    (r"^POST /api/leads/import(/|$)", "kora_iris"),
    # Den skyddade kundlistan (P10, spår D) laddas upp som kundlistan ovan.
    # Frågan om ett bolag står på den ställs av den som får arbeta, inte av
    # läsaren (ListorVy.tsx: fragaratt).
    (r"^POST /api/leads/uteslutning/finns$", "arbeta"),
    (r"^POST /api/leads/uteslutning$", "kora_iris"),
    (r"^POST /api/leads/listor$", "kora_iris"),
    (r"^POST /api/leads/listor/\{list_id\}/omprova$", "kora_iris"),
    # Utkast i mängd är en körning (granskningen S2).
    (r"^POST /api/leads/listor/\{list_id\}/utkast$", "kora_iris"),
    (r"^POST /api/leads/uppfoljningar/skapa$", "kora_iris"),
    (r"^DELETE /api/leads/listor/\{list_id\}$", "kora_iris"),
    (r"^POST /api/leads/uppfoljning/svep$", "kora_iris"),
    (r"^\w+ /api/leads/kampanjer(/|$)", "kora_iris"),
    # Arbeta: godkänna utkast, ringa, svara, anteckna, kön och samtalen.
    # Signaturen: var och en sin egen; arbetsytans och andras prövas i vägen (leads_signatur.py).
    (r"^\w+ /api/leads/signaturer(/|$)", "arbeta"),
    (r"^\w+ /api/leads/(prospects|queue|konversationer|korningar|listor|uppgifter|uppfoljningar|vyer|notiser|webblank|provmejl|outreach|svar)(/|$)", "arbeta"),
    (r"^\w+ /api/(drafts|chattar|inbox|triage|chat|hjalp|plattformsarenden|kalender)(/|$)", "arbeta"),
)


def skrivhandling(metod: str, sokvag: str) -> str | None:
    """Handlingen för en skrivväg (vägens mall), eller None utan träff."""
    import re

    nyckel = f"{metod.upper()} {sokvag}"
    for monster, handling in SKRIVHANDLINGAR:
        if re.search(monster, nyckel):
            return handling
    return None
