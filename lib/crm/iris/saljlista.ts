/**
 * Säljlistan i CRM:et (steg 4.9, LK-117 till LK-151): CRM:et över bolagen man
 * ringt, en per arbetsyta.
 *
 * Samma väg som dagens Leads › Listor › Säljlista: server actions i
 * `lib/actions/saljlista.ts`, som själva grindar inloggning, kundens egen vy
 * (aldrig demovyn eller ett kundbesök), tillägget `leadlists` och läsrollen
 * (LK-151). Vyn tar källan som ett värde (`Saljkalla`), så att demon och
 * förhandsvisningen kan svara ur minnet med exakt samma form.
 */
import { hamtaSaljlista, laggTillSaljrad, sattSaljstatus, taBortSaljrad, uppdateraSaljrad } from "@/lib/actions/saljlista";
import type { Localized } from "@/lib/i18n";
import { SALJLISTA_FALT, normaliseraFalt, type Saljfalt, type Saljfel, type Saljrad, type Saljstatus, type Saljsvar } from "@/lib/leads/saljlista";

export type Saljkalla = {
  hamta: () => Promise<Saljsvar<Saljrad[]>>;
  laggTill: (falt: Partial<Record<Saljfalt, string | null>>) => Promise<Saljsvar<Saljrad>>;
  uppdatera: (id: string, namn: Saljfalt, varde: string | null) => Promise<Saljsvar<Saljrad>>;
  sattStatus: (id: string, status: Saljstatus) => Promise<Saljsvar<Saljrad>>;
  taBort: (id: string) => Promise<Saljsvar<{ id: string }>>;
};

/** Den riktiga källan: server actions med grinden i varje funktion. */
export const SERVERKALLA: Saljkalla = {
  hamta: hamtaSaljlista,
  laggTill: laggTillSaljrad,
  uppdatera: uppdateraSaljrad,
  sattStatus: sattSaljstatus,
  taBort: taBortSaljrad
};

/** Felkoderna på båda språken (LK-117, LK-151). */
export const SALJFEL: Record<Saljfel, Localized> = {
  ej_inloggad: { sv: "Du är inte inloggad. Logga in igen och ladda om sidan.", en: "You are not signed in. Sign in again and reload the page." },
  fel_vy: { sv: "Säljlistan går bara att använda i din egen arbetsyta.", en: "The sales list can only be used in your own workspace." },
  saknar_tillagg: {
    sv: "Säljlistan ingår i tillägget Leadslistor. Hör av dig till oss så slår vi på det.",
    en: "The sales list is included in the Lead lists add-on. Get in touch and we will turn it on."
  },
  las_roll: { sv: "Ditt konto har läsbehörighet och kan inte ändra säljlistan.", en: "Your account is read-only and cannot change the sales list." },
  migration_saknas: {
    sv: "Säljlistans tabell finns inte i den här miljön än (migration 100). Kör migrationerna och ladda om sidan.",
    en: "The sales list table does not exist in this environment yet (migration 100). Run the migrations and reload the page."
  },
  databasfel: { sv: "Databasen svarade med ett fel. Försök igen.", en: "The database returned an error. Please try again." },
  namn_saknas: { sv: "Företagsnamn måste fyllas i.", en: "Company name is required." },
  okant_falt: { sv: "Okänt fält.", en: "Unknown field." },
  ogiltig_mejl: { sv: "Mejladressen ser inte giltig ut.", en: "The email address does not look valid." },
  ogiltigt_datum: { sv: "Datumet är ogiltigt. Använd ÅÅÅÅ-MM-DD.", en: "The date is invalid. Use YYYY-MM-DD." },
  for_lang: { sv: "Texten är för lång för fältet.", en: "The text is too long for the field." },
  finns_inte: { sv: "Företaget finns inte längre i listan. Ladda om sidan.", en: "The company is no longer in the list. Reload the page." }
};

/** Statusen (migration 104): hur samtalet gick. Tonen är objektfärgernas. */
export const SALJSTATUS: { v: Exclude<Saljstatus, "">; namn: Localized; ton: "mossa" | "bla" | "fara" | "ockra" }[] = [
  { v: "salt", namn: { sv: "Sålt", en: "Sold" }, ton: "mossa" },
  { v: "signering", namn: { sv: "Väntar på signering", en: "Awaiting signing" }, ton: "bla" },
  { v: "nej", namn: { sv: "Nej", en: "No" }, ton: "fara" },
  { v: "ej_svar", namn: { sv: "Ej svar", en: "No answer" }, ton: "ockra" }
];

export const FALTNAMN: Record<Saljfalt, Localized> = {
  foretagsnamn: { sv: "Företagsnamn", en: "Company name" },
  orgnr: { sv: "Organisationsnummer", en: "Company reg. no." },
  kontaktperson: { sv: "Kontaktperson", en: "Contact person" },
  kontaktnummer: { sv: "Kontaktnummer", en: "Phone number" },
  kontaktmail: { sv: "Kontaktmail", en: "Contact email" },
  senast_kontaktad: { sv: "Senast kontaktad", en: "Last contacted" },
  anteckningar: { sv: "Anteckningar/Info", en: "Notes/Info" }
};

