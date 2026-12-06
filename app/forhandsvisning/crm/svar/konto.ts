/**
 * Förhandsvisningens svar för Kontots sektioner (steg 5.5). Team och Notiser går i
 * appen genom server actions (lib/actions/team.ts, lib/actions/notiser.ts), inte
 * genom ett API; här svarar källorna ur minnet med EXAKT samma form och samma
 * meningar som de actions de står för:
 *
 * - `lista` → `listTeam`: medlemmar först, sedan obrukade inbjudningar, på etikett.
 * - `bjudIn` → `inviteMember`: ett @ krävs, en känd roll, en öppen inbjudan per adress,
 *   och säljarens och läsarens insyn sparas med inbjudan (planen P11).
 * - `taBort` → `revokeInvite`: bara en obrukad inbjudan tas bort.
 * - `andra` → `andraMedlem`: ägaren och den egna raden ändras inte, en inbjudans roll inte heller.
 * - `produkter`: exemplets två aktiva produkter, som Leads › Produkter visar dem.
 * - `hamta`/`spara` → `hamtaNotiser`/`sparaNotiser`: "på" sparas aldrig med en tom lista.
 *
 * Plan, Tillägg, Tema och Dataskydd läser bara skalets läge och behöver inga svar.
 *
 * Lägen i adressen, för bilderna: `?team=tom` (bara du), `?team=utanmejl` (inbjudans mejl gick inte),
 * `?team=utanprodukter` (inga produkter att välja i insynen), `?team=fel` (listan går inte
 * att hämta), `?notiser=fel` (sparningen faller), `?notiser=hamtfel` (hämtningen faller). Aldrig i den publika demon (/demo).
 *
 * Allt är påhittat (Exempelbolaget AB, domänen .test). Skrivningar ändrar datan tills
 * sidan laddas om, så att flödet går att följa.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import type { Notiskalla, Notisval, Teamkalla, Teammedlem, Teamprodukt } from "@/lib/crm/konto";

/** Testlägena i adressen. Aldrig i den publika demon: där visas bara exempeldatan. */
const lage = (nyckel: string) =>
  typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get(nyckel);

const vanta = (ms: number) => new Promise((r) => setTimeout(r, ms));

let lopnr = 10;

const VAXEL = "00000000-0000-4000-e500-000000000001";
const MOBIL = "00000000-0000-4000-e500-000000000002";
const TEAMPRODUKTER: Teamprodukt[] = [
  { id: VAXEL, namn: "Företagsväxel" },
  { id: MOBIL, namn: "Mobilabonnemang" }
];

let team: Teammedlem[] = [
  { id: "m-1", label: "Kim Exempel", role: "owner", status: "member", sjalv: true },
  { id: "m-2", label: "Robin Exempel", role: "admin", status: "member" },
  { id: "m-4", label: "Alex Exempel", role: "saljare", status: "member", insyn: { produkter: [VAXEL], tilldelade: true, korIris: true } },
  { id: "m-3", label: "Sam Exempel", role: "viewer", status: "member", insyn: null },
  { id: "i-1", label: "ny.kollega@exempelbolaget.test", role: "saljare", status: "invited", insyn: { produkter: null, tilldelade: false, korIris: false } },
  // En utgången inbjudan och en från före länkens token (andra granskningen av P11).
  { id: "i-2", label: "gammal.kollega@exempelbolaget.test", role: "viewer", status: "invited", insyn: null, inbjudan: "utgangen" },
  { id: "i-3", label: "tidig.kollega@exempelbolaget.test", role: "admin", status: "invited", inbjudan: "utan_token" }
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
  async bjudIn(epost, roll, insyn) {
    await vanta(500);
    const adress = epost.trim().toLowerCase();
    if (!adress.includes("@")) return { success: false, error: "Skriv en giltig e-postadress." };
    if (!["admin", "saljare", "viewer"].includes(roll)) return { success: false, error: "Okänd roll.", kod: "okand_roll" };
    if (team.some((m) => m.status === "invited" && m.label === adress)) return { success: false, error: `${adress} har redan en inbjudan som väntar.`, kod: "finns_redan" };
    if (insyn?.produkter && insyn.produkter.length === 0) return { success: false, error: "Välj minst en produkt, eller alla produkter.", kod: "tom_insyn" };
    const medInsyn = roll === "saljare" || roll === "viewer";
    team = [...team, { id: `i-${lopnr++}`, label: adress, role: roll, status: "invited", insyn: medInsyn ? (insyn ?? null) : null }];
    // Förhandsvisningen skickar inget mejl; `?team=utanmejl` visar kvittot när mejlet inte gick.
    return lage("team") === "utanmejl"
      ? { success: true, message: `${adress} är inbjuden, men mejlet gick inte iväg.`, kod: "utan_mailvag" }
      : { success: true, message: `${adress} är inbjuden och har fått ett mejl med länken.`, kod: "mejlad" };
  },
  async taBort(id) {
    await vanta(400);
    team = team.filter((m) => !(m.id === id && m.status === "invited"));
    return { success: true, message: "Inbjudan borttagen." };
  },
  async andra(id, andring) {
    await vanta(450);
    const rad = team.find((m) => m.id === id);
    if (!rad) return { success: false, error: "Medlemmen finns inte i arbetsytan.", kod: "finns_inte" };
    if (rad.role === "owner") return { success: false, error: "Ägarens roll går inte att byta.", kod: "agare" };
    if (rad.sjalv) return { success: false, error: "Du kan inte byta din egen roll.", kod: "sig_sjalv" };
    if (rad.status === "invited" && andring.roll && andring.roll !== rad.role) {
      return { success: false, error: "En inbjudans roll går inte att byta. Ta bort inbjudan och bjud in igen.", kod: "inbjudans_roll" };
    }
    if (andring.insyn?.produkter && andring.insyn.produkter.length === 0) {
      return { success: false, error: "Välj minst en produkt, eller alla produkter.", kod: "tom_insyn" };
    }
    const roll = andring.roll ?? rad.role;
    const medInsyn = roll === "saljare" || roll === "viewer";
    team = team.map((m) =>
      m.id === id ? { ...m, role: roll, insyn: medInsyn ? (andring.insyn ?? m.insyn ?? null) : null } : m
    );
    return { success: true, message: "Rollen och insynen är sparade.", kod: "ok" };
  },
  async produkter() {
    await vanta(200);
    return lage("team") === "utanprodukter" ? [] : TEAMPRODUKTER;
  },
  async skickaIgen(id) {
    await vanta(450);
    const rad = team.find((m) => m.id === id && m.status === "invited");
    if (!rad) return { success: false, error: "Inbjudan finns inte.", kod: "finns_inte" };
    team = team.map((m) => (m.id === id ? { ...m, id: `i-${lopnr++}`, inbjudan: null } : m));
    return { success: true, message: `${rad.label} är inbjuden och har fått ett mejl med länken.`, kod: "mejlad" };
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
