# Underlag 3: fem fel från Antons genomgång 2026-12-03

Datum: 2026-12-04
Underlaget är skrivet genom att läsa koden i grenen `crm-arbete-anton` (samma commit som `origin/development`, 640f1cae) och jämföra med `origin/main` (5da8eecd, 2026-12-01). Ingen kod är ändrad, ingen server startad och inget mätt.

## Sammanfattning

Fyra av de fem felen sitter i backenden och finns likadant i `main` i dag, så de hindrar inte mergen av det nya gränssnittet men behöver egna beslut. Det femte, den tomma vyn under laddning, sitter bara i det nya gränssnittet. Supportsvaret blev svenskt för att mejlvägen aldrig läser kundens språk: chatten har en språkregel, men mejlets utkast skrivs med ett absolut krav på svenska och kläs i en svensk hälsning och signatur. Skriv om-knapparna saknar beskrivning för att det nya gränssnittet aldrig fick några: Support visar samma generiska mening på alla tre, och Leads knappar har inget tips alls, fast backenden har en tydlig instruktion per knapp som går att beskriva sanningsenligt. Mejlet om provperioden eskalerades inte för att varken regler, fack eller prompt känner till ett mejl om kundens eget konto hos en leverantör; dessutom skickar mejlvägen ingen notis alls när den eskalerar, och notisinställningen "eskalering" läses inte av någon kod. Agenten svarade på Snajps eget utskick eftersom provperiodspåminnelsen saknar den header som annars stoppar automatiska mejl. Kontaktpersonen uppdaterades inte för att avsändaren av ett leadsvar aldrig sparas: svaret kopplas till leadet på domänen, men bara texten följer med, och nästa utkast går till den ursprungliga kontakten. Den tomma vyn är inte ett läge utan skelett: skeletten ritas, men med de färger Snajps tema ger dem är de nästan osynliga den första sekunden och svaga därefter, i alla vyer som använder dem.

---

## 1. Språket i supportsvaret

### Grundorsak

Mejlvägen och chattvägen avgör språket på olika sätt, och mejlvägen avgör det inte alls.

- **Chatten** har en språkregel. `snajp-support/app/agent/support_agent.py:1474–1480` räknar ut `svar_sprak` med `support_regler.svarsprak(...)` och `signal_med_ordkontroll(...)`, och standardvalet i kundens inställningar är `"sprak": "kundens"` (`support_regler.py:134`). Svenska och engelska är tillåtna (`svarsprak`, rad 138–162).
- **Mejlet** går en annan väg: `email_pipeline/processor.py:_triage_email` → `agent/triage.py:triage_email_llm`. Där finns ingen språkbedömning. Uppgiften till modellen bär i stället textkvalitetens språkkrav (`triage.py:65` och `116–120`), som är absoluta och svenska:

  > `textkvalitet.py:47–50`: "SPRÅKKRAV (absoluta): Korrekt, naturlig och professionell svenska … Blanda aldrig in engelska i en svensk text."

- Grundprompten (`agent-core/prompts/support-systemprompt.md:195`) säger visserligen "Svara på samma språk som kunden skriver på, om det finns i `{{TILLÅTNA_SPRÅK}}`", och för mejlvägen fylls platshållaren med standardinställningarna ("svenska och engelska. Svarsspråket för ärendet anges i uppgiften när det inte är svenska", `support_systemprompt.py:134–139`). Men uppgiften anger aldrig något språk, och kundens egna inställningar läses inte på mejlvägen (`rendera` anropas utan `installningar`, `triage.py`, så `support_regler.STANDARD` gäller oavsett vad kunden valt).
- Efter modellen klär processorn utkastet i svensk form: `_GREETING = "Hej{name}!\n\n"` (`processor.py:30`), en signatur med "Vänliga hälsningar," (`_wrap_reply`, rad 77–104), textkvalitetens kontroll med `sprak="sv"` som standard (`sakra_utgaende_text`, rad 787–790) och AI-upplysningen på svenska (rad 830). Koden säger det rakt ut:

  > `processor.py:824–825`: "Svenska, för mejlvägen skriver alltid svenska (textkvalitet.SPRAKREGLER, hälsningen och signaturen)."

