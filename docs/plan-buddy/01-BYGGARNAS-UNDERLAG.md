# Underlag till varje byggare och granskare (Sebbes maskin, 2026-12-04)

Läs i den här ordningen, hela filerna: `docs/plan-buddy/00-INSTRUKTION.md`, ditt pakets avsnitt i
`docs/PLAN-BUDDY-2026-12-04.md` (och raderna i dess avsnitt 4 som pekar på paketet), `CLAUDE.md` i
arbetsträdets rot (inte huvudkatalogens, den är gammal), och `docs/plan-buddy/02-LAGET.md` (vad tidigare paket
redan byggt). Rör paketet gränssnittet: `DESIGN.md` § App surfaces, `docs/crm/DESIGN-CRM.md`
och `docs/crm/bestallningar/ui-gemensamt.md` (avsnitten Formen och Reglerna gäller; gränserna om vilka
filer som får röras gäller inte, och `crm_forkontroll.py` gäller inte här).

## Sebbes uppdrag, som styr allt

"Bygg ut hela planen, verifiera all frontend visuellt med dina egna ögon samt backend. Allt ska fungera för
kund och för admin: alla knappar, signaler, listor, CRM. Inga fel eller felkoder. Ta din tid, stressa inte
genom något." Halvfärdigt räknas inte som färdigt. Det du inte kunnat verifiera sägs rakt ut.

Sebbe har gett uppdraget att bygga hela planen utan stopp emellan, så stegspecen skrivs före koden
men väntar inte på läsning. Där instruktionen säger "stanna och fråga Sebbe": välj den försiktigaste
lösningen som går att ångra, skriv den i stegspecen under **Agentens val** med skälet, och lägg den i din rapport.
Det gäller aldrig: en invariant, utkastens facit (INV-LEADS-UTKAST-002), webbplatsbedömningens sekretess,
kundisoleringen och produktionen. Kräver ett steg att någon av dem bryts byggs steget inte, och det står i rapporten.

## Maskinen

- Arbetsträdet är det du startades i. Cd:a aldrig till huvudkatalogen `C:\Users\sebbe\Desktop\snipe-leads`.
- 8 GB minne, cirka 2 GB ledigt. En server åt gången, aldrig `next build`, aldrig hela typkontrollen medan servern
  går. Stoppa servern direkt efter bilderna.
- Python: `$S/venv/Scripts/python.exe` där `S=C:/Users/sebbe/AppData/Local/Temp/claude/s/065448519959/scratchpad`.
  Backendens tester körs från `snajp-support/`, rotens (`tests/`) från roten. Installera ingenting.
- Ingen databas med pgvector finns lokalt. Databastesterna (`tests/db/`) kör CI efter push: en ny fil där måste
  in i steglistan i `.github/workflows/verify.yml` för att köras.
- Servern: `preview_start` med namnet `buddy` (port 3121) ELLER, om verktyget saknas, be orkestratören. Första
  laddningen tar runt 20 s: hämta sidan med curl först.
- Bilder: `"$S/venv/Scripts/python.exe" "$S/bild.py" "$S/bilder/<paket>" "namn=forhandsvisning/..."`
  (skriv sökvägen med inledande `/` och sätt `MSYS_NO_PATHCONV=1` före kommandot). Flaggor: `--bredd 1440,390`,
  `--morkt`, `--en`, `--klick "Knapptext"`, `--hel`, `--vanta 6000` (menyn syns först efter ett par sekunder).
  Skriptet skriver konsolfel, svar över 400 och sidled rullning. Läs varje bild med Read.
- Förhandsvisningen av hela appen: `/forhandsvisning/crm/<vy>?vy=kund` (kund) och `/forhandsvisning/crm/<vy>`
  (plattformsadmin). Svaren bor i `app/forhandsvisning/crm/svar/`. Nya ändpunkter får svar där.
- Typkontroll: `NODE_OPTIONS=--max-old-space-size=2600 npx tsc --noEmit -p .` med servern stoppad.
- Git Bash: heredoc med bakstreck blir fel. Skriv skript med Write. `\n` i inline-Python blir radbrytning.
- `next dev` ändrar `AGENTS.md` och `next-env.d.ts`: lämna dem ocommittade.

## Regler som ofta missas

- Migrationerna bor i `db/migrations/`. **184 och 185 är redan tagna** (planen är skriven före dem). Spår A
  har 186 till 189, B 190 till 194, C 195 till 199, D 200 till 204. Nya tabeller: radnivåskydd, rättigheter till
  `snajp_app` (och `snajp_web` bara om webben läser direkt), gallring, speglingens tabellista och rättighetsskriptets lista.
  Titta på hur de senaste migrationerna (181 till 185) gjorde och vilka tester som räknar upp tabeller.
- Varje lagringsmetod i både `storage/postgres.py` och minneslagringen, med samma beteende. Postgres vägrar sådant
  minnet släpper igenom (NUL, för stora heltal, uuid i fel form): pröva mot det.
- En ny väg genom kundproxyn: läsrollen, kundbesök (`is_test`) och INV-SEC-015 (`UTSKICK_VAGAR`).
- Tvåspråkigt (INV-COPY-001). Inga tankstreck i text till användaren. Kort, rak svenska utan jargong.
- Hjälpagentens artiklar (`snajp-support/app/tenants/snajp_hjalp_crm.py`) beskriver vyerna: ändrar du en vy,
  läs artikeln och rätta den. Ny sida under appen kräver namn i `CRM_SIDOR`.
- Nya rottester (`tests/test_*.py`) körs bara i CI om de står i verify.yml.
- Ett långt påhittat värde intill ordet key/token/secret/api/auth fäller hemlighetsskanningen. Korta id:n.
- Inga riktiga utskick, inga anrop mot betalda tjänster, ingen läsning eller skrivning mot development eller main.

## Commit och rapport

Commit per steg med egna filer utskrivna: `git add <filer>` och `git commit -F <meddelandefil> -- <filer>`. Aldrig
`git add -A`, aldrig push, rebase, reset eller stash. Sista raden i meddelandet:
`Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Nekas ett kommando av behörighetsspärren: gå inte runt den,
lämna filerna ocommittade och skriv det i rapporten.

Rapporten (ditt slutsvar): vad som byggts, filerna, varje test med utfall, bildernas sökvägar och vad du såg i dem,
Agentens val, avvikelser från planen, det du inte kunde verifiera. Kort och konkret.
