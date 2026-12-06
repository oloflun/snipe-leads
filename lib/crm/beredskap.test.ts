/**
 * Redo att skicka (P1): beredskapens logik. Kör: node --test "lib/**\/*.test.ts"
 *
 * Buddy (2026-12-04) fastnade på en spärr som ingen yta nämnde. Kraven kommer
 * från backenden; här prövas vart de leder och vad som stänger Godkänn.
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { readFileSync } from "node:fs";
import {
  beredskapForKo,
  beredskapStart,
  beredskapSvar,
  fragaOmKrav,
  komIgangKrav,
  kravHref,
  kravUrDetalj,
  kravlank,
  kravtext,
  kundenHarKravKvar,
  policyObekraftad,
  stangerGodkann,
  stopparAlla,
  stopparPersonliga,
  tomtBeredskapslage,
  unikaKravlankar,
  type Beredskap,
  type Krav,
  type Kravsvar
} from "./beredskap.ts";
import { faltAttRatta, sparfeltext, VisatVidFalt } from "./sparfel.ts";

const L = (sv: string) => ({ sv, en: `${sv} (en)` });

function krav(nyckel: string, mer: Partial<Krav> = {}): Krav {
  return {
    nyckel,
    slag: "krav",
    uppfyllt: false,
    stoppar: null,
    galler: null,
    rubrik: L(nyckel),
    lage: L(nyckel),
    atgard: null,
    atgardas_av: "kund",
    falt: null,
    ...mer
  };
}

const policy = krav("policylank", {
  stoppar: "personlig",
  atgard: { etikett: L("Fyll i"), sektion: "foretaget", flik: null, ankare: "kund-policy" },
  falt: "policy_url"
});

test("åtgärden leder till sektionen, fliken och fältet", () => {
  assert.equal(kravHref(policy, "/dashboard", ["leads"]), "/dashboard/installningar/foretaget#kund-policy");
  const signatur = krav("signatur", { atgard: { etikett: L("x"), sektion: "iris", flik: "utskick", ankare: "iris-signatur" } });
  assert.equal(kravHref(signatur, "/forhandsvisning/crm", ["leads"]), "/forhandsvisning/crm/installningar/iris?flik=utskick#iris-signatur");
});

test("en sektion arbetsytan inte har ger ingen länk, och Snajps krav ingen åtgärd", () => {
  const regler = krav("regler", { atgard: { etikett: L("Öppna"), sektion: "kundtjanst", flik: null, ankare: null } });
  assert.equal(kravHref(regler, "/dashboard", ["leads"]), null);
  assert.equal(kravHref(regler, "/dashboard", ["leads", "support"]), "/dashboard/installningar/kundtjanst");
  // P2: svarsvägen åtgärdas på sidan Mejl, som finns med Leads eller Support.
  const svarsvag = krav("svarsvag", { atgardas_av: "agare", atgard: { etikett: L("Ange"), sektion: "mejl", flik: null, ankare: "mejl-svar" } });
  assert.equal(kravHref(svarsvag, "/dashboard", ["leads"]), "/dashboard/installningar/mejl#mejl-svar");
  assert.equal(kravHref(krav("fot", { atgardas_av: "snajp" }), "/dashboard", ["leads"]), null);
});

test("stopparAlla och stopparPersonliga skiljer namnet från policylänken", () => {
  const b: Beredskap = { redo: false, krav: [krav("foretagsnamn", { stoppar: "alla" }), policy, krav("autopilot", { slag: "info" })] };
  assert.deepEqual(stopparAlla(b).map((k) => k.nyckel), ["foretagsnamn"]);
  assert.deepEqual(stopparPersonliga(b).map((k) => k.nyckel), ["policylank"]);
  assert.deepEqual(stopparAlla(null), []);
});

test("Godkänn stängs bara av krav som gäller utkastets mottagare, aldrig av testläget", () => {
  const b: Beredskap = {
    redo: false,
    krav: [{ ...policy, galler: true }, krav("testlage", { stoppar: "alla", galler: true }), krav("signatur", { galler: false })]
  };
  assert.deepEqual(stangerGodkann(b).map((k) => k.nyckel), ["policylank"]);
  assert.deepEqual(stangerGodkann({ redo: true, krav: [{ ...policy, galler: false }] }), []);
});

test("Kom igång visar namnet och policylänken och står kvar tills båda är ifyllda", () => {
  const namn = krav("foretagsnamn", { uppfyllt: true });
  const b: Beredskap = { redo: true, krav: [namn, policy, krav("signatur"), krav("testlage", { stoppar: "alla" })] };
  assert.deepEqual(komIgangKrav(b).map((k) => k.nyckel), ["foretagsnamn", "policylank"]);
  assert.equal(kundenHarKravKvar(b), true);
  assert.equal(kundenHarKravKvar({ redo: true, krav: [namn, { ...policy, uppfyllt: true, stoppar: null }] }), false);
  // Ett platshållarnamn stoppar inte men är inte ifyllt.
  assert.equal(kundenHarKravKvar({ redo: true, krav: [krav("foretagsnamn"), { ...policy, uppfyllt: true }] }), true);
  assert.equal(kundenHarKravKvar(null), false);
});

// ---------------------------------------------------------------------------
// Kravet bakom ett stopp, på varje väg som godkänner och skickar (P2, granskningen av P1)
// ---------------------------------------------------------------------------

const mejlval: Kravsvar = { nyckel: "mejlval", atgardas_av: "agare", atgard: { etikett: L("Välj hur ni skickar"), sektion: "mejl", flik: null, ankare: "mejl-satt" } };

test("kravlänken leder till fältet, och den som inte får välja får veta att en admin behöver göra det", () => {
  assert.equal(kravlank(null, "/dashboard", ["leads"], true), null);
  assert.equal(kravlank(undefined, "/dashboard", ["leads"], true), null);
  // Ägaren får vägen till Mejl.
  assert.deepEqual(kravlank(mejlval, "/dashboard", ["leads"], true), {
    nyckel: "mejlval",
    etikett: L("Välj hur ni skickar"),
    href: "/dashboard/installningar/mejl#mejl-satt",
    not: null
  });
  // Säljaren och läsaren får ingen länk som inte hjälper, utan beskedet (tillägg A punkt 6).
  const utan = kravlank(mejlval, "/dashboard", ["leads"], false);
  assert.equal(utan?.href, null);
  // Rollerna som får välja: ägaren och admin (bildfynd B7; beslutet 2026-12-06 lade till admin).
  assert.equal(utan?.not?.sv, "Be arbetsytans ägare eller en admin välja hur ni skickar under Inställningar, Mejl.");
  assert.equal(utan?.not?.en, "Ask the workspace owner or an admin to choose how you send under Settings, Email.");
  // De andra kraven som ägaren och admin åtgärdar säger samma sak med sina ord.
  const svar = kravlank({ ...mejlval, nyckel: "svarsvag" }, "/dashboard", ["leads"], false);
  assert.equal(svar?.href, null);
  assert.equal(svar?.not?.sv, "Be arbetsytans ägare eller en admin göra det under Inställningar, Mejl.");
  assert.match(svar?.not?.en ?? "", /owner or an admin/);
  // Kundens egna fält: länken, för alla.
  const namn: Kravsvar = { nyckel: "foretagsnamn", atgardas_av: "kund", atgard: { etikett: L("Fyll i"), sektion: "foretaget", flik: null, ankare: "foretagsnamn" } };
  assert.equal(kravlank(namn, "/dashboard", ["leads"], false)?.href, "/dashboard/installningar/foretaget#foretagsnamn");
  // Snajps sak: ingen länk, men beskedet.
  assert.deepEqual(kravlank({ nyckel: "fot", atgardas_av: "snajp", atgard: null }, "/dashboard", ["leads"], true)?.not, { sv: "Snajp ordnar det.", en: "Snajp sorts it out." });
  // Ett kundkrav utan väg (sektionen finns inte för produkterna) ger ingenting att visa.
  assert.equal(kravlank({ ...namn, atgard: { ...namn.atgard!, sektion: "iris" } }, "/dashboard", ["support"], true), null);
});

test("kravlänkarna samlas en per krav, i den ordning de kom", () => {
  const a = kravlank(mejlval, "/dashboard", ["leads"], true);
  const b = kravlank({ nyckel: "fot", atgardas_av: "snajp", atgard: null }, "/dashboard", ["leads"], true);
  assert.deepEqual(unikaKravlankar([a, null, a, b, undefined]).map((l) => l.nyckel), ["mejlval", "fot"]);
  assert.deepEqual(unikaKravlankar([]), []);
});

test("kravet läses ur felsvaret när ett utskick i mängd stoppas (409 krav)", () => {
  const detail = { kod: "krav", code: "krav", message: "Ni har inte valt.", meddelande: "Ni har inte valt.", message_en: "You have not chosen.", krav: { ...mejlval, rubrik: L("Hur ni skickar"), falt: "mejlval" } };
  assert.equal(kravUrDetalj(detail)?.nyckel, "mejlval");
  assert.equal(kravUrDetalj(detail)?.atgardas_av, "agare");
  assert.equal(kravUrDetalj(detail)?.atgard?.ankare, "mejl-satt");
  for (const skrap of [null, "text", [], {}, { krav: null }, { krav: "mejlval" }, { krav: { atgard: null } }, { krav: { nyckel: 3 } }]) assert.equal(kravUrDetalj(skrap), null);
  // Ett okänt värde på vem som åtgärdar räknas som kundens: hellre en länk än ett tyst stopp.
  assert.equal(kravUrDetalj({ krav: { nyckel: "x", atgardas_av: "annan", atgard: null } })?.atgardas_av, "kund");
});

// Bildfynd B7 (granskningen av P2 2026-12-05): texten till säljaren var fem
// meningar och blandade admin och ägare. Två meningar och en roll, ägaren.
test("kravets text på Godkänn säger kort att ägaren väljer, för den som inte får", () => {
  const k = { ...krav("mejlval", { atgardas_av: "agare" }), lage: { sv: "Ni har inte valt hur ni skickar mejl.", en: "You have not chosen how you send email." } };
  assert.equal(kravtext(k, true).sv, "Ni har inte valt hur ni skickar mejl.");
  assert.equal(kravtext(k, false).sv, "Inget mejl går ut förrän ni valt hur ni skickar. Be arbetsytans ägare eller en admin välja under Inställningar, Mejl.");
  assert.equal(kravtext(k, false).en, "No email goes out until you have chosen how you send. Ask the workspace owner or an admin to choose under Settings, Email.");
  // De andra kraven som bara ägaren åtgärdar: läget och en mening om ägaren.
  const svar = { ...krav("svarsvag", { atgardas_av: "agare" }), lage: { sv: "Svaren har ingenstans att ta vägen.", en: "Replies have nowhere to go." } };
  assert.equal(kravtext(svar, false).sv, "Svaren har ingenstans att ta vägen. Be arbetsytans ägare eller en admin göra det under Inställningar, Mejl.");
  // Ett krav kunden själv åtgärdar får ingen sådan rad.
  assert.equal(kravtext(krav("foretagsnamn"), false).sv, krav("foretagsnamn").lage.sv);
});

test("anropen bär kravet och den engelska texten, och varje väg som skickar visar kravlänkarna", () => {
  const las = (v: string) => readFileSync(new URL(`../../${v}`, import.meta.url), "utf8");
  const anrop = las("lib/crm/iris/anrop.ts");
  assert.ok(anrop.includes("kravUrDetalj(kropp?.detail)"), "IrisFel bär inte kravet");
  assert.ok(anrop.includes("message_en"), "den engelska texten läses inte ur message_en");
  for (const fil of ["iris/UtkastVy.tsx", "iris/KorningVy.tsx", "iris/KampanjerVy.tsx", "iris/Konversation.tsx", "iris/LeadsVy.tsx"]) {
    const kod = las(`components/crm/app/${fil}`);
    assert.ok(kod.includes("<Kravlankar"), `${fil} visar inte kravlänkarna`);
    assert.ok(kod.includes("useKravlank(bas)"), `${fil} räknar inte fram kravlänken`);
  }
});

// ---------------------------------------------------------------------------
// Kom igång: steget Välj hur ni skickar (P2 steg 10)
// ---------------------------------------------------------------------------

const TILL_SATT = { etikett: L("Välj hur ni skickar"), sektion: "mejl", flik: null, ankare: "mejl-satt" };
const TILL_SVAR = { etikett: L("Ange vart svaren går"), sektion: "mejl", flik: null, ankare: "mejl-svar" };

function mejlkrav(lage: "tomt" | "saknas" | "svarsvag" | "vidare" | "klart"): Krav[] {
  const agare = { atgardas_av: "agare" as const };
  if (lage === "tomt")
    return [
      krav("mejlval", { ...agare, stoppar: "alla", atgard: TILL_SATT, falt: "mejlval" }),
      krav("avsandare", { ...agare, atgard: TILL_SATT, falt: "avsandare" }),
      krav("svarsvag", { ...agare, atgard: TILL_SVAR, falt: "svarsvag" })
    ];
  const val = krav("mejlval", { ...agare, uppfyllt: true, stoppar: "alla", atgard: TILL_SATT, falt: "mejlval" });
  if (lage === "saknas")
    return [val, krav("avsandare", { ...agare, stoppar: "alla", atgard: TILL_SATT, falt: "avsandare" }), krav("svarsvag", { ...agare, atgard: TILL_SVAR, falt: "svarsvag" })];
  const fran = krav("avsandare", { ...agare, uppfyllt: true, stoppar: "alla", atgard: TILL_SATT, falt: "avsandare", lage: L("Leadsmejlen går från x") });
  if (lage === "svarsvag") return [val, fran, krav("svarsvag", { ...agare, stoppar: "alla", atgard: TILL_SVAR, falt: "svarsvag", lage: L("Svaren har ingenstans att ta vägen") })];
  // Svaren går till en adress och syns inte i Snajp: en upplysning, inget hinder.
  if (lage === "vidare") return [val, fran, krav("svarsvag", { ...agare, stoppar: null, atgard: TILL_SVAR, falt: "svarsvag" })];
  return [val, fran, krav("svarsvag", { ...agare, uppfyllt: true, stoppar: "alla", atgard: TILL_SVAR, falt: "svarsvag" })];
}

test("Kom igång: steget Välj hur ni skickar står först av uppgifterna och bär det som hindrar", () => {
  const namn = krav("foretagsnamn", { uppfyllt: true });
  const med = (lage: Parameters<typeof mejlkrav>[0]): Beredskap => ({ redo: false, krav: [namn, { ...policy, uppfyllt: true }, ...mejlkrav(lage)] });

  // Ordningen: mejlvalet stoppar allt, så det står före namnet och policylänken.
  assert.deepEqual(komIgangKrav(med("tomt")).map((k) => k.nyckel), ["mejlval", "foretagsnamn", "policylank"]);

  // Inget val: steget är ogjort och leder till valet.
  const tomt = komIgangKrav(med("tomt"))[0];
  assert.equal(tomt.uppfyllt, false);
  assert.equal(tomt.falt, "mejlval");
  assert.equal(tomt.atgard?.ankare, "mejl-satt");
  assert.equal(kundenHarKravKvar(med("tomt")), true);

  // Valet är gjort men avsändaren saknas: steget är ogjort, och hindret är avsändaren.
  const saknas = komIgangKrav(med("saknas"))[0];
  assert.equal(saknas.uppfyllt, false);
  assert.equal(saknas.falt, "avsandare");

  // Svaren har ingenstans att ta vägen: steget leder till Namn och svar.
  const svar = komIgangKrav(med("svarsvag"))[0];
  assert.equal(svar.uppfyllt, false);
  assert.equal(svar.falt, "svarsvag");
  assert.equal(svar.atgard?.ankare, "mejl-svar");
  assert.equal(svar.lage.sv, "Svaren har ingenstans att ta vägen");
  assert.equal(kundenHarKravKvar(med("svarsvag")), true);

  // Klart: steget bockas av och säger varifrån mejlen går. En upplysning hindrar inte.
  for (const lage of ["klart", "vidare"] as const) {
    const klart = komIgangKrav(med(lage))[0];
    assert.equal(klart.nyckel, "mejlval");
    assert.equal(klart.uppfyllt, true, lage);
    assert.equal(klart.lage.sv, "Leadsmejlen går från x");
    assert.equal(kundenHarKravKvar(med(lage)), false, lage);
  }

  // En backend utan mejlkraven (före P2) ger inget steg.
  assert.deepEqual(komIgangKrav({ redo: true, krav: [namn, policy] }).map((k) => k.nyckel), ["foretagsnamn", "policylank"]);
});

test("en policylänk som sökningen hittat är obekräftad tills kunden sparat den", () => {
  const lank = "https://exempelbolaget.test/integritetspolicy";
  assert.equal(policyObekraftad({ policy_url: lank, policy_url_kalla: "webbplats" }), true);
  // Sparad av kunden eller admin: märkningen är borta.
  assert.equal(policyObekraftad({ policy_url: lank, policy_url_kalla: null }), false);
  assert.equal(policyObekraftad({ policy_url: lank }), false);
  // Ingen länk, inget att kontrollera (också om märkningen skulle stå kvar).
  assert.equal(policyObekraftad({ policy_url: null, policy_url_kalla: "webbplats" }), false);
  assert.equal(policyObekraftad(null), false);

  // Fältet visar märkningen och låter kunden spara den oförändrad.
  const kort = readFileSync(new URL("../../components/crm/app/installningar/UtskicksuppgifterKort.tsx", import.meta.url), "utf8");
  assert.match(kort, /policyObekraftad\(sparat\)/);
  assert.match(kort, /Hittad på er webbplats/);
  assert.match(kort, /Found on your website/);
  assert.match(kort, /k === "policy_url" && obekraftad/);
});

// Granskningen 2026-12-05 (P1 rättning 8). Hooken bakom Godkänn höll kvar förra utkastets
// beredskap när ett nytt utkast öppnades, lät ett sent svar skriva över ett nyare, och lät
// ett lås stå kvar när omläsningen föll.
const stoppad: Beredskap = { redo: true, krav: [krav("policylank", { stoppar: "personlig", galler: true })] };
const fri: Beredskap = { redo: true, krav: [krav("policylank", { uppfyllt: true, galler: false })] };

test("ett nytt utkast börjar utan det förra utkastets lås", () => {
  let l = beredskapStart(tomtBeredskapslage("ko-1"), "ko-1", 1);
  l = beredskapSvar(l, "ko-1", 1, stoppad);
  assert.equal(stangerGodkann(l.beredskap).length, 1);
  // Samma utkast läses om: det gamla svaret står kvar tills det nya kommer.
  const omlast = beredskapStart(l, "ko-1", 2);
  assert.equal(omlast.beredskap, stoppad);
  assert.equal(omlast.laddad, true);
  // Ett annat utkast öppnas: inget lås och inget "laddad" förrän dess eget svar kommit.
  const nytt = beredskapStart(l, "ko-2", 2);
  assert.deepEqual(nytt, { nyckel: "ko-2", lopnr: 2, beredskap: null, laddad: false, fel: false });
  // Också innan effekten hunnit köra: läget för ett annat utkast visas aldrig.
  assert.deepEqual(beredskapForKo(l, "ko-2"), tomtBeredskapslage("ko-2"));
  assert.equal(beredskapForKo(l, "ko-1"), l);
});

test("ett svar som kommer i fel ordning kastas", () => {
  let l = beredskapStart(tomtBeredskapslage("ko-1"), "ko-1", 1);
  l = beredskapStart(l, "ko-1", 2);
  // Det nyare svaret kommer först, det äldre sist.
  l = beredskapSvar(l, "ko-1", 2, fri);
  const efter = beredskapSvar(l, "ko-1", 1, stoppad);
  assert.equal(efter, l);
  assert.equal(stangerGodkann(efter.beredskap).length, 0);
  // Ett svar för ett utkast som inte längre är öppet kastas också.
  const bytt = beredskapStart(l, "ko-2", 3);
  assert.equal(beredskapSvar(bytt, "ko-1", 2, stoppad), bytt);
});

test("en omläsning som faller lämnar inget lås kvar", () => {
  let l = beredskapStart(tomtBeredskapslage("ko-1"), "ko-1", 1);
  l = beredskapSvar(l, "ko-1", 1, stoppad);
  l = beredskapStart(l, "ko-1", 2);
  l = beredskapSvar(l, "ko-1", 2, null);
  assert.deepEqual(l, { nyckel: "ko-1", lopnr: 2, beredskap: null, laddad: true, fel: true });
  assert.equal(stangerGodkann(l.beredskap).length, 0);
  // Nästa lyckade läsning tar bort felet.
  l = beredskapSvar(beredskapStart(l, "ko-1", 3), "ko-1", 3, fri);
  assert.deepEqual([l.fel, l.laddad, l.beredskap], [false, true, fri]);
});

test("hooken använder övergångarna och kastar svar efter avmontering", () => {
  const kod = readFileSync(new URL("../../components/crm/app/beredskap.tsx", import.meta.url), "utf8");
  for (const namn of ["beredskapStart", "beredskapSvar", "beredskapForKo", "tomtBeredskapslage"]) assert.ok(kod.includes(namn), namn);
  assert.ok(!kod.includes("setBeredskap("), "hooken ska inte sätta beredskapen förbi övergångarna");
  assert.ok(kod.includes("levande"), "svar efter avmontering ska kastas");
});

// Granskningen av P1 2026-12-05: kortet Arbetsytan sträcktes till det högre kortets höjd på bred
// skärm och fick ett stort tomrum. `items-start` på rutnätet räckte inte: Panelkortets höjd är
// 100 procent, och hos ett rutnätsbarn räknas procenten mot radens höjd. Varje kort står därför i
// ett eget omslag, som är rutnätsbarnet och har sin egen höjd. Uppmätt i webbläsaren: 647 px för
// båda korten före, 250 och 647 efter (1440 px brett).
test("Företagets kort står i egna omslag, så att det kortare kortet behåller sin höjd", () => {
  const kod = readFileSync(new URL("../../components/crm/app/installningar/ForetagetSektion.tsx", import.meta.url), "utf8");
  const start = kod.indexOf("min-[1360px]:grid-cols-2");
  assert.ok(start > 0 && kod.slice(start - 80, start).includes("items-start"), "rutnätet ska ha items-start");
  const rutnat = kod.slice(start);
  const foreKort = (tagg: string) => {
    const i = rutnat.indexOf(tagg);
    assert.ok(i > 0, tagg);
    return rutnat.slice(0, i).trimEnd();
  };
  for (const tagg of ["<Panelkort", "<UtskicksuppgifterKort"]) {
    assert.ok(foreKort(tagg).endsWith('<div className="min-w-0">'), `${tagg} ska stå i ett eget omslag`);
  }
});

// Orkestratörens bildfynd 2026-12-06 (fel-policy-1440): ett fel som står vid sitt fält
// stod en gång till vid knappen ("Ändringen sparades inte: Policylänken ska vara …").
// Felet står vid fältet; raden vid knappen säger bara att ändringen inte sparades.
test("ett fel vid sitt fält upprepas inte vid knappen", () => {
  // `mening` står för `feltext` (lib/crm/iris/installningar.ts), som läser CrmFel.
  const mening = (e: unknown) => (e instanceof Error ? { sv: e.message, en: e.message } : { sv: "?", en: "?" });
  const fel = new Error("Policylänken ska vara en webbadress.");
  assert.deepEqual(sparfeltext(new VisatVidFalt(fel), mening), { sv: "Ändringen sparades inte.", en: "The change was not saved." });
  // Ett fel utan fält bär fortfarande sin mening vid knappen.
  assert.deepEqual(sparfeltext(new Error("Tjänsten svarar inte."), mening), {
    sv: "Ändringen sparades inte: Tjänsten svarar inte.",
    en: "The change was not saved: Tjänsten svarar inte."
  });
  // Kontrollen före sparningen räknar fälten i stället för att alltid säga "ett fält".
  assert.deepEqual(faltAttRatta(1), { sv: "Ett fält behöver rättas innan uppgifterna kan sparas.", en: "A field needs fixing before the details can be saved." });
  assert.deepEqual(faltAttRatta(2), { sv: "2 fält behöver rättas innan uppgifterna kan sparas.", en: "2 fields need fixing before the details can be saved." });

  const delar = readFileSync(new URL("../../components/crm/app/installningar/iris/delar.tsx", import.meta.url), "utf8");
  assert.match(delar, /sparfeltext\(orsak, feltext\)/, "korts sparning använder sparfeltext");
  const kort = readFileSync(new URL("../../components/crm/app/installningar/UtskicksuppgifterKort.tsx", import.meta.url), "utf8");
  assert.match(kort, /throw new VisatVidFalt\(orsak\)/, "kortet märker felet som visat vid fältet");
  assert.match(kort, /faltAttRatta\(Object\.keys\(fel\)\.length\)/);
  assert.doesNotMatch(kort, /Ett fält behöver rättas/);
});

// Bildfynd B4 (granskningen av P2 2026-12-05): användaren tryckte Godkänn och
// skicka i kampanjens panel, och stoppet ritades i listan bakom panelen,
// avklippt. Utfallet visas där användaren startade det: i panelens fot,
// ovanför knapparna, som konversationen gör.
test("kampanjens stopp står i panelen när panelen är öppen, inte i listan bakom", () => {
  const vy = readFileSync(new URL("../../components/crm/app/iris/KampanjerVy.tsx", import.meta.url), "utf8");
  const skicka = vy.slice(vy.indexOf("async function skickaKampanjen"), vy.indexOf("function stoppIPanel"));
  assert.match(skicka, /stoppIPanel\(id, /, "startfelet går inte till panelen");
  assert.doesNotMatch(skicka, /\bsag\(\{ fel: true/, "startfelet ritas fortfarande i listan");
  const panel = vy.slice(vy.indexOf("function KampanjPanel("));
  const fot = panel.slice(panel.indexOf("footer={"));
  assert.match(fot, /data-kampanjstopp/);
  assert.ok(fot.indexOf("data-kampanjstopp") < fot.indexOf("<HStack"), "stoppet står inte ovanför knapparna");
  assert.match(fot, /<Kravlankar lankar=\{stopp\.lankar\} \/>/);
});

// B4, andra halvan: utkastlistans felrad (från en åtgärd på flera markerade)
// ritades avklippt bakom den öppna utkastpanelen, där kravet redan står. Raden
// döljs medan panelen är öppen och kommer tillbaka när den stängs.
test("utkastlistans felrad ritas inte bakom den öppna utkastpanelen", () => {
  const vy = readFileSync(new URL("../../components/crm/app/iris/UtkastVy.tsx", import.meta.url), "utf8");
  assert.match(vy, /\{besked && !oppen \? \(/);
});

// Bildfynd B5: körningen visade samma stopp två gånger, i felraden överst och
// i en röd toast. Felraden står i flikarna Översikt och Leads; där räcker den.
test("körningens besked visas en gång: ingen toast när felraden syns", () => {
  const vy = readFileSync(new URL("../../components/crm/app/iris/KorningVy.tsx", import.meta.url), "utf8");
  const saga = vy.slice(vy.indexOf("const saga = (b: Besked) => {"), vy.indexOf("};", vy.indexOf("const saga = (b: Besked) => {")));
  assert.ok(saga.length > 0);
  assert.match(saga, /if \(!radenSyns\) visa\(/);
  assert.match(vy, /const radenSyns = flik !== "bortvalda";/);
});

// B7: utkastpanelens notis satte ihop kravets läge och beskedet om ägaren, så
// säljaren läste fem meningar. Den som inte får åtgärda kravet får kravtext,
// samma korta text som Godkänn-knappens förklaring.
test("kravnotisen i panelen ger säljaren den korta texten", () => {
  const notis = readFileSync(new URL("../../components/crm/app/beredskap.tsx", import.meta.url), "utf8");
  const kropp = notis.slice(notis.indexOf("export function Kravnotis("));
  assert.match(kropp, /krav\.atgardas_av === "agare" && !far \? text\(kravtext\(krav, false\)\)/);
});

test("felraden har Fråga Snajp bredvid Åtgärda, och knappen öppnar Hjälprutan i ramen (P4)", () => {
  const las = (v: string) => readFileSync(new URL(`../../${v}`, import.meta.url), "utf8");
  const lankar = las("components/crm/app/Kravlankar.tsx");
  assert.match(lankar, /useHjalpOppnare\(\)/);
  assert.match(lankar, /sv: "Fråga Snajp", en: "Ask Snajp"/);
  // Utan hjälp i ramen (demon, utan inloggning) finns ingen knapp: ingen knapp som inte gör något.
  assert.match(lankar, /oppnaHjalp \?/);
  const ram = las("components/crm/app/CrmRam.tsx");
  assert.match(ram, /<HjalpOppnare varde=\{hjalp \? oppnaHjalp : null\}>/);
  const oppnare = las("components/crm/app/HjalpOppnare.tsx");
  assert.match(oppnare, /createContext<\(\(utkast\?: string\) => void\) \| null>\(null\)/);
  // Knappen skickar inga uppgifter: rutan går som förut genom hjälpens egna vägar (INV-HJALP-001/002).
  assert.doesNotMatch(oppnare, /fetch\(/);
});

// ---------------------------------------------------------------------------
// Fråga Snajp öppnar rutan med kravet (granskningen 2026-12-06, A4)
// ---------------------------------------------------------------------------

test("kravlänken bär kravets rubrik när svaret har den, och felsvaret läser den", () => {
  const medRubrik: Kravsvar = { ...mejlval, rubrik: L("Hur ni skickar mejl") };
  assert.deepEqual(kravlank(medRubrik, "/dashboard", ["leads"], true)?.rubrik, L("Hur ni skickar mejl"));
  assert.deepEqual(kravlank(medRubrik, "/dashboard", ["leads"], false)?.rubrik, L("Hur ni skickar mejl"));
  assert.equal(kravlank(mejlval, "/dashboard", ["leads"], true)?.rubrik, undefined);
  const detail = { krav: { ...mejlval, rubrik: L("Hur ni skickar mejl") } };
  assert.deepEqual(kravUrDetalj(detail)?.rubrik, L("Hur ni skickar mejl"));
  assert.equal(kravUrDetalj({ krav: { ...mejlval, rubrik: "text" } })?.rubrik, undefined);
});

test("frågan till Snajp nämner kraven med deras rubriker, på båda språken, och står osänd i fältet", () => {
  const a = kravlank({ ...mejlval, rubrik: { sv: "Hur ni skickar mejl", en: "How you send email" } }, "/dashboard", ["leads"], true)!;
  const b = kravlank({ nyckel: "fot", atgardas_av: "snajp", atgard: null, rubrik: { sv: "Den lagstadgade foten", en: "The legal footer" } }, "/dashboard", ["leads"], true)!;
  const fraga = fragaOmKrav([a, b]);
  assert.match(fraga.sv, /"Hur ni skickar mejl", "Den lagstadgade foten"/);
  assert.match(fraga.en, /"How you send email", "The legal footer"/);
  assert.doesNotMatch(fraga.en, /[åäöÅÄÖ]/);
  // Utan rubrik: en allmän fråga, aldrig en tom ruta eller kravets interna nyckel.
  const allman = fragaOmKrav([{ nyckel: "mejlval", etikett: L("x"), href: null, not: null }]);
  assert.ok(allman.sv.length > 10 && !allman.sv.includes("mejlval"));
  const las = (v: string) => readFileSync(new URL(`../../${v}`, import.meta.url), "utf8");
  // Knappen ger rutan frågan, ramen ger den till rutan, rutan lägger den i fältet utan att skicka.
  assert.match(las("components/crm/app/Kravlankar.tsx"), /onClick=\{\(\) => oppnaHjalp\(text\(fragaOmKrav\(lankar\)\)\)\}/);
  const ram = las("components/crm/app/CrmRam.tsx");
  assert.match(ram, /<HjalpRuta utkast=\{hjalpUtkast\} onStang=/);
  // Ramen ger aldrig `start`: med `start` blir rutans kort lokala (förhandsvisningen), och samtalet tappas.
  assert.doesNotMatch(ram, /<HjalpRuta[^>]*start=/);
  const ruta = las("components/snajp/HjalpRuta.tsx");
  assert.match(ruta, /hjalpUtkast=\{utkast\}/);
  const chat = las("components/snajp/SupportChat.tsx");
  const effekt = chat.slice(chat.indexOf("// Fråga Snajp i felraden"), chat.indexOf("// Fråga Snajp i felraden") + 500);
  assert.match(effekt, /setInput\(\(nu\) => nu \|\| hjalpUtkast\)/);
  assert.doesNotMatch(effekt, /send\(/);
});
