/**
 * Förhandsvisningens svar för Plattformen (steg 5.6). Agentinstruktionerna och
 * tvåstegsverifieringen går i appen genom server actions
 * (lib/actions/agentinstruktioner.ts, lib/actions/tvafaktor.ts), inte genom ett
 * API; här svarar källorna ur minnet med EXAKT samma form som de actions de står för:
 *
 * - `hamta` → `hamtaInstruktioner`: `{ lage }` med `aktiv_text`, `fran_fil`, `hash`,
 *   `tak` (12 000 för Gemensamt, 40 000 för grundprompterna) och de senaste versionerna.
 * - `forhandsgranska` → `forhandsgranskaInstruktioner`: `{ bakning }` med ändringarna.
 *   Står "ta bort" i feedbacken tas ett stycke bort och varningen kommer med.
 * - `spara`/`aterstall` → `sparaInstruktioner`/`aterstallInstruktioner`: en ny version
 *   som blir den aktiva, källa `bakad`, `manuell` eller `aterstalld`.
 * - Tvåstegsverifieringen → `hamtaTvafaktorStatus`, `paborjaInrullning`,
 *   `bekraftaInrullning`, `avbrytInrullning`, `avaktiveraMedKod`: koder, ingen text.
 *
 * Hemligheten, QR-koden och återställningskoderna är uppenbart påhittade och korta
 * (EXEMPEL, KOD01 …), och QR-koden är ett mönster som inte går att läsa. Lösenordet
 * "fel" och koden 000000 ger fel; tre fel i rad ger spärren.
 *
 * Lägen i adressen, för bilderna: `?instruktioner=tom` (ingen version sparad, filen
 * gäller), `?instruktioner=fel` (hämtningen faller), `?tvasteg=pa`, `?tvasteg=paborjad`,
 * `?tvasteg=kravs` (tvånget påslaget) och `?tvasteg=fel`. Aldrig i den publika demon
 * (/demo), som aldrig visar Plattformen.
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import type { Agentlager, Instruktionskalla, Instruktionslage, Tvastegskalla } from "@/lib/crm/plattformen";

/** Testlägena i adressen. Aldrig i den publika demon. */
const lage = (nyckel: string) =>
  typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get(nyckel);

const vanta = (ms: number) => new Promise((r) => setTimeout(r, ms));
const iso = (dagarSedan: number) => new Date(Date.now() - dagarSedan * 86_400_000).toISOString();

// ---- Agentinstruktionerna ------------------------------------------------------

const FIL: Record<Agentlager, string> = {
  alla: [
    "# Sanningsreglerna",
    "",
    "1. Påstå aldrig något om kundens bolag som inte står i underlaget.",
    "2. Hitta aldrig på priser, villkor eller leveranstider.",
    "3. Säg hellre att du inte vet än att gissa.",
    "4. Kontaktuppgifter används bara när de går att knyta till bolaget.",
    "5. Ett mejl till en person som bett att slippa kontakt skickas aldrig.",
    "",
    "## Ton",
    "",
    "Tonen bestäms av kunden, inte här."
  ].join("\n"),
  support: [
    "# Supportagenten",
    "",
    "Du svarar kunder på uppdrag av Exempelbolaget AB.",
    "Svara bara utifrån kunskapsbasen och ärendet.",
    "Lämna över till en människa när kunden ber om det eller när svaret saknas."
  ].join("\n"),
  leads: [
    "# Iris",
    "",
    "Du researchar bolag och skriver första utkastet till ett säljmejl.",
    "Ingången bygger på något ur bolagets egna sidor.",
    "Ett utkast skickas aldrig utan att en människa godkänt det."
  ].join("\n")
};

const TAK: Record<Agentlager, number> = { alla: 12_000, support: 40_000, leads: 40_000 };

type Rad = Instruktionslage["historik"][number] & { agent: Agentlager };

let lopnr = 20;
let rader: Rad[] = [
  {
    agent: "alla" as const,
    id: "v-3",
    kalla: "bakad",
    aktiv: true,
    created_at: iso(2),
    ravtext_tecken: 0,
    strukturerad_tecken: 0,
    strukturerad_md: `${FIL.alla}\n6. Ett utkast nämner aldrig var bolaget ligger i första meningen.`,
    feedback: "Utkasten öppnar för ofta med var bolaget ligger."
  },
  { agent: "alla" as const, id: "v-2", kalla: "manuell", aktiv: false, created_at: iso(9), ravtext_tecken: 0, strukturerad_tecken: 0, strukturerad_md: FIL.alla, feedback: "" },
  {
    agent: "alla" as const,
    id: "v-1",
    kalla: "ai",
    aktiv: false,
    created_at: iso(31),
    ravtext_tecken: 0,
    strukturerad_tecken: 0,
    strukturerad_md: FIL.alla.split("\n").slice(0, 6).join("\n"),
    feedback: "Kortare regler, en per rad."
  }
].map((r) => ({ ...r, strukturerad_tecken: r.strukturerad_md.length }));

