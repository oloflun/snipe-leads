/**
 * Besiktning av varje vy, i tre roller, i en riktig webbläsare.
 *
 *   node scripts/qa_vyer.mjs                        # mot http://localhost:3000
 *   BASE=https://web-development-6c85.up.railway.app node scripts/qa_vyer.mjs
 *
 * ## Varför en egen fil och inte ett testramverk
 *
 * Det här är en BESIKTNING, inte en svit. Den ställer en fråga sviten inte kan
 * ställa: renderar varje inloggad yta för rätt roll, och bara för rätt roll?
 * Svaret beror på databasrader (platform_admins), på RLS, och på en backend
 * som kan vara nere — alltså på drift, inte på kod. En grön svit sa
 * ingenting om att /admin svarade 404 för rätt person i tre veckor.
 *
 * ## Beroendet är AVSIKTLIGT odeklarerat
 *
 * `playwright` står inte i package.json. Railway och Vercel installerar
 * devDependencies under bygget, och en browser-runtime på ~50 MB i en image
 * som aldrig öppnar en webbläsare är ren kostnad. Installera lokalt när du
 * behöver den:
 *
 *   npm i --no-save playwright && npx playwright install chromium
 *
 * Redan installerad browser: sätt PW_CHROMIUM till binären.
 *
 * ## Vad "grönt" betyder
 *
 * Varje rad visar HTTP-status, vart man HAMNADE (inte vart man bad om — en
 * redirect är ofta hela svaret), sidans h1, och om något 4xx/5xx eller
 * JS-fel utlöstes under laddningen. Sista raden summerar.
 *
 * ## Adresserna sedan steg 7 (2026-12-03)
 *
 * Det nya gränssnittet står på /dashboard och /admin (docs/crm/bestallningar/steg-7-adresser.md).
 * Listorna nedan är det nya gränssnittets sidor, plus de gamla adresserna som ska leda vidare.
 * En kund som öppnar /admin, och en besökare utan session på en skyddad sida, skickas vidare
 * (till /dashboard respektive /login) i stället för att få en 404: det prövas som "hamnar på".
 * Uppdaterad utan att köras mot det nya gränssnittet.
 */
import fs from "node:fs";
import { chromium } from "playwright";
import { hemlighet } from "./qa_hemlighet.mjs";

const BASE = process.env.BASE ?? "http://localhost:3000";
// BILDER=<katalog> sparar en skärmdump per besiktad väg. Avstängt som default:
// 46 PNG per körning är brus när man bara vill se om raden är grön, och guld
// när någon ska granska ytan utan att köra den själv.
const BILDER = process.env.BILDER || null;
if (BILDER) fs.mkdirSync(BILDER, { recursive: true });
const EXEC = process.env.PW_CHROMIUM || undefined;
const PROXY = process.env.HTTPS_PROXY && !BASE.includes("localhost")
  ? { server: process.env.HTTPS_PROXY }
  : undefined;

const ADMIN = [process.env.QA_ADMIN_EPOST ?? "snajpsupport@gmail.com",
               hemlighet("QA_ADMIN_LOSEN")];
const KUND = [process.env.QA_KUND_EPOST ?? "kund@example.com",
              process.env.QA_KUND_LOSEN ?? "Kundtest123!"];

