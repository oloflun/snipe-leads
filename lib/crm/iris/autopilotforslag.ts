/**
 * Frågan om autopiloten efter de tre första godkända utkasten (Antons
 * specifikation 2026-11-30, handoffen § 4.2): svaret dialogen läser, och
 * texterna som beror på talen i det.
 *
 * Reglerna (när frågan ställs, påminnelsens takt, vad som sparas) avgörs i
 * backenden (snajp-support/app/leads/autopilotforslag.py). Här står bara ord.
 *
 * Inga importer med alias: filen läses också av `node --test`.
 */

type Tvasprakig = { sv: string; en: string };

/** Nivåerna reglaget erbjuder, i stigande ordning (snajp-support/app/leads/autonomy.py). */
export type Forslagsniva = "draft" | "first_contact" | "meeting";
export const FORSLAGSNIVAER: Forslagsniva[] = ["draft", "first_contact", "meeting"];

/** `GET /leads/autopilot/forslag` (snajp-support/app/api/leads_autopilot.py). */
export type Autopilotforslag = {
  visa: boolean;
  godkanda: number;
  grans: number;
  /** Kundens nivå i dag. `auto_send` går inte att välja i dialogen. */
  niva: Forslagsniva | "auto_send";
  nivaer: Forslagsniva[];
  autopilot: { pa: boolean; leads_per_dag: number; max: number; aktiv: boolean; starttimme: number };
  /** Dagens tak. null = kunden har inget tak. */
  dagstak: number | null;
  uppfoljningar: { andel: number | null; dagar: number };
  pott: { kvar: number | null; per_dag: number | null } | null;
  paminnelse: { av: boolean; nasta: string | null; senare: number };
};

/** Vad varje steg på reglaget betyder, i en mening. */
export const NIVATEXT: Record<Forslagsniva, Tvasprakig> = {
  draft: {
    sv: "Iris researchar och skriver. Inget skickas förrän du har godkänt det.",
    en: "Iris researches and writes. Nothing is sent until you have approved it."
  },
  first_contact: {
    sv: "Iris skickar det första mejlet själv. Uppföljningar och svar väntar på ditt ja.",
    en: "Iris sends the first email on its own. Follow-ups and replies wait for your approval."
  },
  // Ärligt läge (snajp-support/app/leads/autonomy.py: MEETING_REQUIRES_HANDOFF): nivån går att
  // välja, men beter sig som första kontakten tills mötesbokningen är inkopplad.
  meeting: {
    sv: "Iris ska kunna driva tråden hela vägen till ett bokat möte. Det är inte klart än: tills vidare gör Iris som vid Första kontakten, och du får besked när det ändras.",
    en: "Iris is meant to carry the thread all the way to a booked meeting. That is not ready yet: for now Iris does the same as at First contact, and you will be told when it changes."
  }
};

/** Reglagets läge (0, 1, 2) för en nivå. En nivå utanför reglaget (`auto_send`) står längst till höger. */
export function nivaindex(niva: string): number {
  const i = FORSLAGSNIVAER.indexOf(niva as Forslagsniva);
  return i >= 0 ? i : FORSLAGSNIVAER.length - 1;
}

/** Är antalet per dag hela dagsbudgeten? Då rödmarkeras reglaget. */
export function fulltReglage(antal: number, svar: Pick<Autopilotforslag, "dagstak" | "autopilot">): boolean {
  return antal >= (svar.dagstak ?? svar.autopilot.max);
}

/** Texten under ett fullt reglage: dagsbudgeten är nådd, inga fler leads kan tas fram. */
export function fulltBesked(svar: Pick<Autopilotforslag, "dagstak" | "autopilot">): Tvasprakig {
  const tak = svar.dagstak ?? svar.autopilot.max;
  return {
    sv: `Hela dagsbudgeten på ${tak} leads är nådd. Inga fler leads kan tas fram den dagen, inte heller i egna körningar.`,
    en: `The whole daily budget of ${tak} leads is reached. No more leads can be produced that day, not in your own runs either.`
  };
}

/**
 * Det finstilta om uppföljningarna (handoffen § 4.3): de dras av samma antal,
 * och andelen är uppmätt. Utan underlag står ingen siffra, bara ordningen.
 */
export function uppfoljningstext(u: Autopilotforslag["uppfoljningar"]): Tvasprakig {
  if (u.andel == null) {
    return {
      sv: "Uppföljningar räknas in i antalet. De skrivs först, och resten blir nya leads.",
      en: "Follow-ups count towards the number. They are written first, and the rest become new leads."
    };
  }
  const procent = Math.round(u.andel * 100);
  return {
    sv: `Uppföljningar räknas in i antalet. De senaste ${u.dagar} dagarna gick ${procent} % till uppföljningar och resten till nya leads.`,
    en: `Follow-ups count towards the number. Over the last ${u.dagar} days ${procent}% went to follow-ups and the rest to new leads.`
  };
}

/** Potten, när den är påslagen: vad den är och hur mycket som finns i den. */
export function potttext(pott: NonNullable<Autopilotforslag["pott"]>): Tvasprakig {
  const kvar = pott.kvar ?? 0;
  return {
    sv: `Det autopiloten inte använder samlas i en pott som du kan använda till egna körningar och körningar mot egna listor. Just nu finns ${kvar} leads i potten. Den börjar om varje måndag.`,
    en: `What the autopilot does not use is collected in a pot that you can use for your own runs and runs against your own lists. Right now there are ${kvar} leads in the pot. It starts over every Monday.`
  };
}
