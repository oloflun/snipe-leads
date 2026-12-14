import type { Omfangsrubriker } from "@/lib/snajp/omfangsrubriker";
import { NextResponse } from "next/server";
import { getTenant } from "@/lib/tenants";
import { budgetFor, tidsgransbesked } from "@/lib/snajp/proxybudget";
import { medAdminbevis, signeraAdminbevis } from "@/lib/snajp/adminbevis";

// Tunn proxy mot den headless Snajp-Support-backenden (FastAPI, Railway-tjänsten `api`).
// Webbläsaren träffar bara Next-appen; den interna API-nyckeln sätts server-side.
// SNAJP_SUPPORT_URL sätts på Railway-tjänsten `web` (scripts/railway_provision.py);
// lokalt defaultar den till 8000.

export const SNAJP_SUPPORT_URL = process.env.SNAJP_SUPPORT_URL ?? "http://127.0.0.1:8000";
export const SNAJP_INTERNAL_API_KEY =
  process.env.SNAJP_INTERNAL_API_KEY ?? "snajp_demo_2f8c1a9e4b7d";

/**
 * Railways privata nät till api-tjänsten (t.ex. http://snipe-leads.railway.internal:8080).
 *
 * Utan den gick VARJE proxat anrop ut genom api:ts publika edge: TLS, en
 * extra proxyhopp och utgående trafik som Railway debiterar. Uppmätt
 * 2026-10-09: 652 av 653 anrop i development tog den vägen.
 *
 * Den publika adressen står kvar som reserv. Når vi inte det interna nätet
 * (fel port, en tjänst som inte lyssnar på IPv6) faller proxyn över direkt
 * och prövar det interna igen först efter fem minuter — ett felkonfigurerat
 * värde kostar alltså ett misslyckat anslutningsförsök, aldrig ett fel i UI:t.
 */
const SNAJP_SUPPORT_INTERNAL_URL = process.env.SNAJP_SUPPORT_INTERNAL_URL || null;
const INTERN_VILA_MS = 5 * 60_000;
let internNereTill = 0;

/** Basadressen för nästa anrop: det interna nätet om det är satt och svarar. */
export function backendBas(): string {
  return SNAJP_SUPPORT_INTERNAL_URL && Date.now() >= internNereTill
    ? SNAJP_SUPPORT_INTERNAL_URL
    : SNAJP_SUPPORT_URL;
}

/**
 * Anropas när en fetch mot `bas` kastade utan att ha avbrutits av vår egen
 * timeout. Returnerar true om det var det interna nätet — då ska anropet
 * göras om mot den publika adressen, och det är säkert även för POST:
 * anslutningen kom aldrig fram, så ingenting hann köras.
 */
export function internFel(bas: string, orsak: unknown): boolean {
  if (!SNAJP_SUPPORT_INTERNAL_URL || bas !== SNAJP_SUPPORT_INTERNAL_URL) {
    return false;
  }
  internNereTill = Date.now() + INTERN_VILA_MS;
  console.warn(
    `snajp-support: interna nätet svarar inte (${orsak instanceof Error ? orsak.message : String(orsak)}), ` +
      "använder den publika adressen i fem minuter."
  );
  return true;
}

// Skiljer på "env-varen är inte satt" och "backenden svarar inte" — utan detta
// ser båda felen likadana ut i UI:t och man felsöker åt fel håll.
const URL_IS_CONFIGURED = Boolean(process.env.SNAJP_SUPPORT_URL);

/**
 * En registrerad kund saknar sin API-nyckel i miljön. Kastas i stället för att
 * tyst svara ur demo-tenantens kunskapsbas.
 */
export class MissingTenantKeyError extends Error {
  constructor(
    readonly tenantName: string,
    readonly envVar: string
  ) {
    super(
      `${tenantName} har ingen egen API-nyckel i den här miljön (${envVar} saknas). ` +
        "Supporten svarar inte förrän nyckeln är satt — annars hade svaren kommit " +
        "ur ett annat bolags kunskapsbas."
    );
    this.name = "MissingTenantKeyError";
  }
}