const PUBLIKA = ["/", "/leads", "/support", "/login", "/duo-demo", "/auth/reset",
  "/forhandsvisning/exempelbolag",
  // Den publika demon är förhandsvisningens sidor sedan 2026-11-30 (handoffen § 3).
  "/demo", "/demo/bolag", "/demo/personer", "/demo/affarer", "/demo/uppgifter", "/demo/synk", "/demo/sparrar", "/demo/utvecklare",
  "/demo/leads", "/demo/leads/alla", "/demo/leads/utkast", "/demo/leads/korningar", "/demo/leads/konversationer",
  "/demo/leads/uppfoljningar", "/demo/leads/samtal", "/demo/leads/listor", "/demo/leads/kampanjer",
  "/demo/support", "/demo/support/arenden", "/demo/att-gora", "/demo/larande", "/demo/installningar",
  // Gamla adresser som leder vidare (lib/crm/forhandsvisning.ts: gammalDemoadress), också
  // nycklarna före steg 7 (`iris`, `kundtjanst`).
  "/demo/iris", "/demo/iris/leads", "/demo/kundtjanst", "/demo/kvitton",
  "/chat/livrustning", "/chat/snajp",
  "/design-drafts/editorial-clean", "/design-drafts/editorial-clean/portal"];

// Inställningarna listas KOMPLETT: varje byggd sektion i `INSTALLNINGSSEKTIONER`
// (lib/crm/installningar.ts) som en kund når ska stå här. Plattformens sektioner står
// under ADMINYTA. Lägger du till en sektion i registret: lägg till den här samtidigt.
// En kund utan en produkt landar på översikten för produktens vyer och får 404 på dess
// sektioner (steg 7 D): QA-kunden ska därför ha båda produkterna.
const ARBETSYTA = ["/dashboard/oversikt", "/dashboard/att-gora", "/dashboard/larande",
  "/dashboard/leads", "/dashboard/leads/alla", "/dashboard/leads/konversationer", "/dashboard/leads/samtal",
  "/dashboard/leads/utkast", "/dashboard/leads/uppfoljningar", "/dashboard/leads/korningar",
  "/dashboard/leads/listor", "/dashboard/leads/kampanjer",
  "/dashboard/support", "/dashboard/support/arenden", "/dashboard/support/testchatt", "/dashboard/support/overlamnade",
  "/dashboard/bolag", "/dashboard/personer", "/dashboard/affarer", "/dashboard/uppgifter",
  "/dashboard/synk", "/dashboard/sparrar", "/dashboard/utvecklare",
  "/dashboard/installningar/foretaget", "/dashboard/installningar/vad-ni-saljer",
  "/dashboard/installningar/kunskapsbas", "/dashboard/installningar/rost",
  "/dashboard/installningar/iris", "/dashboard/installningar/kundtjanst",
  "/dashboard/installningar/inkorgar", "/dashboard/installningar/kanaler",
  "/dashboard/installningar/integrationer", "/dashboard/installningar/team",
  "/dashboard/installningar/plan", "/dashboard/installningar/tillagg",
  "/dashboard/installningar/notiser", "/dashboard/installningar/tema", "/dashboard/installningar/dataskydd"];

// Dagens adresser (mejl, notiser, bokmärken) leder till sin vy i det nya (lib/crm/omdirigering.ts).
const GAMLA_ADRESSER = ["/dashboard", "/dashboard/leads?vy=korningar", "/dashboard/emails",
  "/dashboard/kvitton", "/settings", "/settings/affarskontext", "/settings/kunskapsbas", "/settings/soul",
  "/settings/leads", "/settings/regler", "/settings/mailboxes", "/settings/team", "/settings/billing",
  "/settings/addons", "/settings/notiser", "/settings/tema", "/crm", "/crm/iris/leads"];

const ADMINYTA = ["/admin", "/admin/kunder", "/admin/paket", "/admin/logg",
  "/dashboard/installningar/plattformen/instruktioner", "/dashboard/installningar/plattformen/tvasteg",
  // Dagens adminflikar leder till sin motsvarighet (app/(app)/admin/[...gammal]).
  "/admin/korningar", "/admin/testkorningar", "/admin/handelser", "/admin/arbetsyta", "/admin/leads"];

/**
 * Fel som ÄR det önskade beteendet.
 *
 * `/api/snajp-support/*` kräver inloggning med flit — tenanten härleds ur
 * sessionen, och att ytan en gång var anonymt nåbar var Fas 1:s hela poäng
 * (se app/api/snajp-support/[...path]/route.ts). Demo-ytorna är anonyma och
 * anropar den ändå; svaret blir 401 och vyn faller tillbaka på mockdata. Det
 * är rätt, och en besiktning som flaggar det varje körning lär folk att
 * ignorera flaggan.
 */