const aktivFor = (agent: Agentlager) => rader.find((r) => r.agent === agent && r.aktiv) ?? null;

function lageFor(agent: Agentlager): Instruktionslage {
  const tom = lage("instruktioner") === "tom";
  const aktiv = tom ? null : aktivFor(agent);
  const historik = tom ? [] : rader.filter((r) => r.agent === agent).slice(0, 20).map(({ agent: _a, ...r }) => r);
  return {
    agent,
    ravtext: "",
    feedback: aktiv?.feedback ?? "",
    strukturerad_md: aktiv?.strukturerad_md ?? "",
    kalla: aktiv?.kalla ?? "",
    uppdaterad: aktiv?.created_at ?? null,
    aktiv_text: aktiv?.strukturerad_md || FIL[agent],
    fran_fil: !aktiv,
    // Backenden visar hashen bara för det gemensamma lagret. Kort och påhittad.
    hash: agent === "alla" ? (aktiv ? `ex${aktiv.id.replace(/\D/g, "")}a1` : "ex0fil") : "",
    tak: TAK[agent],
    historik
  };
}

function nyVersion(agent: Agentlager, dokument: string, kalla: string, feedback: string) {
  rader = [
    { agent, id: `v-${lopnr++}`, kalla, aktiv: true, created_at: new Date().toISOString(), ravtext_tecken: 0, strukturerad_tecken: dokument.length, strukturerad_md: dokument, feedback },
    ...rader.map((r) => (r.agent === agent ? { ...r, aktiv: false } : r))
  ];
}

export const FORHANDS_INSTRUKTIONSKALLA: Instruktionskalla = {
  async hamta(agent) {
    await vanta(350);
    if (lage("instruktioner") === "fel") return { error: "Backenden svarade 502." };
    return { lage: lageFor(agent) };
  },
  async forhandsgranska(agent, feedback) {
    await vanta(700);
    const bas = lageFor(agent).aktiv_text;
    const rad = feedback.trim().split("\n")[0].slice(0, 160);
    const ny = `${rad.replace(/[.!?]*$/, "")}.`;
    if (/ta bort/i.test(feedback)) {
      // Den sista tredjedelen tas bort, så att varningen och kryssrutan går att följa.
      const delar = bas.split("\n");
      const behall = delar.slice(0, Math.ceil(delar.length * 0.6));
      const bort = delar.slice(behall.length).join("\n");
      return {
        bakning: {
          dokument: behall.join("\n"),
          andringar: [{ typ: "ta_bort", befintlig: bort, ny: "", skal: "Feedbacken ber att stycket tas bort." }],
          ej_tillampade: [{ typ: "ersatt", befintlig: "Regel sju.", ny: "", skal: "", fel: "Texten som skulle ersättas finns inte i dokumentet." }],
          kalla: "bakad",
          sammanfattning: "Ett stycke tas bort. En ändring gick inte att tillämpa.",
          anmarkning: "",
          borttaget_tecken: bort.length,
          varning: `Ändringarna tar bort ${bort.length} tecken. Läs borttagningarna innan du sparar.`
        }
      };
    }
    return {
      bakning: {
        dokument: `${bas}\n${ny}`,
        andringar: [{ typ: "lagg_till", befintlig: "", ny, skal: "Feedbacken beskriver en ny regel." }],
        ej_tillampade: [],
        kalla: "bakad",
        sammanfattning: "En regel läggs till sist i dokumentet. Inget annat ändras.",
        anmarkning: "",
        borttaget_tecken: 0,
        varning: ""
      }
    };
  },
  async spara({ agent, feedback, dokument }) {
    await vanta(600);
    const text = (dokument ?? feedback).trim().slice(0, TAK[agent]);
    if (!text) return { success: false, error: "Backenden svarade 422." };
    nyVersion(agent, text, feedback.trim() ? "bakad" : "manuell", feedback.trim());
    return { success: true, dokument: text };
  },
  async aterstall(id) {
    await vanta(500);
    const gammal = rader.find((r) => r.id === id);
    if (!gammal) return { success: false, error: "Versionen finns inte." };
    nyVersion(gammal.agent, gammal.strukturerad_md ?? "", "aterstalld", `Återställd version från ${gammal.created_at}`);
    return { success: true };
  }
};