/**
 * Nyckelval för de ANONYMA routerna — den publika chatten och jobbpollningen.
 * Där kommer sluggen från klienten, och det är i sin ordning: nyckeln finns bara
 * på servern, och jobb-id är UUID.
 *
 * Inloggad trafik använder INTE den här vägen. Den går via requireSnajpTenant()
 * i lib/snajp/tenant.ts, som härleder tenanten ur sessionen. Att de två skiljer
 * sig åt ÄR säkerhetsgränsen: en slug från en klient får aldrig avgöra vilken
 * kunds inkorg, kunskapsbas eller röstdokument som öppnas.
 */
export function apiKeyForTenant(tenantSlug?: string | null): string {
  if (!tenantSlug) {
    return SNAJP_INTERNAL_API_KEY;
  }

  const tenant = getTenant(tenantSlug);
  if (!tenant) {
    // Sluggen kan komma ur besökarens kropp: högst 64 tecken, på en rad.
    const iLoggen = JSON.stringify(Array.from(String(tenantSlug)).slice(0, 64).join(""));
    console.warn(`snajp-support: okänd tenant ${iLoggen}, använder demonyckeln.`);
    return SNAJP_INTERNAL_API_KEY;
  }

  const key = process.env[tenant.supportKeyEnv];
  if (!key) {
    // INGEN fallback till demonyckeln här. En registrerad kund utan egen nyckel
    // hade annars fått svar ur demo-tenantens kunskapsbas — alltså ett ANNAT
    // bolags villkor, presenterade som kundens egna. För Livrustning betyder det
    // en annan tillverkares garantitider på medicinteknisk utrustning.
    //
    // Ett tydligt fel är alltid bättre än ett trovärdigt men felaktigt svar.
    // Okänd slug (ovan) faller fortfarande tillbaka, eftersom den bara kan komma
    // från en förfalskad payload och inte från en riktig kund.
    throw new MissingTenantKeyError(tenant.name, tenant.supportKeyEnv);
  }

  return key;
}

export function offlineResponse(cause?: unknown) {
  const reason = cause instanceof Error ? cause.message : undefined;
  // Diagnosen — hostnamn, env-varnamn, orsaken — hör hemma i serverloggen.
  // Den stod tidigare i svarskroppen och renderades som en röd bubbla i den
  // PUBLIKA chatten: en besökare fick läsa vår interna URL, vår hostingplan
  // och vilka variabler som saknades. Kunden får en mänsklig mening; vi får
  // hela bilden i loggen.
  console.error(
    URL_IS_CONFIGURED
      ? `snajp-support: backenden på ${SNAJP_SUPPORT_URL} svarar inte${reason ? ` (${reason})` : ""}.`
      : "snajp-support: SNAJP_SUPPORT_URL är inte satt i denna miljö — proxyn föll tillbaka på localhost, som inte finns i deploy. Sätt env-varen och deploya om."
  );

  return NextResponse.json(
    {
      offline: true,
      error:
        "Assistenten har svårt att nå sin motor just nu — den brukar vara tillbaka inom en minut. " +
        "Vänta en liten stund och skicka gärna frågan igen."
    },
    { status: 503 }
  );
}

// Render free-tier somnar efter 15 min och tar ~1 min att vakna. Ett enskilt
// försök kan alltså inte lyckas — men hela budgeten nedan täcker det mesta av
// uppvakningen, förutsatt att route-filerna sätter `maxDuration = 60`.
//
// Budgeten är räknad mot det taket: 5 × 9 s försök + ~5,5 s pauser ≈ 51 s.
// Den gamla varianten (5 × 10 s + 4 × 1 s = 54 s) låg så nära 60 att sista
// försöket kunde dödas mitt i och ge klienten en TOM kropp — precis felet
// som lib/http/json.ts dokumenterar.
// ATTEMPT_TIMEOUT_MS och budgeten per väg bor i lib/snajp/proxybudget.ts.
const MAX_ATTEMPTS = 5;