- Tillägget "Engelsk agent" (`lib/addons.ts:76–79`, nyckeln `multilang`) styr ingenting i backenden. Nyckeln förekommer bara i `lib/addons.ts` och i förhandsvisningens exempeldata. Det är alltså inte en avsiktlig spärr bakom ett tillägg som slog till här, utan en mejlväg som aldrig fick chattens språkregel.

Det är en avsiktlig begränsning i den meningen att kommentaren säger att mejlvägen alltid skriver svenska, men den krockar både med grundpromptens egen regel och med att kundens val "kundens språk" redan är standard i chatten. Mejlet från Allshares var dessutom en säljkontakt, inte ett supportärende; att det alls fick ett supportutkast beror på att inkorgens klassning med Jev är avstängd som standard (`klassning.py`, `INKORG_JEV=off`), så att allt som inte fälls av kodreglerna blir support.

### Finns det i main?

Ja. `triage.py` (rad 65, 116, 120), `_GREETING` och kommentaren om att mejlvägen alltid skriver svenska står likadant i `origin/main`. Felet hindrar inte mergen.

### Vad en rättning rör

- `snajp-support/app/agent/triage.py`: språkregeln i uppgiften måste följa svarsspråket i stället för `SPRAKREGLER` rakt av. `textkvalitet.SPRAKREGLER` används i dag bara här och bör få en engelsk motsvarighet eller en parameter.
- `snajp-support/app/email_pipeline/processor.py`: räkna ut svarsspråket med samma funktioner som chatten (`support_regler.signal_med_ordkontroll` och `svarsprak`, på ämne och brödtext), läsa kundens inställningar (`support_regler.normalisera`) och låta hälsningen, signaturen, `sakra_utgaende_text(..., sprak=...)`, `med_ai_upplysning(..., sprak)` och de fasta texterna (`_NO_MATCH_BODY`, `_ESCALATION_BODY`) följa det.
- `support_systemprompt.rendera` för mejlvägen ska få kundens inställningar, så att `{{TILLÅTNA_SPRÅK}}` stämmer med kundens val "alltid svenska".
- Kunskapsbasen är svensk: chatten söker med en svensk fråga även när kunden skriver engelska (testet `test_kunskapsbasen_soks_pa_svenska_nar_kunden_skriver_engelska`). Mejlvägen behöver samma eftertanke, annars sjunker träffarna för engelska mejl.
- Regler som måste hålla: faktagrinden på mejlvägen (`support_faktagrind`, INV-GROUND-002), AI-upplysningen på autosvar (INV-AI-001), maskeringen av personnummer, och att kundens val "alltid svenska" går före allt (som `svarsprak` redan gör).

### Frågor till ägaren

1. Ska mejlsvaret följa kundens språk (svenska eller engelska) på samma sätt som chatten, med kundens inställning "alltid svenska" som spärr?
2. Ska tillägget "Engelsk agent" betyda något i koden (till exempel att engelska bara tillåts med tillägget), eller är det bara en rad i paketlistan? I dag gäller engelska i chatten för alla kunder utan tillägget.
3. Ska en säljkontakt som Allshares över huvud taget få ett supportutkast, eller ska den klassas som "inte relaterat" (vilket i praktiken kräver att Jev slås på i inkorgen)?

### Verifiering

- `snajp-support/tests/agent/test_support_sprak.py` täcker chattens regel; motsvarande fall för mejlvägen kan läggas till där eller i `snajp-support/tests/test_email_pipeline.py` (engelskt mejl → engelskt utkast med engelsk hälsning och signatur; "alltid svenska" → svenskt).
- Evalsviten `snajp-support/evals/support_livrustning.json` har engelska fall (`frakt-engelska`, `human-request-english`) men körs mot chatten; ett mejlfall saknas.

---

## 2. Skriv om-alternativen saknar beskrivning

### Grundorsak

Det nya gränssnittet har aldrig fått en beskrivning per alternativ.

- **Support** (Ärende): knapparna kommer från `RIKTNINGAR` i `lib/crm/arenden.ts:377–381` (Förbättra, Kortare, Mer personlig) och ritas i `components/crm/app/iris/Utkastredigerare.tsx:750–760`, där alla får samma tips:

  > `tooltip={skriv.skal ?? text({ sv: "Skriver om texten i rutan. Inget skickas förrän du godkänner.", … })}`

