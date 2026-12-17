"""Det Snajp lovar om kundens data: löftestabellen i hjälpens kunskapsbas.

Planen för den autonoma supportagenten, fas 7. Supportskillens säkerhetssvar säger: svara med det
Snajp levererar, säg inte mer än frågan kräver, lova inte det som inte är påslaget i main, och
lämna vidare när svaret inte kan ges sant och tryggt. Hjälpagenten är ingen Claude-agent och har
inga skills, så tabellen blir en artikel här och en regel i samtalsreglerna (hjalp_samtal.py).

## Regeln för en rad

Ett löfte står i LOFTEN först när det är påslaget i main och provat: koden håller det utan en
brytare, och ett prov fäller den dag koden slutar hålla det. Raden bär sina belägg (fil och ord
som ska stå där) och sina prov, och tests/test_hjalp_loften.py fäller en rad vars belägg
försvunnit. Texten säger det koden gör och inget mer. En ny rad läggs till av en människa hos
Snajp som läst källan, aldrig av en agent på eget initiativ.

Hur skyddet är byggt beskrivs inte i artikeln: den är läsbar för alla med ett konto
(INV-HJALP-003). Inte heller vilka bolag Snajp hämtar uppgifter om, interna verktyg eller hur
bolag bedöms: det behöver inte nämnas.

Ren data utan backendens beroenden, så att filen går att läsa var som helst.
"""

from __future__ import annotations

RUBRIK = "Hur Snajp skyddar er data: andra kunder och språkmodellen"

#: Löftena, i den ordning artikeln säger dem. `belagg`: (fil, ord) som ska stå i filen. `prov`:
#: provfilerna som håller löftet. `brytare`: alltid None (se modulens docstring).
LOFTEN: tuple[dict, ...] = (
    {
        "id": "andra_kunder",
        # Varje kunds rader skyddas i databasen per arbetsyta, och både backenden och webben
        # ansluter med roller som inte kan gå förbi skyddet (vilken roll en tjänst ansluter med
        # står i miljöns anslutning, inte i koden). Appen väljer arbetsytan, databasen
        # släpper bara fram dess rader. Leads och listor står inte med, och meningen säger därför
        # vad den gäller i stället för "era uppgifter": plattformsadmin kan kopiera en lista till
        # en annan kund (app/api/admin_listor.py), och webbpoolen ger bolagsnivå vidare.
        "text": (
            "Andra kunder kan inte läsa era uppgifter i kontakter, mejl, utkast, ärenden eller kunskapsbasen. "
            "Varje kund har en egen arbetsyta, och skyddet sitter både i appen och i databasen."
        ),
        "belagg": (
            ("db/migrations/003_snajp_multitenant.sql", "force row level security"),
            ("db/migrations/009_snajp_app_role.sql", "nobypassrls"),
            ("db/migrations/030_snajp_web_role.sql", "nobypassrls"),
            ("snajp-support/app/storage/postgres.py", "set_config('app.tenant_id'"),
        ),
        "prov": (
            "snajp-support/tests/db/test_rls_isolation.py",
            "snajp-support/tests/db/test_rls_tackning.py",
            "snajp-support/tests/db/test_crm_lagring.py",
        ),
        "brytare": None,
    },
    {
        "id": "sprakmodellen",
        # Där data är riktig vägrar backenden starta med en modell utanför Vertex AI i EU, och
        # webbens modellval väljer Vertex bara i en EU-region.
        "text": (
            "Språkmodellen som läser era mejl och ärenden och skriver svar och utkast är Googles "
            "Vertex AI, och den används bara i en region inom EU."
        ),
        # Med den kodande agenten på (KA_PA) går ett tvättat underlag av kundens felrapport, ur
        # hjälpen eller ett mejl till Snajp, till en annan modell (app/ka/underlag.py och
        # körar-repot). Då smalnar raden av till inkorgen, och artikeln säger vart felrapporten går.
        "text_ka_pa": (
            "Språkmodellen som läser mejlen i er inkorg och skriver svar och utkast är Googles "
            "Vertex AI, och den används bara i en region inom EU. Det ni själva skriver till Snajp om "
            "ett fel, i hjälpen eller i ett mejl, kan också läsas av en annan språkmodell när felet "
            "rättas. Frågor om det besvaras av en människa hos Snajp."
        ),
        "belagg": (
            ("snajp-support/app/config.py", "VERTEX_EU_REGIONER"),
            ("snajp-support/app/main.py", "llm_provider_fault"),
            ("lib/llm/modellval.ts", "EU_REGIONER"),
        ),
        "prov": ("snajp-support/tests/invariants/test_inv_data_006.py",),
        "brytare": None,
    },
)

_INLEDNING = "Det här gäller för er data i Snajp i dag:"

_VIDARE = (
    "Säg inte mer än frågan kräver. Frågor om avtal, personuppgiftsbiträdesavtal, radering eller "
    "registerutdrag, och frågor om något som inte står här, besvaras av en människa hos Snajp: svara "
    "inte själv, utan säg att du kontrollerar det med en människa hos Snajp."
)


def artikeltext(ka_pa: bool = False) -> str:
    """Artikelns text: inledningen, ett stycke per löfte och vart resten går. Med `ka_pa`
    (den kodande agenten på, Settings.ka_pa) bär en rad med `text_ka_pa` den texten i stället:
    den smalnar av löftet och lägger inte till något nytt."""
    rader = (rad.get("text_ka_pa", rad["text"]) if ka_pa else rad["text"] for rad in LOFTEN)
    return "\n".join((_INLEDNING, *(f"• {text}" for text in rader), _VIDARE))


def artikel(ka_pa: bool = False) -> dict:
    """Artikeln i hjälpens kunskapsbas. Gäller båda gränssnitten och alla roller. `ka_pa` skickas
    in av den som läst inställningarna (filen har inga av backendens beroenden)."""
    return {"title": RUBRIK, "category": "ovrigt", "content": artikeltext(ka_pa)}