// Vägar som äger sin långsamhet (IMAP-synken, kopplingen, egen domän) får en
// längre, enskild budget: lib/snajp/proxybudget.ts.

/** Exponentiell paus med lite jitter, så fem klienter inte väcker backenden i takt. */
function paus(attempt: number): Promise<void> {
  const bas = Math.min(500 * 2 ** attempt, 2000);
  return new Promise((resolve) => setTimeout(resolve, bas + Math.floor(Math.random() * 250)));
}

/**
 * Vidarebefordran med en REDAN upplöst nyckel. Inloggade routes går hit via
 * proxyAsTenant i _auth.ts; anonyma går via proxyToBackend nedan, som slår upp
 * nyckeln ur en slug först.
 *
 * Svaret är privat för den som frågade: `Cache-Control: private, no-store` och
 * `Vary: Cookie` på varje utgång, så att ingen webbläsare och ingen
 * mellanlagring återanvänder det åt en annan session (kunddemon 2026-11-24,
 * INV-SEC-014). Ett extra skydd: klienterna hämtar redan med no-store.
 */
/**
 * `omfang` är användarens rubriker (lib/snajp/omfangsrubriker.ts): användare,
 * roll och insyn, som backenden tvingar (planen P11). Ett anrop utan dem är
 * ett maskinanrop utan användare. Ett bart användar-id går inte att skicka:
 * backenden hade gjort det till en läsare utan insyn.
 */
export async function proxyWithApiKey(
  path: string,
  init: RequestInit,
  apiKey: string,
  omfang?: Omfangsrubriker,
  isDemo?: boolean
) {
  const svar = await vidarebefordraMedNyckel(path, init, apiKey, omfang, isDemo);
  svar.headers.set("Cache-Control", "private, no-store");
  svar.headers.set("Vary", "Cookie");
  return svar;
}