- **Leads** (utkasten och konversationerna): knapparna kommer från `STUDIOVAL` i `lib/crm/iris/utkast.ts:151–160` och ritas i `Utkastredigerare.tsx:672–683`. De får bara `{...lasning}`, och `lasning` (rad 495) sätter `tooltip: skriv.skal ?? undefined`, alltså ett tips bara när knappen är spärrad. Ovanför knapparna står en gemensam mening (rad 667) om vilka som skrivs in direkt.

Datatyperna saknar ett fält för beskrivningen (`{ v, namn }` i båda listorna), så det finns ingenstans att skriva den.

### Vad varje knapp gör på riktigt

**Leads** anropar `POST /api/email-studio` (Next, `app/api/email-studio/route.ts`). Varje knapp skickar `action`, och instruktionen till modellen står i `ACTION_INSTRUCTIONS` (rad 372–397). Kortare, Förbättra, Personalisera, Ny vinkel och Översätt skriver in resultatet direkt i rutan och går att ångra (`DIREKTA` i `lib/crm/iris/utkast.ts:163`, `korStudio` i `Utkastredigerare.tsx:381–399`); de andra tre visas bredvid och du väljer. Inget sparas och inget skickas.

| Knapp | Instruktionen till modellen (kort citat) | Förslag på beskrivning |
|---|---|---|
| Kortare (`shorter`) | "Gör mejlet kortare och mer slagkraftigt, så kort det går. Behåll kärnsignal och CTA." | Kortar mejlet så mycket det går men behåller det du såg hos bolaget och frågan på slutet. |
| Förbättra (`improve`) | "Optimera ämnesrad, öppning, CTA och språk." | Skärper ämnesraden, inledningen, frågan på slutet och språket, och säger vad som ändrades. |
| Personalisera (`personalize`) | "Väv in 1–2 specifika, icke-uppenbara detaljer från signalen/kontexten …" | Väver in en eller två konkreta detaljer om bolaget och knyter dem till något de rimligen behöver nu. |
| Ny vinkel (`rewrite`) | "Skriv om mejlet med ny vinkel eller bättre struktur. Samma fakta." | Skriver om mejlet med en annan ingång och ordning, med samma fakta. |
| Översätt (`translate`) | "Översätt troget till det andra språket (sv <-> en) …" | Översätter mejlet mellan svenska och engelska utan att ändra innehållet. |
| A/B-varianter (`ab_variants`) | "Generera 2–3 varianter med tydligt olika vinklar …" | Visar två eller tre versioner med olika inledning och fråga, och du väljer en. |
| Uppföljning (`followup`) | "Skapa en uppföljning som adderar nytt värde …" | Föreslår ett uppföljningsmejl som tillför något nytt, och visar det bredvid. |
| Analysera (`analyze`) | "Ge betyg (1–10) och två eller tre konkreta, precisa förbättringar … behåll originaltexten" | Ger mejlet ett betyg från 1 till 10 och två eller tre förbättringar, utan att ändra texten. |

**Support** anropar `POST /api/drafts/{id}/omformulera` (`snajp-support/app/api/drafts.py:114`), som kör `omformulera_utkast` i `snajp-support/app/email_pipeline/omformulering.py`. Instruktionerna står i `LAGEN` (rad 47–66) och gemensamma regler i `_PROMPT` (rad 68 och framåt): inga nya sakuppgifter, priser, datum eller löften, behåll språket, behåll hälsning och avslutning. Resultatet ersätter texten i rutan, inget sparas.

| Knapp | Instruktionen till modellen (kort citat) | Förslag på beskrivning |
|---|---|---|
| Förbättra (`forbattra`) | "tydligare struktur, proffsigare och mer konkreta formuleringar … lägg ALDRIG till sakuppgifter" | Gör svaret tydligare och mer konkret och svarar på allt kunden frågade, utan att lägga till nya uppgifter. |
| Kortare (`kortare`) | "Korta utkastet väsentligt — sikta på ungefär halva längden." | Kortar svaret till ungefär hälften men behåller varje uppgift som besvarar kundens fråga. |
| Mer personlig (`personligare`) | "tilltala kunden med förnamn om det är känt, knyt an till kundens konkreta situation" | Gör tonen varmare, tilltalar kunden med förnamn och knyter an till kundens egna ord. |

Två saker att känna till innan texterna skrivs:

