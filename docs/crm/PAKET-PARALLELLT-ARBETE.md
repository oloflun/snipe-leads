# Paketet för parallellt arbete i Snajp CRM

Skrivet 2026-11-29 på Antons beställning, för att Sebbe (eller någon annan) ska kunna bygga en del av
CRM:ets fas 5 parallellt med Anton och få **samma resultat som om Antons egen orkestrator gjort det**.
Läs hela filen innan du startar något. Den är skriven så att en Claude-session kan följa den rad för rad.

## 0. Ändrat igen 2026-11-29 kväll: du bär hela Leads-vägen

> Starta dem direkt i den nya miljön, så allt måste vara klart, anpassa handoffen till Sebbe för detta

Kunden som onboardas 2026-11-30 startar direkt i det nya gränssnittet. Antons agentsession har slut på
veckokvoten till 2026-12-02 00:59, så **du tar hela den kritiska vägen K1 till K8** i
`docs/crm/VAXLINGEN-TILL-MAIN.md` § 0 ("Kunden som onboardas 2026-11-30"), inte bara L1 och L4. Börja
med `docs/crm/HANDOFF-2026-11-29.md` § 6. Allt annat i det här paketet gäller fortfarande: förkontrollen,
designaspekten (§ 5), bilderna med egna ögon före commit, ingen push till `development` eller `main`
(PR:er, och Antons merge), development-databasen rörs aldrig lokalt. Anton behöver svara på: utkast-PR:en
för CI (K3), testmiljön för K5 (Railway `crm` med egen Postgres föreslås) och var och en av grindarna i K4.

> **Ändrat 2026-11-29 kväll (Anton): bara Leads görs klart för skarp drift på main.** Support behöver
> bara fungera i demovyn och kommer sist. Plattformsadmin i det nya väntar (dagens `/admin` används).
> Din fas är därför Leads-vägens L1 och L4, se § 4 och `docs/crm/VAXLINGEN-TILL-MAIN.md` § 0. Står det
> något annat i `docs/crm/HANDOFF-2026-11-29.md` gäller handoffen.

---

## 1. Kraven innan NÅGOT arbete påbörjas (får inte arbetas runt)

Antons krav 2026-11-29: referenserna ska ligga på grenen på GitHub och **Astryx ska vara installerat
innan något arbete påbörjas**. Det kontrolleras mekaniskt:

```bash
python scripts/crm_forkontroll.py
```

Skriptet ska avslutas med `Alla kontroller gröna. Arbetet får börja.` Faller en enda kontroll:

- påbörja ingenting, varken läsning av beställningar, kod eller arbetsflöde,
- rätta det skriptet säger under "Gör så här",
- ändra aldrig skriptet för att få det grönt (en ändring av gränserna kräver Antons ord i `docs/BESLUT.md`),
- kör det igen.

Arbetsflödet (`docs/crm/bestallningar/crm-ui-steg.workflow.js`) låter varje byggare och rättare köra
förkontrollen först och stoppar hela följden om den faller. Kör den ändå själv före varje commit.

Vad den kontrollerar:

| # | Kontroll | Varför |
|---|---|---|
| 1 | Du står inte på `development` eller `main`, och grenen bär det här paketet | Allt CRM-arbete sker på egna grenar. `development` deployar sig själv till en miljö med en spegel av produktionens data |
| 2 | `@astryxdesign/core`, `cli` och `theme-neutral` installerade i exakt den låsta versionen (0.7.17), `npx astryx` svarar, Astryx projektskill finns (`.claude/skills/astryx-project/SKILL.md`, skriven av `npx astryx init --features agents --to skills`) | Utan rätt version ser komponenterna annorlunda ut eller saknar props. Utan skillen gissar agenten props i stället för att läsa dem |
| 3 | Designkontraktet, beställningarna, verktygslådan och alla referensbilder finns, är versionerade och finns på `origin/crm` | Formen är låst av Anton och mäts mot bilderna |
| 4 | Node 20+, Python-Playwright med Chromium, skillen `bygg-om-app-efter-forlaga` i repot | Bilderna tas med Playwright. Skillen är arbetssättet |
| 5 | Google Fonts går att nå | Utan Geist och Fraunces ritas allt i Arial och Times. En bild utan typsnitten är ingen bild av ytan |
| 6 | `node_modules/gsap` och `lenis` är riktiga mappar, ingen lokal miljöfil pekar mot Railway | Länkar ger 500 på varje sida. Development-databasen är en spegel av produktionen och får aldrig nås lokalt |

