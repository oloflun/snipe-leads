# Kopplingarna i det nya gränssnittet: verifiering 2026-12-03

Antons beställning: "verifiera även alla listade kopplingar, gå så långt du kan själv och
prompta mig endast för det du absolut behöver mig för."

Gjort utan riktiga konton och utan ett enda anrop mot en riktig tjänst med kunddata eller
nycklar: listorna i koden lästes, varje koppling följdes från knappen till backenden och ut
till tjänsten, de befintliga testerna kördes och koden lästes mot tjänsternas gränssnitt så
som de är dokumenterade. Fyra fel rättades, med ett test som fäller den gamla koden. Resten
redovisas här.

**Hur tabellen ska läsas.** *Belagt med test* är det som ett test i repot visar och som kördes
i dag. *Läst i koden* är det som stämmer mot tjänstens dokumenterade gränssnitt men inte
prövas av något test. *Kräver tjänsten* är det som bara går att avgöra mot den riktiga tjänsten.

## Inventeringen

Vad gränssnittet listar, och var listan står:

| Yta | Lista i koden | Vad kunden kopplar |
|---|---|---|
| Inställningar › Inkorgar | `lib/crm/support.ts` (`inkorgar`, `LOSENORDSGUIDE`), `components/crm/app/installningar/inkorgar/KopplaInkorg.tsx` | Gmail och Google Workspace, Outlook och Microsoft 365, iCloud, annan IMAP-server (Loopia och One.com känns igen på MX) |
| Inställningar › Kanaler | `lib/crm/kanaler.ts` (`KANALER`) | WhatsApp, Messenger, Slack, Microsoft Teams |
| Inställningar › Integrationer | `lib/crm/integrationer.ts` (`Integrationstyp`) | Eget system över HTTP, MCP-server |
| Inställningar › Iris › Automation | `components/crm/app/installningar/iris/AutomationSektion.tsx` | CRM-synk ut till HubSpot eller Pipedrive (genom en integration med nyckeln `api_key`) |
| Synk | `lib/crm/api.ts` (`SYSTEMNAMN`) = `snajp-support/app/crm/adaptrar.py` (`SYSTEM`) | Eget CRM som källa in: JSON/CSV, HubSpot, Pipedrive, Lime CRM, Lime Go, Upsales, Salesforce, Twenty, SuperOffice, Dynamics 365, Fortnox, Visma eEkonomi |
| Utvecklare | `components/crm/app/UtvecklareVy.tsx`, `Webhooks.tsx` | API-nycklar till CRM-API:t, webhooks ut |
| Inloggning | `lib/auth.ts`, `lib/actions/auth.ts` | Google, Microsoft (Entra ID) |
| Kundens sajt | `public/widget.js`, `lib/tenants/` | Chattwidgeten |
| (ingen yta) | `snajp-support/app/api/sending_domains_api.py` | Egen sändningsdomän hos Resend |

Varje koppling i den vänstra kolumnen finns i backenden, och tvärtom finns varje kanal och
varje källsystem både i listan och i backenden (`ADAPTRAR`, `SYSTEM`, `STANDARD`). Två saker
finns i backenden men inte i det nya gränssnittet: sändningsdomänen och chattwidgetens
inbäddningskod (se felen nedan).

## Per koppling