const FORVANTADE_FEL = {
  "/demo": [/401 \/api\/snajp-support\//],
  "/duo-demo": [/401 \/api\/snajp-support\//]
};

let avvikelser = 0;

async function loggaIn(page, [epost, losen]) {
  await page.goto(`${BASE}/login`, { waitUntil: "networkidle" });
  const lösenfält = page.getByLabel("Lösenord", { exact: true });
  await lösenfält.waitFor({ state: "visible", timeout: 30000 });
  await page.getByPlaceholder("du@bolag.se").fill(epost);
  await lösenfält.fill(losen);
  // Klicket måste vänta på hydrering. Utan pausen träffar det en knapp som
  // ännu inte har någon onClick, och hela körningen rapporterar "inte inloggad".
  await page.waitForTimeout(1500);
  await page.getByRole("button", { name: /Logga in/ }).last().click();
  await page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 30000 }).catch(() => {});
  await page.waitForLoadState("networkidle").catch(() => {});
  await page.waitForTimeout(1200);
  return new URL(page.url()).pathname;
}

function bildnamn(rubrik, väg) {
  const rent = (s) => s.replace(/[^a-z0-9]+/gi, "-").replace(/^-|-$/g, "").toLowerCase();
  return `${rent(rubrik)}__${rent(väg) || "rot"}.png`;
}

async function svep(page, rubrik, vagar, forvantat) {
  console.log(`\n=== ${rubrik} ===`);
  for (const väg of vagar) {
    const fel = [];
    const påLyssnare = (r) => {
      const u = r.url().replace(BASE, "");
      if (r.status() >= 400 && !u.includes("favicon")) fel.push(`${r.status()} ${u}`);
    };
    const påKrasch = (e) => fel.push(`js: ${e.message.slice(0, 90)}`);
    page.on("response", påLyssnare);
    page.on("pageerror", påKrasch);

    let status = "?";
    try {
      const r = await page.goto(BASE + väg, { waitUntil: "domcontentloaded", timeout: 45000 });
      status = r ? r.status() : "?";
    } catch (e) {
      status = "ERR";
      fel.push(e.message.split("\n")[0].slice(0, 70));
    }
    await page.waitForTimeout(600);

    const info = await page.evaluate(() => ({
      hamnade: location.pathname,
      h1: document.querySelector("h1")?.textContent?.trim().slice(0, 40) ?? "",
      saknas: /Sidan finns inte/.test(document.body.innerText)
    }));

    // En FÖRVÄNTAD 404 är inte en avvikelse — och sidans egen 404-respons ska
    // därför inte heller räknas som ett fel. Utan den här strykningen
    // rapporterade besiktningen 14 avvikelser för att grinden fungerade.
    const tillatna = FORVANTADE_FEL[väg] ?? [];
    const oväntadeFel = (forvantat === "404"
      ? fel.filter((f) => !f.startsWith(`404 ${väg}`))
      : fel
    ).filter((f) => !tillatna.some((m) => m.test(f)));
    const somFörväntat =
      forvantat === "404" ? info.saknas
      : typeof forvantat === "object" ? info.hamnade.startsWith(forvantat.hamnar)
      : !info.saknas && status === 200;
    if (!somFörväntat || oväntadeFel.length) avvikelser++;

    if (BILDER) {
      await page
        .screenshot({ path: `${BILDER}/${bildnamn(rubrik, väg)}`, fullPage: true })
        .catch(() => {});
    }

    page.off("response", påLyssnare);
    page.off("pageerror", påKrasch);

    console.log(
      `  ${somFörväntat && !oväntadeFel.length ? " " : "!"} ${String(status).padEnd(4)} ${väg.padEnd(34)}` +
      ` → ${info.hamnade.padEnd(30)} ${JSON.stringify(info.h1)}` +
      (oväntadeFel.length ? `  [${[...new Set(oväntadeFel)].join(" ; ")}]` : "")
    );
  }
}