- **Översätt i Leads är oklar i koden.** Instruktionen säger "det andra språket", men samma uppgift får raden `Language: Swedish (sv-SE)` när gränssnittet är på svenska (`route.ts:591`), och systemprompten kräver svenska "om inte åtgärden är Översätt" (rad 316–320). Beskrivningen bör inte lova en riktning förrän det är prövat.
- **Kortare betyder olika saker i Leads och Support** ("så kort det går" mot "ungefär halva längden"). Beskrivningarna bör säga det, eller så ska instruktionerna göras lika.

### Finns det i main?

Ja. Dagens app (`components/email/EmailStudioEditor.tsx` och `components/snajp/Dashboard.tsx` i `origin/main`) har samma knappar utan beskrivning, och backendens instruktioner är oförändrade (`app/api/email-studio/route.ts` och `omformulering.py` skiljer sig inte mot main). Det hindrar inte mergen, men eftersom beskrivningen bara rör det nya gränssnittet är det billigt att göra före.

### Vad en rättning rör

- `lib/crm/iris/utkast.ts` (`STUDIOVAL`) och `lib/crm/arenden.ts` (`RIKTNINGAR`): ett fält `beskrivning: Localized` per val.
- `components/crm/app/iris/Utkastredigerare.tsx`: tipset per knapp, med spärrskälet (`skriv.skal`) först när knappen är spärrad, som i dag.
- Varje text på svenska och engelska (CLAUDE.md, tvåspråkighetsregeln; INV-COPY-001 i `tests/invariants/test_inv_copy_001.py` fäller svensk text utan engelskt par).
- Beskrivningen får inte lova mer än instruktionen gör. Ändras instruktionen i `ACTION_INSTRUCTIONS` eller `LAGEN` ska tipset ändras i samma commit.
- Utkastens facit (INV-LEADS-UTKAST-002, `docs/UTKASTKEDJAN-REFERENS-2026-10-16.md`) rörs inte av tipsen. Den gäller Iris egna utkast, inte Email Studio.
- Projektregeln om att titta själv: tipset ska ses i en bild, desktop och mobil (på mobil syns inget hovringstips; beskrivningen kan behöva stå som hjälptext eller nås med tryck).

### Frågor till ägaren

1. Duger förslagen ovan som text, eller ska de skrivas i en annan ton?
2. Hur ska beskrivningen nås på telefon, där det inte går att hovra?
3. Ska Översätt få ett uttryckligt målspråk (till exempel "Till engelska" och "Till svenska")?

### Verifiering

- INV-COPY-001 för tvåspråkigheten.
- Ett enhetstest i stil med `lib/crm/kvitton.test.ts` som kräver att varje post i `STUDIOVAL` och `RIKTNINGAR` har en beskrivning på båda språken.
- En bild av knapparna i förhandsvisningen under `app/forhandsvisning/crm/` (där svaren för Email Studio finns i `app/forhandsvisning/crm/svar/utkast.ts`).

---

## 3. Mejlet om provperioden borde ha eskalerats

### Grundorsak

Tre saker samverkar.

**a) Inget i kedjan känner till ett mejl om kundens eget konto hos en leverantör.**

- Mejlvägen eskalerar bara på fyra sätt (`processor.py:716–732`): triagens beslut ESKALERA, ingen träff i kunskapsbasen, en uttrycklig begäran om en människa, eller att fackets regel är `escalate`.
- Facken (`config.py:43–52`) är skrivna för kundens kunder: teknisk support, garanti, leverans, utbildning, retur, betalning, orderstatus, övrigt. Standardregeln är `draft` för alla fack, också Betalning (`config.py:219`: `DEFAULT_CATEGORY_RULES = {category: "draft" for category in CATEGORIES}`).
- Grundpromptens eskaleringsregler (`support-systemprompt.md:129–143`) handlar om en kund som skriver till företaget: "betalningsproblem, felaktiga fakturor, dubbeldebiteringar eller återkrav", juridik, GDPR med mera. En leverantör som skriver om företagets eget abonnemang, provperiod, förfallodag eller uppsägning finns inte med. Regeln "Vid tveksamhet: eskalera" finns, men modellen var inte tveksam: den läste mejlet som en prisfråga och svarade med paketpriser, vilket uppgiften till och med uppmuntrar (`triage.py`: "Frågar mejlet efter pris … strukturera svarsutkastet som ett kostnadsförslag").
- Klassningen (`email_pipeline/klassning.py`) har bara support, lead och "inte relaterat". Jevs instruktion nämner "vendor pitch, automatic notice" som inte relaterat (rad 160–165), men Jev är avstängd som standard, och "inte relaterat" göms dessutom i stället för att eskaleras.

