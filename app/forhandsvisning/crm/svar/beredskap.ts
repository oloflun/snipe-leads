/**
 * Förhandsvisningens svar för Redo att skicka (planen 2026-12-04, P1), i backendens form
 * (snajp-support/app/api/beredskap.py, app/leads/beredskap.py):
 *
 * - `GET /leads/beredskap` → `{ redo, krav }`; med `?ko=<köpost>` säger `galler` om kravet
 *   stoppar just det utkastet. Här räknas varje utkast som till en namngiven person.
 * - `GET /kunduppgifter` → `{ foretagsnamn, orgnr, foretagsadress, policy_url, policy_url_kalla }`.
 *   `policy_url_kalla` är "webbplats" när länken är sökningens träff och kunden inte sparat den.
 * - `PUT /kunduppgifter` → samma fält och `sparat`, eller 422 med `detail.code` (foretagsnamn,
 *   orgnr, policy_url) och texten på båda språken. Under ett kundbesök (`?besok=1`) 403 `kundbesok`.
 * - `POST /kunduppgifter/policylank` → `{ policy_url, hittad, redan }`.
 *
 * Lägen i adressen, för bilderna: `?beredskap=saknas` (policylänken och signaturen saknas),
 * `?beredskap=namn` (företagsnamnet är tomt), `?beredskap=hittad` (policylänken är den sökningen
 * hittade, inte sparad av kunden). Kraven mejlval, avsandare och svarsvag (P2) räknas ur
 * mejlinställningarna (svar/mejl.ts: `?mejl=tomt` med flera). Utan parametern är allt ifyllt. Skrivningen
 * ändrar datan tills sidan laddas om, så att kraven bockas av i Kom igång och Godkänn öppnas.
 * Allt är påhittat (Exempelbolaget AB, domänen .test).
 */
import { arPublikDemo } from "@/lib/crm/forhandsvisning";
import type { Beredskap, Krav, Kunduppgifter } from "@/lib/crm/beredskap";
import type { Kravsvar } from "@/lib/crm/beredskap";
import { VALT } from "@/lib/crm/mejl";
import { forhandsMejl } from "./mejl";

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
    policy_url: lage === "saknas" || lage === "namn" ? null : "https://exempelbolaget.test/integritetspolicy",
    policy_url_kalla: lage === "hittad" ? "webbplats" : null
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

const TILL_SATT = { sektion: "mejl", flik: null, ankare: "mejl-satt" };

/**
 * Kraven mejlval, avsandare och svarsvag som backenden räknar dem ur avsändarens val
 * (snajp-support/app/leads/beredskap.py: `_mejlkrav`). Bara ägaren kan åtgärda dem (`agare`).
 */