| Koppling | Vad kunden gör, och anropen | Autentisering, och var hemligheten ligger | Testknapp, och vad den prövar | Belagt med test | Läst i koden | Kräver tjänsten | Fel rättade | Fel inte rättade |
|---|---|---|---|---|---|---|---|---|
| **Inkorg: Gmail, Google Workspace, iCloud, annan IMAP** | Skriver adressen (`GET /api/inbox/mailboxes/upptack`, slår upp domänen eller MX över Cloudflares DoH), klistrar in app-lösenordet, Koppla (`POST /api/inbox/mailboxes`). Hämta nya mejl: `POST /api/inbox/sync`. Koppla ur: `DELETE /api/inbox/mailboxes/{id}` | IMAP-inloggning med app-lösenord. Fernet-krypterat i `ss_mailboxes` (`INTEGRATION_NYCKEL`), aldrig i ett svar | Ingen knapp: kopplingen loggar in mot IMAP-servern innan något sparas (`prova_inloggning`), och Hämta nya mejl kör en riktig hämtning | Koppla, synka och koppla ur mot en fejkad IMAP; fel lösenord sparar ingenting; mellanslag i Googles lösenord; Gmail-lösenord med fel längd; okänd domän kräver server; MX-uppslag; isolering mellan kunder; lösenordet syns aldrig i svaret; globala IMAP-värden läcker aldrig till en kund (`tests/test_inkorgskoppling.py`, `tests/api/test_inkorgskoppling.py`, `tests/test_inbox_is_test.py`, `tests/test_mailbox_stampel.py`, `tests/test_email_pipeline.py`, `tests/test_inkorg_oppnade_mejl.py`) | Värdarna `imap.gmail.com`, `imap.mail.me.com`, `mailcluster.loopia.se`, `imap.one.com` och MX-mönstren för Google och iCloud stämmer. Länkarna i guiden (Googles app-lösenord, Apples konto) leder till rätt sidor | Att Google och Apple godtar app-lösenordet över IMAP i dag | — | `DELETE /api/inbox/mailboxes/{id}` prövar inte att id:t är ett uuid; mot Postgres blir ett felaktigt id ett 500 i stället för 404 (`snajp-support/app/api/inbox.py:351`). Inte rättat: MemoryStorage svarar 404 ändå, så inget test kan visa felet utan databas |
| **Inkorg: Outlook, Hotmail, Microsoft 365** | Samma väg som ovan, värden `outlook.office365.com` | Samma | Samma | Uppslaget av domänen och MX (`test_doman_uppslag_kanner_de_stora_leverantorerna`) | Guiden säger själv att Microsoft stängt lösenordsinloggning för många konton | Om inloggningen alls går: Microsoft har stängt grundläggande inloggning över IMAP för Exchange Online (2022) och för Outlook.com (2024). Ett app-lösenord fungerar då inte | — | Ytan lovar "Koppla er Gmail, Outlook eller iCloud" (`components/crm/app/installningar/InkorgarSektion.tsx:253`), men Outlook kommer i de flesta fall att nekas. Att rätta det kräver inloggning med OAuth (XOAUTH2) per kund, som finns för vår egen globala brevlåda (`connectors/imap.py`, `test_imap_oauth.py`) men inte för kunderna. Större än en rättning |
| **WhatsApp** | Anslut kanal: `POST /api/kanaler`, ändra `PATCH`, ta bort `DELETE`, Prova `POST /api/kanaler/{id}/prova`. Kunden klistrar in webhookadressen hos Meta | Åtkomsttoken (Bearer i rubriken, aldrig i adressen), apphemlighet för signaturen, verifieringstoken. Fernet-krypterat (`kanaler/lagring.py`), `GET /kanaler` visar bara namnen | Prova hämtar numret ur Graph (`GET /{phone_number_id}?fields=…`): prövar token och numret, inte apphemligheten eller webhooken | Tolkning, signaturen `X-Hub-Signature-256`, prenumerationens GET, hela flödet webhook till agent till svar, 24-timmarsfönstret, samma nummer två gånger, Prova (`tests/integrationer/test_kanaler.py`) | Graph `v23.0`, `/{id}/messages`, fältet `messages`, felkoderna 190, 131047, 131026 | Att Meta godtar token och att webhooken når fram | — | — |
| **Messenger** | Samma vägar som WhatsApp | Sidans åtkomsttoken, apphemlighet, verifieringstoken | Prova: `GET me?fields=id,name`, prövar att token hör till sidan | Tolkning, eko och postback, signaturen (samma fil) | `me/messages`, prenumerationen `messages` och `messaging_postbacks` | Att Meta godtar token | — | — |
| **Slack** | Samma vägar. Kunden klistrar in Request URL under Event Subscriptions | Bot-token (Bearer), Signing Secret. Fernet-krypterat | Prova: `auth.test`, prövar token och att den hör till arbetsytan (`team_id`) | Signaturen `v0` med fem minuters fönster, `url_verification`, DM och omnämnande men inte botar, fel kanal ger 404 | Rubrikerna och basen `v0:{ts}:{kropp}`, scopes och bot events i guiden stämmer | `users.info` skickas som JSON (`snajp-support/app/kanaler/slack.py:144`). Slack tar enligt sin dokumentation emot JSON bara för skrivande metoder; läsande metoder vill ha formulärkodning. Går det inte får kunden inget namn eller mejl i ärendet (felet sväljs med flit) | — | Möjligt fel ovan. Inte rättat: det går inte att visa med ett test att Slack nekar JSON, bara mot Slack |
| **Microsoft Teams** | Samma vägar. Kunden klistrar in Messaging endpoint i Azure Bot | Klienthemlighet (client credentials mot Entra), JWT från Bot Framework på varje inkommande aktivitet | Prova hämtar en token ur Entra: prövar app-id, hemlighet och tenant | JWT mot Microsofts nycklar (utfärdare, publik, `serviceurl`), serviceUrl på Microsofts domäner, tolkning. **Nytt:** nätfel mot Entra blir KanalFel och Prova svarar `ok: false`, inte 500 (`test_teams_natfel_mot_entra_blir_kanalfel`, `test_prova_teams_vid_natfel_svarar_ok_false_inte_500`) | OpenID-konfigurationen, scope `https://api.botframework.com/.default`, `/v3/conversations/{id}/activities` | Att Azure Bot och Teams levererar till webhooken | `_token` fångade bara nätvaktens fel: en tidsgräns mot `login.microsoftonline.com` blev ett 500 i Prova och ett okänt undantag i leveransen. Rättat i `snajp-support/app/kanaler/teams.py:224` | En token med okänd `kid` hämtar Microsofts nycklar på nytt vid varje anrop (`teams.py:116`); den som känner en webhookadress kan få oss att hämta dem upprepat. Litet, men inte rättat: kräver en spärr på hur ofta, ett beslut |
| **Integration: eget system över HTTP** | Lägg till system (`POST /api/integrationer`), ändra, ta bort, Prova (`POST /api/integrationer/{id}/prova`) | Nycklar som `{{hemlighet.namn}}` i rubriker eller adress, Fernet-krypterade. Nätvakten stoppar interna adresser | Prova kör en riktig förfrågan mot kundens system; skrivande metoder kräver ett uttryckligt ja | Skapa, lista, ändra, ta bort utan att läcka nycklar; ogiltig konfig ger 422; samma namn 409; provkörning med och utan skrivtillstånd; nätvakten (`tests/integrationer/test_api.py`, `test_http_verktyg.py`, `test_natvakt.py`, `test_handelser.py`, `test_uppslag.py`, `test_support_kedjan.py`); webbens logik (`lib/crm/integrationer.test.ts`) | — | Kundens eget API | — | — |
| **Integration: MCP-server** | Samma vägar; verktygen listas med `GET /api/integrationer/{id}/verktyg` | Rubrik med nyckel, Fernet-krypterad | Prova anropar ett verktyg; listan ansluter till servern | Listar verktyg och skickar nyckeln, anropar, verktygsfel, destruktiva döljs, skrivande simuleras, intern adress nås aldrig, nekad åtkomst (`test_mcp_klient.py`) | — | Kundens MCP-server | — | `GET …/verktyg` ansluter till kundens MCP-server även i testläge (`snajp-support/app/api/integrationer.py:245`). Bara läsning, och en integration kan inte skapas i testläge, men raden saknas i `docs/crm/TESTLAGE.md` § 1.3 |
| **CRM-synk ut: HubSpot** | Väljer HubSpot och en integration med nyckeln `api_key` under Iris › Automation. Varje statusbyte och anteckning speglas (`app/leads/crm_synk.py`) | Private app-token som Bearer. Fernet-krypterad i integrationen | Ingen | **Nytt** (`tests/leads/test_crm_synk.py`): sök, skapa och anteckning med HubSpots adresser, Bearer i rubriken och aldrig i adressen, associationen 190 anteckning till bolag | `/crm/v3/objects/companies/search`, `/companies`, `/notes` | Att HubSpot godtar token och scopes | — | — |
| **CRM-synk ut: Pipedrive** | Samma, med Pipedrive | API-token som `api_token` i adressen. Fernet-krypterad | Ingen | **Nytt:** sök, uppdatera och anteckning med Pipedrives adresser och fält; nyckeln står aldrig i loggen; leverantörens fel fäller aldrig kundens klick | `/v1/organizations/search` med `term` och `exact_match`, `/organizations/{id}`, `/notes` med `org_id` | Att Pipedrive godtar token | httpx loggar varje förfrågans hela adress på INFO-nivå, och rotloggaren står på INFO i drift, så Pipedrives nyckel skrevs i driftloggen vid varje synk. Rättat med ett filter som döljer nycklar i adresser (`api_token`, `key`, `access_token` med flera) i httpx-loggen (`snajp-support/app/sparning.py:140` och `:170`). Filtret döljer också Googles `?key=` (`app/leads/discovery.py:533`) | — |
| **Synk in: eget CRM som källa** (12 system) | Ny anslutning, mappning och förhandsvisning (`/api/crm/v1/connections`), körningar (`/api/crm/v1/sync/...`). Kundens eget system eller integratör skickar posterna; Snajp anropar aldrig källsystemet | CRM-API-nyckel (`X-API-Key`), se nästa rad | Förhandsvisa mappningen (`POST /connections/{id}/preview`), skriver ingenting | Mappningarna per system, körningar och felrader (`tests/crm/test_falt_och_adaptrar.py`, `test_api.py`, `test_handelser_webhooks.py`) | Listan i gränssnittet är densamma som backendens | — | — | — |
| **CRM-API: nycklar** | Utvecklare › Ny nyckel (`POST /api/crm/nycklar`), återkalla (`DELETE`) | Klartexten visas en gång; bara sha256-hashen sparas | `GET /api/crm/v1/me` | Nyckelhantering, omfång, tak, OpenAPI (`tests/crm/test_api.py`, `test_openapi_fil.py`, `test_sparr.py`) | — | — | — | Sidan visar adressen som `/api/crm/v1` utan värd (`components/crm/app/UtvecklareVy.tsx:325`). API:t svarar bara på API-tjänstens domän; på webbens domän finns ingen sådan väg (proxyn `/api/snajp-support/...` kräver inloggning). En utvecklare kan alltså inte nå API:t med det som står. Inte rättat: kräver att API:ts publika domän bestäms och görs känd för webben |
| **CRM-API: webhooks ut** | Utvecklare › Ny webhook (`POST /api/crm/v1/webhooks`), ändra, ta bort, ping (`…/test`), skicka om | Hemligheten `whsec_…` visas en gång, Fernet-krypterad. Varje leverans signeras `X-Snajp-Signature: t=…,v1=<HMAC-SHA256 över "t.kropp">` | Ping | Signerad leverans, omförsök och skicka om, avstängning efter upprepade fel, bara publika https-adresser, ping och synkens slut (`tests/crm/test_handelser_webhooks.py`) | — | Kundens mottagare | — | — |
| **Sändningsdomän (Resend)** | Ingen yta i det nya gränssnittet. Backenden: `POST /api/sending-domain`, `/verify`, och Resends webhooks till `/api/webhooks/resend/domains` och `/emails` | Plattformens Resend-nyckel; webhooks signerade enligt Svix med `RESEND_WEBHOOK_SECRET` | — | Avsändare och svarsadress med och utan verifierad domän. **Nytt:** Svix-signaturen (rätt, fel, gammal, flera signaturer, saknad hemlighet, trasig tidsstämpel) i `tests/test_sending_domains.py` | `POST /domains` med `region` och `custom_return_path`, `POST /domains/{id}/verify` | Att Resend skickar till våra webhookadresser och med vilken hemlighet | En webhook med en tidsstämpel som inte var ett tal, eller en hemlighet som inte var base64, gav ett 500 i stället för 401. Rättat i `snajp-support/app/sending_domains.py:85` | Ytan Iris › Utskick säger "Avsändardomänen ställs inte in här" utan att säga var (`components/crm/app/installningar/iris/UtskickSektion.tsx:223`), och ingen yta i appen anropar `/api/sending-domain`. Inte rättat: var domänen ska ställas in är ett beslut |
| **Inloggning med Google** | Fortsätt med Google på `/login` (och vid Skapa konto, åter till `/onboarding`) | OAuth med state och PKCE, Auth.js. `AUTH_GOOGLE_ID` och hemligheten i miljön; inga är satta i någon miljö (AUTH.md) | — | **Nytt** (`lib/auth/oauth-inloggning.test.ts`): Auth.js egen kärna med en påhittad leverantör visar att en GET till `/api/auth/signin/<leverantör>` leder till `/login?error=Configuration`, att POST leder till leverantören med state och PKCE och återanropet `…/api/auth/callback/<leverantör>`, och att åtgärden inte längre bygger GET-adressen | Återanropet `/api/auth/callback/google` ligger kvar oförändrat under `app/api/auth/[...nextauth]`, som proxyn inte rör; felsidan är `/login`, som läser `?error=` | Hela flödet med ett riktigt Google-konto | Knappen kunde aldrig fungera: åtgärden svarade med `/api/auth/signin/google`, som klienten öppnade med GET, och Auth.js 5 avvisar det. Rättat i `lib/actions/auth.ts:524`: `signIn(providerId, { redirectTo, redirect: false })`, som Auth.js själv gör med POST och som sätter state- och PKCE-kakorna | — |
| **Inloggning med Microsoft** | Fortsätt med Microsoft | Samma, `AUTH_MICROSOFT_ENTRA_ID_ID`; återanropet `/api/auth/callback/microsoft-entra-id` | — | Samma test | Samma | Hela flödet med ett riktigt Microsoft-konto | Samma fel och samma rättning | — |
| **Chattwidgeten** | Kunden lägger in `<script src="https://<vår domän>/widget.js" data-nyckel="pk_…" async></script>`. Inget i gränssnittet visar koden; Snajp lägger in kunden i `lib/tenants` och skickar koden | Ingen hemlighet: nyckeln är publik. CSP `frame-ancestors` per nyckel i `proxy.ts` och CORS på `/api/widget/<nyckel>` | — | Konfigurationen lämnar inte ut nycklar, slug eller miljövariabler (`lib/tenants/widget.test.ts`) | `widget.js` öppnar `/embed/<nyckel>` och läser `/api/widget/<nyckel>`, båda finns; proxyns matcher täcker `/embed/:path*` | Att den syns och fungerar på en riktig kundsajt | — | Kopplingen erbjuds inte i det nya gränssnittet; kunden kan inte själv hämta koden. Ett produktbeslut, inte ett fel i koden |