**b) Mejlvägen skickar ingen notis när den eskalerar.**

- Chatten skickar ett prioriterat mejl till Snajp när ett ärende lämnas över (`support_agent.py:2539–2547`, `skicka_prioriterat`). Mejlvägens eskalering (`processor.py:732–779`) sätter status och loggar, men anropar ingen notis.
- `skicka_prioriterat` (`snajp-support/app/notifications/prioriterat_mejl.py`) går till Snajps egen inkorg (snajpsupport@gmail.com), inte till kunden.
- Kundens notisinställning "eskalering" (`lib/notiser.ts:12–30`, tabellen `notification_preferences`, skrivs av `lib/actions/notiser.ts`) läses inte av någon kod som skickar något. Tabellen förekommer bara i migrationen, i inställningarnas skrivväg, i kontoexporten (`lib/crm/kontokalla.ts`) och i raderingstester. Inställningen lovar alltså något som inte händer.
- I det nya gränssnittet är klockan i sidhuvudet (`components/crm/app/Notiser.tsx`) bara för Leads: olästa svar, utkast och möten.

**c) Agenten svarade på Snajps eget utskick.**

- Påminnelsen skickas av `snajp-support/app/jobs/trial_paminnare.py:88–92` med `provider.send(to=…, subject=…, body=…)`, utan headers. Ämnet är exakt "Er provperiod hos Snajp går ut imorgon" (rad 44).
- Skyddet mot automatiska mejl finns: `connectors/imap.py:58–66` (`ar_automatutskick`) känner igen `Auto-Submitted`, listheaders och `Precedence`, och klassningen gör sådana mejl till "inte relaterat" (`klassning.py:138–140`). Provmejlen sätter just den headern av det skälet (`leads/provmejl.py:22–25` och `46`). Påminnelsen gör det inte, och avsändaradressen (sändvägens standardavsändare) är inte en maskinadress som `ar_maskinavsandare` fäller.
- Det enda skyddet mot Snajps egna mejl är `ar_snajp_notis` (`processor.py:516–528`), som bara känner igen eskaleringslarmen (`[PRIORITERAT]` i ämnet och Snajps avsändarrad i texten). Det finns ingen kontroll mot Snajps egna sändadresser eller mot kundens egna kopplade brevlådor.

Observera spänningen mellan c och Antons önskan: rättas c bara med headern blir påminnelsen "inte relaterat" och göms. Anton vill att ett riktigt leverantörsmejl av den sorten ska nå en människa med notis, inte gömmas.

### Finns det i main?

Ja, allt ovan. `trial_paminnare.py`, klassningen, processorns eskalering och `DEFAULT_CATEGORY_RULES` är oförändrade mot `origin/main`. Hindrar inte mergen.

### Vad en rättning rör

- **Ett nytt utfall för leverantörs- och kontomejl.** Antingen en kodregel i `klassning.py` (ämnes- och textmönster för faktura, förfallodag, påminnelse, provperiod, uppsägning, "ert konto", betalning misslyckades) som skickar mejlet till Att hantera med hög prioritet, eller ett tillägg i grundpromptens 6.3 och i `triage.py`. En kodregel är förutsägbar och kostar ingen modell; en promptregel fångar fler formuleringar. Att hantera finns redan som status (`att_hantera`, `processor.py:539–546`).
- **Notisen.** Mejlvägens eskalering bör anropa samma `skicka_prioriterat` som chatten, och den som ska få en notis hos kunden behöver en sändväg som läser `notification_preferences`. Den vägen finns inte i dag och är ett eget bygge.
- **Egna utskick.** `trial_paminnare.py` (och andra systemmejl, till exempel felrapporter) bör bära `Auto-Submitted: auto-generated`, och klassningen kan dessutom känna igen Snajps egna sändadresser. Görs det ska påminnelsen ändå inte gömmas hos en arbetsyta som faktiskt behöver läsa den.
- Regler att hålla: grundprompten är källan för eskaleringsreglerna (agent-core), fail mot människa (ett osäkert mejl går till granskning, aldrig autosvar), prioriterade mejl bär aldrig kundens text (`prioriterat_mejl.py`, "Vad som INTE står i mejlet"), och beslut skrivs i `docs/BESLUT.md`.