---

## 2. Abonnemang, modell och verktyg

**Samma resultat kräver samma modell och samma arbetssätt.** Det här är inte förhandlingsbart:

- **Ett eget Claude Max-abonnemang.** Pro räcker inte för Opus-byggare i den här volymen: ett steg (bygg,
  granska, rätta, bildgranskning) tar ungefär en miljon tokens och 40 minuter. Dela aldrig Antons konto:
  ni delar då också hans veckokvot, och den räcker inte ens för hans egen del (73 procent använd
  2026-11-29).
- **Claude Code** (skrivbordsappen eller CLI:t) med **Opus** som sessionens modell. Byggare, granskare och
  rättare körs på Opus (arbetsflödet sätter `model: 'opus'`). Ingen agent i något led får lämna arbete
  till Sonnet eller Haiku. Kontrollera i arbetsflödets journal vilken modell som faktiskt gjorde jobbet.
- **Arbetsflöden med flera agenter** måste vara tillåtna i sessionen (säg det uttryckligen till Claude:
  "kör arbetsflödet", annars startar det inte).
- **Maskinen:** git, Node 22 LTS (20 eller senare), Python 3.11 eller senare, minst 8 GB ledigt minne
  för en `next dev` och en webbläsare samtidigt, och 10 GB ledigt på disken där `.next` hamnar.
- **Åtkomst:** läsrätt och skrivrätt till `oloflun/snipe-leads` på GitHub (din egen gren och PR mot `crm`).
  **Inga hemligheter behövs.** Förhandsvisningen svarar på alla anrop i webbläsaren. Be aldrig om
  `.env.deploy`, Railway-token eller databasadresser, och lägg aldrig in några.

---

## 3. Uppsättningen, steg för steg

```bash
git clone https://github.com/oloflun/snipe-leads.git snajp-crm
cd snajp-crm
git fetch origin crm
git switch -c crm-sebbe origin/crm        # din egen gren, alltid från origin/crm
npm ci                                     # exakt de låsta versionerna, aldrig npm install
python -m pip install pytest playwright
python -m pip install -r snajp-support/requirements.txt
python -m playwright install chromium
python scripts/crm_forkontroll.py          # ska bli grön innan något annat
```

Skulle Astryx projektskill saknas eller vara för fel version (förkontrollen säger det):

```bash
npx astryx init --features agents --to skills
```

Den skriver `.claude/skills/astryx-project/SKILL.md`, `.agents/skills/astryx-project/SKILL.md` och
`astryx.config.mjs`. Committa dem. Kör aldrig `astryx init` utan `--to skills` (standardläget skriver i
`AGENTS.md`, som inte ska röras), och aldrig `astryx upgrade`, `swizzle` eller `theme`.

Valfritt men bra: Astryx plugin för Claude Code på användarnivå (`claude plugin marketplace add meta/astryx`
och `claude plugin install astryx@astryx`). Projektskillen går före pluginet.

Starta förhandsvisningen (ingen inloggning, ingen databas):

```bash
NODE_OPTIONS=--max-old-space-size=3072 npx next dev -p 3111
# öppna http://localhost:3111/forhandsvisning/crm
```

Lägen i förhandsvisningen: `?roll=lasare` (läsroll), `?besok=1` (kundbesök), `?produkter=leads` (utan
Support), cookien `snajp.tema=morkt` (mörkt läge). Den levande versionen av grenen `crm` finns på
`https://crm-web-crm-f9e3c48e.up.railway.app/forhandsvisning/crm` (ingen databas, inga nycklar).

