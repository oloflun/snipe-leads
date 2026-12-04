/**
 * Förhandsvisningens kalender (planen 2026-12-04, del H): `GET /api/snajp-support/kalender?fran=&till=`
 * i backendens form (snajp-support/app/kalender/vy.py). Allt är påhittat och märkt som exempel här.
 *
 * Posterna pekar på förhandsvisningens egna data, så att ett klick öppnar rätt panel:
 *
 * - mötet: Låtsasbolag 13 i svar/iris.ts (`RADER[13].mote`), tråden i svar/konversationer.ts;
 * - ett andra möte i tråden med Iris tidsförslag (Låtsasbolag 8), på en vardag nästa vecka;
 * - uppgiften hos Iris: "Ring och fråga om växeln" på Låtsasbolag 3 (svar/iris.ts);
 * - återkomdatumet: tråden i steget Återkom (Låtsasbolag 23);
 * - samtalets återkomst: Skissad Städ AB i svar/samtal.ts;
 * - CRM:ets uppgifter u3 och u6 (Forhandsvisning.tsx), bara med tillägget; u6 krockar med mötet.
 *
 * Lägen i adressen: `?lage=vecka` (eller `lista`, `manad`) väljer vyns läge, och
 * `?kalender=tom` ger en kalender utan poster (det tomma läget),
 * `?tillagg=saknas` tar bort CRM:ets uppgifter och `?produkter=` utan leads tar bort Leads poster,
 * som servern gör.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import type { Kalenderpost, Kalendersvar } from "@/lib/crm/kalender";
import { RADER } from "./iris";

const DAG = 864e5;
const tradId = (i: number) => `00000000-0000-4000-c000-${String(100000000000 + i).slice(-12)}`;
const lokalDag = (d: Date) => d.toLocaleDateString("sv-SE", { timeZone: "Europe/Stockholm" });

/** En vardag (måndag till fredag) minst `dagar` fram, klockan `timme` svensk vintertid (+1). */
function vardag(dagar: number, timme: number, minut = 0): Date {
  const d = new Date(Date.now() + dagar * DAG);
  while (d.getUTCDay() === 0 || d.getUTCDay() === 6) d.setTime(d.getTime() + DAG);
  d.setUTCHours(timme - 1, minut, 0, 0);
  return d;
}

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

function adressens(namn: string): string | null {
  if (typeof window === "undefined" || arPublikDemo(window.location.pathname)) return null;
  return new URLSearchParams(window.location.search).get(namn);
}

function poster(): Kalenderpost[] {
  const ut: Kalenderpost[] = [];
  const bokat = RADER[13];
  if (bokat?.mote?.start) {
    ut.push({
      id: `mote:${bokat.mote.id}`, typ: "mote", start: bokat.mote.start, slut: bokat.mote.slut, heldag: false,
      rubrik: bokat.company_name, under: bokat.mote.deltagare_namn,
      lank: { slag: "konversation", id: tradId(13) }, detalj: { lage: "bekraftad", form: bokat.mote.form, tidszon: "Europe/Stockholm", lead: bokat.id }
    });
  }
  const andra = RADER[8];
  const start = vardag(8, 14);
  ut.push({
    id: "mote:00000000-0000-4000-b100-000000000108", typ: "mote", start: start.toISOString(), slut: new Date(start.getTime() + 30 * 6e4).toISOString(), heldag: false,
    rubrik: andra.company_name, under: andra.contact_name,
    lank: { slag: "konversation", id: tradId(8) }, detalj: { lage: "bekraftad", form: "telefon", tidszon: "Europe/Stockholm", lead: andra.id }
  });
  ut.push({
    id: "irisuppgift:00000000-0000-4000-a000-000000000001", typ: "irisuppgift", start: new Date(Date.now() + 2 * DAG).toISOString().slice(0, 10), slut: null, heldag: true,
    rubrik: "Ring och fråga om växeln", under: RADER[3].company_name, lank: { slag: "lead", id: RADER[3].id }, detalj: {}
  });
  ut.push({
    id: `aterkom:${tradId(23)}`, typ: "aterkom", start: lokalDag(new Date(Date.now() - 2 * DAG)), slut: null, heldag: true,
    rubrik: RADER[23].company_name, under: RADER[23].contact_name, lank: { slag: "konversation", id: tradId(23) }, detalj: { lead: RADER[23].id }
  });
  ut.push({
    id: "samtal:aterkoppling:00000000-0000-4000-8100-100000000002", typ: "samtal", start: lokalDag(new Date(Date.now() + 4 * DAG)), slut: null, heldag: true,
    rubrik: "Skissad Städ AB", under: "Alex Exempelsson", lank: { slag: "samtal", id: "00000000-0000-4000-8100-100000000002" }, detalj: { lista: "aterkoppling" }
  });
  if (adressens("tillagg") !== "saknas") {
    const motetsStart = bokat?.mote?.start ? new Date(bokat.mote.start) : null;
    const krock = motetsStart && !Number.isNaN(motetsStart.getTime()) ? new Date(motetsStart.getTime() + 15 * 6e4) : new Date(Date.now() + 4 * DAG);
    ut.push(
      { id: "uppgift:u3", typ: "uppgift", start: new Date(Date.now() + 3 * 36e5).toISOString(), slut: null, heldag: false, rubrik: "Boka uppföljning efter demon", under: "Exempel Säljare", lank: { slag: "uppgift", id: "u3" }, detalj: { status: "att_gora" } },
      // Uppgiften ligger en kvart in i mötet med Låtsasbolag 13, så att Vecka visar två poster som krockar
      // och delar bredden på tidsaxeln.
      { id: "uppgift:u6", typ: "uppgift", start: krock.toISOString(), slut: new Date(krock.getTime() + 45 * 6e4).toISOString(), heldag: false, rubrik: "Förbered kvartalsgenomgång", under: "Exempel Kollega", lank: { slag: "uppgift", id: "u6" }, detalj: { status: "att_gora" } }
    );
  }
  return ut;
}

function ordning(p: Kalenderpost): string {
  const dag = p.heldag ? p.start : lokalDag(new Date(p.start));
  return `${dag}|${p.heldag ? "0" : `1${p.start}`}|${p.id}`;
}

export function svaraKalender(url: URL, _init?: RequestInit): Promise<Response> | null {
  if (url.pathname !== "/api/snajp-support/kalender") return null;
  const fran = url.searchParams.get("fran") ?? "";
  const till = url.searchParams.get("till") ?? "";
  if (!/^\d{4}-\d{2}-\d{2}$/.test(fran) || !/^\d{4}-\d{2}-\d{2}$/.test(till)) return Promise.resolve(json({ detail: "fran och till krävs." }, 422));
  const produkter = adressens("produkter");
  const leads = produkter == null || produkter.split(",").includes("leads");
  const crm = adressens("tillagg") !== "saknas";
  const alla = adressens("kalender") === "tom" ? [] : poster();
  const iIntervallet = alla
    .filter((p) => (p.typ === "uppgift" ? crm : leads))
    .filter((p) => {
      const dag = p.heldag ? p.start : lokalDag(new Date(p.start));
      return dag >= fran && dag <= till;
    })
    .sort((a, b) => ordning(a).localeCompare(ordning(b)));
  const svar: Kalendersvar = { fran, till, tidszon: "Europe/Stockholm", kallor: { leads, crm }, poster: iIntervallet };
  return Promise.resolve(json(svar));
}
