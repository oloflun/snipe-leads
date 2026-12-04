#!/usr/bin/env python3
"""Lägg Railway-tokenen på rätt rad i .env.deploy, och fråga Railway vad den är.

    python scripts/railway_token.py            # mät det som står i filen
    python scripts/railway_token.py --satt     # läs tokenen dolt, mät den, skriv den på rätt rad

Tokenen skrivs ALDRIG ut: inte i terminalen, inte i en logg och inte i ett
felmeddelande. Bara längd och en kort sha256 visas, vilket räcker för att se
om två rader bär samma värde. Den går aldrig som kommandoradsargument och
aldrig genom en chatt: `--satt` läser den från terminalen utan eko.

## Varför skriptet finns

Railway har tre slags token, och de går inte att skilja åt på utseendet:

  * **Projekttoken** (projektets Settings, Tokens) gäller ETT projekt och EN
    miljö. Den bärs av huvudet `Project-Access-Token` och hör hemma på raden
    `RAILWAY_PROJECT_TOKEN`. Det är den Sebbes åtkomst till main är (Antons
    beslut 2026-11-30, docs/crm/HANDOFF-2026-11-30-TILL-SEBBE.md § 2.1).
  * **Kontotoken** och **teamtoken** (Account Settings, Tokens) når allt som
    kontot eller arbetsytan når. De bärs av `Authorization: Bearer` och hör
    hemma på raden `RAILWAY_TOKEN`.

En token på fel rad avvisas med "Not Authorized" på varje fråga, och det ser
ut precis som en död token. Skriptet frågar därför Railway först och väljer
raden efter svaret. Det skriver ingenting som Railway inte godkänt, och det
skriver inte över en token som fortfarande gäller utan `--ersatt`.

Det ersätter `set_railway_token.py`, som skrev tokenen också när Railway sagt
nej (svaret var ett par och prövades som ett sanningsvärde, och ett par är
alltid sant) och som inte kände till projekttokenen.

## Två saker som är uppmätta och lätta att ta fel på

  * Utan egen User-Agent svarar Cloudflare 403 (error 1010) INNAN Railway ser
    tokenen (2026-08-20). Det är ett nätverkssvar, inte ett nej till tokenen.
  * En teamtoken svarar "Not Authorized" på `{ me }`, eftersom den inte hör
    till ett användarkonto, men läser projekten utan problem (2026-08-20).
    Frågan som avgör är alltså om tokenen ser projektet, inte vems den är.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import re
import stat
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import railway  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

#: Projektet `brave-passion` och dess två miljöer. Samma id som resten av
#: skripten bär (railway_provision.PROJECT_ID, api_key_setup.MILJOER).
PROJEKT_ID = "b4ec4f98-2d00-4410-bfae-12fb69652d0b"
MILJOER = {
    "02c39616-1b8e-47b7-beea-d8c6cfba1acd": "development",
    "47bc7047-a458-404b-a1de-ccec612cb96e": "main",
}

KONTORAD = "RAILWAY_TOKEN"
#: Vilken rad varje slag av token hör hemma på.
RAD = {"projekt": railway.PROJEKTTOKEN, "konto": KONTORAD, "team": KONTORAD}
SLAG = {"projekt": "projekttoken", "konto": "kontotoken", "team": "teamtoken"}

#: Det en token får bestå av. Allt annat (blanksteg mitt i, en radbrytning, en
#: hel mening ur urklippet) stoppas INNAN något skickas: ett huvud med en
#: radbrytning får http.client att kasta ett fel som citerar hela värdet.
_TOKENFORM = re.compile(r"[A-Za-z0-9._~+/=-]{8,200}")


@dataclass(frozen=True)
class Matning:
    """Railways svar om en token. `slag` är projekt, konto, team, avvisad eller fel."""

    slag: str
    forklaring: str = ""
    projekt_id: str = ""
    miljo_id: str = ""
    #: Hur många projekt en konto- eller teamtoken ser, och om vårt är ett av dem.
    antal_projekt: int = 0
    ser_projektet: bool = False

    @property
    def godkand(self) -> bool:
        return self.slag in RAD

    @property
    def rad(self) -> str | None:
        return RAD.get(self.slag)

    @property
    def ratt_projekt(self) -> bool:
        return self.projekt_id == PROJEKT_ID if self.slag == "projekt" else self.ser_projektet

    @property
    def miljo(self) -> str:
        return MILJOER.get(self.miljo_id, "")


def fingeravtryck(token: str) -> str:
    """Längd och en kort sha256. Aldrig något av själva värdet."""
    return f"längd {len(token)}, sha256 {hashlib.sha256(token.encode()).hexdigest()[:8]}"


def _fraga(query: str, huvud: dict[str, str], variabler: dict | None = None) -> tuple[dict, str]:
    """(svar, fel). Felet är tomt när Railway svarade, också om svaret är ett nej.

    Ett nej kommer i dag som HTTP 200 med ett fel i svaret (uppmätt
    2026-11-30: "Project Token not found" för en påhittad projekttoken, "Not
    Authorized" för en påhittad kontotoken). Skulle Railway börja svara 401
    eller 403 är det fortfarande ett nej till tokenen och inget fel i
    anropet: då ges svaret som ett vanligt nej, så att nästa slag prövas.

    Felet bär aldrig tokenen: bara statuskod, Railways egen felkropp och
    undantagets klass."""
    req = urllib.request.Request(
        railway.ENDPOINT,
        data=json.dumps({"query": query, "variables": variabler or {}}).encode(),
        headers={**huvud, "Content-Type": "application/json", "User-Agent": railway.USER_AGENT},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read()), ""
    except urllib.error.HTTPError as exc:
        kropp = exc.read().decode("utf-8", "replace").strip()[:200]
        if exc.code == 403 and "1010" in kropp:
            return {}, ("Cloudflare avvisade anropet (403, error 1010) innan Railway såg tokenen. "
                        "Det är ett fel i skriptet (User-Agent saknas), inte i tokenen.")
        if exc.code in (400, 401, 403):
            return {"errors": [{"message": f"HTTP {exc.code}"}]}, ""
        return {}, f"Railway svarade HTTP {exc.code}: {kropp}"
    except urllib.error.URLError as exc:
        return {}, f"Railways API gick inte att nå ({exc.reason})."
    except Exception as exc:  # TLS, tidsgräns, trasig JSON: klassen räcker, texten kan citera anropet
        return {}, f"Railways API gick inte att nå ({type(exc).__name__})."


def _nej(svar: dict) -> str:
    return "; ".join(str(e.get("message", "?")) for e in svar.get("errors") or [])


def mat(token: str) -> Matning:
    """Fråga Railway vad tokenen är. Prövar projekttoken först: den är den avgränsade."""
    svar, fel = _fraga("query { projectToken { projectId environmentId } }", {"Project-Access-Token": token})
    if fel:
        return Matning("fel", fel)
    pt = (svar.get("data") or {}).get("projectToken") or {}
    if pt.get("projectId"):
        return Matning("projekt", projekt_id=pt["projectId"], miljo_id=pt.get("environmentId") or "")
    som_projekt = _nej(svar)

    bararen = {"Authorization": f"Bearer {token}"}
    svar, fel = _fraga("query { me { id } }", bararen)
    if fel:
        return Matning("fel", fel)
    konto = bool(((svar.get("data") or {}).get("me") or {}).get("id"))
    som_konto = _nej(svar)

    lista, fel = _fraga("query { projects { edges { node { id } } } }", bararen)
    if fel:
        return Matning("fel", fel)
    kanter = (((lista.get("data") or {}).get("projects") or {}).get("edges")) or []
    idn = [k.get("node", {}).get("id") for k in kanter]
    ser = PROJEKT_ID in idn
    if not ser and (konto or idn):
        # Ett konto listar bara sina egna projekt; ett projekt det nått genom en arbetsyta frågas direkt.
        ett, _ = _fraga("query($id: String!) { project(id: $id) { id } }", bararen, {"id": PROJEKT_ID})
        ser = bool(((ett.get("data") or {}).get("project") or {}).get("id"))
    if konto:
        return Matning("konto", antal_projekt=len(idn), ser_projektet=ser)
    if idn or ser:
        return Matning("team", antal_projekt=len(idn), ser_projektet=ser)
    return Matning("avvisad", som_konto or som_projekt or "Railway svarade utan konto och utan projekt.")


def beskriv(m: Matning) -> str:
    """En rad om vad tokenen är och vad den når."""
    if m.slag == "projekt":
        projekt = "projektet brave-passion" if m.ratt_projekt else f"ETT ANNAT PROJEKT ({m.projekt_id})"
        miljo = f"miljön {m.miljo}" if m.miljo else f"en miljö som skripten inte känner ({m.miljo_id or 'okänd'})"
        return f"projekttoken, {projekt}, {miljo}"
    if m.godkand:
        ser = "ser brave-passion" if m.ser_projektet else "ser INTE brave-passion"
        return (f"{SLAG[m.slag]}, {ser} (listar {m.antal_projekt} projekt). "
                "Den är inte avgränsad till en miljö: den når allt kontot eller arbetsytan når")
    if m.slag == "avvisad":
        return f"avvisad av Railway ({m.forklaring})"
    return m.forklaring


# ---------------------------------------------------------------------------
# Filen. Den rörs som bytes, så att inget annat än den egna raden ändras: en
# rad med ett flerradigt JSON-värde eller ett ovanligt tecken ska komma ut
# precis som den gick in, med samma radslut.
# ---------------------------------------------------------------------------
def las_rad(fil: Path, namn: str) -> str | None:
    """Radens värde: None om raden saknas, tom sträng om den står tom.

    För en vanlig fil är det raden railway._hemlighet läser. De skiljer sig i
    udda filer: _hemlighet läser filen som text och bryter också rader på
    sidmatning och U+2028, och den läser en miljövariabel med samma namn
    först (`visa` säger till när en sådan finns)."""
    if not fil.exists():
        return None
    for rad in fil.read_bytes().splitlines():
        rad = rad.strip()
        if rad.startswith(namn.encode() + b"="):
            return rad.split(b"=", 1)[1].decode("utf-8", "replace").strip().strip('"').strip("'")
    return None


def skriv_rad(fil: Path, namn: str, varde: str) -> str:
    """Sätt `namn=varde` och rör ingenting annat. Svarar "ersatt" eller "tillagd".

    Skrivs till en fil bredvid och byts in i ett steg, så att ett avbrott mitt i
    aldrig lämnar en halv .env.deploy."""
    ra = fil.read_bytes() if fil.exists() else b""
    slut = b"\r\n" if b"\r\n" in ra else b"\n"
    rader = ra.splitlines(keepends=True)
    ny = f"{namn}={varde}".encode()
    utfall = "tillagd"
    for i, rad in enumerate(rader):
        if rad.strip().startswith(namn.encode() + b"="):
            rader[i] = ny + (rad[len(rad.rstrip(b"\r\n")):] or slut)
            utfall = "ersatt"
            break
    else:
        if rader and not rader[-1].endswith((b"\n", b"\r")):
            rader[-1] += slut
        rader.append(ny + slut)
    bredvid = fil.with_name(fil.name + ".ny")
    # Samma rättigheter som filen hade; en ny fil läses bara av ägaren. Utan det får den nya
    # filen umaskens standard (oftast läsbar för alla) på Linux och macOS.
    lage = stat.S_IMODE(fil.stat().st_mode) if fil.exists() else 0o600
    try:
        bredvid.write_bytes(b"".join(rader))
        os.chmod(bredvid, lage)
        os.replace(bredvid, fil)
    finally:
        if bredvid.exists():
            bredvid.unlink()
    return utfall


def _mat_raden(varde: str) -> Matning:
    """Mätningen av ett värde som redan står i filen. Det som inte ser ut som en token skickas inte, och är ett nej."""
    return mat(varde) if _ren(varde) else Matning("avvisad", "värdet ser inte ut som en token")


def _ren(ra: str) -> str:
    """Tokenen utan blanksteg och citattecken runt om, eller tom sträng om den inte ser ut som en token."""
    token = ra.strip().strip('"').strip("'").strip()
    return token if _TOKENFORM.fullmatch(token) else ""


# ---------------------------------------------------------------------------
# Kommandona
# ---------------------------------------------------------------------------
def visa(fil: Path) -> int:
    """Mät det som står i filen. 0 när projekttokenen gäller projektet, annars 1."""
    print(f"Fil: {fil}")
    if not fil.exists():
        print("  Filen finns inte. Kör med --satt, så skapas den med tokenen på rätt rad.")
        return 1
    if las_rad(fil, railway.PROJEKTTOKEN) is None:
        skriv_rad(fil, railway.PROJEKTTOKEN, "")
        print(f"  Raden {railway.PROJEKTTOKEN}= saknades och är tillagd, tom, sist i filen.")
    klart = False
    for namn in (railway.PROJEKTTOKEN, KONTORAD):
        if os.environ.get(namn):
            print(f"  {namn}: OBS, miljövariabeln med samma namn är satt och går före filen i skripten.")
        varde = las_rad(fil, namn)
        if not varde:
            print(f"  {namn}: {'tom' if varde == '' else 'raden saknas'}")
            continue
        if not _ren(varde):
            print(f"  {namn}: satt, men värdet ser inte ut som en token (blanksteg eller tecken som inte hör dit). "
                  "Inget skickades till Railway.")
            continue
        m = mat(varde)
        print(f"  {namn}: satt ({fingeravtryck(varde)})")
        print(f"    Railway: {beskriv(m)}")
        if m.godkand and m.rad != namn:
            print(f"    FEL RAD: en {SLAG[m.slag]} hör hemma på {m.rad}. Här avvisas den på varje fråga. "
                  "Kör skriptet med --satt, så hamnar den rätt.")
        if namn == railway.PROJEKTTOKEN and m.slag == "projekt" and m.ratt_projekt:
            klart = True
    if not klart:
        print(f"\nIngen gällande projekttoken på raden {railway.PROJEKTTOKEN}.")
        print("Lägg den där med:  python scripts/railway_token.py --satt")
    return 0 if klart else 1


def satt(fil: Path, *, ersatt: bool) -> int:
    """Läs tokenen dolt, mät den och skriv den på raden som hör till dess slag."""
    if not sys.stdin.isatty():
        # Utan terminal faller getpass tillbaka på en läsning MED eko. Hellre ingen läsning alls.
        print("Ingen terminal att läsa från. Kör kommandot i ett eget terminalfönster, så syns inte tokenen.")
        return 2
    print(f"Fil: {fil}")
    print("Klistra in tokenen och tryck Enter. Ingenting syns medan du klistrar in, det är meningen.")
    try:
        token = _ren(getpass.getpass("  Railway-token: "))
    except (EOFError, KeyboardInterrupt):
        print("\nAvbrutet. Inget skrevs.")
        return 2
    if not token:
        print("Det som klistrades in ser inte ut som en token (tomt, blanksteg mitt i eller fel tecken). "
              "Inget skickades och inget skrevs.")
        return 2

    m = mat(token)
    print(f"  Railway: {beskriv(m)}")
    if not m.godkand:
        print("Inget skrevs. Kontrollera att hela tokenen kom med, och att den inte är återkallad.")
        return 1
    if m.slag == "projekt" and not m.ratt_projekt:
        print("Inget skrevs: tokenen gäller ett annat projekt än brave-passion.")
        return 1

    rad = m.rad or KONTORAD
    gammal = las_rad(fil, rad)
    if gammal and gammal != token and not ersatt:
        gammalt = _mat_raden(gammal)
        if gammalt.slag == "avvisad":
            print(f"  Raden {rad} bar en token som Railway inte längre godkänner. Den byts ut.")
        elif gammalt.godkand:
            print(f"Inget skrevs: raden {rad} bär redan en token som gäller ({fingeravtryck(gammal)}). "
                  "Kör med --ersatt om den nya ska ta dess plats.")
            return 1
        else:
            # Ett nätfel är inget nej. En token som kanske gäller skrivs inte över på en gissning.
            print(f"Inget skrevs: raden {rad} bär redan en token, och den gick inte att mäta ({gammalt.forklaring}) "
                  "Försök igen, eller kör med --ersatt om den nya ska ta dess plats.")
            return 1
    utfall = skriv_rad(fil, rad, token)
    print(f"\nKLART: {rad} {utfall} i {fil.name} ({fingeravtryck(token)}). Tokenen lämnade aldrig terminalen.")
    if m.slag != "projekt":
        print("OBS: handoffen § 2.1 säger en PROJEKTTOKEN för main. Den här når mer än main. "
              "Säg det till Anton om det inte är meningen.")
        # Skripten tar projektraden FÖRE kontoraden (railway.auktorisering). Bär den en token som
        # Railway avvisar skickas den ändå, och den nya tokenen används aldrig.
        projekt = las_rad(fil, railway.PROJEKTTOKEN)
        if projekt:
            pa_raden = _mat_raden(projekt)
            if pa_raden.godkand:
                print(f"OBS: raden {railway.PROJEKTTOKEN} bär en token som gäller. Skripten använder den, "
                      "inte den du just lade in.")
            elif pa_raden.slag == "avvisad":
                skriv_rad(fil, railway.PROJEKTTOKEN, "")
                print(f"  Raden {railway.PROJEKTTOKEN} bar en token som Railway inte längre godkänner. "
                      "Den gick före kontoraden och är tömd, så att den nya används.")
            else:
                print(f"OBS: raden {railway.PROJEKTTOKEN} bär en token som inte gick att mäta ({pa_raden.forklaring}) "
                      "Den går före den du just lade in. Kör skriptet utan flagga för att se läget.")
    elif m.miljo != "main":
        print(f"OBS: tokenen gäller miljön {m.miljo or m.miljo_id}, inte main. Driftstegen i § 2.1 går mot main.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lägg Railway-tokenen på rätt rad i .env.deploy och mät den.")
    parser.add_argument("--satt", action="store_true", help="läs tokenen dolt i terminalen, mät och skriv den")
    parser.add_argument("--ersatt", action="store_true", help="byt ut en token som fortfarande gäller")
    parser.add_argument("--fil", type=Path, default=None,
                        help="en annan fil än repots .env.deploy (i en worktree: huvudkatalogens)")
    args = parser.parse_args(argv)
    fil = args.fil or railway.env_deploy()
    return satt(fil, ersatt=args.ersatt) if args.satt else visa(fil)


if __name__ == "__main__":
    sys.exit(main())