---

## 4. Omfattningen: din fas (provisorisk, se handoffen)

Det som återstår av appen står i `docs/crm/STATUS-MIGRERING.md` § Fas 5. **Byggarna går efter
beställningarnas numrering**, som från 5.14 skiljer sig från statusens tabell (tabellen "Beställningarna"
i samma avsnitt visar hur de hänger ihop). Antons sida bygger i ordning beställningarna 5.1
(Inställningsskalet), 5.19 (läsroll och kundbesök i de äldre vyerna) och 5.2 till 5.6 (resten av
Inställningar).

**Din fas (Antons prioritering 2026-11-29): Leads skarpt på main, delarna L1 och L4.** De är valda för att
de inte rör samma filer som Antons sida, som bygger L2 (växlingens kod, beställning 6.1) samtidigt.

| Del | Vad | Var |
|---|---|---|
| L1 | Kontots sektioner i Inställningar för en Leads-kund: Team, Plan och fakturering, Tillägg, Notiser, Tema, Dataskydd. **Inte Kvitton.** | Beställning `ui-steg-5-5.md`, utom Kvitton. Bilder `55-*` |
| L4 | Backendens grindar som rör Leads-kunden, **först när Anton sagt ja till var och en**: demolänkens data bara för plattformsadmin (SEC-08), webbpoolens fält och `webbpool_startad` (SEC-02 till SEC-04), spärr i proxyn för utskick under kundbesök (SEC-10), CRM-API:t stängt för kunder utan tillägget (SEC-15, REL-23) | `docs/crm/vaxling/PUNKTERNA.md`, punkternas åtgärd. Varje grind med test i `snajp-support/tests/` eller `tests/invariants/` |

Ordningen: L1 först (den kräver inget beslut). L4 en punkt i taget när Anton sagt ja.

**L4 är ett undantag från "rör aldrig backend"** i § 4 och i `ui-gemensamt.md`: bara de filer punkten pekar
ut, additivt, med test, och utan att dagens app beter sig annorlunda för den som får se fälten.

Det som tidigare var din fas (Plattformsadmin, 5.14 till 5.16) har prioriteten *senare*.

**Filerna du äger:** för L1 de nya sektionskomponenterna under `components/crm/app/installningar/`
(Team, Plan, Tillägg, Notiser, Tema, Dataskydd) och deras svar i `app/forhandsvisning/crm/svar/`, bilderna
`docs/crm/bilder/fas5/55-*`; för L4 de backendfiler varje punkt pekar ut; och `docs/crm/parallellt/STATUS-SEBBE.md`.

**Delade filer** (Antons sida rör dem också): `components/crm/app/kit.tsx`, `lib/crm/navigering.ts`,
`app/forhandsvisning/crm/Forhandsvisning.tsx`, `components/crm/app/CrmRam.tsx`, `crm.css`,
`crm-vyer.css`, `lib/i18n.tsx`. Regler:

- Ändra dem bara när steget inte går att bygga utan det, och då i en **egen liten commit** som bara rör
  den delade filen, med meddelandet `chore(crm): delad <fil> för steg <nr>`.
- Lägg till, ta aldrig bort och byt aldrig namn på något som redan finns där.
- `Forhandsvisning.tsx` får EN ny rad i `fangaAnrop` per svarsfil. Svaren ligger i egna filer.
- Antons sida bygger beställning 6.1 samtidigt, och den rör `CrmRam.tsx`, `lib/crm/navigering.ts`,
  `lib/crm/installningar.ts` och `app/crm/layout.tsx`. Rör dem inte; behöver L1 en ändring där, gör den
  efter att du slagit ihop `origin/crm`.

