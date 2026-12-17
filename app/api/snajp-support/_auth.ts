import { omfangsrubriker } from "@/lib/snajp/omfangsrubriker";
import { NextResponse } from "next/server";
import { LASROLL, LASROLL_FEL } from "@/lib/auth/lasroll";
import { medTestflagga } from "@/lib/crm/testflagga";
import { granskarNekar } from "@/lib/snajp/granskare";
import { loggaOmKundbesok } from "@/lib/snajp/kundbesoksloggDb";
import { requireSnajpTenant, SnajpTenantError, snajpIdentitet, svarForTenantfel } from "@/lib/snajp/tenant";
import { proxyWithApiKey } from "./_lib";

/** Svarshuvudet som säger vilken identitet svaret gäller (INV-SEC-014). */
export const IDENTITET_HUVUD = "X-Snajp-Identitet";

/**
 * Backendvägar som skickar, schemalägger eller köar ett riktigt mejl (SEC-10).
 * Under kundbesök stoppas de här: backenden läser inte `is_test` på dem, så ett
 * klick eller ett anrop förbi gränssnittet hade skickat i kundens namn.
 * Sedan 2026-12-02 också medarbetarens svar i ett överlämnat samtal och
 * återlämningen (`chattar/<kund>/svar|aterlamna`): svaret står i slutkundens
 * chattfönster eller går ut i WhatsApp, Messenger, Slack eller Teams.
 * Och provningarna av en kanal och en integration (`kanaler|integrationer/<id>/prova`):
 * de anropar Meta, Slack, Microsoft eller kundens eget system med kundens nycklar.
 * tests/invariants/test_inv_sec_015.py (INV-SEC-015) kräver att varje
 * backendrutt som når en sändning matchar.
 */
export const UTSKICK_VAGAR =
  /^\/api\/(leads\/(queue\/[^/?]+\/(approve|skicka-nu)|queue\/schemalagg|provmejl|signaturer\/prov|korningar\/[^/?]+\/utkast\/skicka(-jobb)?|konversationer\/[^/?]+\/utkast\/skicka|kampanjer\/[^/?]+\/skicka(-jobb)?|listor\/[^/?]+\/items\/[^/?]+\/koa)|drafts\/[^/?]+\/approve|chattar\/[^/?]+\/(svar|aterlamna)|(kanaler|integrationer)\/[^/?]+\/prova)(\?|$)/;

/**
 * Läsningar som annars skriver (granskningen av P6): GET /api/leads/produkter
 * flyttar kundens gamla produktlista till tabellen. En läsning som kunden inte
 * gör själv (kundbesök, läsrollen) får `is_test`, och backenden flyttar då
 * inget. Bara de här vägarna: `is_test` på en annan GET gömmer skarpa rader.
 */
export const LASNING_UTAN_FLYTT = /^\/api\/leads\/produkter(\?|$)/;

/**
 * Varje svar bär identiteten, även felsvaren: en utgången session svarar 401,
 * och det är just då en gammal flik ska märka bytet och ladda om
 * (components/dashboard/DashboardContext.tsx). Ett fel i uppslaget ger ett
 * tomt värde, som klienten läser som "okänt" och inte laddar om för.
 */
export async function proxyAsTenant(path: string, init: RequestInit) {
  const svar = await vidarebefordra(path, init);
  svar.headers.set(IDENTITET_HUVUD, await snajpIdentitet().catch(() => ""));
  return svar;
}

/**
 * Vidarebefordran för INLOGGAD trafik: inkorg, utkast, regler, kunskapsbas,
 * leads och röstdokument.
 *
 * Före det här lagret gjorde ingen route under app/api/ någon sessionskontroll,
 * och proxy.ts-matchern täcker inte /api. Följden var mätbar mot produktion:
 * GET /api/snajp-support/leads/soul svarade 200 med innehåll utan cookie, och
 * en PUT nådde ända fram till backendens typvalidering. Vem som helst kunde
 * skriva demo-agentens röstdokument.
 *
 * Matchern i proxy.ts utökas medvetet INTE till /api: den svarar med en
 * omdirigering till /login, vilket är fel form för ett API-anrop och skulle
 * dölja 401:an nedan. Grinden hör hemma i routen.
 */
