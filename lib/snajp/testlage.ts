/**
 * Testkundens läge i webben: svarets form, felkoderna och valideringen av
 * provperiodens start. Ren kod utan databas, så att den går att testa med
 * `node --test` (testlage.test.ts) och delas av serveråtgärden
 * (lib/actions/testlage.ts) och gränssnittet.
 *
 * Kontraktet står i docs/crm/TESTLAGE.md § 2. Backenden är
 * snajp-support/app/testlage.py.
 */
import { formateraOrgnr, orgnrFel } from "../orgnr.ts";

/** GET /api/snajp-support/testlage (backendens GET /api/testlage). */
export type Testlage = {
  /** Sant när kunden är i testläge: inget skickas, inga kopplingar, taket gäller. */
  testlage: boolean;
  /** Sant för en arbetsyta som skapades som testkund, också efter ett lyft. */
  testkund: boolean;
  /** Varför läget är lyft: "provperiod", "undantag" eller null. */
  lyft: "provperiod" | "undantag" | null;
  provperiod_start: string | null;
  /** Provperiodens sista dag, ÅÅÅÅ-MM-DD. */
  provperiod_slut: string | null;
  undantag: boolean;
  korningar_per_dygn: number;
  /** null när kunden inte är i testläge. */
  korningar_kvar_idag: number | null;
  /** Supportärenden per dygn i testläge (10): nya testchattar, testmejl och körningar av supportagenten. */
  arenden_per_dygn: number;
  /** Supportärenden kvar i dag; null utanför testläge. Eget tak, inte ur körningarnas. */
  arenden_kvar_idag: number | null;
  /** Högst så många meddelanden från kunden i ett supportärende i testläge (5). */
  max_meddelanden_per_arende: number;
  /** När taket nollställs (ISO-tid, nästa midnatt svensk tid); null utanför testläge. */
  nollstalls: string | null;
  max_leads_per_korning: number;
  max_rader_per_lista: number;
};

/** Backendens felkoder i testläge. */
export type TestlageKod = "testlage" | "testlage_dagstak" | "testlage_max" | "testlage_meddelanden";

export const TESTLAGE_KODER: readonly TestlageKod[] = ["testlage", "testlage_dagstak", "testlage_max", "testlage_meddelanden"];

/** Vilket tak ett `testlage_dagstak` gäller (`detail.tak`). */
export type TestlageTak = "korningar" | "arenden";

/** Läser `detail.tak` ur ett `testlage_dagstak`, eller null. */
export function testlageTak(detail: unknown): TestlageTak | null {
  if (!detail || typeof detail !== "object") return null;
  const tak = (detail as { tak?: unknown }).tak;
  return tak === "korningar" || tak === "arenden" ? tak : null;
}

/** Läser koden ur ett felsvars `detail`, eller null om felet inte gäller testläget. */
export function testlageKod(detail: unknown): TestlageKod | null {
  if (!detail || typeof detail !== "object") return null;
  const kod = (detail as { kod?: unknown; code?: unknown }).kod ?? (detail as { code?: unknown }).code;
  return typeof kod === "string" && (TESTLAGE_KODER as readonly string[]).includes(kod) ? (kod as TestlageKod) : null;
}

export type ProvperiodInput = {
  orgnr: string;
  faktureringsadress: { gata: string; postnummer: string; ort: string };
};

export type ValideradProvperiod = {
  /** "556824-9022" */
  orgnr: string;
  /** "Gata 1, 411 01 Ort", samma form som onboardingen och kundregistret. */
  faktureringsadress: string;
};

/** "41101" och "411 01" → "411 01". Allt annat → null. Samma regel som onboardingen. */
export function postnummer(rå: string): string | null {
  const siffror = (rå ?? "").replace(/\s/g, "");
  return /^\d{5}$/.test(siffror) ? `${siffror.slice(0, 3)} ${siffror.slice(3)}` : null;
}

/**
 * Samma validering som onboardingen (lib/actions/onboarding.ts): giltigt
 * organisationsnummer och en hel faktureringsadress med femsiffrigt
 * postnummer. Ger det validerade, eller ett felmeddelande på svenska och
 * engelska.
 */
