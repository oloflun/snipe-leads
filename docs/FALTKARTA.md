# Fältkartan: vilket fält ändrar vad

Varje ifyllbart fält i produkten, var det lagras, vem som läser det, och **var i
prompten det hamnar**. Läget per 2026-08-24, efter migration 049. Kunskapsbasens
säljfakta och Hjälprutans tabeller är tillagda 2026-11-25 (migration 153, 156 och 157).

Kartan finns för att frågan "jag ändrade X, varför hände ingenting?" hade fyra
olika svar och inget ställe att slå upp dem på. Tre av svaren var buggar.

## Varför positionen är kartans viktigaste kolumn

Två textrutor som ser likadana ut i ett formulär gör helt olika saker:

- **system** — agenten läser texten som **regler** och följer dem. Bara vi kan
  skriva här.
- **user** — agenten läser texten som **uppgifter** och följer den inte. Kundens
  text ligger här, inramad som opålitligt innehåll.

Gränsen går vid **vem som skrev texten**, inte vid vad den handlar om. En kund
ska kunna be om en ton och ska inte kunna be om att reglerna ignoreras, och den
enda robusta skillnaden mellan de två är positionen i meddelandekedjan
(INV-SEC-009, `snajp-support/app/leads/soul.py`).

Flyttas ett fält från admin till kundens yta **måste** det samtidigt flyttas
till user-position. De två besluten är ett beslut.

---

## Instruktionslagren — vår text, system-position

| Fält | Yta | Lagras i | Läses av | Position |
|---|---|---|---|---|
| Globala agentinstruktioner | `/admin/installningar/agentinstruktioner` | `agent_global_instructions.strukturerad_md` | `agentcore/instruktioner.py:las_instruktioner` | system, **först** |
| — fallback när inget sparats | (git) | `agent-core/AGENTS.md` | `agentcore/overlays.py:load_global_instructions` | system, först |
| Kundinstruktioner | `/admin/kunder/<id>` | `agent_configs.instructions_md` | samma | system, **efter overlayen** |
| Steg-overlay | git (PR) | `agent-core/overlays/*.md` | `agentcore/overlays.py:load_overlay` | system, efter skillen |
| Vendorad skill | git (låst) | `agent-core/skills/<ns>/<id>/` | `agentcore/registry.py:load_full_skill` | system |
| Utdatakontrakt | kod | `agent/step_runner.py:_CONTRACT_INSTRUCTION` | — | system, **sist och ovillkorligt** |

Ordningen i systemprompten är `global → skill → overlay → kund → kontrakt`.
Senare vinner vid konflikt, och avgränsartexten säger det uttryckligen. Kontraktet
ligger sist därför att inget tuninglager ska kunna försvaga det.

**Råtexten** (`agent_global_instructions.ravtext`,
`agent_configs.instructions_rav`) når **aldrig** prompten. Den sparas för att
struktureringen ska gå att köra om, och för att frågan "vad bad vi om?" ska ha
ett svar som inte är modellens omskrivning.

---

## Kundens egna fält — user-position