/**
 * En källa i minnet med serverns regler (normalisering, krav på namn). Demon
 * (LK-117: "Demon är ifylld med påhittade bolag") och förhandsvisningen.
 */
export function minneskalla(start: readonly Saljrad[]): Saljkalla {
  let rader: Saljrad[] = start.map((r) => ({ ...r }));
  let nr = 0;
  const nu = () => new Date().toISOString();
  return {
    hamta: async () => ({ ok: true, data: rader.map((r) => ({ ...r })) }),
    laggTill: async (falt) => {
      const v = {} as Record<Saljfalt, string | null>;
      for (const namn of SALJLISTA_FALT) {
        const n = normaliseraFalt(namn, falt[namn] ?? null);
        if (!n.ok) return { ok: false, fel: n.fel };
        v[namn] = n.varde;
      }
      if (!v.foretagsnamn) return { ok: false, fel: "namn_saknas" };
      nr += 1;
      const rad: Saljrad = {
        id: `00000000-0000-4000-a000-${String(nr).padStart(12, "0")}`,
        foretagsnamn: v.foretagsnamn,
        orgnr: v.orgnr ?? "",
        kontaktperson: v.kontaktperson ?? "",
        kontaktnummer: v.kontaktnummer ?? "",
        kontaktmail: v.kontaktmail ?? "",
        senast_kontaktad: v.senast_kontaktad,
        anteckningar: v.anteckningar ?? "",
        status: "",
        created_at: nu(),
        updated_at: nu()
      };
      rader = [rad, ...rader];
      return { ok: true, data: { ...rad } };
    },
    uppdatera: async (id, namn, varde) => {
      const n = normaliseraFalt(namn, varde);
      if (!n.ok) return { ok: false, fel: n.fel };
      if (namn === "foretagsnamn" && !n.varde) return { ok: false, fel: "namn_saknas" };
      const i = rader.findIndex((r) => r.id === id);
      if (i < 0) return { ok: false, fel: "finns_inte" };
      rader[i] = { ...rader[i], [namn]: namn === "senast_kontaktad" ? n.varde : (n.varde ?? ""), updated_at: nu() };
      return { ok: true, data: { ...rader[i] } };
    },
    sattStatus: async (id, status) => {
      const i = rader.findIndex((r) => r.id === id);
      if (i < 0) return { ok: false, fel: "finns_inte" };
      rader[i] = { ...rader[i], status, updated_at: nu() };
      return { ok: true, data: { ...rader[i] } };
    },
    taBort: async (id) => {
      const fanns = rader.some((r) => r.id === id);
      rader = rader.filter((r) => r.id !== id);
      return fanns ? { ok: true, data: { id } } : { ok: false, fel: "finns_inte" };
    }
  };
}

/** Påhittade bolag för demon: domänen .test och numren 070-174 06 xx, inga riktiga bolag. */
export const SALJ_EXEMPEL: Saljrad[] = [
  { id: "00000000-0000-4000-9000-000000000001", foretagsnamn: "Exempelbolaget AB", orgnr: "556000-0001", kontaktperson: "Kim Exempel", kontaktnummer: "070-174 06 41", kontaktmail: "kim@exempelbolaget.test", senast_kontaktad: null, anteckningar: "Vill ha en offert efter semestern.", status: "signering", created_at: "2026-11-26T09:10:00Z", updated_at: "" },
  { id: "00000000-0000-4000-9000-000000000002", foretagsnamn: "Låtsas Bygg AB", orgnr: "556000-0002", kontaktperson: "Alex Prov", kontaktnummer: "070-174 06 42", kontaktmail: "alex@latsasbygg.test", senast_kontaktad: null, anteckningar: "", status: "", created_at: "2026-11-25T09:10:00Z", updated_at: "" },
  { id: "00000000-0000-4000-9000-000000000003", foretagsnamn: "Påhittat Måleri AB", orgnr: "556000-0003", kontaktperson: "Sam Testsson", kontaktnummer: "070-174 06 43", kontaktmail: "sam@pahittatmaleri.test", senast_kontaktad: "2026-10-12", anteckningar: "Nej tack, har redan en leverantör.", status: "nej", created_at: "2026-11-20T09:10:00Z", updated_at: "" },
  { id: "00000000-0000-4000-9000-000000000004", foretagsnamn: "Fiktiv Ventilation AB", orgnr: "556000-0004", kontaktperson: "Robin Exempel", kontaktnummer: "070-174 06 44", kontaktmail: "robin@fiktivventilation.test", senast_kontaktad: "2026-11-27", anteckningar: "Skrev på i går. Start i januari.", status: "salt", created_at: "2026-11-18T09:10:00Z", updated_at: "" },
  { id: "00000000-0000-4000-9000-000000000005", foretagsnamn: "Skissad Städ AB", orgnr: "", kontaktperson: "Alex Exempelsson", kontaktnummer: "070-174 06 45", kontaktmail: "", senast_kontaktad: "2026-11-21", anteckningar: "Ring igen efter lunch.", status: "ej_svar", created_at: "2026-11-15T09:10:00Z", updated_at: "" }
];