**Det du aldrig rör:** dagens app (`components/leads/`, `components/snajp/`, `components/settings/`,
`components/admin/`, `app/dashboard/`, `app/settings/`, `app/admin/`, `lib/leads/`, `lib/data/`), backend
(`snajp-support/`), `db/`, `AGENTS.md`, `CLAUDE.md`, `docs/crm/DESIGN-CRM.md`,
`docs/crm/MIGRERING-FUNKTIONSLISTA.md`, `docs/crm/STATUS-MIGRERING.md`, `docs/BESLUT.md`.
De fyra sista skriver Antons orkestrator när din gren slås ihop (se § 7).

---

## 5. Designaspekten (det viktigaste i hela paketet)

Det här är det som avgör om resultatet blir "samma som om vi gjort det". Kod som fungerar men ser
annorlunda ut är fel, även om den är hel och läsbar. Version 1 av CRM:et var hel och läsbar och föll ändå.

### 5.1 Vad Anton har sagt, ordagrant

Domen över version 1 (2026-11-26), som formade allt:

> De senaste skärmbilderna ser väldigt generiska ut, lika och nästan sämre än den nuvarande dashboarden,
> inte i närheten av den polerade UI:n hos riktiga Twenty, och inga tydliga element hämtade från Astryx.
> [...] Jag förväntar mig en blandning av det polerade, Apple-inspirerade utseendet hos Twenty, blandat
> med mer moderna, lekfulla influenser och element från Astryx för lite större och rundade element samt
> mer lekfulla dashboards, kombinerat med enbart färgpaletten och serif-rubrikerna från Snajp, och satt
> ihop med designreglerna från vårt designsystem.

Godkännandet av version 2 (2026-11-26):

> Perfekt, utseendet och gränssnittet var precis det jag föreställde mig. Lås in precis alla delar av det
> som framtida referens att bygga utifrån.

Målet för fas 4 och 5 (2026-11-28):

> var noga med att inte avvika från den nuvarande designen och använda samma tillvägagångssätt för nya
> sidor och komponenter- Twenty- struktur, med Snajps färger och komponenter från Astryx

Och 2026-11-29: den nuvarande översikten är också godkänd (`docs/crm/bilder/referens/oversikter/`).

### 5.2 Formeln: vem bestämmer vad

| Källa | Bestämmer | Bestämmer INTE |
|---|---|---|
| **Twenty** (`docs/crm/bilder/twenty/`, `docs/crm/underlag/twenty-*.md`, `twenty-finish.md`) | Strukturen: lista med sidhuvud och vyrad, posten i en panel från höger, vyer och filter, tomlägen med väg vidare, tät men luftig tabell, finishen (mått i `twenty-finish.md`) | Färger, typsnitt, ikoner |
| **Astryx** (`npx astryx component <Namn>`, `docs/crm/underlag/astryx-kokbok.md`) | Komponenterna och deras props: knappar, menyer, dialoger, tabell, piller, kort, kommandopalett, större rundade kontroller | Färgerna (de kommer ur Snajps tema), sidornas form (den kommer ur DESIGN-CRM.md) |
| **Snajp** (`app/globals.css`, `lib/crm/astryx/snajpTema.ts`, `DESIGN.md`) | Hela paletten (bläck, papper, ockra, mossa, fara, diagrammens toner), Fraunces i sidrubriken, designreglerna (inga kickers, inga versaler som etikett, inga tankstreck, ingen kursiv rubrik, 4,5:1, 44 px tryckytor, tvåspråkigt) | Strukturen |
| **CRM-kontraktet** (`docs/crm/DESIGN-CRM.md`, `components/crm/app/kit.tsx`, `Sida.tsx`, `CrmRam.tsx`, `crm.css`, `crm-vyer.css`) | Hur allt ovan sitter ihop. **Låst av Anton.** Går före allt annat, också före Astryx projektskill | |

Astryx projektskill har egna allmänna regler (inga `div`, starta varje sida ur `astryx template`, teman i
temaeditorn). **De gäller inte här.** Använd skillen och CLI:t för att veta vilken komponent och vilka
props. DESIGN-CRM.md och verktygslådan säger hur det ska se ut.