function mejlkrav(ko: boolean): Krav[] {
  const o = forhandsMejl();
  const i = o.idag;
  const atgard = {
    mejlval: { etikett: L("Välj hur ni skickar", "Choose how you send"), ...TILL_SATT },
    avsandare: { etikett: L("Gör klart avsändaren", "Finish setting up the sender"), ...TILL_SATT },
    svarsvag: { etikett: L("Ange vart svaren går", "Set where replies go"), sektion: "mejl", flik: null, ankare: "mejl-svar" }
  };
  const rubrik = {
    mejlval: L("Hur ni skickar mejl", "How you send email"),
    avsandare: L("Avsändaren", "The sender"),
    svarsvag: L("Vart svaren går", "Where replies go")
  };
  const ett = (nyckel: keyof typeof atgard, uppfyllt: boolean, lage: { sv: string; en: string }, stoppar: boolean) =>
    krav({ nyckel, uppfyllt, stoppar: stoppar ? "alla" : null, rubrik: rubrik[nyckel], lage, atgard: atgard[nyckel], atgardas_av: "agare", falt: nyckel }, ko);

  if (!o.mejlval) {
    return [
      ett(
        "mejlval",
        false,
        L(
          "Ni har inte valt hur ni skickar mejl. Inget utskick går förrän valet är gjort. Körningar och utkast fungerar som vanligt.",
          "You have not chosen how you send email. No email goes out until the choice is made. Runs and drafts work as usual."
        ),
        true
      ),
      ett("avsandare", false, L("Avsändaren bestäms när ni valt hur ni skickar.", "The sender is set once you have chosen how you send."), false),
      ett("svarsvag", false, L("Vart svaren går bestäms när ni valt hur ni skickar.", "Where replies go is set once you have chosen how you send."), false)
    ];
  }
  const namn = VALT[o.mejlval];
  const ut = [ett("mejlval", true, L(`Ni har valt att skicka med ${namn.sv}.`, `You have chosen to send with ${namn.en}.`), false)];
  if (i.hinder === "saknas" || !i.fran_adress) {
    ut.push(
      ett(
        "avsandare",
        false,
        L(
          `Avsändare saknas. Ni har valt ${namn.sv}, men den är inte klar än, och Snajp-adresser går inte att använda just nu. Inget utskick går förrän en avsändare finns.`,
          `No sender. You chose ${namn.en}, but it is not ready yet, and Snajp addresses cannot be used right now. No email goes out until there is a sender.`
        ),
        true
      ),
      ett("svarsvag", false, L("Vart svaren går bestäms när avsändaren finns.", "Where replies go is set once there is a sender."), false)
    );
    return ut;
  }
  ut.push(ett("avsandare", true, L(`Leadsmejlen går från ${i.fran_adress}.`, `Your lead emails go from ${i.fran_adress}.`), false));
  if (i.hinder === "svarsvag") {
    ut.push(
      ett(
        "svarsvag",
        false,
        L(
          "Svaren har ingenstans att ta vägen: Snajp-adressen har ingen egen inkorg. Koppla en inkorg eller ange en adress som svaren skickas till. Inget utskick går förrän det är gjort.",
          "Replies have nowhere to go: the Snajp address has no mailbox of its own. Connect a mailbox or give an address the replies are sent to. No email goes out until that is done."
        ),
        true
      )
    );
  } else if (i.svarsvag === "inkorg") {
    ut.push(ett("svarsvag", true, L(`Svaren på leadsmejlen går till ${i.svar_till} och syns i Snajp.`, `Replies to your lead emails go to ${i.svar_till} and show in Snajp.`), false));
  } else if (i.svarsvag === "via_snajp") {
    ut.push(
      ett(
        "svarsvag",
        true,
        L("Svaren på leadsmejlen tas emot av Snajp, syns i Snajp och skickas vidare till er.", "Replies to your lead emails are received by Snajp, show in Snajp and are forwarded to you."),
        false
      )
    );
  } else {
    const vart = i.svar_till ?? i.fran_adress;
    ut.push(
      ett(
        "svarsvag",
        false,
        L(`Svaren på leadsmejlen går till ${vart}. De syns inte i Snajp förrän en inkorg är kopplad.`, `Replies to your lead emails go to ${vart}. They do not show in Snajp until a mailbox is connected.`),
        false
      )
    );
  }
  return ut;
}

/**
 * Kravet som stoppar varje utskick just nu (mejlvalet, avsändaren, svarsvägen eller
 * företagsnamnet), som backenden lämnar det på varje väg som godkänner och skickar
 * (`krav` i svaret, P2 och granskningen av P1). Null när inget stoppar. Svaren i
 * svar/iris.ts, utkast.ts, korningar.ts, kampanjer.ts och konversationer.ts läser
 * det, så att stoppet och länken till fältet syns i förhandsvisningen.
 */
export function forhandsStopp(): { text: { sv: string; en: string }; krav: Kravsvar } | null {
  const k = beredskap(true).krav.find((x) => x.slag === "krav" && !x.uppfyllt && x.stoppar === "alla");
  return k ? { text: k.lage, krav: { nyckel: k.nyckel, atgard: k.atgard, atgardas_av: k.atgardas_av } } : null;
}

/** Svaret från Godkänn och skicka när ett krav stoppar (`approve`, `skicka-nu`, konversationens `utkast/skicka`). */
export function stoppatSvar(id: string | null): Response | null {
  const s = forhandsStopp();
  if (!s) return null;
  return json({ ...(id ? { id } : {}), status: "blocked", utfall: "blocked", besked: `Stoppat av en sändspärr: ${s.text.sv}`, skal: s.text.sv, krav: s.krav });
}

/** 409 från jobben som skickar i mängd (körningens och kampanjens `skicka-jobb`): inget startas. */
export function stoppatJobb(): Response | null {
  const s = forhandsStopp();
  if (!s) return null;
  return json({ detail: { kod: "krav", code: "krav", message: s.text.sv, meddelande: s.text.sv, message_en: s.text.en, krav: s.krav } }, 409);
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
    ...mejlkrav(ko),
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
        atgard: { etikett: L("Lägg in signaturen", "Add the signature"), sektion: "iris", flik: "utskick", ankare: "iris-signatur" }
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
          atgard: { etikett: L("Autopilotens inställning", "Autopilot setting"), sektion: "iris", flik: "automation", ankare: null }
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
  foretagsadress: { status: 422, sv: "Skriv en postadress, till exempel Gatan 1, 123 45 Orten.", en: "Enter a postal address, for example Street 1, 123 45 Town." },
  policy_url: {
    status: 422,
    sv: "Policylänken ska vara en webbadress, till exempel https://bolaget.se/integritetspolicy.",
    en: "The policy link must be a web address, for example https://company.com/privacy."
  }
};