export function valideraProvperiod(
  input: ProvperiodInput
): { ok: true; varde: ValideradProvperiod } | { ok: false; fel: { sv: string; en: string } } {
  const orgnrProblem = orgnrFel(input.orgnr ?? "");
  if (orgnrProblem) {
    return { ok: false, fel: { sv: orgnrProblem, en: "Check the organisation number. It has ten digits, for example 556824-9022." } };
  }
  const gata = (input.faktureringsadress?.gata ?? "").trim();
  const postnrRa = (input.faktureringsadress?.postnummer ?? "").trim();
  const ort = (input.faktureringsadress?.ort ?? "").trim();
  if (!gata || !postnrRa || !ort) {
    return {
      ok: false,
      fel: {
        sv: "Fyll i faktureringsadressen. Dit går fakturan efter gratisperioden.",
        en: "Fill in the billing address. The invoice goes there after the free period."
      }
    };
  }
  const postnr = postnummer(postnrRa);
  if (!postnr) {
    return { ok: false, fel: { sv: "Postnumret ska ha fem siffror.", en: "The postcode has five digits." } };
  }
  return { ok: true, varde: { orgnr: formateraOrgnr(input.orgnr), faktureringsadress: `${gata}, ${postnr} ${ort}` } };
}

/**
 * Produkttextens rader efter lyftet: testmärkningens organisationsnummerrad
 * byts mot det riktiga numret, och faktureringsadressen läggs till eller
 * byts. Övriga rader står kvar. Idempotent.
 */
export function produkttextEfterLyft(produkt: string, varde: ValideradProvperiod): string {
  const rader = (produkt ?? "").split("\n");
  let harOrgnr = false;
  let harAdress = false;
  const ut = rader.map((rad) => {
    if (rad.startsWith("Organisationsnummer:")) {
      harOrgnr = true;
      return `Organisationsnummer: ${varde.orgnr}`;
    }
    if (rad.startsWith("Faktureringsadress:")) {
      harAdress = true;
      return `Faktureringsadress: ${varde.faktureringsadress}`;
    }
    return rad;
  });
  if (!harOrgnr) ut.push(`Organisationsnummer: ${varde.orgnr}`);
  if (!harAdress) ut.push(`Faktureringsadress: ${varde.faktureringsadress}`);
  return ut.join("\n");
}

/**
 * Kundens webbplats ur affärskontextens produkttext (raden `Webbplats: …` som
 * onboardingen skriver, lib/actions/onboarding.ts). Provperiodens start söker
 * policylänken där: en kund som började med Testa först fick aldrig sökningen,
 * eftersom uppstarten hoppar över den för testarbetsytor. Null när raden saknas.
 */
export function webbplatsUrProdukttext(produkt: string | null | undefined): string | null {
  for (const rad of (produkt ?? "").split(/\r?\n/)) {
    if (rad.startsWith("Webbplats:")) return rad.slice("Webbplats:".length).trim() || null;
  }
  return null;
}

/**
 * Omkörningen av provperiodens sista steg (granskningens fynd 2, 2026-12-03): lyftet i
 * backenden gick igenom men arbetsytans `trial_slut` och `is_demo` skrevs inte. Knappen
 * Slutför anropar `startaProvperiod` utan uppgifter: de sparades redan före lyftet, och
 * ska inte krävas en gång till.
 *
 * Sant när inget av fälten är ifyllt.
 */
export function arOmkorning(input: ProvperiodInput): boolean {
  const a = input.faktureringsadress;
  return ![input.orgnr, a?.gata, a?.postnummer, a?.ort].some((v) => (v ?? "").trim() !== "");
}

/**
 * Provperiodens slutdatum att skriva i arbetsytan vid en omkörning, eller null när
 * backenden inte säger att provperioden redan är startad (då krävs uppgifterna som vanligt).
 */
export function slutForOmkorning(t: Pick<Testlage, "lyft" | "provperiod_slut"> | null): string | null {
  if (!t || t.lyft !== "provperiod") return null;
  return t.provperiod_slut && /^\d{4}-\d{2}-\d{2}$/.test(t.provperiod_slut) ? t.provperiod_slut : null;
}

/**
 * Den gamla DELADE testkunden (migration 038), som onboardingens reservväg
 * kopplar en testarbetsyta till när den egna kunden inte gick att skapa. Den är
 * alltid i testläge och kan inte lyftas: backenden svarar 409
 * `delad_testkund` (snajp-support/app/testlage.py).
 */
export function arDeladTestkund(slug: string | null | undefined): boolean {
  return slug === "testkund";
}

/** `testkund-<…>` eller den delade `testkund`: samma regel som backendens `ar_testkund_slug`. */
export function arTestkundSlug(slug: string | null | undefined): slug is string {
  return typeof slug === "string" && (slug === "testkund" || slug.startsWith("testkund-"));
}
