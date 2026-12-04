/**
 * Förhandsvisningens svar för Kontots sektioner (steg 5.5). Team och Notiser går i
 * appen genom server actions (lib/actions/team.ts, lib/actions/notiser.ts), inte
 * genom ett API; här svarar källorna ur minnet med EXAKT samma form och samma
 * meningar som de actions de står för:
 *
 * - `lista` → `listTeam`: medlemmar först, sedan obrukade inbjudningar, på etikett.
 * - `bjudIn` → `inviteMember`: ett @ krävs, en känd roll, en öppen inbjudan per adress.
 * - `taBort` → `revokeInvite`: bara en obrukad inbjudan tas bort.
 * - `hamta`/`spara` → `hamtaNotiser`/`sparaNotiser`: "på" sparas aldrig med en tom lista.
 *
 * Plan, Tillägg, Tema och Dataskydd läser bara skalets läge och behöver inga svar.
 *
 * Lägen i adressen, för bilderna: `?team=tom` (bara du), `?team=fel` (listan går inte
 * att hämta), `?notiser=fel` (sparningen faller), `?notiser=hamtfel` (hämtningen faller). Aldrig i den publika demon (/demo).
 *
 * Allt är påhittat (Exempelbolaget AB, domänen .test). Skrivningar ändrar datan tills
 * sidan laddas om, så att flödet går att följa.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import type { Notiskalla, Notisval, Teamkalla, Teammedlem } from "@/lib/crm/konto";

/** Testlägena i adressen. Aldrig i den publika demon: där visas bara exempeldatan. */
const lage = (nyckel: string) =>
  typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get(nyckel);

const vanta = (ms: number) => new Promise((r) => setTimeout(r, ms));

let lopnr = 10;

let team: Teammedlem[] = [
  { id: "m-1", label: "Kim Exempel", role: "owner", status: "member" },
  { id: "m-2", label: "Robin Exempel", role: "member", status: "member" },
  { id: "m-3", label: "Sam Exempel", role: "viewer", status: "member" },
  { id: "i-1", label: "ny.kollega@exempelbolaget.test", role: "member", status: "invited" }
];

const ordnat = (lista: Teammedlem[]) =>
  [...lista].sort((a, b) => (a.status === b.status ? a.label.localeCompare(b.label, "sv") : a.status === "member" ? -1 : 1));

export const FORHANDS_TEAMKALLA: Teamkalla = {
  async lista() {
    await vanta(300);
    if (lage("team") === "fel") throw new Error("Kunde inte hämta teamet.");
    // `listTeam` svarar med en tom lista när sessionen saknar arbetsyta; dagens sida säger då "Du är ensam".
    if (lage("team") === "tom") return [];
    return ordnat(team);
  },
  async bjudIn(epost, roll) {
    await vanta(500);
    const adress = epost.trim().toLowerCase();
    if (!adress.includes("@")) return { success: false, error: "Skriv en giltig e-postadress." };
    if (!["owner", "member", "viewer"].includes(roll)) return { success: false, error: "Okänd roll." };
    if (team.some((m) => m.status === "invited" && m.label === adress)) return { success: false, error: `${adress} har redan en inbjudan som väntar.` };
    team = [...team, { id: `i-${lopnr++}`, label: adress, role: roll, status: "invited" }];
    // Serverns egen mening, tankstrecket med: vyn byter ut den (lib/crm/konto.ts: kontobesked).
    return { success: true, message: `${adress} läggs till i arbetsytan nästa gång de loggar in. Skicka länken till dem — vi mejlar inte inbjudan automatiskt än.` };
  },
  async taBort(id) {
    await vanta(400);
    team = team.filter((m) => !(m.id === id && m.status === "invited"));
    return { success: true, message: "Inbjudan borttagen." };
  }
};

// Exemplet visar de fyra valen (migration 176): två på, två av.
let notiser: Notisval = { epost: true, handelser: ["escalation", "account_mail"] };

export const FORHANDS_NOTISKALLA: Notiskalla = {
  async hamta() {
    await vanta(300);
    if (lage("notiser") === "hamtfel") throw new Error("Notiserna gick inte att hämta.");
    return { epost: notiser.epost, handelser: [...notiser.handelser] };
  },
  async spara(val) {
    await vanta(450);
    if (lage("notiser") === "fel") return { success: false, error: "Kunde inte spara." };
    notiser = { epost: val.epost && val.handelser.length > 0, handelser: [...val.handelser] };
    return { success: true };
  }
};
