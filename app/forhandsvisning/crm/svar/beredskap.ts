/**
 * Förhandsvisningens svar för Redo att skicka (planen 2026-12-04, P1), i backendens form
 * (snajp-support/app/api/beredskap.py, app/leads/beredskap.py):
 *
 * - `GET /leads/beredskap` → `{ redo, krav }`; med `?ko=<köpost>` säger `galler` om kravet
 *   stoppar just det utkastet. Här räknas varje utkast som till en namngiven person.
 * - `GET /kunduppgifter` → `{ foretagsnamn, orgnr, foretagsadress, policy_url }`.
 * - `PUT /kunduppgifter` → samma fält och `sparat`, eller 422 med `detail.code` (foretagsnamn,
 *   orgnr, policy_url) och texten på båda språken. Under ett kundbesök (`?besok=1`) 403 `kundbesok`.
 * - `POST /kunduppgifter/policylank` → `{ policy_url, hittad, redan }`.
 *
 * Lägen i adressen, för bilderna: `?beredskap=saknas` (policylänken och signaturen saknas),
 * `?beredskap=namn` (företagsnamnet är tomt). Utan parametern är allt ifyllt. Skrivningen
 * ändrar datan tills sidan laddas om, så att kraven bockas av i Kom igång och Godkänn öppnas.
 * Allt är påhittat (Exempelbolaget AB, domänen .test).
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import type { Beredskap, Krav, Kunduppgifter } from "@/lib/crm/beredskap";

function json(kropp: unknown, status = 200) {
  return new Response(JSON.stringify(kropp), { status, headers: { "Content-Type": "application/json" } });
}

const vanta = (svar: () => Response, ms = 220) => new Promise<Response>((r) => setTimeout(() => r(svar()), ms));

const fraga = (nyckel: string) =>
  typeof window === "undefined" || arPublikDemo(window.location.pathname) ? null : new URLSearchParams(window.location.search).get(nyckel);

let uppgifter: Kunduppgifter | null = null;

function data(): Kunduppgifter {
  if (uppgifter) return uppgifter;
  const lage = fraga("beredskap");
  uppgifter = {
    foretagsnamn: lage === "namn" ? "" : "Exempelbolaget AB",
    orgnr: "556824-9022",
    foretagsadress: "Exempelgatan 1, 123 45 Exempelstad",
    policy_url: lage === "saknas" || lage === "namn" ? null : "https://exempelbolaget.test/integritetspolicy"
  };
  return uppgifter;
}

const L = (sv: string, en: string) => ({ sv, en });

function krav(k: Omit<Krav, "slag" | "atgardas_av" | "falt" | "galler" | "stoppar"> & Partial<Krav>, ko: boolean): Krav {
  const stoppar = k.uppfyllt ? null : (k.stoppar ?? null);
  return {
    slag: "krav",
    atgardas_av: "kund",
    falt: null,
    ...k,
    stoppar,
    // Utan köpost: null. Med: varje utkast räknas som till en namngiven person.
    galler: ko ? stoppar === "alla" || stoppar === "personlig" : null
  };
}

function beredskap(ko: boolean): Beredskap {
  const u = data();
  const signatur = fraga("beredskap") !== "saknas";
  const namn = u.foretagsnamn.trim();
  const lista: Krav[] = [
    krav(
      {
        nyckel: "foretagsnamn",
        uppfyllt: Boolean(namn),
        stoppar: "alla",
        rubrik: L("Företagsnamnet i utskicken", "The company name in your emails"),
        lage: namn
          ? L(`Foten under leadsmejlen säger "${namn}" som företagsnamn.`, `The footer of your lead emails gives "${namn}" as the company name.`)
          : L(
              "Företagsnamnet saknas. Utan det stoppas varje utskick, eftersom mottagaren ska kunna se vem som skriver.",
              "The company name is missing. Without it every email is stopped, because the recipient must be able to see who is writing."
            ),
        atgard: { etikett: L("Fyll i företagsnamnet", "Fill in the company name"), sektion: "foretaget", flik: null, ankare: "kund-foretagsnamn" },
        falt: "foretagsnamn"
      },
      ko
    ),
    krav(
      {
        nyckel: "policylank",
        uppfyllt: Boolean(u.policy_url),
        stoppar: "personlig",
        rubrik: L("Länk till er integritetspolicy", "Link to your privacy policy"),
        lage: u.policy_url
          ? L(`Foten under leadsmejlen länkar till er integritetspolicy: ${u.policy_url}.`, `The footer of your lead emails links to your privacy policy: ${u.policy_url}.`)
          : L(
              "Länken till er integritetspolicy saknas. Leadsmejl till en namngiven person stoppas tills den finns, eftersom mottagaren har rätt att läsa hur ni behandlar uppgifterna. Mejl till adresser som info@ går ut.",
              "The link to your privacy policy is missing. Lead emails to a named person are stopped until it is there, because the recipient has the right to read how you handle their data. Emails to addresses like info@ go out."
            ),
        atgard: { etikett: L("Fyll i policylänken", "Fill in the policy link"), sektion: "foretaget", flik: null, ankare: "kund-policy" },
        falt: "policy_url"
      },
      ko
    ),
    krav(
      {
        nyckel: "avsandare",
        uppfyllt: false,
        rubrik: L("Avsändaren", "The sender"),
        lage: L(
          "Leadsmejlen går från Snajps gemensamma avsändaradress, med ert företagsnamn i foten. Vill ni skicka från er egen domän ordnar Snajp det med er.",
          "Your lead emails go from Snajp's shared sender address, with your company name in the footer. If you want to send from your own domain, Snajp sets it up with you."
        ),
        atgard: { etikett: L("Läs om avsändaren", "About the sender"), sektion: "iris", flik: "utskick", ankare: "iris-avsandare" },
        atgardas_av: "snajp"
      },
      ko
    ),
    krav(
      {
        nyckel: "svarsvag",
        uppfyllt: false,
        rubrik: L("Vart svaren går", "Where replies go"),
        lage: L(
          "Ingen inkorg är kopplad. Svaren på leadsmejlen går till avsändaradressen och syns inte i Snajp förrän en inkorg är kopplad.",
          "No mailbox is connected. Replies to your lead emails go to the sender address and do not show in Snajp until a mailbox is connected."
        ),
        atgard: { etikett: L("Koppla en inkorg", "Connect a mailbox"), sektion: "inkorgar", flik: null, ankare: null }
      },
      ko
    ),
    krav(
      {
        nyckel: "signatur",
        uppfyllt: signatur,
        rubrik: L("Signaturen", "The signature"),
        lage: signatur
          ? L("Er signatur läggs under varje leadsmejl.", "Your signature is added below every lead email.")
          : L(
              "Leadsmejlen har ingen signatur. De slutar med texten och foten. Ett namn och ett telefonnummer under texten gör det lättare att svara.",
              "Your lead emails have no signature. They end with the text and the footer. A name and a phone number below the text make it easier to reply."
            ),
        atgard: { etikett: L("Lägg till en signatur", "Add a signature"), sektion: "iris", flik: "utskick", ankare: "iris-signatur" }
      },
      ko
    ),
    {
      ...krav(
        {
          nyckel: "autopilot",
          uppfyllt: false,
          rubrik: L("Autopiloten", "The autopilot"),
          lage: L("Autopiloten är av. Iris kör när ni startar en körning.", "The autopilot is off. Iris runs when you start a run."),
          atgard: { etikett: L("Autopiloten", "The autopilot"), sektion: "iris", flik: "automation", ankare: "iris-autopilot" }
        },
        ko
      ),
      slag: "info",
      galler: ko ? false : null
    }
  ];
  return { redo: !lista.some((k) => k.stoppar === "alla"), krav: lista };
}

const FEL: Record<string, { sv: string; en: string; status: number }> = {
  kundbesok: { status: 403, sv: "Under ett kundbesök ändras inte kundens uppgifter.", en: "The customer's details are not changed during a customer visit." },
  foretagsnamn: { status: 422, sv: "Fyll i företagsnamnet. Mottagaren ska se vem som skriver.", en: "Enter the company name. The recipient must see who is writing." },
  orgnr: { status: 422, sv: "Organisationsnumret ska ha tio siffror, till exempel 556677-8899.", en: "The organisation number has ten digits, for example 556677-8899." },
  policy_url: {
    status: 422,
    sv: "Policylänken ska vara en webbadress, till exempel https://bolaget.se/integritetspolicy.",
    en: "The policy link must be a web address, for example https://company.com/privacy."
  }
};

const fel = (kod: string) => json({ detail: { kod, code: kod, message: FEL[kod].en, message_en: FEL[kod].en, meddelande: FEL[kod].sv } }, FEL[kod].status);

/** Policylänken som backenden gör den: https:// framför, en värd med punkt. Tom sträng nollställer. */
function policy(text: string): string | null | undefined {
  const r = text.trim();
  if (!r) return null;
  const med = /^https?:\/\//i.test(r) ? r : `https://${r}`;
  try {
    const u = new URL(med);
    return u.hostname.includes(".") && !/\s/.test(r) ? med : undefined;
  } catch {
    return undefined;
  }
}