// ---- Tvåstegsverifieringen -----------------------------------------------------

/** Ett mönster i QR-kodens form (hörnmarkeringarna och en fyllnad) som inte går att läsa: inget att skanna. */
function pahittadQr(storlek = 25): boolean[][] {
  const hornet = (x: number, y: number) => {
    for (const [ox, oy] of [[0, 0], [storlek - 7, 0], [0, storlek - 7]]) {
      const dx = x - ox;
      const dy = y - oy;
      if (dx >= 0 && dx < 7 && dy >= 0 && dy < 7) {
        const kant = dx === 0 || dx === 6 || dy === 0 || dy === 6;
        const karna = dx >= 2 && dx <= 4 && dy >= 2 && dy <= 4;
        return kant || karna;
      }
      if (dx >= -1 && dx <= 7 && dy >= -1 && dy <= 7) return false;
    }
    return null;
  };
  let fro = 7;
  return Array.from({ length: storlek }, (_, y) =>
    Array.from({ length: storlek }, (_, x) => {
      const h = hornet(x, y);
      if (h !== null) return h;
      fro = (fro * 31 + 17) % 97;
      return fro % 3 === 0;
    })
  );
}

/** Läget läses ur adressen första gången det behövs (i webbläsaren, inte när modulen laddas på servern). */
let tillstand: { aktiv: boolean; paborjad: boolean; koderKvar: number; fel: number } | null = null;
const tvasteg = () => (tillstand ??= { aktiv: lage("tvasteg") === "pa", paborjad: lage("tvasteg") === "paborjad", koderKvar: 10, fel: 0 });

/** Tre fel i rad ger spärren, som inloggningens. */
const fel = (kod: "fel_kod" | "fel_losenord") => {
  const tva = tvasteg();
  tva.fel += 1;
  return { ok: false as const, fel: tva.fel >= 3 ? ("for_manga_forsok" as const) : kod };
};

export const FORHANDS_TVASTEGSKALLA: Tvastegskalla = {
  async status() {
    await vanta(300);
    const tva = tvasteg();
    if (lage("tvasteg") === "fel") return { ok: false, fel: "fel" };
    return { ok: true, aktiv: tva.aktiv, paborjad: tva.paborjad && !tva.aktiv, koderKvar: tva.koderKvar, kravs: lage("tvasteg") === "kravs" };
  },
  async paborja(losenord) {
    await vanta(500);
    const tva = tvasteg();
    if (tva.aktiv) return { ok: false, fel: "redan_aktiv" };
    if (tva.fel >= 3) return { ok: false, fel: "for_manga_forsok" };
    if (!losenord || losenord === "fel") return fel("fel_losenord");
    tva.fel = 0;
    tva.paborjad = true;
    const hemlighet = ["EXEM", "PELK", "ODEN"].join("");
    return { ok: true, hemlighet, otpauth: ["otpauth://totp/Snajp", "?issuer=Snajp"].join(""), qr: pahittadQr() };
  },
  async bekrafta(kod) {
    await vanta(500);
    const tva = tvasteg();
    if (!tva.paborjad) return { ok: false, fel: "ingen_inrullning" };
    if (kod.trim() === "000000" || !/^\d{6}$/.test(kod.replace(/\s/g, ""))) return { ok: false, fel: "fel_kod" };
    tva.aktiv = true;
    tva.paborjad = false;
    tva.koderKvar = 10;
    return { ok: true, koder: Array.from({ length: 10 }, (_, i) => `EXEMP-KOD${String(i + 1).padStart(2, "0")}`) };
  },
  async avbryt() {
    await vanta(300);
    const tva = tvasteg();
    tva.paborjad = false;
    return { ok: true };
  },
  async avaktivera(kod) {
    await vanta(500);
    const tva = tvasteg();
    if (tva.fel >= 3) return { ok: false, fel: "for_manga_forsok" };
    if (!tva.aktiv) return { ok: false, fel: "ingen_inrullning" };
    if (kod.trim() === "000000") return fel("fel_kod");
    tva.fel = 0;
    tva.aktiv = false;
    return { ok: true };
  }
};