## Särskilda kontroller

**(a) Adresser kunden klistrar in hos en tjänst.** Kanalernas webhookadresser byggs på API-tjänstens
publika adress (`API_PUBLIK_URL`, annars `RAILWAY_PUBLIC_DOMAIN`) och pekar på
`/api/kanaler/{kanal}/{kund}/{anslutning}/webhook`, som finns. De beror inte på webbens adresser och
påverkas inte av flytten till `/dashboard`. Saknas adressen visar gränssnittet att den kommer när
anslutningen är sparad. Resends webhooks ligger på samma API-tjänst. OAuth-återanropen ligger på webben
under `/api/auth/callback/...`. Undantaget är CRM-API:ts adress på Utvecklare, som saknar värd (se tabellen).

**(b) Återanropen efter flytten.** `/api/auth/callback/google` och `/api/auth/callback/microsoft-entra-id`
är Auth.js egen väg och rörs inte av proxyn (matchern tar `/dashboard`, `/settings`, `/onboarding`, `/crm`,
`/gamla`, `/admin`, `/login`, `/auth/reset`, `/embed`). Efter återanropet går kunden till `callbackUrl`, som
`sakerNasta` begränsar till egna vägar: `/dashboard` eller `/onboarding?vag=…`, som båda finns. Ett fel går
till `/login?error=…`, som den nya inloggningen visar. Kanalerna har inga OAuth-återanrop: Slack, Meta och
Teams kopplas med nycklar som kunden klistrar in. Felet som fanns låg före återanropet: kunden kom aldrig
till leverantören (rättat).

