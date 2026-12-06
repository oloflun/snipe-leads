/**
 * Kunder i Snajp CRM (steg 5.15). Kör: node --test "lib/**\/*.test.ts"
 *
 * Det som avgör att plattformsadmin ser rätt kund och rätt läge: provperiodens räkning
 * och ordning, kundbasens tal utan testarbetsytor, bläddringen i namnordning, vilka
 * kunduppgifter som skickas, när trafiken är stoppad, urvalet av körningar och nodernas
 * utfall, och att kundsidan bara visas för plattformsadmin i förhandsvisningen.
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  agentUr,
  autopilotcell,
  autopilotkort,
  autopilotsummering,
  andradeKunduppgifter,
  bladdring,
  flikUr,
  hamtarKedja,
  iTestlage,
  kontolage,
  kontolagen,
  korningsetikett,
  korningsval,
  kundtal,
  noderUtfall,
  provperiod,
  provperioder,
  provperiodston,
  redanFlyttade,
  sedan,
  sokKunder,
  stapeldelar,
  summaAntal,
  synkutfallOk,
  tolkaSynkutfall,
  trafikStoppad,
  trialDagar
} from "./adminkunder.ts";
import { adminvyVisas } from "./forhandsvisning.ts";

const IDAG = "2026-12-02";

test("flikarna och agenten ur adressen: okänt blir standard, och agentens standard skiljer sig per flik", () => {
  assert.equal(flikUr(null), "agentprofil");
  assert.equal(flikUr("underlag"), "underlag");
  assert.equal(flikUr("insyn"), "agentprofil");
  assert.equal(agentUr("agentprofil", null), "support");
  assert.equal(agentUr("agentprofil", "leads"), "leads");
  assert.equal(agentUr("underlag", null), "leads");
  assert.equal(agentUr("underlag", "support"), "support");
  assert.equal(agentUr("underlag", "annat"), "leads");
});

test("provperioden räknas i dagar, veckor och slut, och avtal släcker den", () => {
  assert.equal(trialDagar("2026-12-09", IDAG), 7);
  assert.deepEqual(provperiod({ avtal_signerat: "2026-01-01", trial_slut: "2026-12-09" }, IDAG), { slag: "ingen" });
  assert.deepEqual(provperiod({ avtal_signerat: null, trial_slut: null }, IDAG), { slag: "ingen" });
  assert.deepEqual(provperiod({ avtal_signerat: null, trial_slut: "2026-12-02" }, IDAG), { slag: "sista" });
  assert.deepEqual(provperiod({ avtal_signerat: null, trial_slut: "2026-12-09" }, IDAG), { slag: "dagar", dagar: 7, snart: true });
  assert.deepEqual(provperiod({ avtal_signerat: null, trial_slut: "2026-12-12" }, IDAG), { slag: "dagar", dagar: 10, snart: false });
  assert.deepEqual(provperiod({ avtal_signerat: null, trial_slut: "2026-12-30" }, IDAG), { slag: "veckor", veckor: 4 });
  assert.deepEqual(provperiod({ avtal_signerat: null, trial_slut: "2026-11-30T10:00:00Z" }, IDAG), { slag: "slut", datum: "2026-11-30", dagar: -2 });
  assert.equal(provperiodston(-1), "neutral");
  assert.equal(provperiodston(7), "red");
  assert.equal(provperiodston(14), "yellow");
  assert.equal(provperiodston(15), "green");
});

test("panelen Provperioder: löpande först (snarast överst), sedan slutade inom 28 dagar, inga testytor eller avtal", () => {
  const rader = [
    { id: "a", slug: "a", avtal_signerat: null, trial_slut: "2026-12-20" },
    { id: "b", slug: "b", avtal_signerat: null, trial_slut: "2026-12-04" },
    { id: "c", slug: "c", avtal_signerat: null, trial_slut: "2026-11-30" },
    { id: "d", slug: "d", avtal_signerat: null, trial_slut: "2026-11-20" },
    { id: "e", slug: "e", avtal_signerat: null, trial_slut: "2026-10-01" },
    { id: "f", slug: "testkund-x", avtal_signerat: null, trial_slut: "2026-12-05" },
    { id: "g", slug: "g", avtal_signerat: "2026-01-01", trial_slut: "2026-12-05" }
  ];
  assert.deepEqual(provperioder(rader, IDAG).map((r) => r.id), ["b", "a", "c", "d"]);
});

test("kundbasens tal räknar aldrig testarbetsytor", () => {
  const rader = [
    { slug: "a", avtal_signerat: "2026-01-01", trial_slut: null },
    { slug: "b", avtal_signerat: null, trial_slut: "2026-12-05" },
    { slug: "c", avtal_signerat: null, trial_slut: "2026-12-20" },
    { slug: "d", avtal_signerat: null, trial_slut: "2026-11-01" },
    { slug: "testkund-x", avtal_signerat: null, trial_slut: "2026-12-03" }
  ];
  assert.deepEqual(kundtal(rader, IDAG), { kunder: 4, medAvtal: 1, iTrial: 2, trialSnart: 1, trialSlut: 1 });
});

test("kontoläget: testyta för sig, annars status, annars härlett ur active", () => {
  assert.equal(kontolage({ slug: "testkund", status: "aktiv", active: true }), "testyta");
  assert.equal(kontolage({ slug: "a", status: "pausad", active: false }), "pausad");
  assert.equal(kontolage({ slug: "a", status: null, active: false }), "avstangd");
  assert.equal(kontolage({ slug: "a", active: undefined }), "aktiv");
  assert.deepEqual(kontolagen([{ slug: "a", active: true }, { slug: "b", status: "avstangd" }, { slug: "testkund-1" }]), { aktiv: 1, pausad: 0, avstangd: 1, testyta: 1 });
});

test("sökningen tar namn och slug utan hänsyn till skiftläge, och bläddringen följer namnordningen", () => {
  const rader = [
    { id: "1", name: "Örnbolaget AB", slug: "orn" },
    { id: "2", name: "Alfa AB", slug: "alfa" },
    { id: "3", name: "Beta AB", slug: null }
  ];
  assert.deepEqual(sokKunder(rader, "ALF").map((r) => r.id), ["2"]);
  assert.deepEqual(sokKunder(rader, "orn").map((r) => r.id), ["1"]);
  assert.equal(sokKunder(rader, "  ").length, 3);
  const b = bladdring(rader, "3");
  assert.equal(b.forra?.id, "2");
  assert.equal(b.nasta?.id, "1");
  assert.equal(b.position, 1);
  assert.equal(bladdring(rader, "saknas").position, -1);
  assert.equal(bladdring(rader, "2").forra, null);
  // Svensk kollation lägger Ö efter Z, engelsk sorterar Ö som O: bläddringen följer listans språk.
  const en = [...rader, { id: "4", name: "Zeta AB", slug: "zeta" }];
  assert.equal(bladdring(en, "1", "sv").nasta, null);
  assert.equal(bladdring(en, "1", "en").nasta?.id, "4");
});

test("kunduppgifterna: bara ändrade fält skickas, tomt nollställer, grinden bara när den bytt läge", () => {
  const utgang = { orgnr: "556000-0001", telefon: "", kund_sedan: "2026-01-01" };
  assert.equal(andradeKunduppgifter(utgang, utgang, true, true), null);
  assert.deepEqual(andradeKunduppgifter({ ...utgang, orgnr: "" }, utgang, true, true), { orgnr: "" });
  assert.deepEqual(andradeKunduppgifter({ ...utgang, telefon: "070-174 06 01" }, utgang, false, true), { telefon: "070-174 06 01", kraver_avtal: false });
});

test("trafiken är stoppad bara när grinden är på och inget avtalsdatum är sparat", () => {
  assert.equal(trafikStoppad({ tenant: { kraver_avtal: true }, falt: { avtal_signerat: { varde: null } } }), true);
  assert.equal(trafikStoppad({ tenant: { kraver_avtal: true }, falt: { avtal_signerat: { varde: "2026-01-01" } } }), false);
  assert.equal(trafikStoppad({ tenant: { kraver_avtal: false }, falt: {} }), false);
});

test("körningsvalet: agentens typer, högst 40, etikett ur sammanfattningen, och vilka som hämtar kedjan", () => {
  assert.equal(korningsetikett({ agent_type: "leads_research", output: JSON.stringify({ company_summary: ["Exempel", "", "AB\nsäljer"].join(" ") }) }), "Exempel AB säljer");
  assert.equal(korningsetikett({ agent_type: "support", input: "Hej", output: "Svar" }), "Hej");
  assert.equal(korningsetikett({ agent_type: "leads_svar", output: "x".repeat(200) }).length, 140);
  const runs = [
    ...Array.from({ length: 45 }, (_, i) => ({ id: `r${i}`, agent_type: "leads_outreach", created_at: "2026-12-01", prospect_id: "p" })),
    { id: "s", agent_type: "support", created_at: "2026-12-01" }
  ];
  assert.equal(korningsval(runs, "leads").length, 40);
  assert.deepEqual(korningsval(runs, "support").map((r) => r.id), ["s"]);
  assert.equal(hamtarKedja({ prospect_id: "p", agent_type: "leads_research" }, "leads"), true);
  assert.equal(hamtarKedja({ prospect_id: "p", agent_type: "leads_svar" }, "leads"), false);
  assert.equal(hamtarKedja({ prospect_id: null, agent_type: "leads_outreach" }, "leads"), false);
});

test("nodernas utfall: kedjans egna, eller stegspårets kördes och hoppades över", () => {
  const noder = [
    { typ: "grind", id: "g" },
    { typ: "steg", id: "s1", agent_type: "support", skill: "triage" },
    { typ: "steg", id: "s2", agent_type: "support", skill: "svar" },
    { typ: "steg", id: "s3", agent_type: "leads_research", skill: "research" }
  ];
  assert.deepEqual(noderUtfall(noder, [{ id: "g", utfall: "falld" }], null), { g: "falld" });
  assert.deepEqual(noderUtfall(noder, null, { agent_type: "support", step_log: [{ skill: "triage" }] }), { s1: "kord", s2: "hoppad" });
});

test("lagerstapeln: andelar efter tecken, och ett tomt lager syns ändå", () => {
  const d = stapeldelar([{ tecken: 300 }, { tecken: 100 }, { tecken: 0 }], 400, 2);
  assert.deepEqual(d.map((x) => Math.round(x.w)), [300, 100, 2]);
  assert.equal(d[1].x, 300);
});

test("flytten: synkens utfall, ålder och redan flyttade rader", () => {
  assert.equal(summaAntal({ prospects: { nya: 2, uppdaterade: 3 }, ss_emails: { nya: 1 } }), 6);
  assert.equal(summaAntal(null), 0);
  assert.deepEqual(tolkaSynkutfall("hoppade:0"), { slag: "hoppade", antal: 0 });
  assert.equal(synkutfallOk(tolkaSynkutfall("hoppade:0")), true);
  assert.equal(synkutfallOk(tolkaSynkutfall("hoppade:3")), false);
  assert.deepEqual(tolkaSynkutfall("avbruten: låst"), { slag: "avbruten", skal: "låst" });
  assert.deepEqual(tolkaSynkutfall("fel: Timeout"), { slag: "fel", skal: "Timeout" });
  assert.deepEqual(sedan(90), { enhet: "min", antal: 90 });
  assert.deepEqual(sedan(300), { enhet: "timmar", antal: 5 });
  assert.deepEqual(sedan(3000), { enhet: "dagar", antal: 2 });
  assert.deepEqual([...redanFlyttade([{ ref_id: "a", resultat: "ok" }, { ref_id: "b", resultat: "fel" }])], ["a"]);
});

test("kundsidan visas bara för plattformsadmin, aldrig i demovyn eller den publika demon", () => {
  const admin = { isPlatformAdmin: true, vy: "admin" as const };
  assert.equal(adminvyVisas("admin/kunder", admin, false), true);
  assert.equal(adminvyVisas("admin/kunder/00000000-0000-4000-a000-000000000001", admin, false), true);
  assert.equal(adminvyVisas("admin/kunder/a/b", admin, false), false);
  assert.equal(adminvyVisas("admin/kunder/x", admin, true), false);
  assert.equal(adminvyVisas("admin/kunder/x", { isPlatformAdmin: false, vy: "admin" }, false), false);
  assert.equal(adminvyVisas("admin/kunder/x", { isPlatformAdmin: true, vy: "demo" }, false), false);
});

test("steg 7: testläget läses ur fältet testlage, och en lyft testkund är en riktig kund", () => {
  assert.equal(iTestlage({ slug: "testkund-a", testlage: true }), true);
  assert.equal(iTestlage({ slug: "testkund-a", testlage: false }), false);
  assert.equal(iTestlage({ slug: "testkund-a" }), true);
  assert.equal(iTestlage({ slug: "kund" }), false);
  // Den gamla delade testytan har aldrig testläge i backenden, men är ingen kund.
  assert.equal(iTestlage({ slug: "testkund", testlage: false }), true);
  const lyft = { id: "l", slug: "testkund-lyft", avtal_signerat: null, trial_slut: "2027-02-02", testlage: false };
  const kvar = { id: "k", slug: "testkund-kvar", avtal_signerat: null, trial_slut: null, testlage: true };
  assert.deepEqual(provperioder([lyft, kvar], IDAG).map((r) => r.id), ["l"]);
  assert.equal(kundtal([lyft, kvar], IDAG).kunder, 1);
  assert.equal(kundtal([lyft, kvar], IDAG).iTrial, 1);
  assert.equal(kontolage({ slug: "testkund-lyft", status: "aktiv", testlage: false }), "aktiv");
  assert.equal(kontolage({ slug: "testkund-kvar", status: "aktiv", testlage: true }), "testyta");
});

test("tillägg E: autopilotens kolumn säger samma sak som backendens läge, på båda språken", () => {
  const pa = autopilotcell({ lage: "pa", leads_per_dag: 7 });
  assert.equal(pa.ton, "pa");
  assert.deepEqual(pa.text, { sv: "På", en: "On" });
  assert.deepEqual(pa.under, { sv: "7 per dag", en: "7 a day" });
  const avstangd = autopilotcell({ lage: "avstangd", leads_per_dag: 10 });
  assert.equal(avstangd.ton, "vantar");
  assert.deepEqual(avstangd.text, { sv: "Väntar", en: "Waiting" });
  assert.deepEqual(avstangd.under, { sv: "av globalt", en: "off globally" });
  assert.equal(autopilotcell({ lage: "testlage", leads_per_dag: 10 }).ton, "av");
  assert.deepEqual(autopilotcell({ lage: "testlage", leads_per_dag: 10 }).text, { sv: "Testläge", en: "Test mode" });
  assert.deepEqual(autopilotcell({ lage: "av", leads_per_dag: 10 }), { ton: "av", text: { sv: "Av", en: "Off" }, under: null });
  assert.equal(autopilotcell({ lage: "pa" }).under, null);
  // Ett äldre svar utan fältet, eller ett läsfel i backenden: okänt, aldrig "av".
  for (const okant of [undefined, null, { lage: "okant" as const }]) {
    assert.deepEqual(autopilotcell(okant), { ton: "okant", text: { sv: "Okänt", en: "Unknown" }, under: null });
  }
  // Varje text är tvåspråkig och skild mellan språken där orden skiljer sig.
  for (const lage of ["pa", "avstangd", "testlage", "av", "okant"] as const) {
    const c = autopilotcell({ lage, leads_per_dag: 3 });
    assert.ok(c.text.sv && c.text.en);
  }
});

test("tillägg E: summeringen räknar vem som får körningar nu och vem som får dem när låset slås på", () => {
  const rader = [
    { autopilot: { lage: "pa" as const, leads_per_dag: 5 } },
    { autopilot: { lage: "avstangd" as const, leads_per_dag: 5 } },
    { autopilot: { lage: "avstangd" as const, leads_per_dag: 5 } },
    { autopilot: { lage: "testlage" as const, leads_per_dag: 5 } },
    { autopilot: { lage: "av" as const, leads_per_dag: 5 } },
    { autopilot: { lage: "okant" as const } },
    {}
  ];
  assert.deepEqual(autopilotsummering(rader), { nu: 1, narLasetSlasPa: 3, okanda: 2, spegel: 0 });
});

test("granskningen 2026-12-06: en pausad kund och spegeln säger vad svepet gör, på båda språken", () => {
  const pausad = autopilotcell({ lage: "pausad", leads_per_dag: 7 });
  assert.equal(pausad.ton, "av");
  assert.deepEqual(pausad.text, { sv: "Av", en: "Off" });
  assert.deepEqual(pausad.under, { sv: "inaktiv", en: "inactive" });
  const spegel = autopilotcell({ lage: "spegel", leads_per_dag: 7 });
  assert.equal(spegel.ton, "spegel");
  assert.deepEqual(spegel.text, { sv: "Kör inte här", en: "Not run here" });
  assert.deepEqual(spegel.under, { sv: "körs i main", en: "in main" });
  // Summeringen: en pausad kund får inga körningar, inte heller när låset slås på; spegeln räknas för sig.
  const rader = [
    { autopilot: { lage: "pausad" as const, leads_per_dag: 5 } },
    { autopilot: { lage: "spegel" as const, leads_per_dag: 5 } },
    { autopilot: { lage: "spegel" as const, leads_per_dag: 5 } }
  ];
  assert.deepEqual(autopilotsummering(rader), { nu: 0, narLasetSlasPa: 0, okanda: 0, spegel: 2 });
});

test("granskningen 2026-12-06: mobilraden bär förklaringen som desktopcellen har i title", () => {
  assert.deepEqual(autopilotkort({ lage: "avstangd", leads_per_dag: 10 }), { sv: "autopilot: väntar (av globalt)", en: "autopilot: waiting (off globally)" });
  assert.deepEqual(autopilotkort({ lage: "pausad", leads_per_dag: 10 }), { sv: "autopilot: av (inaktiv)", en: "autopilot: off (inactive)" });
  assert.deepEqual(autopilotkort({ lage: "av", leads_per_dag: 10 }), { sv: "autopilot: av", en: "autopilot: off" });
  // Antalet per dag hör till tabellen, inte till den korta raden.
  assert.deepEqual(autopilotkort({ lage: "pa", leads_per_dag: 7 }), { sv: "autopilot: på", en: "autopilot: on" });
});
