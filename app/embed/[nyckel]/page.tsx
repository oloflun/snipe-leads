import { notFound } from "next/navigation";
import type { Metadata } from "next";
import { EmbedYta } from "@/components/snajp/EmbedYta";
import { tenantTypsnittKlass } from "@/lib/fonts-tenant";
import { getTenantByPublicKey, paletteToCss } from "@/lib/tenants";

/**
 * Widgetens iframe-sida: /embed/<publik nyckel>.
 *
 * Adresseras med den PUBLIKA nyckeln, aldrig sluggen — nyckeln står redan i
 * kundens HTML och är slumpad så att /embed inte blir en katalog av gissade
 * kundnamn. Vilka domäner som får rama in sidan bestäms av CSP
 * frame-ancestors, som proxy.ts sätter per nyckel (lib/tenants/index.ts,
 * frameAncestors). Innehållet är detsamma som kundens publika /chat-sida —
 * ingen inloggning, ingen kunddata, bara chatten.
 *
 * Utseendet är KUNDENS (docs/BESLUT.md 2026-11-30): paletten skriver över
 * :root som på kundsajterna, och har kunden ett eget typsnitt pekas Snajps
 * typsnittsvariabler om till det, så att varje komponent i chatten följer
 * med utan att känna till kunden.
 */

type Props = { params: Promise<{ nyckel: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { nyckel } = await params;
  const tenant = getTenantByPublicKey(nyckel);
  return {
    title: tenant ? `Chatt — ${tenant.visningsnamn ?? tenant.name}` : "Chatt",
    robots: { index: false, follow: false }
  };
}

export default async function EmbedPage({ params }: Props) {
  const { nyckel } = await params;
  const tenant = getTenantByPublicKey(nyckel);

  if (!tenant) {
    notFound();
  }

  const typsnittKlass = tenantTypsnittKlass(tenant.typsnitt);
  const reserv = "ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif";
  const css = [
    paletteToCss(tenant.palette),
    // De dämpade textfärgerna följer kundens gråskala i stället för Snajps
    // blågrå, och texten på accenten får sin egen färg.
    `:root{--ink-muted:${tenant.palette.seal};--ink-subtle:${tenant.palette.mineral};` +
      `--accent-text:${tenant.accentText ?? "1 0 0"};}`,
    typsnittKlass
      ? `.embed-typsnitt{--font-geist:var(--font-tenant);` +
        `--font-sans:var(--font-tenant), ${reserv};--font-modern:var(--font-tenant), ${reserv};` +
        `font-family:var(--font-tenant), ${reserv};}` +
        // Sidhuvudets lilla rad ("Powered by Snajp") följer med i samma snitt.
        `.embed-typsnitt .kicker{font-family:var(--font-tenant), ${reserv};}`
      : "",
    // Smal rullist i kundens gråskala, i stället för systemets breda grå.
    `.embed-yta *{scrollbar-width:thin;scrollbar-color:oklch(var(--ink) / 0.22) transparent;}`,
    // Skickaknappen bär kundens accent: på kundens sajt är det den färgen
    // som betyder handling.
    `.embed-yta [data-chatt-skicka]{background:oklch(var(--ochre));color:oklch(var(--accent-text));}` +
      `.embed-yta [data-chatt-skicka]:hover:not(:disabled){background:color-mix(in oklch, oklch(var(--ochre)), black 12%);}`
  ].join("");

  return (
    <div className={typsnittKlass ? `${typsnittKlass} embed-typsnitt` : undefined}>
      {/* Kundens palett, samma mekanism som kundsajterna: komponenterna
          läser tokens, style-taggen byter deras värden. */}
      <style dangerouslySetInnerHTML={{ __html: css }} />
      <EmbedYta
        slug={tenant.slug}
        namn={tenant.visningsnamn ?? tenant.name}
        logo={tenant.logo}
        farg={`oklch(${tenant.palette.ochre})`}
        inbjudan={tenant.widgetInbjudan}
        integritetspolicy={tenant.integritetspolicy}
        webbplats={tenant.website}
      />
    </div>
  );
}