### Frågor till ägaren

1. Vilka ämnen ska alltid gå till en människa när en leverantör skriver om kundens eget konto: fakturor, påminnelser, förfallodagar, provperioder, uppsägningar, misslyckade dragningar, något mer?
2. Ska de hamna i Att hantera utan utkast, eller som eskalerat ärende med utkast?
3. Vem ska få notisen: Snajp (prioriterat mejl som i chatten), kundens användare enligt inställningen "eskalering", eller båda? Den senare vägen finns inte och behöver byggas.
4. Ska Snajps egna utskick till en kund (påminnelser, felrapporter) någonsin bli ärenden i kundens inkorg?

### Verifiering

- `snajp-support/tests/email_pipeline/test_klassning.py`: fall för leverantörsmejl (faktura, provperiod) och för mejl med `Auto-Submitted`.
- `snajp-support/tests/test_email_pipeline.py`: ett eskalerat mejl ska anropa notisen (med en ersättare för `skicka_prioriterat`, som chattens tester gör).
- Grundpromptens ändring prövas med evalsviten `snajp-support/evals/support_livrustning.json` (ett fall "leverantörens faktura förfaller", förväntat ESKALERA).

---

## 4. Kontaktpersonen uppdateras inte

### Grundorsak

Avsändaren av ett leadsvar sparas aldrig, och ingen kod jämför den med leadets kontakt.

- Svaret kopplas till leadet i `klassning.py:_prospektmatch` (rad 81–95): samma adress som leadets kontakt, eller samma domän som bolagets webbplats (utom gratisdomäner). Det var domänen som gjorde att Henriks svar hittade Telecom Buddy.
- `processor.py:_hantera_lead` (rad 406–478) skickar bara brödtexten vidare: `hantera_prospektsvar(storage, tenant_id, thread_id=…, body=…, …)` (rad 446). Funktionen i `snajp-support/app/leads/svar.py:148–159` har ingen parameter för avsändaren.
- Svaret sparas av `record_inbound_reply` (`storage/postgres.py:2148–2168`) med `tenant_id, thread_id, direction, body, sent_at`, utan avsändare.
- Följden går längre än att namnet inte byts:
  - Iris svarsutkast går till trådens ursprungliga adress (`svar.py:746`, `prospect_email=thread.get("prospect_email")`), inte till den som svarade.
  - Svarar någon annan än kontakten "avregistrera mig", spärras kontaktens adress, inte avsändarens (`svar.py:364–371`, `add_suppression(email=prospect_email)`).
  - Konversationen kan inte visa vem som skrev (`leads_konversationer.py:_meddelande` saknar avsändare).
  - CRM:ets tidslinje knyter leads till en person på exakt e-postadress (`snajp-support/app/crm/tidslinje.py`, docstringen: "En person hittar sina leads på exakt e-postadress"), så Henrik som person i CRM:et ser inte tråden.
- Mejlraden i inkorgen (`emails.from_email`, `from_name`) har avsändaren, så uppgiften finns i databasen; den följer bara inte med till tråden.

### Vad reglerna säger

CLAUDE.md:s leadsregler säger inget om en ny person som dyker upp i ett svar. Det närmaste:

- Regel 10 (Iris-leads): en namngiven persons styrkta adress föredras framför bolagets allmänna adress, och aldrig en privat adress, en främmande domän eller en HR-, ekonomi- eller robotadress.
- Regel 13: en adress bolaget självt publicerar räknas som bolagets kontaktadress.
- Regel 14 (tilltal): personlig adress ger personens namn.
- Regel 1 och 6: registret och privatpersonsidor är aldrig en kontaktkälla. Ett svar är varken det ena eller det andra.
- Regel 15: för ringlistan räcker sajtens publicerade nummer, och registrets nummer kräver namngiven VD. Ett nummer i en signatur nämns inte.
- CRM:ets personregler kräver att personens källa sparas (GDPR art. 14, `crm/synk.py:60–63`, `kalla_typ`, `kalla_namn`, `insamlad_at`).

Ett svar från personens egen adress med namnet i signaturen är ett starkare belägg än något av det reglerna godtar i dag, men att byta eller lägga till kontakt på det sättet är ett nytt beslut, inte en tillämpning av en befintlig regel.

### Finns det i main?