**(c) Guiderna.** `KopplaInkorg.tsx` (adressen, app-lösenordet, koppla) följer backendens ordning: uppslaget,
inloggningen prövas innan något sparas, och servern efterfrågas bara när domänen är okänd. Kanalernas
instruktioner (`lib/crm/kanaler.ts`, `INSTRUKTION`) stämmer med adaptrarna: Metas fält och prenumerationer,
Slacks Request URL, bot events och scopes (users:read och users:read.email behövs för `users.info`), Teams
Messaging endpoint och Entra-tenanten. `IntegrationGuide.tsx` skickar det backenden prövar (namn, konfig,
bara ändrade nycklar). Inga gamla adresser under `/crm/...` eller `/settings/...` finns i texter till kunden
i det nya gränssnittet. En gammal adress finns kvar i backenden: synkens felrapporter sparas med sidan
`/crm/synk` (`snajp-support/app/crm/supportrapport.py:63`); den leds vidare till `/dashboard/synk` och är
låst av tre tester, så den lämnades.

**(d) Listat mot byggt.** Varje kanal, integrationstyp och källsystem som listas finns i backenden och
tvärtom. Det som finns i backenden men inte i gränssnittet: sändningsdomänen och widgetens kod.

**(e) Testläget.** Varje koppling som skapar, ändrar, prövar, synkar eller tar emot är spärrad
(`docs/crm/TESTLAGE.md` § 1.3 stämmer mot koden). Ta bort och koppla ur är inte spärrade, med rätta: de
minskar. Utanför tabellen i § 1.3: listan över en MCP-servers verktyg (läser, se tabellen) och
domänuppslaget för inkorgen (DNS över Cloudflare, ingen kundhemlighet). Valet av CRM-synk under Iris ›
Automation går att spara i testläge, men synken själv hoppar över (`crm_synk.py`), så inget går ut.
Radnumren i § 1.3 för inkorgen har glidit (`inbox.py:225`, `:337`, `:420` är i dag `:250`, `:362`, `:445`);
filen har ocommittade ändringar från ett annat arbete och rördes inte.

