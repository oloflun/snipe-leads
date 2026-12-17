"""INV-SEC-010 — ingen route under app/api/ är anonymt nåbar utan att någon
skrivit ner varför.

Bakgrunden är mätt, inte befarad: före 2026-08-15 gjorde INGEN route under
app/api/ någon sessionskontroll, och proxy.ts-matchern täcker inte /api.
`GET /api/snajp-support/leads/soul` svarade 200 med innehåll mot produktion
utan cookie. Fixen var enkel; att den inte kan glida tillbaka är det som
kräver ett test.

Formen är statisk med flit. Ett test som startar Next och gör riktiga anrop
hade mätt en instans vid ett tillfälle; det här mäter KÄLLKODEN, kör i CI utan
nätverk, och — det avgörande — fäller en NY route som någon lägger till utan
att ta ställning. Det är den fällan som gäller, för hålet uppstod inte genom
att någon tog bort en kontroll utan genom att ingen la till en.

Den anonyma ytan är inte förbjuden. Den publika demon SKA vara anonym. Kravet
är att varje sådan route står i ANON_ALLOWLIST nedan med ett skäl som en
människa skrivit, och att skälet också står i filen.

Levande verifiering (den som faktiskt bevisar produktionen) körs separat:
  bash scripts/verify_inv_sec_010.sh https://<deploy>
Skriptet gör oautentiserade anrop och kräver 401. Det här testet är spärren
som gör att skriptet inte behöver köras för varje commit.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
API_DIR = ROOT / "app" / "api"

#: Routes som är anonyma MED FLIT. Nyckeln är sökvägen relativt app/api/,
#: värdet är skälet — och skälet måste också stå i filen (se testet nedan),
#: annars är den här listan bara en tyst avstängning av kontrollen.
ANON_ALLOWLIST: dict[str, str] = {
    "snajp-support/chat/route.ts": (
        "Den publika demon och kundernas egna chattlänkar. Kunden publicerar "
        "länken själv; att kräva inloggning här hade varit att kräva inloggning "
        "av kundens kunder. Skyddas av tak, inte session: ursprungskontroll och "
        "skurspärr i routen, tak per chattsession och adress i backenden "
        "(docs/WIDGET.md, Skyddet mot missbruk)."
    ),
    "snajp-support/chat/samtal/route.ts": (
        "Chattfönstrets hämtning av sitt EGET samtal: medarbetarens svar efter "
        "en överlämning (bd snipe-1fl). Samma besökare som chatten ovan, som "
        "aldrig loggar in. Backenden läser bara tillbaka sessionsidentiteter "
        "(slumpad uuid@session.snajp.se), aldrig en riktig mejladress, och "
        "skapar ingen kundrad för en okänd session."
    ),
    "snajp-support/jobs/[jobId]/route.ts": (
        "Pollning av ett jobb som chatten ovan startade. Jobb-id är UUID och "
        "backenden kontrollerar att jobbet tillhör den tenant nyckeln pekar på."
    ),
    "snajp-support/triage/route.ts": (
        "Triagering av ett inkommande meddelande innan avsändaren är känd — "
        "samma anonyma yta som chatten, samma tak."
    ),
    "crm/v1/[[...path]]/route.ts": (
        "Snajp CRM:s publika API på webbens domän (Anton 2026-12-04). Ingen session: "
        "anropet bär kundens CRM-nyckel (snajp_crm_…), som backendens require_crm_nyckel "
        "prövar med omfång, tillägg och tak. Routen släpper bara igenom CRM-nycklar och "
        "bara /api/crm/v1, aldrig plattformens egna nycklar eller andra vägar."
    ),
    "widget/[nyckel]/route.ts": (
        "Chattwidgetens inställningar (docs/WIDGET.md): färger, visningsnamn, "
        "inbjudans text och kundens offentliga kontaktvägar, hämtade av "
        "public/widget.js på kundens sajt innan någon chatt finns. Besökaren "
        "loggar aldrig in. Ren kod ur lib/tenants: ingen nyckel, ingen slug, "
        "ingen databas, inget anrop till backenden. CORS bara för kundens "
        "egna domäner (lib/tenants/widget.test.ts)."
    ),
    "avregistrera/[kod]/route.ts": (
        "Ett klick utan bekräftelse ur mejlprogrammet (List-Unsubscribe-Post, RFC 8058, "
        "planen 2026-12-04 P3). Mottagaren har inget konto. Bara POST avregistrerar, och "
        "bara den kod som står i länken, genom avregistrera_via_token (security definer, "
        "den enda dörren in i suppressions); GET svarar 405. Ingen backend, ingen nyckel."
    ),
    "granskare/session/route.ts": (
        "Inlösningen av granskarens biljett (den autonoma supportagenten, uppgift 2.1). "
        "Granskarens webbläsare har ingen inloggning med flit: biljetten i huvudet är "
        "grinden, löses in en gång av backenden under master-nyckeln och ger en session "
        "som bara läser hos ärendets kund (INV-GRANSK-001 till 003). En inloggad nekas. "
        "Med GRANSKARE_PA av finns vägen inte."
    ),
    "health/route.ts": (
        "Hälsokontroll. Railways healthcheck skickar ingen cookie, så en "
        "grindad kontroll kan inte användas av det som ska kontrollera hälsan. "
        "Svarar bara ok/degraded — inga tabellnamn, inga rader, ingen version."
    ),
    "auth/[...nextauth]/route.ts": (
        "Själva inloggningen. Att kräva en session för att få skapa en session "
        "är en cirkel: /api/auth/signin, /api/auth/callback/<provider>, "
        "/api/auth/csrf och /api/auth/session MÅSTE nå oautentiserade "
        "besökare. Grinden ligger i Auth.js egna kontroller — CSRF-token på "
        "varje POST och state/PKCE på OAuth-callbacken — inte i en "
        "sessionskontroll."
    ),
}

#: Vad som räknas som en sessionsgrind. Alla härleder identiteten ur sessionen
#: på servern; ingen av dem litar på något klienten skickar.
#: `getPlatformAdmin` är den strängaste — den kräver dessutom en rad i
#: platform_admins — och används av /api/admin.
SESSION_GATES = (
    "proxyAsTenant",
    "requireSnajpTenant",
    "getWorkspaceContext",
    "getPlatformAdmin",
)

#: Anonyma routes får aldrig nå den administrativa ytan. `keys` är den farliga:
#: catch-allen kunde tidigare adressera POST /api/keys, och det enda som
#: räddade oss var att SNAJP_INTERNAL_API_KEY råkade vara demonyckeln.
FORBIDDEN_IN_ANON = ("/api/keys", "/api/tenants", "/api/admin")


def _route_files() -> list[Path]:
    return sorted(API_DIR.rglob("route.ts"))


def _rel(path: Path) -> str:
    return path.relative_to(API_DIR).as_posix()


def test_det_finns_routes_att_kontrollera():
    """Om globben slutar hitta filer blir alla test nedan grönt av fel skäl."""
    assert _route_files(), f"Inga route.ts hittades under {API_DIR} — testet mäter ingenting."


@pytest.mark.parametrize("route", _route_files(), ids=_rel)
def test_varje_route_ar_grindad_eller_medvetet_anonym(route: Path):
    rel = _rel(route)
    source = route.read_text(encoding="utf-8")

    if rel in ANON_ALLOWLIST:
        pytest.skip(f"anonym med flit: {ANON_ALLOWLIST[rel]}")

    assert any(gate in source for gate in SESSION_GATES), (
        f"{rel} har ingen sessionsgrind och står inte i ANON_ALLOWLIST.\n"
        f"Lägg till en av {SESSION_GATES}, eller lägg routen i allowlistan "
        f"med ett skrivet skäl — och skriv skälet i filen också.\n"
        f"Att bara lägga till den i listan är att stänga av kontrollen tyst."
    )


@pytest.mark.parametrize("rel", sorted(ANON_ALLOWLIST), ids=lambda r: r)
def test_allowlistad_route_finns_och_motiverar_sig_i_filen(rel: str):
    route = API_DIR / rel
    assert route.exists(), (
        f"{rel} står i ANON_ALLOWLIST men filen finns inte. En stale allowlist "
        f"är hur en NY route med samma namn ärver ett undantag ingen läst."
    )

    source = route.read_text(encoding="utf-8").lower()
    assert "anonym" in source, (
        f"{rel} är allowlistad men säger inte i filen att den är anonym med flit. "
        f"Skälet ska stå där någon läser det, inte bara i det här testet."
    )


@pytest.mark.parametrize("rel", sorted(ANON_ALLOWLIST), ids=lambda r: r)
def test_anonym_route_ror_aldrig_den_administrativa_ytan(rel: str):
    source = (API_DIR / rel).read_text(encoding="utf-8")
    for forbidden in FORBIDDEN_IN_ANON:
        assert forbidden not in source, (
            f"{rel} är anonym och adresserar {forbidden}. Den ytan skapar "
            f"tenants och API-nycklar och får aldrig nås utan session."
        )


def test_proxy_matchern_utokas_inte_till_api():
    """Matchern svarar med en omdirigering till /login. För ett API-anrop är
    det fel form — den hade dolt 401:an bakom en 307 mot en HTML-sida, och
    grinden hade sett ut att finnas utan att göra sitt jobb.

    Grinden hör hemma i routen. Det här testet finns för att den slutsatsen
    är kontraintuitiv nog att någon kommer att vilja "fixa" matchern."""
    proxy = ROOT / "proxy.ts"
    if not proxy.exists():
        pytest.skip("proxy.ts finns inte i den här checkouten")

    source = proxy.read_text(encoding="utf-8")
    matcher = re.search(r"matcher\s*:\s*\[(.*?)\]", source, re.DOTALL)
    assert matcher, "Hittade ingen matcher i proxy.ts — testet mäter ingenting."

    # Bara de faktiska strängposterna. Att söka i råtexten fällde på en
    # KOMMENTAR som förklarade varför /api medvetet utelämnas — testet
    # anklagade alltså filen för det den uttryckligen inte gör.
    entries = re.findall(r'"([^"]+)"', matcher.group(1))
    assert entries, "Matchern innehåller inga poster — testet mäter ingenting."

    offending = [entry for entry in entries if entry.startswith("/api")]
    assert not offending, (
        f"proxy.ts-matchern täcker {offending}. Ta bort det: en omdirigering "
        f"till /login är fel svarsform för ett API-anrop och döljer 401:an. "
        f"Grinden hör hemma i routen."
    )


def test_anonym_chatt_tar_bara_sessionsidentiteter():
    """Fas 0-fyndet H1 (2026-11-09): backenden laddar kundens tidigare samtal
    och sparade fakta in i agentens kontext utifrån `customer_email`. Den
    anonyma vägen skickade fältet vidare orört, så en besökare som angav en
    riktig kunds adress kunde fråga agenten om den kundens ärenden.

    Testet är statiskt av samma skäl som resten av filen: det fäller den som
    tar bort kontrollen, i CI och utan nätverk.
    """
    source = (API_DIR / "snajp-support/chat/route.ts").read_text(encoding="utf-8")
    assert "@session.snajp.se" in source and "arSessionsidentitet(parsed.customer_email)" in source, (
        "Den anonyma chattvägen måste avvisa en customer_email som inte är en "
        "chattsession (<uuid>@session.snajp.se) innan anropet går till backenden."
    )
    kontroll = source.index("arSessionsidentitet(parsed.customer_email)")
    vidare = source.index('proxyToBackend("/api/chat"')
    assert kontroll < vidare, "Identitetskontrollen måste stå före anropet till backenden."


ANONYM_CHATT = ROOT / "lib" / "snajp" / "anonymChatt.ts"
CHATTSCHEMA = ROOT / "snajp-support" / "app" / "api" / "schemas.py"


def _lista(namn: str) -> set[str]:
    """Fältnamnen i en av listorna i lib/snajp/anonymChatt.ts."""
    kalla = ANONYM_CHATT.read_text(encoding="utf-8")
    traff = re.search(namn + r"\s*=\s*\[(.*?)\]", kalla, re.DOTALL)
    assert traff, f"Hittade inte {namn} i lib/snajp/anonymChatt.ts — testet mäter ingenting."
    falt = set(re.findall(r'"([a-z_]+)"', traff.group(1)))
    assert falt, f"{namn} är tom — testet mäter ingenting."
    return falt


def _chattens_falt() -> set[str]:
    """Fälten i backendens ChatRequest, lästa ur källkoden."""
    import ast

    trad = ast.parse(CHATTSCHEMA.read_text(encoding="utf-8"))
    for nod in trad.body:
        if isinstance(nod, ast.ClassDef) and nod.name == "ChatRequest":
            return {
                rad.target.id
                for rad in nod.body
                if isinstance(rad, ast.AnnAssign) and isinstance(rad.target, ast.Name)
            }
    raise AssertionError("Hittade inte ChatRequest i snajp-support/app/api/schemas.py — testet mäter ingenting.")


def test_anonym_chatt_tar_bort_falt_som_bara_inloggade_far_satta():
    """Funnet 2026-12-01 under driftprovet av chatten på snajp.se: den anonyma
    vägen tog bort `arbetsyta` men skickade `is_test` vidare orörd. Backenden
    märker då ärendet som test (utanför kundens volym och ärendelista) och ger
    agenten kundens rättningar från testchatten i prompten. En besökare ska
    inte kunna välja det.

    Beteendet prövas i lib/snajp/anonymChatt.test.ts. Det här testet fäller
    den som tar bort anropet ur vägen eller ett fält ur listan.
    """
    source = (API_DIR / "snajp-support/chat/route.ts").read_text(encoding="utf-8")
    assert "rensaAnonymChatt(parsed" in source, (
        "Den anonyma chattvägen måste ta bort fälten i lib/snajp/anonymChatt.ts "
        "(BARA_INLOGGADE_FALT) innan anropet går till backenden."
    )
    rensning = source.index("rensaAnonymChatt(parsed")
    vidare = source.index('proxyToBackend("/api/chat"')
    assert rensning < vidare, "Fälten måste tas bort före anropet till backenden."

    borttagna = _lista("BARA_INLOGGADE_FALT")
    assert {"arbetsyta", "is_test"} <= borttagna, (
        f"BARA_INLOGGADE_FALT bär {sorted(borttagna)}. Både arbetsyta och is_test ska "
        f"tas bort i den anonyma chattvägen."
    )


def test_varje_falt_i_chattens_begaran_ar_klassat():
    """Luckan ovan uppstod inte genom att någon tog bort en kontroll, utan genom
    att ett fält lades till i backendens schema och den anonyma vägen inte
    rördes. Samma sak som resten av filen: det som ska fällas är den som lägger
    till utan att ta ställning.

    Varje fält i ChatRequest ska därför stå i en av de två listorna i
    lib/snajp/anonymChatt.ts: något en besökare får sätta, eller något den
    anonyma vägen tar bort.
    """
    schemat = _chattens_falt()
    besokarens = _lista("BESOKARENS_FALT")
    borttagna = _lista("BARA_INLOGGADE_FALT")

    assert {"message", "is_test", "arbetsyta"} <= schemat, (
        f"ChatRequest lästes som {sorted(schemat)} — fälten som ska finnas saknas, så testet mäter fel sak."
    )
    dubbla = besokarens & borttagna
    assert not dubbla, f"{sorted(dubbla)} står i båda listorna i lib/snajp/anonymChatt.ts."

    oklassade = schemat - besokarens - borttagna
    assert not oklassade, (
        f"ChatRequest har fält som ingen har klassat: {sorted(oklassade)}.\n"
        f"Avgör om en besökare i den publika chatten får sätta dem. Lägg dem i "
        f"BESOKARENS_FALT (går orörda till backenden) eller BARA_INLOGGADE_FALT "
        f"(tas bort i den anonyma vägen) i lib/snajp/anonymChatt.ts, och skriv skälet där."
    )
    okanda = (besokarens | borttagna) - schemat
    assert not okanda, (
        f"Listorna i lib/snajp/anonymChatt.ts bär fält som inte finns i ChatRequest: {sorted(okanda)}. "
        f"Ett bytt fältnamn i schemat lämnar annars det nya namnet oklassat utan att någon märker det."
    )
