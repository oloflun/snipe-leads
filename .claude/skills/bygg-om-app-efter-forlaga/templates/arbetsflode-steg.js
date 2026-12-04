// Arbetsflöde: gränssnittssteg i följd. Varje steg byggs, granskas och rättas av tre olika agenter.
// Körs med Workflow({ scriptPath, args: { rot, gemensamt, steg: [{ nr, namn, fil }] } }).
// Kräver ägarens uttryckliga ja till arbetsflöden med flera agenter. Två steg per körning räcker:
// huvudagenten ska se bilderna mellan omgångarna.
//
// Modellen: ändra 'opus' nedan efter projektets delegeringsregel, och läs efteråt i journalen
// (subagents/workflows/<runId>/agent-*.jsonl, fältet "model") vilken modell som gjorde jobbet.
export const meta = {
  name: 'steg-i-foljd',
  description: 'Gränssnittssteg i följd: varje steg byggs, granskas mot funktionslistan och rättas',
  phases: [
    { title: 'Bygg', detail: 'en byggare i taget, samma arbetskatalog, tar bilder', model: 'opus' },
    { title: 'Granska', detail: 'en granskare läser commiten mot raderna och reglerna', model: 'opus' },
    { title: 'Rätta', detail: 'fynden prövas mot koden, rättas och committas', model: 'opus' },
  ],
}

const ROT = args.rot
const GEMENSAMT = args.gemensamt
const STEG = args.steg || []

const RAPPORT = {
  type: 'object',
  properties: {
    commits: { type: 'array', items: { type: 'string' } },
    filer: { type: 'array', items: { type: 'string' } },
    byggda_rader: { type: 'string', description: 'Rad-ID:n som är byggda, och var (fil och komponent)' },
    inte_byggda_rader: { type: 'array', items: { type: 'string' }, description: 'Rad-ID och skälet, en per post' },
    andpunkter: { type: 'array', items: { type: 'string' } },
    saknas_i_backend: { type: 'array', items: { type: 'string' } },
    kontroller: { type: 'string', description: 'Typkontroll och tester med utfall i tal' },
    bilder: { type: 'array', items: { type: 'string' } },
    adresser: { type: 'array', items: { type: 'string' } },
    inte_verifierat: { type: 'array', items: { type: 'string' } },
  },
  required: ['commits', 'filer', 'byggda_rader', 'inte_byggda_rader', 'andpunkter', 'saknas_i_backend', 'kontroller', 'bilder', 'inte_verifierat'],
}

const FYND = {
  type: 'object',
  properties: {
    fynd: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          allvar: { type: 'string', enum: ['fel', 'risk', 'lucka'] },
          fil: { type: 'string' },
          rad: { type: 'number' },
          vad: { type: 'string' },
          scenario: { type: 'string', description: 'Vad användaren gör eller vilket läge som råder, och vad som då blir fel' },
          forslag: { type: 'string' },
        },
        required: ['allvar', 'fil', 'vad', 'scenario'],
      },
    },
    rader_som_saknas: { type: 'array', items: { type: 'string' }, description: 'Rad-ID ur beställningen som varken är byggda eller redovisade' },
    last: { type: 'array', items: { type: 'string' }, description: 'Vad granskaren faktiskt läste' },
  },
  required: ['fynd', 'rader_som_saknas', 'last'],
}

const utfall = []
for (const b of STEG) {
  phase('Bygg')
  const rapport = await agent(
    'Du är byggare. Läs FÖRST hela ' + GEMENSAMT + ' och sedan hela din beställning: ' + b.fil + '. Arbetskatalog: ' + ROT +
      '. Tidigare steg har redan byggt och committat sina delar: läs `git log --oneline -12` och `git status`, och bygg ovanpå det som finns' +
      ' (ligger det ocommittade filer i dina mappar är de ett avbrutet försök på samma steg: pröva dem och fortsätt).' +
      ' Bygg allt beställningen säger, kör kontrollerna tills de är gröna, ta bilderna, stäng servern, och committa bara dina egna filer. Svara med rapporten.',
    { label: 'bygg:' + b.nr + ' ' + b.namn, phase: 'Bygg', model: 'opus', agentType: 'general-purpose', schema: RAPPORT },
  )
  if (!rapport) { utfall.push({ steg: b.nr, rapport: null }); log('Steg ' + b.nr + ' gav ingen rapport'); continue }

  phase('Granska')
  const hashar = (rapport.commits || []).map((c) => String(c).split(' ')[0]).join(' ')
  const granskning = await agent(
    'Du granskar ett steg som en annan agent just committat. Arbetskatalog: ' + ROT +
      '. Ändra INGA filer, committa ingenting, starta ingen server och ingen typkontroll. Läs ' + GEMENSAMT + ' och beställningen ' + b.fil +
      ', sedan `git show --stat ' + hashar + '` och HELA innehållet i de nya och ändrade filerna.' +
      ' Läs radernas beskrivning i underlaget och backendens ändpunkter som vyn anropar, och jämför: stämmer anropen, fälten och felformen mot backendkoden?' +
      ' Leta efter: fel beteende mot raderna, kapplöpningar (byte av post medan ett svar är på väg, två svar i fel ordning), utfall som försvinner,' +
      ' förlopp som inte finns kvar efter omladdning, sekretessregler som inte hålls, roller som inte stänger av knappar, språk som saknar sitt par,' +
      ' fokus som försvinner, och logik som kopierats i stället för att återanvändas.' +
      ' Varje fynd ska ha ett konkret scenario. Inga smaksaker. Byggarens rapport: ' + JSON.stringify(rapport),
    { label: 'granska:' + b.nr + ' ' + b.namn, phase: 'Granska', model: 'opus', agentType: 'general-purpose', schema: FYND },
  )
  const fynd = (granskning && granskning.fynd) || []
  const saknas = (granskning && granskning.rader_som_saknas) || []

  let rattning = null
  if (fynd.length || saknas.length) {
    phase('Rätta')
    rattning = await agent(
      'Du rättar granskarens fynd. Arbetskatalog: ' + ROT + '. Läs FÖRST hela ' + GEMENSAMT + ' och beställningen ' + b.fil +
        '. Fynden: ' + JSON.stringify(fynd) + '\n\nRader som granskaren säger saknas: ' + JSON.stringify(saknas) +
        '\n\nPröva varje fynd mot koden innan du rättar: stämmer det, rätta det. Stämmer det inte, säg varför och rör inte koden.' +
        ' Kör kontrollerna tills de är gröna, ta om de bilder som ändrats, stäng servern, och committa bara dina egna filer i en egen commit.' +
        ' Svara med rapporten för läget efter rättningen, och säg under inte_verifierat vilka fynd du avfärdade och vilka du rättade utan att kunna pröva i webbläsaren.',
      { label: 'rätta:' + b.nr + ' ' + b.namn, phase: 'Rätta', model: 'opus', agentType: 'general-purpose', schema: RAPPORT },
    )
  }
  utfall.push({ steg: b.nr, namn: b.namn, rapport, fynd, saknas, rattning })
  log('Steg ' + b.nr + ' (' + b.namn + '): ' + fynd.length + ' fynd, ' + saknas.length + ' rader saknades')
}
return utfall