## Testerna som kördes i dag

Backenden, en pytest-process i taget från `snajp-support/`:
`tests/integrationer/test_kanaler.py` 22 (varav 2 nya), `test_api.py` 6, `test_http_verktyg.py` 21,
`test_mcp_klient.py` 8, `test_natvakt.py` 22, `test_handelser.py` 2, `test_uppslag.py` 8,
`test_support_kedjan.py` 5; `tests/api/test_inkorgskoppling.py` 4; `tests/test_inkorgskoppling.py` 10;
`tests/test_imap_oauth.py` 3; `tests/test_inbox_is_test.py` 3; `tests/test_mailbox_stampel.py` 4;
`tests/test_sender.py` 13; `tests/test_sending_domains.py` 6 (varav 4 nya); `tests/test_email_pipeline.py` 8;
`tests/test_inkorg_oppnade_mejl.py` 19; `tests/crm/test_handelser_webhooks.py` 12; `tests/crm/test_api.py` 41;
`tests/crm/test_sparr.py` 24; `tests/test_testlage.py` 84; `tests/crm/test_falt_och_adaptrar.py` 71;
`tests/crm/test_openapi_fil.py` 2; `tests/test_sparning.py` 6; `tests/leads/test_crm_synk.py` 4 (ny fil).
Alla gröna.