### 5.3 Läsordningen före första raden kod

1. `docs/crm/DESIGN-CRM.md`, hela, inklusive tabellen över vad som är låst och avsnitten "inte sett av
   Anton än" (de är byggda och används, men nya mönster där får inte spridas utan att du ser dem i bild).
2. `docs/crm/bilder/referens/README.md` och sedan bilderna själva: `oversikter/`, `v2/slut-*`,
   `docs/crm/bilder/app/`, `genomgang1/`, och `fas4/` för de vyer som liknar ditt steg.
3. `docs/crm/bestallningar/ui-gemensamt.md`, hela (uppdrag, gränser, form, regler, förhandsvisning,
   kontroller, bilder, lärdomar).
4. Verktygslådan och mönstervyerna, hela filerna: `kit.tsx`, `Sida.tsx`, `CrmRam.tsx`, `oversiktdelar.tsx`,
   `diagram.tsx`, `BolagVy.tsx`, `BolagPanel.tsx`, `BolagFormular.tsx`, `SparrarVy.tsx`, `UppgiftPanel.tsx`,
   `OversiktVy.tsx`, `iris/IrisOversiktVy.tsx`, `iris/KampanjerVy.tsx`, `crm.css`, `crm-vyer.css`.
5. Din stegbeställning, funktionslistans rader och läsarens underlag för samma ID:n.
6. Dagens komponent för samma sak: facit för BETEENDET, aldrig för formen.

### 5.4 Så ser du med egna ögon (orkestratören gör det, aldrig bara byggaren)

Efter varje steg tar orkestratorn (din huvudsession, inte en subagent) bilder och LÄSER dem:

- 1440×900 ljust, 1440×900 mörkt, 390×844 ljust. Varje vy, panel, dialog, tomläge och fel.
- Läsroll (`?roll=lasare`) och kundbesök (`?besok=1`) för varje ny vy.
- `await document.fonts.ready`, och skriptet avbryter om Geist och Fraunces inte är laddade.
- Bladet rullar inuti sig självt: rulla bladet och ta en bild per skärm.
- `chromium.launch(ignore_default_args=["--hide-scrollbars"])` där rullningslisten spelar roll.

Lägg varje bild bredvid närmaste referens i samma storlek och svara på frågorna. Ett "nej" ska rättas
innan commit:

1. Skulle den här vyn kunna ligga bredvid `v2/slut-bolag-1440.png` och `oversikter/leads-oversikt-1440-1.png`
   utan att man ser att den byggts av någon annan? Samma sidhuvud (objektikon, Fraunces-rubrik, antal),
   samma vyrad, samma tabellhuvud med ikoner, samma radhöjd, samma piller och chips, samma kort med 16 px
   radie, samma luft?
2. Kommer varje färg ur en token? Finns det en enda hex, `rgb()` eller egen `oklch()`?
3. Är det Astryx-komponenter (Button, DropdownMenu, Dialog, Badge/Token, Table) eller hemgjorda?
4. Ryms vyraden på en rad i 1440? Ryms tabellen i bladet (`scrollWidth` lika med förälderns `clientWidth`,
   1165 px i 1440)? Visar någon cell "…" medan en annan kolumn har tomrum? (Mät, och läs bilden: en
   tidsstämpel med ellips syns bara i bilden.)
5. Står besluten (Spara, Godkänn) i panelens fot, synliga utan att rulla?
6. Är något nytt lagt OVANPÅ (en egen ruta, en ny rad tal) i stället för in i den befintliga ytan?
   Två tal som säger nästan samma sak på samma sida är tecknet.
7. Mörkt läge: läses allt, är sidofältet marinblått, har inget blivit vitt på vitt?
8. 390: ingen vågrät rullning, tabellen blir rader, inget kapas, tryckytor 44 px?
9. Svenska och engelska: byt språk och ta en bild till. Ryms den engelska texten?
10. Leder varje länk dit dess etikett säger? (Anton hittade 2026-11-29 att "Svar" ledde till Utkast och
    "Möten" till Leads: klicka på varje kort och länk i din vy.)

