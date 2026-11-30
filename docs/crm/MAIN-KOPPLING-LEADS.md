# Kopplingen till main: Leads-kunden i det nya systemet

Checklistan för att koppla Snajp CRM till `main` så att en ny Leads-kund onboardas direkt i det nya
gränssnittet (Antons beslut 2026-11-29). Inventerad 2026-11-29 mot Railway (variabelnamn, aldrig värden)
och grenen `crm-anton`. Ordningen är `VAXLINGEN-TILL-MAIN.md` § 0 (K1 till K8). Varje steg som ändrar
`development` eller `main` kräver Antons ord; agenten mergar ingenting.

## 1. Före allt annat

| # | Vad | Vem | Läge |
|---|---|---|---|
| 1.1 | Byt `RAILWAY_TOKEN` i `.env.deploy`: den avvisas ("Not Authorized"). `python scripts/set_railway_token.py` | Anton | saknas |
| 1.2 | CI grön på hela grenen: utkast-PR `crm` → `development` (Verify, hemlighetsskanning, migrationerna 000–170 från noll) | Antons ja | väntar |
| 1.3 | Kört inloggat enligt `TESTPLAN-LEADS-VAXLING.md` (K5) i en testmiljö | Antons beslut om miljö | väntar |

## 2. Migrationerna

Main har kört till och med 152 (release-kontrollen 2026-11-24). Development har kört 153 och 156–159.

| Ordning | Migrationer | Var de körs | Not |
|---|---|---|---|
| 1 | 153, 156–159 | main, med en egen release av dagens `development` (3 commits) | 159 ändrar data: rensar exempelartiklar hos `testkund-%` som har eget innehåll |
| 2 | 160–170 | `development` när `crm` mergas dit (`migrera` kör dem), sedan `main` med CRM-releasen | aldrig körda mot en riktig Postgres utanför CI. 168 bygger ett index på `prospects` utan `concurrently`: merga när ingen Iris-körning pågår. 170 är onboardingens funktion `ny_kund_till_crm()` |

**Kostnadsläckan i uppföljningssvepet (måste följa med, Antons beställning 2026-11-29).** Fixen ligger på
`development` (`5e67d19a`) och som egen PR mot main (PR 116, `76dff085`). Grenen `crm` skapades före den
och bär den inte förrän `development` förts in. Migrationen heter
`20261129120000_160_uppfoljningens_stopp.sql`: nummer 160 finns alltså två gånger (CRM:ets
`20261126090000_160_crm_grund.sql`). Kedjan körs per filnamn och hoppar över det som redan körts, så det
fungerar i båda ordningarna, men numret är inte längre unikt. Kontrollera efter bytet:

1. Migrationen med kolumnerna `uppfoljning_stopp_sekvens`, `uppfoljning_stopp_antal`,
   `uppfoljning_stoppad_at` på `outreach_threads` är körd. Utan dem faller svepet tyst tillbaka till den
   gamla, läckande loopen; ingenting larmar.
2. Koden som går ut bär `5e67d19a` eller `76dff085`.
3. Bara en miljö sveper. Sveper gamla och nya main samtidigt dubblas anropen och uppföljningarna.
4. Dagen efter: Cloud Billing, Reports på kreditkontot, en dag i taget per SKU. "Gemini 3.5 Flash Lite
   Regional Text Input" ska ligga långt under 30 till 50 miljoner tokens per dygn utan körningar.

Torrkörning mot main bara med Antons ord: `python scripts/railway_migrate.py --env main` (utan `--apply`
listar den, men den ansluter som superuser och skapar ledgerns schema om det saknas).

## 3. Variablerna

**web i main**

| Variabel | Före kunden | När kunden ska in | Vem |
|---|---|---|---|
| `CRM_FOR_KUNDER` | osatt | `1` efter CRM-releasen och migration 169–170 | agent på Antons ord |
| `CRM_NYA_KUNDER` | osatt | `1` innan kunden onboardas. Då landar VARJE ny onboarding i det nya, också prov- och demokonton | agent på Antons ord |
| `CRM_FORHANDSVISNING` | aldrig | aldrig (leder alla sidor till förhandsvisningen) | ingen |
| `SNAJP_KEY_SNAJP_HJALP` | saknas (också i development) | hjälprutans nyckel, annars svarar Hjälp och fel 503 i skalet | Anton via `api-key-setup`, se 4.2 |

**api i main**

| Variabel | Värde | Not |
|---|---|---|
| `CRM_OPPEN` | osatt (av) | Leads-kunden ska inte nå CRM-API:t; provperioden öppnar det inte (SEC-15, väntar på Antons ja) |
| `CRM_STADJOBB`, `CRM_SUPPORTARENDEN`, `SCB_BAS_URL`, `HJALP_TENANT_SLUG` | osatta | standardvärdena räcker |
| `SCB_API_NYCKEL` | osatt | behövs bara för Kunder och Data (BES-13) |
| `LEADS_DAGSTAK`, `LEADS_DAGSTAK_UNDANTAG` | se taket på 50 leads per dag | undantaget = Antons lista över adminens arbetsytor |

**Skillnad mellan miljöerna som inte kommer från CRM-grenen:** development-api har `LEADS_MERINFO`,
`IRIS_JEV`, `LEADS_WORKERS`, `LLM_TIMEOUT_CHATT_S`, `FLYTT_MAL_URL`, `SUPPORT_BUDGET_LIVRUSTNING` som main
saknar, och main har `LEADS_REGISTER` som development saknar. Iris i main kör alltså med registret av och
Jev av, annorlunda än i development där Iris prövas. Anton bekräftar om det ska vara så.

## 4. Data

| # | Vad | Vem |
|---|---|---|
| 4.1 | Ingen data flyttas: CRM-tabellerna är nya och tomma. Ny kunds tenant och nyckel skapas av onboardingen, ingen `SNAJP_KEY_<slug>` per kund | – |
| 4.2 | Hjälpens kund `snajp-hjalp` i main: `python -m app.tenants.snajp_hjalp` i api-miljön (omkörbart), en API-nyckel som i `scripts/onboard_tenant.py`, värdet som `SNAJP_KEY_SNAJP_HJALP` på web i main och development | Anton (nyckelvärdet) |
| 4.3 | Leads-kunden får produkten Leads, inte tillägget `crm` | – |

## 5. Ordningen på dagen

1. Release av dagens `development` till `main` (153, 156–159). `/api/health` grön.
2. `crm` in i `development`, `migrera` grön (160–170), acceptans i spegeln som plattformsadmin.
3. CRM-releasen till `main`, `migrera` grön. Flaggorna fortfarande av: appen beter sig som i dag.
4. `CRM_FOR_KUNDER=1` och `CRM_NYA_KUNDER=1` på web i main. En testkund onboardas och landar i `/crm/oversikt`.
5. Kunden onboardas. Följ upp första inloggningen. Väg tillbaka: läget `klassisk` i Admin › kunden.