const browser = await chromium.launch({ executablePath: EXEC, proxy: PROXY });

// 1. Anonym: publika ytor renderar, skyddade gör det inte.
{
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  await svep(page, "ANONYM — publika ytor", PUBLIKA, "ok");
  // Utan session leder proxyn och adminens layout till inloggningen (INV-AUTH-002), ingen 404.
  await svep(page, "ANONYM — adminytan (ska hamna på /login)", ADMINYTA.slice(0, 4), { hamnar: "/login" });
  await svep(page, "ANONYM — arbetsytan (ska hamna på /login)", ARBETSYTA.slice(0, 3), { hamnar: "/login" });
  await page.context().close();
}

// 2. Kund: arbetsytan renderar, adminytan finns inte.
{
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  const landade = await loggaIn(page, KUND);
  console.log(`\nkund landar på: ${landade}`);
  if (landade === "/login") { console.log("  ! inloggningen misslyckades"); avvikelser++; }
  await svep(page, "KUND — arbetsytan", ARBETSYTA, "ok");
  await svep(page, "KUND — gamla adresser leder vidare", GAMLA_ADRESSER, "ok");
  // En kund på adminytan: sin startsida, inte en felsida (app/(app)/admin/layout.tsx).
  await svep(page, "KUND — adminytan (ska hamna på /dashboard)", ADMINYTA.slice(0, 6), { hamnar: "/dashboard" });

  // INV-SEC-011. Vyväxeln Admin / Demo styrs av cookien `snajp.vy`, och en
  // cookie är något klienten skickar. Grinden är getPlatformAdmin(), alltså ett
  // uppslag i platform_admins — för en kund ska raden inte betyda något alls.
  // Mäts som EFFEKT och inte som frånvaron av en knapp: en manipulerad cookie
  // som gav demokontots data hade inte ändrat en enda sak i menyn.
  await page.context().addCookies([{ name: "snajp.vy", value: "demo", url: BASE }]);
  await page.goto(BASE + "/dashboard", { waitUntil: "domcontentloaded", timeout: 45000 });
  await page.waitForTimeout(800);
  const efter = await page.evaluate(() => ({
    hamnade: location.pathname,
    text: document.body.innerText.slice(0, 600)
  }));
  console.log(`
KUND med snajp.vy=demo → ${efter.hamnade}`);
  if (/Nordlys Handel/.test(efter.text)) {
    console.log("  ! LÄCKA: kunden ser demokontot. INV-SEC-011 är bruten.");
    avvikelser++;
  } else if (!efter.hamnade.startsWith("/dashboard")) {
    // `/dashboard` leder till översikten (/dashboard/oversikt) sedan steg 7.
    console.log(`  ! kunden hamnade på ${efter.hamnade} i stället för under /dashboard`);
    avvikelser++;
  } else {
    console.log("  ok — cookien betyder ingenting för en kund");
  }

  await page.context().close();
}

// 3. Admin: adminytan renderar hela vägen, och de gamla adminflikarna leder vidare.
{
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  const landade = await loggaIn(page, ADMIN);
  console.log(`\nadmin landar på: ${landade}${landade === "/admin" ? "" : "   ! förväntat /admin"}`);
  if (landade !== "/admin") avvikelser++;
  await svep(page, "ADMIN — adminytan", ADMINYTA, "ok");
  await page.context().close();
}

await browser.close();
console.log(`\n${avvikelser === 0 ? "GRÖNT — inga avvikelser." : `${avvikelser} avvikelser, se raderna märkta !`}`);
process.exit(avvikelser === 0 ? 0 : 1);