| Fält | Yta | Lagras i | Läses av | Position |
|---|---|---|---|---|
| Röstdokument (SOUL) | `/settings/soul` · `/admin/kunder/<id>` | `agent_context_docs` kind=`soul` | `leads/soul.py:load_soul` | user, wrappad |
| Affärskontext | `/settings/affarskontext` · `/admin/kunder/<id>` | `agent_context_docs` kind=`product_marketing` | `leads/context_pack.py` (leads), `agent/support_agent.py` (support) | user, wrappad |
| Kunskapsbas | `/settings/kunskapsbas` | `ss_knowledge_base` | `storage.search_kb` | user, **enda faktakällan** |
| Kunskapsbas, säljfakta | `/settings/kunskapsbas`, kategorin Erbjudande och säljfakta | `ss_knowledge_base` category=`salj` (migration 153) | `leads/context_pack.py:_kb_salj` (leads), dessutom `storage.search_kb` som alla artiklar | user, i kontextpaketet under "Kundens egna fakta ur kunskapsbasen", **inte** inramad |
| Förslag till kunskapsbasen | `/settings/kunskapsbas` (skanningen) · Hjälprutan (ur samtalet) | `ss_kb_forslag`, med `kalla` (`skanning`/`chatt`/`agent`), `kalla_ref` och `skapad_av` (migration 157) | ingen agent: bara kundens beslut lägger till en artikel (INV-LEARN-001) | når **aldrig** prompten |
| Produktens instruktion och länkar | Leads › Produkter › produkten, fliken Översikt (`PUT /api/leads/produkter/{id}`) | `leads_produkter.instruktion`, `.lankar` (migration 195) | `leads/upplagg.py:produktblock` i utkaststeget | user, wrappad |
| Produktens namn och nytta | samma | `leads_produkter.namn`, `.nytta`, speglade till `agent_configs.settings.produkter` (`leads/produkter.py:spegla`) | `leads_research_v2.las_produkter` som före produkttabellen (research, val av produkt, erbjudandet) | user |
| Eget mejlupplägg, instruktion och förebild | Leads › Produkter › produkten, fliken Mejl (`POST /api/leads/produkter/{id}/upplagg`, `PUT /api/leads/upplagg/{id}`) | `leads_upplagg.falt.instruktion`, `.forebild` | `leads/upplagg.py:block` i utkaststeget och humanizern | user, wrappad, sist i blocket (INV-LEADS-UPPLAGG-001). Uppläggets namn når aldrig prompten |
| Tonläge | `/admin/kunder/<id>` | `agent_configs.tone` | `agent/support_agent.py` | user (ärendekontext) |
| Kanalton (default) | — (seed) | `ss_channel_configs.tone` | samma | user (ärendekontext) |

**Säljfakta når leadskedjan bara när kunden lagt till dem.** `_kb_salj` läser
`list_kb`, alltså kundens tillagda artiklar i kategorin `salj`, och hoppar över
en artikel vars `giltig_till` passerat. Ett förslag i `ss_kb_forslag` som
kunden inte lagt till läses aldrig. Texten ramas inte in, med flit: kunden har
granskat den, och ramens slumpade id hade annars blivit siffror i
grundningsgrindens tillåtna mängd. Ärendenas fack rörs inte: triagen får
aldrig välja `salj` (`config.CATEGORIES` mot `config.KB_CATEGORIES`).

Tonen har två källor med en tydlig ordning: kundens egen `agent_configs.tone`
vinner, kanalens `ss_channel_configs.tone` gäller när den är tom.

**Affärskontexten har två lagringsplatser och de är inte synkade.** Dashboardens
formulär skriver `business_contexts` (per **arbetsyta**, i Next-appens databas)
och skickar dessutom vidare till `agent_context_docs`. Agenten läser **bara**
det senare. Se `lib/actions/affarskontext.ts` och
`snajp-support/app/leads/business_context.py`; avvikelsen är noterad med flit,
inte hopjämkad.

---

## Fält som styr KODEN, inte prompten

De här ändrar vad som händer, inte vad modellen läser. Ett vanligt
missförstånd — man ändrar dem och letar sedan efter en skillnad i texten.