/** Texterna som säger just vad som var fel i fältet (backendens `Faltfel`). Koden är fältets namn. */
const RADFEL: Record<string, { sv: string; en: string }> = {
  foretagsnamn: { sv: "Företagsnamnet ska stå på en rad, utan radbrytningar och tabbar.", en: "The company name must be on one line, without line breaks or tabs." },
  foretagsadress: { sv: "Postadressen ska stå på en rad, till exempel Gatan 1, 123 45 Orten.", en: "The postal address must be on one line, for example Street 1, 123 45 Town." },
  adresslank: {
    sv: "Postadressen ska vara en adress, inte en länk. Policylänken har ett eget fält.",
    en: "The postal address must be an address, not a link. The policy link has its own field."
  }
};

const fel = (kod: string, egen?: { sv: string; en: string }) => {
  const t = egen ?? FEL[kod];
  return json({ detail: { kod, code: kod, message: t.en, message_en: t.en, meddelande: t.sv } }, FEL[kod].status);
};

/** Styrtecken (NUL, tab, radbrytning) och rad- och styckesavgränsarna, som backendens `har_styrtecken`. */
const harStyrtecken = (text: string) =>
  Array.from(text).some((t) => {
    const kod = t.charCodeAt(0);
    return kod < 32 || (kod >= 127 && kod < 160) || kod === 0x2028 || kod === 0x2029;
  });

/**
 * Policylänken som backenden gör den (`policy_url_ur` i snajp-support/app/leads/kunduppgifter.py):
 * https:// framför, ett domännamn med minst två delar och en toppdomän av bokstäver, aldrig en
 * IP-adress, `mailto:` eller en inloggning i adressen. Tom sträng nollställer.
 */
function policy(text: string): string | null | undefined {
  const r = text.trim();
  if (!r) return null;
  if (/[\s<>"'`]/.test(r) || r.includes(String.fromCharCode(92)) || /mailto:/i.test(r)) return undefined;
  const harSchema = /^https?:\/\//i.test(r);
  if (!harSchema && (r.includes("://") || r.startsWith("//") || (/^[a-z][a-z0-9+.-]*:/i.test(r) && !/^[^/:]+\.[^/:]+:\d+(\/|$)/.test(r)))) return undefined;
  const med = harSchema ? r.replace(/^https?/i, (s) => s.toLowerCase()) : `https://${r}`;
  const natdel = med.replace(/^https?:\/\//, "").split(/[/?#]/)[0];
  if (natdel.includes("@")) return undefined;
  const vard = natdel.replace(/:\d+$/, "");
  const delar = vard.split(".");
  const etikett = /^[\p{L}\p{N}][\p{L}\p{N}-]*$/u;
  if (delar.length < 2 || delar.some((d) => !etikett.test(d) || d.endsWith("-"))) return undefined;
  const topp = delar[delar.length - 1];
  return topp.length >= 2 && (/^\p{L}+$/u.test(topp) || topp.toLowerCase().startsWith("xn--")) ? med : undefined;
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
      for (const k of ["foretagsnamn", "orgnr", "foretagsadress", "policy_url"] as const) {
        const varde = kropp[k];
        if (varde != null && harStyrtecken(varde)) return fel(k, RADFEL[k]);
      }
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
        const adress = kropp.foretagsadress.trim();
        if (/https?:|:\/\/|www\.|mailto:/i.test(adress)) return fel("foretagsadress", RADFEL.adresslank);
        if (adress && !/[\p{L}\p{N}]/u.test(adress)) return fel("foretagsadress");
        ny.foretagsadress = adress || null;
        sparat.push("foretagsadress");
      }
      if (kropp.policy_url != null) {
        const p = policy(kropp.policy_url);
        if (p === undefined) return fel("policy_url");
        ny.policy_url = p;
        // Sparad av kunden: inte längre sökningens träff.
        ny.policy_url_kalla = null;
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
      uppgifter = { ...u, policy_url: "https://exempelbolaget.test/integritetspolicy", policy_url_kalla: "webbplats" };
      return json({ policy_url: uppgifter.policy_url, hittad: true, redan: false });
    }, 900);
  }
  return null;
}