async function vidarebefordraMedNyckel(
  path: string,
  init: RequestInit,
  apiKey: string,
  omfang?: Omfangsrubriker,
  isDemo?: boolean
) {
  const metod = String(init.method ?? "GET").toUpperCase();
  // GET får göras om: kallstart är idempotent. POST/PUT/PATCH är det inte —
  // fem omförsök mot /leads/runs/batch startade fem Gemini-sökningar och
  // lämnade spökprospekt när den första ändå blev klar efter aborten.
  const farGorasOm = metod === "GET" || metod === "HEAD";
  const forsok = farGorasOm ? MAX_ATTEMPTS : 1;
  const budgetMs = budgetFor(path, metod);
  let lastCause: unknown;

  // Åtkomstloggen (migration 123): ett master-anrop bär plattformsadminens
  // användar-id, så att backendens rad i audit_logs säger VEM. Id:t kommer ur
  // sessionen här på servern, aldrig från klienten, och backenden godtar det
  // bara om det står i platform_admins. Utan admin (provisioneringen av en ny
  // kund) skickas ingen rubrik och raden blir "master-nyckel".
  //
  // Adminbeviset (orkestratörens beslut 2026-12-06, S9): ett anrop med
  // kundens nyckel från en plattformsadmin bär ett HMAC-bevis signerat med
  // master-nyckeln, så att backenden kan visa driftens uppgifter (kostnaden,
  // felets klassnamn) för admin men aldrig för kunden. Sätts bara här, ur
  // sessionen; en inkommande rubrik med samma namn tas bort nedan
  // (lib/snajp/adminbevis.ts, snajp-support/app/api/adminbevis.py).
  const adminHuvud: Record<string, string> = {};
  let adminbevis: string | null = null;
  // Beviset kräver en inloggad användare (användaren i omfångsrubrikerna, ur
  // sessionen i _auth.ts), så att de anonyma vägarna (chattrutan, demon) inte
  // slår upp någon admin.
  const userId = omfang?.["X-Snajp-User"];
  const master = process.env.SNAJP_MASTER_API_KEY;
  if (master && (apiKey === master || userId)) {
    try {
      const { getPlatformAdmin } = await import("@/lib/auth/admin");
      const admin = await getPlatformAdmin();
      if (admin && apiKey === master) adminHuvud["X-Snajp-Admin"] = admin.userId;
      else if (admin && admin.userId === userId) {
        adminbevis = signeraAdminbevis(master, apiKey, admin.userId, Math.floor(Date.now() / 1000));
      }
    } catch {
      // Utanför en begäran (ingen session att läsa): raden blir utan admin
      // och anropet utan bevis.
    }
  }

  for (let attempt = 0; attempt < forsok; attempt += 1) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), budgetMs);
    const bas = backendBas();
    try {
      const response = await fetch(`${bas}${path}`, {
        ...init,
        headers: medAdminbevis(
          {
            "Content-Type": "application/json",
            "X-API-Key": apiKey,
            // Användare, roll och insyn (P11). Sätts efter sessionen, aldrig
            // från klienten, och backenden kan bara BEGRÄNSA på dem, inte höja.
            ...(omfang ?? {}),
            ...(isDemo ? { "X-Snajp-Demo": "true" } : {}),
            ...adminHuvud,
            ...((init.headers ?? {}) as Record<string, string>)
          },
          adminbevis
        ),
        cache: "no-store",
        signal: controller.signal
      });
      // Ett riktigt HTTP-svar ska vidarebefordras, inte göras om.
      //
      // Tidigare stod `await response.json()` här, i samma try som fetch. En
      // kropp som inte var JSON — Renders HTML-sida vid 502, eller en tom kropp
      // när tjänsten dödades mitt i — kastade då likadant som ett nätverksfel
      // och föll in i retry-slingan. Fem försök à 10 s plus pauser tog över 50
      // sekunder, vilket i sin tur sprängde Vercels maxDuration. Klienten fick
      // ett TOMT svar, och frontends `.json()` kastade "Unexpected end of JSON
      // input" — ett felmeddelande som pekar på frontend fast orsaken satt här.
      //
      // Kroppen läses därför som text först, och bara fetch-fel når catch.
      const rawBody = (await response.text()).trim();

      if (response.status === 204 || response.status === 205) {
        return new NextResponse(null, { status: response.status });
      }

      // 502/503/504 utan JSON-kropp är uppvakningsfasen: Renders/Railways egen
      // HTML- eller tomsida, inte ett svar från vår backend. Det är EXAKT det
      // läge retry-slingan finns för, så det behandlas som ett transient fel
      // i stället för att skickas vidare som ett trasigt svar.
      const arGatewayStatus = response.status === 502 || response.status === 503 || response.status === 504;

      if (!rawBody) {
        if (arGatewayStatus && farGorasOm && attempt < forsok - 1) {
          lastCause = new Error(`uppströms ${response.status} utan innehåll`);
          await paus(attempt);
          continue;
        }
        console.error(`snajp-support: backenden svarade ${response.status} utan innehåll (${path}).`);
        return NextResponse.json(
          {
            error: "Svaret kom aldrig fram helt. Vänta en liten stund och prova igen.",
            upstreamStatus: response.status
          },
          { status: response.status >= 400 ? response.status : 502 }
        );
      }

      try {
        const parsed = JSON.parse(rawBody);
        // FastAPI:s HTTPException serialiseras som {"detail": ...} men varje
        // klientkomponent läser `error`. Utan raden blev backendens omsorgsfullt
        // skrivna 429-text "Okänt fel" i chatten.
        if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
          if (typeof parsed.detail === "string" && typeof parsed.error !== "string") {
            parsed.error = parsed.detail;
          } else if (typeof parsed.error !== "string" && parsed.detail) {
            // Två former till som klienten inte kunde läsa (Fas 0, 2026-11-09):
            // backendens egna {"detail": {"message": ...}} och pydantics
            // valideringslista på engelska. Båda blev "Okänt fel" i vyn.
            const detalj = parsed.detail as { message?: unknown };
            parsed.error =
              !Array.isArray(detalj) && typeof detalj.message === "string"
                ? detalj.message
                : "Uppgifterna gick inte att läsa. Kontrollera det du fyllt i och försök igen.";
          }
        }
        // api:ts mätning (frågor och databastid, app/matning.py) följer med
        // till webbläsarens nätverkspanel, och anropets id (app/sparning.py)
        // gör att ett fel i vyn går att hitta i api:ts logg.
        const utHuvuden: Record<string, string> = {};
        const timing = response.headers.get("server-timing");
        if (timing) utHuvuden["Server-Timing"] = timing;
        const anrop = response.headers.get("x-request-id");
        if (anrop) utHuvuden["X-Request-Id"] = anrop;
        return NextResponse.json(parsed, {
          status: response.status,
          headers: utHuvuden
        });
      } catch {
        if (arGatewayStatus && farGorasOm && attempt < forsok - 1) {
          lastCause = new Error(`uppströms ${response.status} med icke-JSON-kropp`);
          await paus(attempt);
          continue;
        }
        console.error(
          `snajp-support: backenden svarade ${response.status} med icke-JSON-kropp (${path}): ${rawBody.slice(0, 200)}`
        );
        return NextResponse.json(
          {
            error: "Svaret gick inte att tolka. Vänta en liten stund och prova igen.",
            upstreamStatus: response.status
          },
          { status: response.status >= 400 ? response.status : 502 }
        );
      }
    } catch (cause) {
      lastCause = cause;
      // En långsam väg som ändå nådde gränsen: säg det som det är. Backenden kan
      // ha hunnit spara, så kunden ska läsa om läget, inte få höra att motorn
      // är borta (granskningen av P2 2026-12-05, fynd 15).
      const tidsgrans = controller.signal.aborted && !farGorasOm ? tidsgransbesked(path) : null;
      if (tidsgrans) {
        console.error(`snajp-support: ${path} nådde tidsgränsen (${budgetMs} ms).`);
        return NextResponse.json({ error: tidsgrans.meddelande, detail: tidsgrans }, { status: 504 });
      }
      // Det interna nätet föll — samma försök igen, mot den publika adressen.
      // En timeout räknas också som fel på det interna nätet (ett nät som
      // tappar paket svarar aldrig "refused"), men görs inte om här: en
      // avbruten POST kan ha hunnit köras, och GET tar omförsöket nedan.
      if (internFel(bas, cause) && !controller.signal.aborted) {
        attempt -= 1;
        continue;
      }
      // Bara timeout/nätverksfel är värt att göra om — ett riktigt HTTP-svar
      // har redan returnerats ovan.
      if (farGorasOm && attempt < forsok - 1) {
        await paus(attempt);
      }
    } finally {
      clearTimeout(timer);
    }
  }

  return offlineResponse(lastCause);
}

/** Anonym väg: slug från klienten → nyckel → vidarebefordran. */
export async function proxyToBackend(path: string, init: RequestInit, tenantSlug?: string | null) {
  let apiKey: string;
  try {
    apiKey = apiKeyForTenant(tenantSlug);
  } catch (error) {
    if (error instanceof MissingTenantKeyError) {
      // 503, inte 500: tjänsten är riktigt konfigurerad men saknar en nyckel i
      // just den här miljön. Loggen namnger variabeln så felet går att åtgärda
      // utan att läsa koden — men KLIENTEN får inte env-varnamnet: den texten
      // renderades tidigare ordagrant i den publika chattens felbubbla.
      console.error(`snajp-support: ${error.message}`);
      return NextResponse.json(
        {
          error:
            "Supporten är inte färdigaktiverad för det här kontot ännu. " +
            "Hör av dig till oss så sätter vi den i drift.",
          configured: false
        },
        { status: 503 }
      );
    }
    throw error;
  }

  return proxyWithApiKey(path, init, apiKey);
}