/** Svarar på beredskapens och kunduppgifternas vägar, och `null` för allt annat. */
export function svaraBeredskap(url: URL, init?: RequestInit): Promise<Response> | null {
  const v = url.pathname.replace(/^\/api\/snajp-support/, "");
  const metod = (init?.method ?? "GET").toUpperCase();
  if (v === "/leads/beredskap" && metod === "GET") return vanta(() => json(beredskap(Boolean(url.searchParams.get("ko")))));
  if (v === "/kunduppgifter" && metod === "GET") return vanta(() => json(data()));
  if (v === "/kunduppgifter" && metod === "PUT") {
    return vanta(() => {
      if (fraga("besok") || url.searchParams.get("is_test") === "true") return fel("kundbesok");
      const kropp = JSON.parse(typeof init?.body === "string" ? init.body : "{}") as Partial<Record<keyof Kunduppgifter, string>>;
      const ny = { ...data() };
      const sparat: string[] = [];
      if (kropp.foretagsnamn != null) {
        const namn = kropp.foretagsnamn.split(/\s+/).filter(Boolean).join(" ");
        if (!namn) return fel("foretagsnamn");
        ny.foretagsnamn = namn;
        sparat.push("foretagsnamn");
      }
      if (kropp.orgnr != null) {
        const siffror = kropp.orgnr.replace(/\D/g, "");
        if (kropp.orgnr.trim() && siffror.length !== 10) return fel("orgnr");
        ny.orgnr = siffror ? `${siffror.slice(0, 6)}-${siffror.slice(6)}` : null;
        sparat.push("orgnr");
      }
      if (kropp.foretagsadress != null) {
        ny.foretagsadress = kropp.foretagsadress.trim() || null;
        sparat.push("foretagsadress");
      }
      if (kropp.policy_url != null) {
        const p = policy(kropp.policy_url);
        if (p === undefined) return fel("policy_url");
        ny.policy_url = p;
        sparat.push("policy_url");
      }
      uppgifter = ny;
      return json({ ...ny, sparat: sparat.sort() });
    }, 420);
  }
  if (v === "/kunduppgifter/policylank" && metod === "POST") {
    return vanta(() => {
      const u = data();
      if (u.policy_url) return json({ policy_url: u.policy_url, hittad: false, redan: true });
      uppgifter = { ...u, policy_url: "https://exempelbolaget.test/integritetspolicy" };
      return json({ policy_url: uppgifter.policy_url, hittad: true, redan: false });
    }, 900);
  }
  return null;
}
