#!/usr/bin/env python3
"""Railway-klient: GraphQL v2, token ur .env.deploy (kontotoken eller projekttoken).

Ett kommando som går att köra om och falsifiera, i stället för en punktlista i
ett dokument (samma mönster som scripts/verify_railway.py).

Leakage-spärr: token läses ur .env.deploy (gitignorerad) och skrivs aldrig ut.

Användning:
    python scripts/railway.py projects
    python scripts/railway.py show <projectId>
    python scripts/railway.py q '<graphql>' '<json-vars>'
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

# Windows-konsolen kör cp1252. Svaren härifrån är RAILWAYS text, inte vår:
# byggloggar, commit-meddelanden, felkroppar. Next.js skriver "▲" i sin
# byggrubrik och "✓" per steg, och ingetdera finns i cp1252 — en `buildLogs`
# dog därför med UnicodeEncodeError efter att ha hämtat loggen, alltså precis
# när den skulle visa svaret. Felet ser ut som ett trasigt skript och skickar
# felsökningen till dashboarden, vilket är vad skriptet finns för att slippa.
# Samma rad som i set_railway_token.py, av samma skäl.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ENDPOINT = "https://backboard.railway.com/graphql/v2"

#: Railway sitter bakom Cloudflare, som svarar 403 (error 1010) på Python-urllibs
#: default-UA. Det är INTE auth som faller — svaret är identiskt oavsett om
#: tokenen duger, och ett skript som tolkar det som "tokenen avvisades" pekar
#: felsökningen åt fel håll. Konstanten är delad med railway_token.py; den äldre
#: set_railway_token.py hade en egen kopia av anropet UTAN headern och avvisade
#: därför giltiga tokens.
#: Uppmätt: utan headern 403/1010, med headern 200 med ett riktigt auth-svar.
USER_AGENT = "snajp-railway-client/1.0"
REPO_ROOT = Path(__file__).resolve().parents[1]


def env_deploy() -> Path:
    """Repots .env.deploy. I en git-worktree: huvudkatalogens.

    Filen är gitignorerad och följer inte med till en worktree. Utan det här
    läser skripten ingenting där, och det de skriver (en ny kundnyckel, en
    token) hamnar i en fil som ingen annan katalog ser och som städas bort
    med worktreen. En egen .env.deploy i worktreen gäller om den finns.

    Gäller det som går genom den här filen och railway_provision.ENV_DEPLOY
    (tokenen, env_read, env_set). Skript som själva skriver
    `REPO_ROOT / ".env.deploy"` läser fortfarande worktreens egen sökväg."""
    egen = REPO_ROOT / ".env.deploy"
    if egen.exists():
        return egen
    pekare = REPO_ROOT / ".git"
    if pekare.is_file():
        text = pekare.read_text(encoding="utf-8", errors="replace").strip()
        if text.startswith("gitdir:"):
            gitdir = Path(text[len("gitdir:"):].strip())
            if not gitdir.is_absolute():
                gitdir = (REPO_ROOT / gitdir).resolve()
            # <huvudkatalog>/.git/worktrees/<namn>
            if gitdir.parent.name == "worktrees":
                return gitdir.parent.parent.parent / ".env.deploy"
    return egen


def _hemlighet(namn: str) -> str | None:
    """Värdet ur miljön, annars ur .env.deploy. Skrivs aldrig ut."""
    tok = os.environ.get(namn)
    if tok:
        return tok
    env = env_deploy()
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith(f"{namn}="):
                return line.split("=", 1)[1].strip().strip('"').strip("'") or None
    return None


def load_token() -> str | None:
    """Kontotokenen (RAILWAY_TOKEN)."""
    return _hemlighet("RAILWAY_TOKEN")


#: En Railway-projekttoken gäller ETT projekt och EN miljö (Antons beslut
#: 2026-11-30, handoffen § 2.1: Sebbes åtkomst till main). Den bärs av huvudet
#: `Project-Access-Token`; som `Authorization: Bearer` avvisas den, eftersom
#: det huvudet bara gäller en kontotoken.
PROJEKTTOKEN = "RAILWAY_PROJECT_TOKEN"


def auktorisering() -> tuple[str, dict[str, str]] | None:
    """Vilken token som gäller och huvudet som bär den, eller None utan token.

    Projekttokenen går FÖRE kontotokenen: den som fått en avgränsad åtkomst
    ska inte råka använda en bredare som ligger kvar i samma fil."""
    projekt = _hemlighet(PROJEKTTOKEN)
    if projekt:
        return PROJEKTTOKEN, {"Project-Access-Token": projekt}
    konto = load_token()
    if konto:
        return "RAILWAY_TOKEN", {"Authorization": f"Bearer {konto}"}
    return None


#: Railways egen CLI. Är den inloggad bär den en giltig session även när
#: RAILWAY_TOKEN i .env.deploy har gått ut (2026-11-19: tokenen svarade "Not
#: Authorized" medan `railway whoami` var inloggad).
CLI = "railway"


def _gql_cli(query: str, variables: dict) -> dict:
    """Samma fråga genom `railway api`. Variablerna går via stdin, så att ett
    lösenord i en variabel aldrig syns i processlistan eller i en fil.
    Sessionen ligger hos CLI:t; skriptet läser den inte."""
    import shutil
    import subprocess

    # Hela sökvägen: på Windows hittar subprocess inte railway.cmd på namnet.
    cli = shutil.which(CLI)
    if not cli:
        sys.exit("RAILWAY_TOKEN saknas eller avvisades, och Railways CLI finns inte. "
                 "Sätt en ny token i .env.deploy (scripts/set_railway_token.py) eller kör `railway login`.")
    import tempfile

    # Frågan som fil: en flerradig fråga som argument bryts av cmd-skalet runt
    # railway.cmd på Windows. Filen bär bara frågan, aldrig ett värde.
    with tempfile.NamedTemporaryFile("w", suffix=".graphql", delete=False, encoding="utf-8") as fil:
        fil.write(query)
    try:
        resultat = subprocess.run(
            [cli, "api", "--file", fil.name, "--variables", "@-", "--compact", "--allow-errors"],
            input=json.dumps(variables), capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120,
        )
    finally:
        os.unlink(fil.name)
    if resultat.returncode != 0:
        sys.exit(f"railway api föll ({resultat.returncode}): {(resultat.stderr or resultat.stdout).strip()[:800]}")
    return json.loads(resultat.stdout)


def gql(query: str, variables: dict | None = None) -> dict:
    """Kör en GraphQL-fråga. Kastar SystemExit med felmeddelandet vid fel.

    Med en token går frågan direkt mot API:t (`auktorisering`). Saknas
    kontotokenen, eller avvisas den, går samma fråga genom den inloggade CLI:n
    (`_gql_cli`). En avvisad PROJEKTTOKEN går aldrig vidare till CLI:t: den är
    avgränsad till en miljö med flit, och CLI:ts session kan nå fler."""
    variables = variables or {}
    auth = auktorisering()
    payload: dict
    if auth:
        namn, huvud = auth
        body = json.dumps({"query": query, "variables": variables}).encode()
        req = urllib.request.Request(
            ENDPOINT,
            data=body,
            headers={
                **huvud,
                "Content-Type": "application/json",
                # Se USER_AGENT ovan — utan den svarar Cloudflare 403 före auth.
                "User-Agent": USER_AGENT,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                payload = json.load(resp)
        except urllib.error.HTTPError as exc:  # ponytail: felkroppen är det enda intressanta
            sys.exit(f"HTTP {exc.code}: {exc.read().decode()[:800]}")
        if _avvisad(payload):
            if namn == PROJEKTTOKEN:
                sys.exit(f"{PROJEKTTOKEN} avvisades. Den gäller ett projekt och en miljö: "
                         "frågan rör något annat, eller tokenen är återkallad. Inget går vidare till Railways CLI.")
            print("RAILWAY_TOKEN avvisades; frågan går genom Railways CLI.", file=sys.stderr)
            payload = _gql_cli(query, variables)
    else:
        payload = _gql_cli(query, variables)
    if payload.get("errors"):
        msgs = "; ".join(e.get("message", "?") for e in payload["errors"])
        raise RuntimeError(msgs)
    return payload["data"]


def _avvisad(payload: dict) -> bool:
    """Tokenen avvisades (utgången eller fel scope), till skillnad från ett
    fel i själva frågan."""
    # "Project Token not found" är Railways nej till en projekttoken som inte finns eller är
    # återkallad (uppmätt 2026-11-30); en kontotoken får "Not Authorized".
    nej = ("not authorized", "project token not found")
    return any(n in (e.get("message") or "").lower() for e in payload.get("errors") or [] for n in nej)


PROJECTS = """
query { projects { edges { node { id name } } } }
"""

SHOW = """
query($id: String!) {
  project(id: $id) {
    id name
    environments { edges { node { id name } } }
    services { edges { node { id name
      serviceInstances { edges { node {
        environmentId rootDirectory
        source { image repo }
        builder
        healthcheckPath
        startCommand
        region
      } } }
    } } }
  }
}
"""


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd = sys.argv[1]
    if cmd == "projects":
        print(json.dumps(gql(PROJECTS), indent=2, ensure_ascii=False))
    elif cmd == "show":
        print(json.dumps(gql(SHOW, {"id": sys.argv[2]}), indent=2, ensure_ascii=False))
    elif cmd == "q":
        variables = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
        print(json.dumps(gql(sys.argv[2], variables), indent=2, ensure_ascii=False))
    else:
        sys.exit(f"okänt kommando: {cmd}")


if __name__ == "__main__":
    main()
