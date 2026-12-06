/**
 * Dialogens texter efter tre godkända utkast (Antons specifikation 2026-11-30,
 * handoffen § 4.2 och § 4.3): reglagets tre steg, det röda vid fullt reglage,
 * det finstilta om uppföljningarna (uppmätt, aldrig antaget) och potten.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { FORSLAGSNIVAER, NIVATEXT, fulltBesked, fulltReglage, nivaindex, potttext, uppfoljningstext } from "./autopilotforslag.ts";

const ROT = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "..");
const las = (vag: string) => readFileSync(join(ROT, vag), "utf8");
const svar = (dagstak: number | null) => ({ dagstak, autopilot: { pa: false, leads_per_dag: 10, max: 50, aktiv: true, starttimme: 6 } });

test("reglagets steg är backendens nivåer, i samma ordning", () => {
  const backend = las("snajp-support/app/leads/autopilotforslag.py");
  assert.match(backend, /NIVAER = \("draft", "first_contact", "meeting"\)/);
  assert.deepEqual(FORSLAGSNIVAER, ["draft", "first_contact", "meeting"]);
  assert.deepEqual(FORSLAGSNIVAER.map(nivaindex), [0, 1, 2]);
  assert.equal(nivaindex("auto_send"), 2, "en nivå utanför reglaget står längst till höger");
  for (const n of FORSLAGSNIVAER) assert.ok(NIVATEXT[n].sv.length > 30 && NIVATEXT[n].en.length > 30 && NIVATEXT[n].sv !== NIVATEXT[n].en, n);
});

test("möte lovar inget som inte finns", () => {
  // snajp-support/app/leads/autonomy.py: uppföljningarna går självt (Anton 2026-12-04), men svaren
  // väntar så länge MEETING_REQUIRES_HANDOFF är satt. Texten får inte lova att Iris bokar mötet.
  assert.match(las("snajp-support/app/leads/autonomy.py"), /MEETING_REQUIRES_HANDOFF = True/);
  assert.match(NIVATEXT.meeting.sv, /uppföljningarna själv/);
  assert.match(NIVATEXT.meeting.sv, /väntar på ditt ja/);
  assert.match(NIVATEXT.meeting.en, /wait for your approval/);
});

test("fullt reglage är dagsbudgeten, och beskedet säger att inga fler leads kan tas fram", () => {
  assert.equal(fulltReglage(49, svar(50)), false);
  assert.equal(fulltReglage(50, svar(50)), true);
  assert.equal(fulltReglage(30, svar(30)), true, "ett lägre tak är också fullt");
  assert.equal(fulltReglage(50, svar(null)), true, "utan tak är reglagets högsta det fulla");
  const besked = fulltBesked(svar(50));
  assert.match(besked.sv, /Hela dagsbudgeten på 50 leads är nådd/);
  assert.match(besked.sv, /Inga fler leads kan tas fram/);
  assert.match(besked.en, /daily budget of 50 leads is reached/);
});

test("uppföljningarnas andel står bara som siffra när den är uppmätt", () => {
  const utan = uppfoljningstext({ andel: null, dagar: 14 });
  assert.ok(!/\d\s?%/.test(utan.sv + utan.en), "ingen antagen procent");
  assert.match(utan.sv, /De skrivs först, och resten blir nya leads/);
  const med = uppfoljningstext({ andel: 0.24, dagar: 14 });
  assert.match(med.sv, /De senaste 14 dagarna gick 24 % till uppföljningar och resten till nya leads/);
  assert.match(med.en, /Over the last 14 days 24% went to follow-ups/);
});

test("potten säger vad den är, hur mycket som finns och när den börjar om", () => {
  const t = potttext({ kvar: 135, per_dag: 50 });
  assert.match(t.sv, /egna körningar och körningar mot egna listor/);
  assert.match(t.sv, /135 leads i potten/);
  assert.match(t.sv, /börjar om varje måndag/);
  assert.match(t.en, /starts over every Monday/);
});

test("dialogen ställs aldrig till den som inte får ändra, och aldrig i den publika demon", () => {
  const dialog = las("components/crm/app/iris/AutopilotForslag.tsx");
  assert.match(dialog, /const farFragan = signedIn && products\.includes\("leads"\) && !arLasare && !impersonation && !isDemo && vy !== "demo";/);
  // Och först när rutan Välj hur ni skickar är stängd (granskningen av P2 2026-12-05, fynd 17).
  assert.match(las("components/crm/app/CrmRam.tsx"), /\{publikDemo \? null : mejlruta === "stangd" \? <AutopilotForslag bas=\{bas\} \/> : null\}/);
  // Reglaget börjar på kundens egen nivå: ett snabbt klick på Starta autopiloten höjer den aldrig.
  assert.match(dialog, /setNiva\(nivaindex\(s\.niva\)\);/);
  assert.ok(!/Math\.max\(nivaindex/.test(dialog));
  // Varje godkännande går genom irisAnrop, som sänder händelsen dialogen lyssnar på.
  const anrop = las("lib/crm/iris/anrop.ts");
  assert.match(anrop, /snipra:utkast-godkant/);
  assert.match(dialog, /export const UTKAST_GODKANT = "snipra:utkast-godkant";/);
});