### 5.5 Det Anton har underkänt eller rättat (gör aldrig om det)

- Generiskt, platt, "00-tals-CRM": mörk rail som ljusnar i mörkt läge, naken tabell, ingen Astryx-form.
- Interna agentnamn i texten (Jev heter Förbedömning; Iris får heta Iris).
- Detaljer som öppnas genom att lämna vyn i stället för i en panel i samma vy.
- En popover från sidofältet som är bredare än sidofältet (232 px).
- Diagramtips som hamnar under diagrammets egen text.
- Tavlor och breda ytor som inte går att röra i sidled med hjul, drag och pilar.
- Att något godkänt togs bort för att lösa något annat (synkkortet och översiktens paneler, 2026-11-28).
  **En rättning tar aldrig bort något godkänt.**
- Bilder tagna utan typsnitten (alla 23 bilder i första omgången 2026-11-28).
- Länkar som leder fel (2026-11-29).

### 5.6 Mätbara krav (gäller varje vy)

- Tabellens `scrollWidth` = förälderns `clientWidth` i 1440. Namnkolumnen proportionell, kolumner med
  känt innehåll fast bredd som rymmer det längsta värdet på båda språken.
- Ingen vågrät rullning av sidan i 390.
- Text minst 4,5:1 mot sin bakgrund, i båda lägena. Tooltip i sidofältet uttryckligen ljus på mörkt.
- En popover från sidofältet högst 232 px bred.
- Tryckytor minst 44 px på telefon, fält 16 px text på pekskärm.
- Invarianterna gröna (`python -m pytest tests/invariants -q -p no:cacheprovider`), avgränsad typkontroll
  med noll fel (se `ui-gemensamt.md` § Kontroller).

---

## 6. Arbetssättet: ett steg i taget, tre agenter per steg

Arbetssättet står i skillen `.claude/skills/bygg-om-app-efter-forlaga/SKILL.md` (läs den en gång, och
`references/retrospektiv-snajp-crm-2026-11.md`). Kort:

1. **Kör arbetsflödet** för ett eller två steg åt gången. Be Claude i din session:
   "Kör arbetsflödet `docs/crm/bestallningar/crm-ui-steg.workflow.js` med args
   `{ rot: '<din repo-rot, absolut, snedstreck framåt>', steg: [{ nr: '5.5', namn: 'Kontot utom Kvitton', fil: 'ui-steg-5-5.md' }] }`".
   Byggaren bygger, tar bilder och committar. Granskaren läser commiten mot raderna och reglerna utan att
   ändra något. Rättaren prövar varje fynd mot koden och rättar.
2. **Efter varje omgång gör din huvudsession själv**, i den här ordningen:
   a. Läs rapporterna: inte byggda rader, saknas i backenden, inte verifierat.
   b. Kontrollera i journalen att varje agent körde Opus.
   c. Kör förkontrollen. Starta EN server, ta bilderna enligt § 5.4, LÄS dem och rätta. Stäng servern
      (döda porten, `git checkout -- next-env.d.ts`).
   d. Avgränsad typkontroll och invarianterna.
   e. Committa rättningarna med sökvägarna utskrivna.
   f. Skriv stegets rad i `docs/crm/parallellt/STATUS-SEBBE.md` (se § 7) och lägg det som gick fel i bild
      som en ny punkt under "Lärdomar" i samma fil, så att nästa byggare gör rätt från början.
3. **Saknas något i backenden:** bygg aldrig runt det i klienten. Skriv det i statusfilen.
4. **Beslut** du eller dina agenter tar själva märks som era, inte som Antons. Frågor till Anton ställs i
   klartext med ett konkret förslag.

