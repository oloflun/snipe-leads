/**
 * Autopilotens läge i dag, i kundens ord (Antons handoff 2026-11-30 § 4.1:
 * utfallet ska synas där körningarna visas).
 *
 * Backenden räknar läget (snajp-support/app/leads/autopilot.py:lage) och skickar
 * det med körningslistan (`GET /leads/korningar` → `autopilot`). Här blir det en
 * mening på svenska och engelska. Ingen regel avgörs här.
 *
 * Inga importer med alias: filen läses också av `node --test`.
 */

/** Som `lib/i18n.tsx: Localized`, utan alias-importen. */
type Tvasprakig = { sv: string; en: string };

export type Autopilotutfall =
  | "av"
  | "avstangd"
  | "helg"
  | "vantar"
  | "startad"
  | "pagar"
  | "uppfoljningar"
  | "dagstak"
  | "strax"
  /** Kunden är i testläge: autopiloten startar inget (docs/crm/TESTLAGE.md § 2.5). */
  | "testlage";

export type Autopilotlage = {
  pa: boolean;
  utfall: Autopilotutfall;
  /** Kundens antal per dag: uppföljningar och nya leads tillsammans. */
  leads_per_dag: number;
  /** Beställda leads i dagens autopilotkörning, eller null om ingen startats. */
  korning?: number | null;
  /** Uppföljningar autopiloten skrivit i dag. De dras av dagens antal. */
  uppfoljningar?: number;
  /** Kvar under dagens tak. null = kunden har inget tak. */
  kvar?: number | null;
  /** Timmen körningen startar tidigast, svensk tid. */
  starttimme?: number;
};

/** `lugn` = som det ska, `vantar` = på väg, `hinder` = inget startades i dag fast kunden slagit på autopiloten. */
export type Autopilotton = "lugn" | "vantar" | "hinder";

const antalLeads = (n: number): Tvasprakig => (n === 1 ? { sv: "1 lead", en: "1 lead" } : { sv: `${n} leads`, en: `${n} leads` });
const antalUppfoljningar = (n: number): Tvasprakig =>
  n === 1 ? { sv: "1 uppföljning", en: "1 follow-up" } : { sv: `${n} uppföljningar`, en: `${n} follow-ups` };
const klockan = (timme: number) => `${String(timme).padStart(2, "0")}:00`;

/**
 * Raden under körningarna, eller null när autopiloten är av (då finns inget att
 * berätta) eller läget inte kom med.
 */
export function autopilotbesked(lage: Autopilotlage | null | undefined): { ton: Autopilotton; text: Tvasprakig } | null {
  if (!lage || !lage.pa) return null;
  const u = lage.uppfoljningar ?? 0;
  const start = klockan(lage.starttimme ?? 6);
  switch (lage.utfall) {
    case "startad": {
      const leads = antalLeads(lage.korning ?? 0);
      const upp = antalUppfoljningar(u);
      return {
        ton: "lugn",
        text: u
          ? { sv: `Autopiloten startade dagens körning: ${leads.sv} och ${upp.sv}.`, en: `The autopilot started today's run: ${leads.en} and ${upp.en}.` }
          : { sv: `Autopiloten startade dagens körning: ${leads.sv}.`, en: `The autopilot started today's run: ${leads.en}.` }
      };
    }
    case "vantar":
      return { ton: "vantar", text: { sv: `Autopiloten startar dagens körning klockan ${start}.`, en: `The autopilot starts today's run at ${start}.` } };
    case "strax":
      return { ton: "vantar", text: { sv: "Autopiloten startar dagens körning inom någon minut.", en: "The autopilot starts today's run within a minute or so." } };
    case "helg":
      return {
        ton: "lugn",
        text: { sv: `Autopiloten kör inte på helger och helgdagar. Nästa körning startar nästa vardag klockan ${start}.`, en: `The autopilot does not run on weekends and public holidays. The next run starts on the next working day at ${start}.` }
      };
    case "pagar":
      return {
        ton: "vantar",
        text: { sv: "Autopilotens förra körning arbetar fortfarande. Ingen ny startar förrän den är klar.", en: "The autopilot's previous run is still working. No new run starts until it is done." }
      };
    case "uppfoljningar": {
      const upp = antalUppfoljningar(u);
      return {
        ton: "hinder",
        text: {
          sv: `Autopiloten startade ingen körning i dag: dagens ${lage.leads_per_dag} gick till ${upp.sv}. Höj antalet per dag om ni också vill ha nya leads.`,
          en: `The autopilot started no run today: today's ${lage.leads_per_dag} went to ${upp.en}. Raise the number per day if you also want new leads.`
        }
      };
    }
    case "dagstak": {
      const kvar = antalLeads(lage.kvar ?? 0);
      return {
        ton: "hinder",
        text: {
          sv: `Autopiloten startade ingen körning i dag: den ryms inte under dagens tak (${kvar.sv} kvar). Den startar i morgon.`,
          en: `The autopilot started no run today: it does not fit under today's limit (${kvar.en} left). It starts tomorrow.`
        }
      };
    }
    case "testlage":
      return {
        ton: "hinder",
        text: {
          sv: "Autopiloten startar inga körningar i testläget. Starta provperioden för att låta den arbeta.",
          en: "The autopilot starts no runs in test mode. Start the trial to let it work."
        }
      };
    case "avstangd":
      return {
        ton: "hinder",
        text: {
          sv: "Autopiloten är påslagen hos er, men startar inga körningar just nu: den är avstängd hos Snajp. Kör Iris själv så länge.",
          en: "The autopilot is switched on for you, but starts no runs right now: it is switched off at Snajp. Run Iris yourself in the meantime."
        }
      };
    default:
      return null;
  }
}