| Fält | Yta | Lagras i | Vad det gör |
|---|---|---|---|
| Autonominivå | `/settings/leads` | `agent_configs.settings.autonomy` | `draft` / `first_contact` / `meeting` — om ett utkast får skickas utan människa (`leads/autonomy.py`) |
| Produktens målgrupp | Leads › Produkter › produkten, fliken Målgrupp | `leads_produkter.malgrupp` (segment och offentlig sektor), speglade tillsammans till `agent_configs.settings.segment` och `.offentlig_sektor` | en körning för produkten (`LeadRunRequest.produkt_id`) får segmenten som körningens branscher när den som startar inte angett egna; Iris-profilen läser den speglade listan. Sökprofilen är fortfarande en per kund |
| Mejluppläggens fasta val | Leads › Produkter › produkten, fliken Mejl | `leads_upplagg.falt` (längd, öppning, delar, avslut, ämnesrad), `.bas`, `.last`, `.standard` | vilken text vi skriver i uppläggets block och vad grinden prövar (ordtak, avslut, ämnesrad: `upplagg.grindregler`). A och B är låsta rader per produkt och skrivs av `utkaststruktur.py` och `erbjudanden.py` som förut. Vilket upplägg ett utkast får avgör `upplagg.for_trad`: uttryckligt val, trådens tidigare, produktens test, produktens standard, annars A |
| Testet av upplägg | Leads › Produkter › produkten, fliken Mejl (Starta ett test) | `leads_tester` (armar, vikter, status) | vilket upplägg och erbjudande ett nytt lead får (`erbjudanden.tilldela`, saltad med testets id); sparas på tråden som `upplagg_id`, `test_id`, `test_arm` och mäts per arm |
| Upplägg i automatiska körningar | Iris inställningar › Automation (Låt produkten avgöra) | `agent_configs.settings.automation.struktur` (`produkt`, `a`, `b`) | `produkt` (standard) låter produkten avgöra; ett äldre A- eller B-val gäller för autopiloten och för bolag som flyttas till eller prövas mot Iris igen tills kunden släpper det |
| ICP (målgrupp) | `/settings/leads` | `agent_configs.settings.icp` | urvalet av prospekt (`leads/icp.py`). SOUL styr ton, ICP styr urval |
| Fackregler | `/settings/regler` | `ss_category_rules` | `auto` / `draft` / `escalate` per fack (`api/rules.py`) |
| Ärendetaxonomi | — | `agent_configs.taxonomy` | vilka fack som är giltiga; hamnar även i ärendekontexten |
| Inkorgar | `/settings/mailboxes` | `ss_inboxes` | vilka adresser som läses |
| Notiser | `/settings/notiser`, Inställningar › Notiser | `notification_preferences` (händelserna `lead`, `escalation`, `meeting`, `account_mail`, migration 176); utskicken i `notis_utskick` | per **användare**, inte per arbetsyta. Läses av `snajp-support/app/notifications/kundnotis.py`: varje användare i arbetsytan får mejl om ett positivt svar (Nytt lead), en eskalering i mejl eller chatt, ett bokat möte (del E) och ett kontomejl från en leverantör, efter sin egen rad; saknad rad ger standarden (alla på). Ett mejl per användare, händelse och objekt, högst fem i timmen, inget från en spegel. Mejlet bär aldrig kundens kunders text |
| Uppgifter i utskicken: företagsnamn, org.nr, postadress, integritetspolicy | Inställningar › Företaget, kortet Uppgifter i utskicken (admin: Kunder & Data) | `ss_tenants.name` och `ss_customer_details.orgnr`, `foretagsadress`, `policy_url`. Två märkningar sedan migration 187: `ss_tenants.namn_fran_kund` (kunden har själv sparat namnet) och `ss_customer_details.policy_url_kalla` (`webbplats` när policysökningen fyllde länken, tomt när en människa sparat den) | foten under varje leadsmejl (`leads/utskicksfot.py`). Tomt företagsnamn stoppar varje utskick och tom eller oanvändbar policylänk stoppar mejl till namngivna personer (`send_guard.py` regel 1 och 2, kraven `foretagsnamn` och `policylank` i beredskapen). `namn_fran_kund` gör att en ny nyckel inte skriver över namnet och att namnet aldrig räknas som platshållare; `policy_url_kalla` visar texten Hittad på er webbplats tills kunden sparat. Samma validering på kundens och adminens väg (`leads/kunduppgifter.py`). Når ingen prompt |
| Hur ni skickar (mejlvalet) | Inställningar › Företaget › Mejl, och rutan Välj hur ni skickar vid inloggningen | `ss_tenants.mejlval` (`egen_doman`, `inkorg`, `snajp_adress` eller tomt; migration 186) | om något utskick alls får gå: tomt val stoppar varje godkännande och varje köat utskick (`leads/avsandare.py: valj`, kravet `mejlval` i beredskapen). Bara arbetsytans ägare skriver. Når ingen prompt |
| Avsändaren: namn, adress, svarsläge och vidare-adress | Inställningar › Företaget › Mejl, korten Hur ni skickar och Namn och svar | `ss_avsandare` (`namn`, `adress`, `slag`, `svarslage`, `vidare_till`, `standard`; migration 186) | From, avsändarnamn och Reply-To på varje leadsmejl (`scheduler._avsandaridentitet`). Aldrig plattformens adress (INV-AVS-001). `auto_send` kräver en avsändare härifrån. Når ingen prompt |
| Avsändaren ett mejl gick med | ingen yta att skriva: sätts när mejlet skickas. Visas som Skickat från i leadets historik | `outreach_messages.fran_adress`/`fran_namn`/`svar_till`/`leverantor_id` (migration 186) | spårbarhet: vilken adress mottagaren såg och vart svaret gick, också efter att inställningarna ändrats. `leverantor_id` visas aldrig. Når ingen prompt |
| Svarskoden per tråd | ingen yta | `outreach_threads.svarskod` (migration 186) | svarsadressen `<kod>@<svarsdomänen>` när svaren går genom Snajp. Koden är det enda som knyter ett inkommet svar till kund och tråd (`email_pipeline/svarsmottagning.py`), aldrig mejlets innehåll. Når ingen prompt |
| Tema | `/settings/tema` | cookie | bara den här webbläsaren |
| Plan och tillägg | `/settings/billing`, `/settings/addons` | `workspaces.products`, `.addons` | vilka vyer och produkter som finns |
| Spårningsnivå | — | `agent_configs.settings.trace_verbose` | om `agent_runs.step_log` bär hela prompttexten |
| Avsändaren på ett svar och trådens svarsadress | ingen yta: sätts ur mejlets avsändarrad (inkorgen) eller `POST /api/leads/svar` (`avsandare_epost`, `avsandare_namn`) | `outreach_messages.avsandare_epost`/`avsandare_namn`, `outreach_threads.svarsadress`/`svarsnamn` (migration 175) | vart Iris svar och nästa utskick i tråden går (`get_outreach_thread` → `mottagare`, `leads/svarsadress.py`), vilken adress send_guard och avregistreringslänken gäller, och att en avregistrering spärrar avsändaren (INV-SVAR-001). Visas i konversationen och som Svarade senast i leadets panel. Leadets kontakt ändras aldrig. Når ingen prompt |
| Svarets Message-ID | ingen yta: sätts ur inkorgens mejl (`provider_message_id`, bara formen `<...@...>`) | `outreach_messages.rfc_message_id` (migration 178) | In-Reply-To och References på Iris svar och mötets bekräftelse i samma tråd (`scheduler.tradningsheaders`), så att de hamnar i prospektets tråd. Nollas med avsändaren vid radering. Når ingen prompt |
| Mötet som post och förhandlingen om tid | tråden i Konversationer (mötet som kort, etiketten Tid förhandlas), leadets panel under status, Samtal och stegbytet Möte bokat (frivillig tid) | `lead_moten`, `lead_mote_tider` och `outreach_messages.mote_data` (migration 179) | att Möte bokat betyder en bekräftad tid (`leads/moten.py`, INV-MOTE-002), talet Möten bokade, mötets bekräftelse med kalenderfil och notisen Bokat möte. Deltagaren är trådens svarsadress eller kontakt (del A), aldrig en adress modellen läst ut. Kaskaderar med prospektet. Tiderna och prospektets ordagranna uttryck når klassningens prompt som en del av svaret, inget annat |
| Kalenderkopplingen | Inställningar › Kalender (gäller bara den inloggade) | `kalenderkopplingar` (migration 181): kund, användare, leverantör, kontots adress (`konto_epost`), behörigheter, nycklarna krypterade med INTEGRATION_NYCKEL (`nycklar`), läge och felkod; `kalender_tillstand` (engångs, tio minuter, PKCE-verifieraren krypterad) | om Snajp får läsa användarens upptagna tider och skapa, flytta och ställa in Snajps egna möten i kalendern (`snajp-support/app/kalender/`). Per **användare**. Upptagen tid läses som intervall, aldrig ämnen, deltagare eller text; inget ur kalendern når en prompt eller en språkmodell. Raderas vid Koppla från (Google återkallas först), med användaren (`on delete cascade` från `auth.users`) och när användaren inte längre hör till kunden. Synkas aldrig till development |
| Mötets händelse i kalendern | ingen egen yta: mötet i tråden och i Kalender | `lead_moten.extern_leverantor`, `extern_id`, `vard_user_id`, `plats` (länken till Teams eller Meet) och `kalender_utskick` (migration 182) | vilken händelse i värdens kalender mötet är, och sändkön för inbjudan, flytt och avbokning (`kalender/utskick.py`, INV-MOTE-001). Kaskaderar med mötet och prospektet |
| Mötesinställningar | Inställningar › Målgrupp och automation › Överlämning: `PUT /api/leads/config` (`moten`) | `agent_configs.settings.moten` (leads) | vem som håller mötena (`vard_user_id`, del F: annars ägaren; mötet skapas i den personens kalender), tidszon, mötets längd, mötestider (dagar, från, till) och förvald form för Iris tidsförslag och kodens tolk av tidsuttryck (`leads/moten.py:normalisera`). Standard Europe/Stockholm, 30 minuter, vardagar 9–16. Når ingen prompt utom som datum och tidszon i klassningen |
| Felrapport (plattformsärende) | Hjälprutan · `/admin`, Kunder › Fel & eskaleringar › Felrapporter (Snajps svar och läge) | `plattformsarenden` och `plattformsarende_handelser` (migration 156), utan `tenant_id` | ett ärende med nummer och förlopp som finns kvar efter omladdning. Rapportör, arbetsyta, vy och roll sätts av Next-servern ur sessionen, aldrig ur kroppen. Lägesbilden `lage` (migration 180) bär bara uppräkningar och sant eller falskt: paket, tillägg, roll, testkonto, vy, språk, sidans val och sorten på en öppen panel, aldrig ett id eller namn. Samma lägesbild går i hjälpens chatt till hjälpagentens prompt som rader ur fasta tabeller (`snajp_hjalp.lageblock`) och lagras inte där utöver körningens steglogg. Nås bara utan tenantkontext, under hjälpens nyckel eller master-nyckeln (INV-HJALP-001, INV-HJALP-002); `synlig_for_kund` skiljer kundens förlopp från Snajps anteckningar. Når ingen kunds prompt |
| Kodande agentens varv | `/admin`, Kunder › Fel & eskaleringar › Felrapporter (spåret och Stoppa); kunden ser bara stegen i Hjälp och fel › Mina ärenden | `ka_varv` (migration 183) och `plattformsarenden.kalla` | ett varv per försök: läge, gren, ändringsbegäran, version, grindens och granskarens utslag, nycklar till bilder i Snajps lagring, förhandsvisningens adress, kostnad och eskaleringskod. `underlag` är modellstegets tvättade underlag (steg, väntat, faktiskt, kategori, sidans namn ur den fasta tabellen och lägesbilden) efter kodens kontroll av adresser, nummer och namn; det kan ändå bära rester av kundens text och raderas med ärendet (`on delete cascade`, `scripts/gdpr_radera.py` KASKAD). `kalla` är kund eller system; dirigenten tar bara kund. Samma radskydd som plattformsärendena. Når ingen kunds prompt; underlaget når den kodande agenten först när dirigenten är påslagen (`KA_PA`, av) |

