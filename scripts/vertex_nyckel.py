#!/usr/bin/env python3
"""Vilken Vertex-nyckel kör Snajp, och byt till en annan när krediten tar slut.

    python scripts/vertex_nyckel.py                                   # läget: nycklar, miljöer, modeller
    python scripts/vertex_nyckel.py --till snajp-vertex-reserv        # prövar nyckeln mot miljöernas modeller
    python scripts/vertex_nyckel.py --till snajp-vertex-reserv --env development --apply

`--till` tar ett projekt-id eller ett filnamn i `~/.secrets/`. Utan `--apply`
skrivs ingenting. Med `--apply` byts `GOOGLE_SERVICE_ACCOUNT_JSON` på varje
Railway-tjänst i miljön som har variabeln (api, web …), men först efter att
nyckeln svarat 200 på allt miljön faktiskt anropar: `MODEL`, `VISION_MODEL`,
inbäddningen och den grundade sökningen, i miljöns egna regioner. Railway
deployar om tjänsterna själv när variabeln ändras.

Nyckelns innehåll skrivs aldrig ut. Bara projekt-id, servicekonto och de
första tecknen av nyckelns id (`private_key_id`) visas.

Bakgrund: `docs/KOSTNADER-SPRAKMODELL.md` och skillen `vertex-gratiskrediter`.
Ett byte av Google-konto ska stå i `docs/BESLUT.md` och i compliance-dokumenten
(registerförteckningen) i samma ändring som variabeln byts. Main byts bara på
Antons ord.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import requests
from google.auth.transport.requests import Request
from google.oauth2 import service_account

sys.path.insert(0, str(Path(__file__).resolve().parent))
from railway_provision import envs_by_name, read_vars, set_vars, state  # noqa: E402

SECRETS = Path.home() / ".secrets"
VARIABEL = "GOOGLE_SERVICE_ACCOUNT_JSON"
MILJOER = ("development", "main")
SCOPE = "https://www.googleapis.com/auth/cloud-platform"
#: Samma lista som app/config.py:_VERTEX_MULTIREGIONER.
MULTIREGIONER = ("eu",)
#: Samma standardvärden som app/config.py, för variabler som inte är satta.
STANDARD = {
    "GOOGLE_CLOUD_REGION": "europe-west1",
    "VISION_MODEL": "gemini-2.5-flash",
    "EMBEDDING_MODEL": "gemini-embedding-001",
}


def vard(region: str) -> str:
    return f"aiplatform.{region}.rep.googleapis.com" if region in MULTIREGIONER else f"{region}-aiplatform.googleapis.com"


def lokala_nycklar() -> list[dict]:
    """Servicekontonycklarna i ~/.secrets, utan nyckelmaterialet."""
    ut = []
    for fil in sorted(SECRETS.glob("*.json")):
        try:
            info = json.loads(fil.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if info.get("type") != "service_account":
            continue
        ut.append({
            "fil": fil, "projekt": info.get("project_id", ""), "konto": info.get("client_email", ""),
            "id": (info.get("private_key_id") or "")[:8],
        })
    return ut


def beskriv(varde: str, nycklar: list[dict]) -> str:
    try:
        info = json.loads(varde)
    except ValueError:
        return "oläslig JSON"
    kid = (info.get("private_key_id") or "")[:8]
    fil = next((n["fil"].name for n in nycklar if n["id"] == kid), "ingen lokal kopia")
    return f"{info.get('project_id', '?')} (nyckel {kid}…, {fil})"


def valj_nyckel(till: str, nycklar: list[dict]) -> dict:
    traffar = [n for n in nycklar if till in (n["projekt"], n["fil"].name, n["fil"].stem)]
    if len(traffar) != 1:
        namn = ", ".join(f"{n['projekt']} ({n['fil'].name})" for n in nycklar)
        sys.exit(f"--till {till!r} matchar {len(traffar)} nycklar. Finns: {namn}")
    return traffar[0]


def miljons_tjanster(projekt: dict, env_id: str) -> dict[str, dict[str, str]]:
    """{tjänstnamn: variabler} för tjänsterna i miljön som bär nyckeln."""
    ut = {}
    for s in projekt["services"]["edges"]:
        node = s["node"]
        if not any(i["node"]["environmentId"] == env_id for i in node["serviceInstances"]["edges"]):
            continue
        variabler = read_vars(node["id"], env_id)
        if VARIABEL in variabler:
            ut[node["name"]] = {"id": node["id"], **variabler}
    return ut


def prova(nyckelfil: Path, v: dict[str, str]) -> list[tuple[str, bool, str]]:
    """Anropar det miljön anropar, med miljöns modeller och regioner."""
    creds = service_account.Credentials.from_service_account_file(str(nyckelfil), scopes=[SCOPE])
    creds.refresh(Request())
    projekt = creds.project_id
    h = {"Authorization": f"Bearer {creds.token}", "Content-Type": "application/json"}
    get = lambda k: (v.get(k) or "").strip() or STANDARD.get(k, "")  # noqa: E731
    huvud = get("GOOGLE_CLOUD_REGION")
    bild = get("VERTEX_BILD_REGION") or huvud
    inbaddning = get("VERTEX_INBADDNING_REGION") or huvud
    modell, vision, emb = get("MODEL"), get("VISION_MODEL"), get("EMBEDDING_MODEL")

    def oai(m: str, region: str) -> requests.Response:
        url = f"https://{vard(region)}/v1beta1/projects/{projekt}/locations/{region}/endpoints/openapi/chat/completions"
        return requests.post(url, headers=h, timeout=60, json={
            "model": f"google/{m}", "max_tokens": 200,
            "messages": [{"role": "user", "content": "Svara bara: ok"}],
        })

    prov: list[tuple[str, requests.Response]] = [
        (f"MODEL {modell} i {huvud}", oai(modell, huvud)),
        (f"VISION_MODEL {vision} i {bild}", oai(vision, bild)),
        (f"inbäddning {emb} i {inbaddning}", requests.post(
            f"https://{vard(inbaddning)}/v1/projects/{projekt}/locations/{inbaddning}/publishers/google/models/{emb}:predict",
            headers=h, timeout=60, json={"instances": [{"content": "prov"}], "parameters": {"outputDimensionality": 1536}},
        )),
        (f"grundad sökning {modell} i {huvud}", requests.post(
            f"https://{vard(huvud)}/v1beta1/projects/{projekt}/locations/{huvud}/publishers/google/models/{modell}:generateContent",
            headers=h, timeout=120, json={
                "contents": [{"role": "user", "parts": [{"text": "Vilken stad är Sveriges huvudstad? Ett ord."}]}],
                "tools": [{"google_search": {}}],
            },
        )),
    ]
    return [(namn, r.status_code == 200, f"{r.status_code} {'' if r.ok else r.text[:160]}") for namn, r in prov]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--till", help="projekt-id eller filnamn i ~/.secrets att byta till")
    p.add_argument("--env", choices=(*MILJOER, "alla"), help="miljön att byta i (krävs med --apply)")
    p.add_argument("--apply", action="store_true", help="skriv till Railway")
    p.add_argument(
        "--utan-sokning", action="store_true",
        help="byt trots att den grundade sökningen faller (gratiskonton får 403 där; "
             "den används bara när registret ger för få bolag, CLAUDE.md regel 11)",
    )
    a = p.parse_args()
    if a.apply and not (a.till and a.env):
        sys.exit("--apply kräver --till och --env.")

    nycklar = lokala_nycklar()
    print("Nycklar i ~/.secrets:")
    for n in nycklar:
        print(f"  {n['projekt']:<28} {n['konto']:<55} nyckel {n['id']}…  {n['fil'].name}")

    projekt = state()
    env_ids = envs_by_name(projekt)
    valda = MILJOER if a.env in (None, "alla") else (a.env,)
    tjanster = {m: miljons_tjanster(projekt, env_ids[m]) for m in valda}

    print("\nI drift:")
    for m, ts in tjanster.items():
        for namn, v in ts.items():
            print(f"  {m:<12} {namn:<10} {beskriv(v[VARIABEL], nycklar)}")
        if ts.get("api"):
            api = ts["api"]
            print(f"  {m:<12} modeller   MODEL={api.get('MODEL', '?')} VISION_MODEL={api.get('VISION_MODEL', '?')} "
                  f"region={api.get('GOOGLE_CLOUD_REGION', STANDARD['GOOGLE_CLOUD_REGION'])}")

    if not a.till:
        return 0

    ny = valj_nyckel(a.till, nycklar)
    print(f"\nPrövar {ny['projekt']} ({ny['fil'].name}) mot varje miljös modeller:")
    alla_ok = True
    for m, ts in tjanster.items():
        api = ts.get("api") or next(iter(ts.values()), {})
        for namn, ok, detalj in prova(ny["fil"], api):
            undantag = not ok and a.utan_sokning and namn.startswith("grundad sökning")
            alla_ok &= ok or undantag
            print(f"  {m:<12} {'OK ' if ok else ('UND' if undantag else 'FEL')} {namn}: {detalj}")
    if not alla_ok:
        print("\nNyckeln klarar inte allt miljön anropar. Inget byts.")
        return 1
    if not a.apply:
        print("\nAllt svarar. Lägg till --env <miljö> --apply för att byta.")
        return 0

    varde = ny["fil"].read_text(encoding="utf-8").strip()
    for m, ts in tjanster.items():
        for namn, v in ts.items():
            print(f"  {m}/{namn}: ", end="")
            set_vars(v["id"], env_ids[m], {VARIABEL: varde})
    print(
        "\nBytt. Railway deployar om tjänsterna. Kontrollera:\n"
        "  1. Deployen gick igenom och loggen har inga Vertex-fel (403/404).\n"
        "  2. Kör kommandot utan flaggor: miljön ska visa det nya projektet.\n"
        "  3. Inom ett dygn: kreditsidan för det nya kontot har sjunkit (skillen vertex-gratiskrediter, steg 9).\n"
        "  4. docs/BESLUT.md och registerförteckningen säger vilket Google-konto som bär driften."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
