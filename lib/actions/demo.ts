"use server";

import type { Localized } from "@/lib/i18n";
import { after } from "next/server";
import { backendBas } from "@/app/api/snajp-support/_lib";
import { BOKNINGSTAK, kandKalla, meddelaSnajp, putsaFalt } from "@/lib/demo/forfragan";
import { headers } from "next/headers";
import { klientIp } from "@/lib/snajp/anonymtak";
import { skickaTillBackenden } from "@/lib/felrapport-server";
import { hasDatabase, sql } from "@/lib/db";

/**
 * Demobokningen — skrivvägen.
 *
 * ## Notisen och mejlet till Snajp (Antons beslut 2026-12-03)
 *
 * "Notis i Snajp och mejl till oss": en sparad förfrågan går efter svaret till
 * besökaren (`after`) vidare till backenden (lib/demo/forfragan.ts), som gör
 * den till ett plattformsärende i adminytan och mejlar Snajp. Faller det når
 * felet oss genom felrapporten, och förfrågan finns ändå kvar i tabellen.
 * Mejlet går till Snajp, aldrig till besökaren: det finns fortfarande inget
 * bekräftelsemejl, och texten nedan lovar inget.
 *
 * ## `sql()` och inte `sqlAsUser()`
 *
 * Den som bokar en demo är per definition inte inloggad. Det finns ingen
 * användaridentitet att skopa på, och `sqlAsUser` hade krävt ett user_id som
 * inte existerar. Tabellens insert-policy är därför öppen med flit — se
 * migration 050 för varför det är säkert och vad som INTE är öppet.
 *
 * ## Varför den inte skickar något mejl
 *
 * Next-appen har ingen utskicksväg. Den skickar inte ens teaminbjudningar
 * (se lib/actions/team.ts, som säger det rakt ut i sitt svar till användaren).
 * Att låtsas här hade betytt en bekräftelsetext som lovar ett mejl som aldrig
 * kommer, vilket är sämre än att inte lova något: den som väntar på det hör
 * inte av sig igen.
 *
 * Bekräftelsen säger därför vad som FAKTISKT händer — förfrågan är sparad och
 * vi svarar från en människa. Cal.com är bortvalt (Antons beslut 2026-12-03).
 */

/** `fel` bär båda språken: besökarens språkval finns bara i webbläsaren. */
export type Bokningsresultat = { ok: boolean; fel?: Localized };

/** Så mycket text vi sparar per fält. Databasen har ingen längdgräns; den här
 *  finns för att en klistrad roman inte ska bli en rad på en megabyte. */
const TAK = { namn: 120, foretag: 160, epost: 254, onskad_tid: 200, meddelande: 2000 };

/** Trimmad och klippt på hela tecken (lib/demo/forfragan.ts: `putsaFalt`). */
function putsa(varde: FormDataEntryValue | null, tak: number): string {
  return putsaFalt(typeof varde === "string" ? varde : null, tak);
}

/**
 * En e-postadress som duger att svara på.
 *
 * Medvetet tillåtande: den fångar uppenbara stavfel ("anna@" utan domän) och
 * inget mer. En strikt RFC-regex avvisar giltiga adresser, och priset för ett
 * falskt avslag här är en förlorad kund — priset för en felstavad adress som
 * släpps igenom är ett svarsmejl som studsar.
 */
function seUtSomEpost(varde: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(varde);
}

export async function bokaDemo(form: FormData): Promise<Bokningsresultat> {
  const namn = putsa(form.get("namn"), TAK.namn);
  const foretag = putsa(form.get("foretag"), TAK.foretag);
  const epost = putsa(form.get("epost"), TAK.epost);
  const onskadTid = putsa(form.get("onskad_tid"), TAK.onskad_tid);
  const meddelande = putsa(form.get("meddelande"), TAK.meddelande);
  // Det dolda fältet styrs av besökaren: bara kända sidor behålls, annat blir tomt.
  const kalla = kandKalla(putsa(form.get("kalla"), 120));

  // Honungsfällan: ett fält som är dolt för människor. Fylls det i är det en
  // robot, och vi svarar med ok utan att spara. Att svara med ett fel hade
  // lärt roboten vilket fält som avslöjade den.
  if (putsa(form.get("webbplats"), 200)) return { ok: true };

  if (!namn) return { ok: false, fel: { sv: "Fyll i ditt namn.", en: "Enter your name." } };
  if (!epost) return { ok: false, fel: { sv: "Fyll i din e-postadress.", en: "Enter your email address." } };
  if (!seUtSomEpost(epost)) {
    return { ok: false, fel: { sv: "E-postadressen ser inte ut att stämma. Kontrollera den gärna.", en: "The email address does not look right. Please check it." } };
  }

  // Hastighetsgränsen per besökare, samma skurspärr som den anonyma chattens
  // (lib/snajp/anonymtak.ts). Utan läsbar adress släpps förfrågan igenom: ett
  // tak på fel nyckel hade stängt formuläret för alla.
  const ip = klientIp(await headers());
  if (ip && !BOKNINGSTAK.prova(ip).tillaten) {
    return { ok: false, fel: { sv: "Det har kommit många förfrågningar på kort tid. Vänta en stund, eller mejla oss direkt.", en: "We have had many requests in a short time. Wait a while, or email us directly." } };
  }

  if (!hasDatabase()) {
    // Ärligt fel i stället för en tyst framgång. En bokning som inte sparades
    // och sa "tack" är den värsta varianten: kunden väntar, vi vet ingenting.
    return {
      ok: false,
      fel: { sv: "Vi kan inte ta emot bokningen just nu. Mejla oss så återkommer vi.", en: "We cannot take your booking right now. Email us and we will get back to you." }
    };
  }

  try {
    // Inget `returning`. Tabellen har ingen select-policy för webbrollen med
    // flit, och RETURNING hade krävt en. Se migration 050.
    await sql(
      `insert into public.demo_requests (namn, foretag, epost, onskad_tid, meddelande, kalla)
       values ($1, $2, $3, $4, $5, $6)`,
      [namn, foretag || null, epost, onskadTid || null, meddelande || null, kalla || null]
    );
  } catch (orsak) {
    // Orsaken loggas serverside; besökaren får inte se ett SQL-fel. Men de får
    // en väg vidare, för deras ärende är fortfarande giltigt. Felet når Snajp
    // genom felrapporten, utan besökarens uppgifter.
    console.error("bokaDemo: kunde inte spara förfrågan", orsak);
    after(() =>
      skickaTillBackenden({ kalla: "webbserver", kod: 500, vag: "/boka-demo", metod: "POST", feltyp: "demoforfragan_sparad" }).catch(() => undefined)
    );
    return {
      ok: false,
      fel: { sv: "Något gick fel när vi skulle spara förfrågan. Mejla oss så tar vi det den vägen.", en: "Something went wrong when we tried to save your request. Email us and we will sort it out that way." }
    };
  }

  // Sparad. Notisen och mejlet till Snajp går efter svaret, så att besökaren
  // inte väntar på dem, och de kan inte längre ta förfrågan ifrån besökaren.
  after(() =>
    meddelaSnajp(
      { namn, foretag, epost, onskad_tid: onskadTid, meddelande, kalla },
      { fetch, bas: backendBas(), nyckel: process.env.SNAJP_MASTER_API_KEY, rapportera: skickaTillBackenden }
    )
  );
  return { ok: true };
}
