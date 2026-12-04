import type { Metadata } from "next";
import { appBasUrl } from "@/lib/mail";
import { notFoundOnTenant } from "@/lib/tenants/server";
import { KalenderForItSida } from "./KalenderForItSida";

export const metadata: Metadata = {
  title: "Kalenderkopplingen för IT-administratören — Snajp",
  description:
    "Vad Snajp begär när en anställd kopplar sin kalender hos Microsoft 365 eller Google, och hur en administratör godkänner Snajp för organisationen.",
  alternates: { canonical: "/kalender-for-it" }
};

// Klient-id läses vid varje begäran, inte vid bygget (som SITE_URL i lib/mail.ts).
export const dynamic = "force-dynamic";

/**
 * Sidan för kundens IT-administratör (planen 2026-12-04, del F0 steg 17). Publik, utan
 * inloggning: den skickas vidare till någon som inte har ett Snajp-konto. Samma text finns
 * som hjälpartikel (snajp-support/app/tenants/snajp_hjalp_crm.py), och texten här står i
 * lib/crm/kalender-for-it.json, som tests/test_kalender_dataskydd.py prövar mot spärren
 * i hjälpens artiklar (inga sökvägar, ändpunkter, miljövariabler eller kundnamn).
 *
 * Klientens id är inte hemligt: det står i varje inloggningsadress. Webben läser
 * `KALENDER_MICROSOFT_KLIENT_ID` och `KALENDER_GOOGLE_KLIENT_ID` (samma värden som i
 * backenden, DEPLOY.md). Saknas de visar sidan i stället vart man skriver.
 *
 * Länken för Microsofts administratörsgodkännande går till Microsofts egen sida
 * (`/organizations/v2.0/adminconsent`, behörigheterna appregistreringen har) och tillbaka
 * hit, som är registrerad som återanrop (docs/kalender/verifiering/checklista-microsoft.md).
 */
export default async function Page() {
  await notFoundOnTenant();
  const microsoft = (process.env.KALENDER_MICROSOFT_KLIENT_ID ?? "").trim();
  const google = (process.env.KALENDER_GOOGLE_KLIENT_ID ?? "").trim();
  const tillbaka = `${appBasUrl()}/kalender-for-it`;
  const medgivande = microsoft
    ? `https://login.microsoftonline.com/organizations/v2.0/adminconsent?${new URLSearchParams({
        client_id: microsoft,
        scope: "https://graph.microsoft.com/.default",
        redirect_uri: tillbaka
      }).toString()}`
    : null;
  return <KalenderForItSida microsoftLank={medgivande} microsoftId={microsoft || null} googleId={google || null} />;
}