Ja. `hantera_prospektsvar` har samma signatur i `origin/main`, och klassningen och lagringen är oförändrade. Hindrar inte mergen.

### Vad en rättning rör

- `processor.py:_hantera_lead` och `leads/svar.py:hantera_prospektsvar`: ta emot avsändarens adress och namn.
- Lagringen: en avsändarkolumn på `outreach_messages` (additiv, idempotent migration i `db/migrations/`, båda lagren `postgres.py` och `memory.py`).
- Logik för en ny person: när avsändaren skiljer sig från kontakten men delar bolagets domän, lägg till personen (och i CRM:et en person på bolaget med källa "svar på mejl"), och bestäm om leadets kontakt byts. Signaturen (namn, roll, telefon) kan tolkas, men den texten är skriven av en utomstående och ska behandlas som data (samma princip som `untrusted_content`).
- Svarsutkastets mottagare och spärren vid avregistrering ska gälla avsändaren.
- Webbplatsbedömningen får inte följa med in i en ny person eller ett nytt fält (CLAUDE.md, "Webbplatsbedömningen är hemlig").
- Kontakta inte, avregistreringar och `send_guard` ska gälla den nya adressen från första stund.

### Frågor till ägaren

1. Ska den som svarar bli leadets kontaktperson, eller läggas till som en andra person medan den ursprungliga står kvar?
2. Ska Iris svar gå till den som svarade (normalt i ett mejlsamtal) eller till den ursprungliga kontakten?
3. Räcker ett svar från personens egen adress på bolagets domän som belägg, och gäller det också en adress på gmail eller liknande?
4. Får telefonnumret i signaturen användas i ringlistan (regel 15 säger inget om det)?
5. Ska roll och nummer ur signaturen tolkas automatiskt, eller föreslås för en människa att godkänna?

### Verifiering

- `snajp-support/tests/leads/test_svar.py`: ett svar från en annan adress på samma domän ska spara avsändaren, och utkastet och spärren ska gälla rätt adress.
- `snajp-support/tests/email_pipeline/test_klassning.py` och `snajp-support/tests/test_inkorg_oppnade_mejl.py` (anropar redan `_hantera_lead`).
- `snajp-support/tests/leads/test_konversation.py` för att konversationen visar avsändaren.

---

## 5. Sidor som laddar långsamt och blir tomma

### Grundorsak

Det finns inget läge i Konversationer där varken skelett, tomläge eller innehåll ritas. Skeletten ritas, men de syns nästan inte.

- Listan visar `Tradskelett` så länge `lista` är `null` (`components/crm/app/iris/KonversationerVy.tsx:309–315`), felrutan vid fel och tomlägen annars. Den öppna tråden (`?trad=`) visar ett eget skelett medan den hämtas (`components/crm/app/iris/Konversation.tsx:192–222`), och utan vald tråd står tomläget "Välj en konversation i listan". Trådbytet nollställer tråden och visar skelettet igen (rad 129–134).
- Skeletten är verktygslådans `Skeleton` (`@astryxdesign/core`). Den vilar på opacitet 0,25 och börjar pulsera först efter en fördröjning (`node_modules/@astryxdesign/core/src/Skeleton/Skeleton.tsx:30`: `DELAY_TIME = 1000`, plus 100 ms per rad), och pulsen går mellan 0,25 och 0,925.
- Snajps tema sätter skelettfärgen till 8 procent bläck (`lib/crm/astryx/snajp.css:239`: `--color-skeleton: oklch(var(--ink) / 0.08)`). Under den första sekunden blir det alltså ungefär 2 procent bläck mot bakgrunden, vilket ser ut som en tom yta, och även på toppen av pulsen bara cirka 7 procent. Dagens app hade 5,5 procent bläck med Tailwinds puls från första stund (`SkeletonRows` i `components/ui.tsx` i main).
- Så ser exakt det Anton beskrev ut: sidhuvudet och flikarna (som inte väntar på något) står kvar, listan och tråden är "tomma" i några sekunder, och inga skelett märks.

Själva väntetiden förklaras inte av koden i vyn. Listan hämtas med ett anrop (`GET /api/leads/konversationer` via proxyn `/api/snajp-support`, `lib/crm/iris/konversation.ts:78`), tråden med ett till, och dessutom görs `/last` när tråden öppnas. Leads layout är `force-dynamic` och läser arbetsytans läge på servern vid varje navigering (`app/(app)/dashboard/leads/layout.tsx`); under tiden visas `app/(app)/loading.tsx`, som också består av samma svaga skelett. Hur lång tid backend och proxy tar är inte mätt.