Webben, `node --test`: `lib/crm/kanaler.test.ts` 14, `lib/crm/integrationer.test.ts` 25,
`lib/crm/inloggning.test.ts` 17, `lib/crm/omdirigering.test.ts` 17, `lib/tenants/widget.test.ts` 12,
`lib/auth/nasta.test.ts` 3, `lib/crm/adress.test.ts` 8, `lib/crm/supportoversikt.test.ts` 6,
`lib/auth/oauth-inloggning.test.ts` 3 (ny fil). Alla gröna.

Varje nytt test som visar ett fel kördes först mot den gamla koden och föll.

## Det här behövs av Anton

- **Google-inloggning:** skapa en OAuth-klient (webbapp) i Google Cloud Console med återanropet `https://web-development-6c85.up.railway.app/api/auth/callback/google`, och lägg `AUTH_GOOGLE_ID` och `AUTH_GOOGLE_SECRET` på webbtjänsten i development (med api-key-setup-skillen). Sedan går rättningen av knappen Fortsätt med Google att pröva hela vägen.
- **Microsoft-inloggning:** registrera en app i Microsoft Entra med återanropet `https://web-development-6c85.up.railway.app/api/auth/callback/microsoft-entra-id`, och lägg `AUTH_MICROSOFT_ENTRA_ID_ID`, `AUTH_MICROSOFT_ENTRA_ID_SECRET` (och `AUTH_MICROSOFT_ENTRA_ID_ISSUER` om appen bara ska gälla en tenant) på webben i development. Sedan går Fortsätt med Microsoft att pröva.
- **CRM-API:ts adress:** bestäm vilken publik adress API:t ska ha för kunder (till exempel en egen domän på API-tjänsten i Railway, vilket kräver en DNS-post hos er domänleverantör). Sedan kan Utvecklare-sidan visa hela adressen och en nyckel provas utifrån.
- **Slack:** skapa en gratis Slack-arbetsyta för prov och en app där (api.slack.com/apps). Sedan går det att pröva Prova, webhooken och om `users.info` ger namn och mejl.
- **WhatsApp och Messenger:** en Meta-utvecklarapp med WhatsApps gratis testnummer, och en Facebook-sida du administrerar för Messenger. Sedan går Prova, webhookens verifiering och ett svar i kanalen att pröva.
- **Teams:** en Azure Bot (gratisnivån F0) med en appregistrering i Entra, och en Microsoft 365-tenant med Teams. Sedan går Prova och en riktig aktivitet med JWT att pröva.
- **HubSpot och Pipedrive:** ett gratis HubSpot-konto med en private app (läsa och skriva bolag och anteckningar) och ett Pipedrive-prov. Sedan går CRM-synken ut att pröva mot båda.
- **Resend:** bekräfta att webhookarna i Resend pekar på API-tjänstens `/api/webhooks/resend/domains` och `/api/webhooks/resend/emails`, och att `RESEND_WEBHOOK_SECRET` är satt på API-tjänsten. Sedan går domänstatusen och studsarna att pröva.
- **Inkorgar:** ett Gmail-konto med tvåstegsverifiering och ett app-lösenord, och gärna ett Outlook.com-konto. Sedan går kopplingen att pröva, och det går att se om Microsoft nekar som väntat.
- **Sändningsdomänen och widgetens kod:** beslut om de ska kunna ställas in av kunden i det nya gränssnittet, och i så fall var.
