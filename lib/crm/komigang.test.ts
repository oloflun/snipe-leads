/**
 * Översiktens Kom igång och veckans utfall (steg 5.12, OV-044 till OV-048, OV-101, SU-126, SU-190).
 * Kör: node --test lib/crm/komigang.test.ts
 *
 * Facit för beteendet: components/dashboard/KomIgang.tsx och villkoret i Aktivitet.tsx (nyArbetsyta).
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { egnaArtiklar, harSupportaktivitet, komIgangIngress, komIgangSteg, stegetFar, skanningsrader, stegHref, svarsfrekvens, veckansUtfall, visaKomIgang, type Komigangsunderlag, type Usagedag } from "./komigang.ts";

const NU = Date.parse("2026-12-02T10:00:00Z"); // en onsdag

const underlag = (extra: Partial<Komigangsunderlag> = {}): Komigangsunderlag => ({
  demo: false,
  leads: true,
  support: true,
  iris: { laddad: true, fel: false, korningar: 0 },
  usage: { laddad: true, fel: false, ejAktiverad: false, dagar: [] },
  nu: NU,
  ...extra
});

const dag = (datum: string, korningar = 0, korningar_test = 0): Usagedag => ({ datum, korningar, korningar_test, tokens_in: 0, tokens_out: 0 });

test("stegen följer produkterna: Support först, sedan Leads, rösten alltid sist", () => {
  assert.deepEqual(komIgangSteg({ leads: true, support: true }), ["kunskapsbas", "testchatt", "malgrupp", "korning", "rost"]);
  assert.deepEqual(komIgangSteg({ leads: true, support: false }), ["malgrupp", "korning", "rost"]);
  assert.deepEqual(komIgangSteg({ leads: false, support: true }), ["kunskapsbas", "testchatt", "rost"]);
  assert.deepEqual(komIgangSteg({ leads: false, support: false }), []);
});

test("varje steg leder till CRM:ets egen vy under /dashboard, aldrig till dagens /settings", () => {
  const installning = (n: string) => `/dashboard/installningar/${n}`;
  const vag = (s: Parameters<typeof stegHref>[0], skriv = true, forslag = false) => stegHref(s, { bas: "/dashboard", installning, skriv, forslagVantar: forslag });
  assert.equal(vag("kunskapsbas"), "/dashboard/installningar/kunskapsbas");
  assert.equal(vag("kunskapsbas", true, true), "/dashboard/installningar/kunskapsbas?flik=forslag");
  assert.equal(vag("testchatt"), "/dashboard/support/testchatt");
  assert.equal(vag("malgrupp"), "/dashboard/installningar/iris");
  assert.equal(vag("korning"), "/dashboard/leads/korningar?ny=1");
  // Den som inte får skriva öppnar körningarna, inte dialogen som startar en.
  assert.equal(vag("korning", false), "/dashboard/leads/korningar");
  assert.equal(vag("rost"), "/dashboard/installningar/rost");
  for (const s of komIgangSteg({ leads: true, support: true })) {
    const h = vag(s);
    assert.ok(h.startsWith("/dashboard/"), h);
    assert.ok(!h.includes("/settings"), h);
  }
  // Förhandsvisningens rot följer med.
  assert.equal(stegHref("testchatt", { bas: "/forhandsvisning/crm", installning: (n) => `/forhandsvisning/crm/installningar/${n}`, skriv: true, forslagVantar: false }), "/forhandsvisning/crm/support/testchatt");
});

test("kortet visas för en arbetsyta utan aktivitet när allt laddats felfritt", () => {
  assert.equal(visaKomIgang(underlag()), true);
});

test("kortet visas aldrig i demon, och inte utan agenter", () => {
  assert.equal(visaKomIgang(underlag({ demo: true })), false);
  assert.equal(visaKomIgang(underlag({ leads: false, support: false })), false);
});

test("kortet försvinner vid första Iris-körningen", () => {
  assert.equal(visaKomIgang(underlag({ iris: { laddad: true, fel: false, korningar: 1 } })), false);
});

test("kortet försvinner när kundtjänsten kört, testkörningar inräknade", () => {
  assert.equal(visaKomIgang(underlag({ usage: { laddad: true, fel: false, ejAktiverad: false, dagar: [dag("2026-11-30", 1)] } })), false);
  assert.equal(visaKomIgang(underlag({ usage: { laddad: true, fel: false, ejAktiverad: false, dagar: [dag("2026-11-30", 0, 2)] } })), false);
});

test("kundtjänstens körningar räknas de åtta senaste kalenderveckorna", () => {
  // Måndagen i veckan för sju veckor sedan är 2026-10-12; dagen före ligger utanför.
  assert.equal(harSupportaktivitet([dag("2026-10-12", 1)], NU), true);
  assert.equal(harSupportaktivitet([dag("2026-10-11", 1)], NU), false);
  assert.equal(harSupportaktivitet([dag("2026-11-30", 0, 0)], NU), false);
});

test("inget visas medan en källa laddar, och inte när en källa felar", () => {
  assert.equal(visaKomIgang(underlag({ iris: { laddad: false, fel: false, korningar: 0 } })), false);
  assert.equal(visaKomIgang(underlag({ iris: { laddad: true, fel: true, korningar: 0 } })), false);
  assert.equal(visaKomIgang(underlag({ usage: { laddad: false, fel: false, ejAktiverad: false, dagar: null } })), false);
  assert.equal(visaKomIgang(underlag({ usage: { laddad: true, fel: true, ejAktiverad: false, dagar: null } })), false);
});

test("en kundtjänst som inte är aktiverad räknas som laddad utan aktivitet", () => {
  assert.equal(visaKomIgang(underlag({ usage: { laddad: true, fel: false, ejAktiverad: true, dagar: null } })), true);
});

test("en produkt arbetsytan inte har hämtas inte och väntas inte på", () => {
  assert.equal(visaKomIgang(underlag({ support: false, usage: { laddad: false, fel: false, ejAktiverad: false, dagar: null } })), true);
  assert.equal(visaKomIgang(underlag({ leads: false, iris: { laddad: false, fel: false, korningar: 0 } })), true);
});

test("skanningens rader på kunskapsbassteget står var för sig", () => {
  assert.deepEqual(skanningsrader(null, 0), []);
  assert.deepEqual(skanningsrader({ status: "pagar" }, 0), ["pagar"]);
  assert.deepEqual(skanningsrader({ status: "klar" }, 3), ["forslag"]);
  assert.deepEqual(skanningsrader({ status: "klar" }, 0), []);
  assert.deepEqual(skanningsrader({ status: "fel" }, 0), ["fel"]);
  // Förslag från en tidigare skanning syns även medan en ny pågår, som i facit.
  assert.deepEqual(skanningsrader({ status: "pagar" }, 2), ["pagar", "forslag"]);
});

test("kunskapsbasen räknar kundens egna artiklar, inte exempelraderna", () => {
  assert.equal(egnaArtiklar([]), 0);
  assert.equal(egnaArtiklar([{ is_placeholder: true }, { is_placeholder: true }]), 0);
  assert.equal(egnaArtiklar([{ is_placeholder: true }, { is_placeholder: false }, {}]), 2);
});

test("svarsfrekvensen är svar genom skick i hela procent, och saknas utan skick", () => {
  assert.equal(svarsfrekvens(9, 140), 6);
  assert.equal(svarsfrekvens(0, 0), null);
  assert.equal(svarsfrekvens(3, 0), null);
});

test("veckans utfall är seriens sista vecka, mot veckan före", () => {
  const veckor = [{ week: "v47", a: 1 }, { week: "v48", a: 2 }, { week: "v49", a: 3 }];
  assert.deepEqual(veckansUtfall(veckor), { nu: { week: "v49", a: 3 }, forra: { week: "v48", a: 2 } });
  assert.deepEqual(veckansUtfall([{ week: "v49", a: 3 }]), { nu: { week: "v49", a: 3 }, forra: null });
  assert.equal(veckansUtfall([]), null);
});

test("ingressen nämner målet efter produkterna: svaret, leadet eller båda", () => {
  const alla = { andra: true, prova: true };
  assert.equal(komIgangIngress({ leads: false, support: true }, alla)?.mal, "svar");
  assert.equal(komIgangIngress({ leads: true, support: false }, alla)?.mal, "lead");
  assert.equal(komIgangIngress({ leads: true, support: true }, alla)?.mal, "bada");
  assert.equal(komIgangIngress({ leads: false, support: false }, alla), null);
});

test("varje steg följer sin mottagares skrivrätt: provstegen som test, inställningarna stängda", () => {
  // Kundbesöket: testkörning och testchatt släpps igenom som test, inställningarna inte.
  const besok = { andra: false, prova: true };
  assert.equal(stegetFar("korning", besok), true);
  assert.equal(stegetFar("testchatt", besok), true);
  assert.equal(stegetFar("kunskapsbas", besok), false);
  assert.equal(stegetFar("malgrupp", besok), false);
  assert.equal(stegetFar("rost", besok), false);
  // Läsrollen får inget, den som får ändra arbetsytan får allt.
  for (const s of komIgangSteg({ leads: true, support: true })) {
    assert.equal(stegetFar(s, { andra: false, prova: false }), false);
    assert.equal(stegetFar(s, { andra: true, prova: true }), true);
  }
});

test("ingressens läge: alla steg, bara provstegen (kundbesöket) eller inga (läsrollen)", () => {
  const p = { leads: true, support: true };
  assert.equal(komIgangIngress(p, { andra: true, prova: true })?.lage, "alla");
  assert.equal(komIgangIngress(p, { andra: false, prova: true })?.lage, "prova");
  assert.equal(komIgangIngress(p, { andra: false, prova: false })?.lage, "las");
  assert.equal(komIgangIngress({ leads: true, support: false }, { andra: false, prova: true })?.lage, "prova");
});

test("kundbesöket öppnar dialogen för en testkörning, läsrollen körningarna", () => {
  const installning = (n: string) => `/dashboard/installningar/${n}`;
  const besok = { andra: false, prova: true };
  assert.equal(stegHref("korning", { bas: "/dashboard", installning, skriv: stegetFar("korning", besok), forslagVantar: false }), "/dashboard/leads/korningar?ny=1");
  assert.equal(stegHref("korning", { bas: "/dashboard", installning, skriv: stegetFar("korning", { andra: false, prova: false }), forslagVantar: false }), "/dashboard/leads/korningar");
});


// -- P1 Redo att skicka: beredskapens steg ------------------------------------------------

test("med Leads står uppgifterna i utskicken efter första körningen, aldrig utan Leads", () => {
  assert.deepEqual(komIgangSteg({ leads: true, support: false }, ["foretagsnamn", "policylank"]), ["malgrupp", "korning", "foretagsnamn", "policylank", "rost"]);
  assert.deepEqual(komIgangSteg({ leads: false, support: true }, ["policylank"]), ["kunskapsbas", "testchatt", "rost"]);
});

test("stegen leder till fältet under Företaget", () => {
  const installning = (n: string) => `/dashboard/installningar/${n}`;
  assert.equal(stegHref("policylank", { bas: "/dashboard", installning, skriv: true, forslagVantar: false }), "/dashboard/installningar/foretaget#kund-policy");
  assert.equal(stegHref("foretagsnamn", { bas: "/dashboard", installning, skriv: true, forslagVantar: false }), "/dashboard/installningar/foretaget#kund-foretagsnamn");
  assert.equal(stegetFar("policylank", { andra: false, prova: true }), false);
});

test("kortet står kvar efter första körningen så länge en uppgift saknas", () => {
  const korts = { iris: { laddad: true, fel: false, korningar: 1 } };
  assert.equal(visaKomIgang(underlag({ ...korts, beredskap: { laddad: true, kravKvar: true } })), true);
  assert.equal(visaKomIgang(underlag({ ...korts, beredskap: { laddad: true, kravKvar: false } })), false);
  assert.equal(visaKomIgang(underlag({ ...korts, beredskap: { laddad: false, kravKvar: true } })), false);
  // Aldrig i demon, och aldrig utan Leads.
  assert.equal(visaKomIgang(underlag({ ...korts, demo: true, beredskap: { laddad: true, kravKvar: true } })), false);
  assert.equal(visaKomIgang(underlag({ leads: false, ...korts, usage: { laddad: true, fel: false, ejAktiverad: false, dagar: [dag("2026-11-30", 1)] }, beredskap: { laddad: true, kravKvar: true } })), false);
});

// -- P2: steget Välj hur ni skickar ---------------------------------------------------------

test("steget Välj hur ni skickar: före namnet, till sidan Mejl, och bara för den som får välja", () => {
  assert.deepEqual(komIgangSteg({ leads: true, support: false }, ["mejlval", "foretagsnamn", "policylank"]), [
    "malgrupp",
    "korning",
    "mejlval",
    "foretagsnamn",
    "policylank",
    "rost"
  ]);
  const installning = (n: string) => `/dashboard/installningar/${n}`;
  const l = { bas: "/dashboard", installning, skriv: true, forslagVantar: false };
  assert.equal(stegHref("mejlval", l), "/dashboard/installningar/mejl#mejl-satt");
  assert.equal(stegHref("mejlval", { ...l, ankare: "mejl-svar" }), "/dashboard/installningar/mejl#mejl-svar");
  // Säljaren får ändra inställningar men inte välja hur mejlen skickas (tillägg A punkt 6).
  assert.equal(stegetFar("mejlval", { andra: true, prova: true }), true);
  assert.equal(stegetFar("mejlval", { andra: true, prova: true, valjaMejl: false }), false);
  assert.equal(stegetFar("mejlval", { andra: false, prova: true, valjaMejl: true }), false);
  assert.equal(stegetFar("policylank", { andra: true, prova: true, valjaMejl: false }), true);
});