Reglerna i `CLAUDE.md` gäller i sin helhet. De som oftast går fel: tvåspråkigt utan undantag
(INV-COPY-001), webbplatsbedömningen syns bara när svaret bär fälten, läsrollen stänger av skrivande
knappar med en förklaring, förlopp och utfall syns där handlingen startades och finns kvar efter omladdning,
text säger supportagent (aldrig supportbot), inga riktiga bolag eller personer i exempeldata.

---

## 7. Commit, gren och sammanslagning

- **Pusha bara din egen gren** (`git push origin crm-sebbe`). Aldrig `development`, aldrig `main`, aldrig
  `crm` direkt, aldrig `railway-main`.
- Commit med sökvägarna utskrivna: `git add <filer>` och `git commit -F <meddelandefil> -- <filer>`.
  Aldrig `git add -A` eller `git commit -a`. Avsluta meddelandet med
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Hämta `origin/crm` minst en gång per omgång: `git fetch origin crm` och `git merge origin/crm`. Aldrig
  rebase, aldrig reset, aldrig force-push. Vid konflikt i en delad fil: behåll båda sidornas tillägg; går
  det inte, stanna och fråga.
- **Status och beslut:** skriv INTE i `STATUS-MIGRERING.md` eller `BESLUT.md` (Antons sida skriver där hela
  tiden, och det blir konflikter). Skriv i `docs/crm/parallellt/STATUS-SEBBE.md`: en rad per steg med
  läge, commits, rad-ID:n som inte är byggda med skälet, saknas i backenden, bilderna, och era egna beslut
  med skälet. Antons orkestrator flyttar in det vid sammanslagningen.
- **Sammanslagning:** öppna en PR från din gren mot `crm` (aldrig mot `development`). PR:en ska ha:
  stegen, bilderna per vy (sökvägar), förkontrollens utfall, typkontrollen och invarianterna i siffror,
  och "inte verifierat". Anton eller hans orkestrator granskar bilderna och koden innan merge.

---

## 8. Sekretess och data

- **Development-databasen är en spegel av produktionen** med riktiga kunders ärenden och mejladresser.
  Peka aldrig en lokal server dit, ta inga skärmdumpar därifrån. Förhandsvisningen behöver ingen databas.
- Inga hemligheter i repot, i loggar eller i chatten. Läs aldrig ut en nyckel.
- Webbplatsbedömningen (webbrevision, webbnivå, betyg, brister, platshållarskäl, webbpoolen, `lan`) är
  hemlig: den syns bara för plattformsadmin, Umeå Webdesign och Alunix. I din fas (plattformsadmin) syns
  den, men grinda den ändå på att svaret bär fälten, och följ den aldrig med till en kundyta.
- DeepSeek får aldrig se kunddata.

---

## 9. Maskinen och fällorna

| Fälla | Gör så här |
|---|---|
| Lite minne | En tung process i taget. Aldrig full `tsc`, aldrig `next build` lokalt, aldrig två `next dev` |
| `.next` fyller disken | Lägg `.next` på en disk med plats (Anton har en länk till D:), kontrollera ledigt före `next dev` |
| Python på Windows skriver CRLF | `write_bytes(text.encode("utf-8"))`, aldrig `write_text` |
| Heredoc förstör `\n` i skript | Skriv ändringsskript till en fil och kör den |
| Kvarlämnad server | Stäng, döda porten 3111, `git checkout -- next-env.d.ts`, efter varje bildomgång |
| Next 16 | Proxyns matchare ska exporteras som `config`, inte `proxyConfig` |
| Typsnitten laddas inte | Bildskriptet avbryter, serverns logg får inte säga `Failed to download` |
| Förhandsvisningen sparar i `localStorage` | Ta bilder i nya webbläsarkontexter, annars syns förra körningens läge |
| Astryx-dialog | Är `dialog[open]`, inte `[role=dialog]` |

---

## 10. Vem du frågar

Anton äger alla beslut om form och omfattning. Det som redan väntar på hans beslut står i `docs/BESLUT.md`
(2026-11-29) och i handoffen: bygg inte de delarna. Frågor ställs i klartext, en i taget, med ett förslag.
