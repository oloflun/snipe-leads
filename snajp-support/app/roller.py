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