async function vidarebefordra(path: string, init: RequestInit) {
  try {
    const tenant = await requireSnajpTenant();

    let begaran: RequestInit = init;

    let backendPath = path;
    const metod = String(begaran.method ?? "GET").toUpperCase();
    const arSkrivning = metod !== "GET" && metod !== "HEAD";

    // Granskarens session (uppgift 2.1, lib/snajp/granskare.ts): bara läsningar, och
    // aldrig en adminväg. Först av allt, så att ingen gren nedan (märkningen som test,
    // kundbesökets logg) ens prövas. Backenden nekar samma skrivning med sessionsnyckeln
    // (INV-GRANSK-001), så det här är det första av två lås, inte det enda.
    if (tenant.granskare) {
      const nej = granskarNekar(metod, backendPath);
      if (nej) return NextResponse.json(nej.kropp, { status: nej.status });
    }

    // Läsrollen (lib/auth/lasroll.ts): en viewer läser varje tenant-scopad
    // yta men skriver ingenting. Spärren sitter HÄR för att varje inloggad
    // backend-skrivning (kunskapsbas, inkorgsåtgärder, testchatt,
    // inställningar, leads) passerar den här punkten — en dold knapp i UI:t
    // är hövlighet, det här är skyddet.
    if (arSkrivning && tenant.roll === LASROLL) {
      return NextResponse.json({ error: LASROLL_FEL, kod: "lasroll" }, { status: 403 });
    }

    // CRM:et har inget testläge: en skrivning där hade ändrat kundens riktiga
    // register. Den som tittar som kund läser därför bara. Utan den här grinden
    // lade raderna nedan `is_test` i kroppen, och CRM-API:t (som vägrar okända
    // fält) svarade 422 utan att säga varför.
    if (tenant.impersonerar && arSkrivning && backendPath.startsWith("/api/crm/")) {
      return NextResponse.json(
        {
          detail: {
            code: "impersonation_read_only",
            message: "You are viewing as the customer. Nothing is written to the CRM in that mode.",
            meddelande: "Du tittar som kunden. I det läget skrivs ingenting till CRM:et."
          }
        },
        { status: 403 }
      );
    }

    // Inget riktigt mejl och inget svar till en slutkund under kundbesök (SEC-10). Före is_test-grenen: de här
    // vägarna har inget testläge, och raden nedan hade bara lagt till ett fält
    // som backenden inte läser.
    if (tenant.impersonerar && arSkrivning && UTSKICK_VAGAR.test(backendPath)) {
      return NextResponse.json(
        {
          detail: {
            code: "impersonation_no_send",
            message: "You are viewing as the customer. Nothing goes out in that mode: no emails, no replies and no calls to the customer's systems.",
            meddelande: "Du tittar som kunden. I det läget går ingenting ut: inga mejl, inga svar och inga anrop till kundens system."
          }
        },
        { status: 403 }
      );
    }

    if (tenant.impersonerar && arSkrivning) {
      // Admin som tittar som kund: allt som SKRIVS är test. Läsning måste
      // visa kundens riktiga inkorg — annars gömmer `?is_test=true` på GET
      // de skarpa ärendena och admin tror att profilen är tom.
      // Frågesträngen bär märket på VARJE skrivning, och ett `is_test` som
      // klienten själv skrivit (`is_test=false`) ersätts: backenden nekar
      // kundens egna vägar på det (snajp-support/app/api/deps.py:
      // `neka_kundbesok`). JSON-kroppen får fältet för chat, batch och mock.
      backendPath = medTestflagga(backendPath); // lib/crm/testflagga.ts
      const kropp = kundbesoksKropp(begaran.body);
      if (kropp === null) {
        // En kropp som inte är ett JSON-objekt går inte att märka. Förut gick den
        // vidare orörd, och backenden (Pythons json.loads läser också UTF-16) tog
        // emot den som kundens egen skrivning (granskningen av P10 2026-12-06).
        return NextResponse.json(
          {
            detail: {
              code: "impersonation_unreadable_body",
              message: "You are viewing as the customer. A request whose body is not a JSON object cannot be marked as a test, so it is not sent.",
              meddelande: "Du tittar som kunden. Ett anrop vars kropp inte är ett JSON-objekt går inte att märka som test, så det skickas inte."
            }
          },
          { status: 403 }
        );
      }
      if (kropp !== undefined) begaran = { ...begaran, body: kropp };
    }

    if (!arSkrivning && (tenant.impersonerar || tenant.roll === LASROLL) && LASNING_UTAN_FLYTT.test(backendPath)) {
      // Samma hjälpare som skrivningarna: en befintlig `is_test`, hur den än stavas,
      // ersätts (lib/crm/testflagga.ts), så att `?is_test=false` aldrig låter läsningen flytta.
      backendPath = medTestflagga(backendPath);
    }

    // Kundbesöket: varje anrop som når backenden blir en rad i kundens åtkomstlogg
    // (planen P10, steg 7). Ett nekat anrop ovan når aldrig hit och loggas inte.
    await loggaOmKundbesok(tenant, metod, backendPath);

    return await proxyWithApiKey(backendPath, begaran, tenant.apiKey, omfangsrubriker(tenant), tenant.isDemo);
  } catch (error) {
    if (error instanceof SnajpTenantError) {
      // `kod` går med, så att gränssnittet kan skilja "inte aktiverad ännu"
      // från "något gick sönder" utan att tolka svensk text.
      return NextResponse.json(
        svarForTenantfel(error),
        { status: error.status }
      );
    }
    throw error;
  }
}

/**
 * Kroppen under ett kundbesök: `undefined` när det inte finns någon kropp (märket
 * i frågesträngen räcker), ett JSON-objekt med `is_test: true` som text, eller
 * `null` när kroppen inte går att märka (inte text, inte JSON, eller JSON som
 * inte är ett objekt). `null` nekas av anroparen.
 */
export function kundbesoksKropp(body: RequestInit["body"]): string | null | undefined {
  if (body === undefined || body === null || body === "") return undefined;
  if (typeof body !== "string") return null;
  try {
    const parsed: unknown = JSON.parse(body);
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      return JSON.stringify({ ...(parsed as Record<string, unknown>), is_test: true });
    }
  } catch {
    // Inte JSON.
  }
  return null;
}