### Samma mönster i fler vyer

Alla vyer jag läste har riktiga laddningslägen, men samtliga använder samma `Skeleton` och får därmed samma nästan osynliga första sekund:

- Ärenden: `Tradskelett` i `components/crm/app/kundtjanst/ArendenVy.tsx:509`, ärendets skelett i `Arende.tsx:175–181`.
- Utkast: `Tabellskelett` i `components/crm/app/iris/UtkastVy.tsx:1008–1009`, panelens skelett i `UtkastPanel.tsx:195–199`.
- Leads: `Tabellskelett` i `components/crm/app/iris/LeadsVy.tsx:1505–1506`, panelens skelett i `LeadPanel.tsx:385–414`.
- `Tabellskelett` och `Tradskelett` bor i `components/crm/app/kit.tsx` och `components/crm/app/Tradvy.tsx:178`.

### Finns det i main?

Nej, inte för kunden. Routerna `/dashboard/...` med de nya vyerna finns bara i development (`app/(app)/dashboard/leads/konversationer/page.tsx` saknas i `origin/main`); dagens app i main använder `SkeletonRows`, som syns. Det här är det enda av de fem felen som hör till det nya gränssnittet och därmed till mergen.

### Vad en rättning rör

- Den enklaste punkten är temat: `--color-skeleton` i `lib/crm/astryx/snajp.css` (och dess mörka motsvarighet, om den finns) behöver ett värde som syns på 0,25 i opacitet, eller så får CRM:ets skelett en egen klass med högre vila och ingen fördröjning. Ett tema-värde rör alla vyer på en gång.
- Alternativt skickas fördröjningen bort i `Tradskelett` och `Tabellskelett`, men fördröjningen styrs inuti verktygslådan och går inte att stänga av med en prop i dag (bara `index` för förskjutningen).
- Kontrasten ska hålla också i mörkt läge och med `prefers-contrast` (verktygslådan har redan ett läge för det).
- Projektregeln om att titta själv: skeletten ska ses i en bild på desktop och mobil, gärna med fördröjda svar i förhandsvisningen under `app/forhandsvisning/crm/`.
- Om väntetiden i sig ska kortas krävs mätning av `GET /api/leads/konversationer` och proxyn, vilket inte går att göra utan server.

### Frågor till ägaren

1. Ska skeletten synas direkt (som i dagens app), eller ska de få vänta en kort stund för att inte blinka vid snabba svar?
2. Ska väntetiden mätas i development innan något mer görs, så att det framgår om backenden också är långsam?

### Verifiering

- En bild av Konversationer, Ärenden, Utkast och Leads i förhandsvisningen med fördröjda svar, desktop och mobil, ljust och mörkt.
- Ett test på temat är möjligt (att `--color-skeleton` har en viss lägsta kontrast mot bakgrunden), men en bild är det som avgör enligt projektets regler.

---

## Inte verifierat

- Inget av felen är återskapat. Jag har inte sett mejlen, utkasten eller loggraderna från 2026-12-03; slutsatserna bygger på att koden bara tillåter den väg som beskrivs.
- Jag vet inte om Allshares-mejlet gick genom mejlvägen (`process_email`) eller genom chatten; svaret och statusen "Väntar på godkännande" pekar på mejlvägen.
- Jag vet inte från vilken adress påminnelsen om provperioden skickades i development, eller om den inkorg den hamnade i är kopplad till Snajps egen arbetsyta. Att påminnelsen saknar `Auto-Submitted` är läst i koden, inte i mejlets headers.
- Att Henriks svar hittade leadet via domänen är en slutsats: det kan också ha skett via adressen om kontakten och Henrik delar adress, men då hade kontakten redan varit rätt.
- Skelettets synlighet är räknad ur färgvärdena (8 procent bläck gånger 0,25), inte sedd i en bild. Hur lång tid hämtningarna tar är inte mätt.
- Översätt-knappens faktiska beteende med raden `Language: Swedish` är inte prövat mot modellen.
- Att `notification_preferences` inte läses av någon sändväg bygger på en sökning i `snajp-support/app`, `lib` och `app`; en sändväg i ett annat repo eller en extern tjänst har jag inte kunnat se.