---

## Hur du kontrollerar att ett fält faktiskt når fram

```bash
python scripts/verifiera_instruktioner.py
```

Fyller varje fält med en unik markör, kör en riktig agentkörning och rapporterar
vilken position varje markör hamnade i. `--skarp` lägger till ett riktigt
modellanrop och kontrollerar att modellen faktiskt lydde instruktionen.

I efterhand: `agent_runs.step_log` bär `global_chars`, `kund_chars`,
`overlay_chars` och `instruktionshash` per steg — noll tecken betyder att lagret
var tomt, inte att det gick fel. `pack_version` bär samma hash, så två körningar
med olika regler aldrig ser ut att ha samma version (INV-AUDIT-001).

---

## Vad som var trasigt före 2026-08-24

Kartan hade tre osanningar, och alla tre visade sig som "jag ändrar något och
ingenting händer":

1. `agent_configs.instructions_md` och `.tone` fanns sedan migration 010. Ingen
   kodväg läste dem, ingen yta skrev dem.
2. Affärskontexten lästes **bara** av leads-agenten. En supportkund kunde
   beskriva hela sin verksamhet utan att ett enda supportsvar visste om det.
3. Vektorsökningen i kunskapsbasen hade ingen fallback till fulltext när den kom
   tom tillbaka. Tom träfflista är ett hårt eskaleringsvillkor, så en
   retrievalmiss blev ett ärende hos en människa i stället för ett sämre svar.

Och en fjärde, som inte är en kartfråga men som gör hela kartan overksam medan
den gäller: **når ingen LLM-provider fram kör tjänsten sin deterministiska
regelmotor**, och då spelar det ingen roll vad som står i något fält.
`GET /health/ready` svarar `"mode": "simulation"` när det är läget. Kontrollera
den först.
