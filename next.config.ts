import type { NextConfig } from "next";

/**
 * Route map moved in the Snajp redesign:
 *   /leads, /support        → public product pages (were: authenticated workspace)
 *   /dashboard/<slug>       → the authenticated workspace (was: top-level slugs)
 *   /snajp-support          → /support (that path is public and already shared)
 *
 * Every old path keeps working. 308 preserves the method and tells crawlers the
 * move is permanent.
 */
const workspaceSlugs = [
  "companies",
  "contacts",
  "campaigns",
  "emails",
  "analytics",
  "inbox",
  "assistant"
];

const nextConfig: NextConfig = {
  experimental: {
    /**
     * Klientens routercache för dynamiska sidor: en flik man nyss lämnat
     * öppnas igen ur minnet i stället för med en ny serverrendering. Standard
     * är 0 s, alltså en rundtur per flikbyte även fram och tillbaka.
     *
     * 30 s är säkert här: vyernas data hämtas av klientkomponenterna vid
     * mount (de monteras om även från cachen), och en server action som sätter
     * en cookie eller kör revalidatePath tömmer cachen — vybytet i "Byt kund"
     * (lib/actions/vy.ts) sätter cookien.
     */
    staleTimes: { dynamic: 30 }
  },

  async headers() {
    return [
      {
        /**
         * HSTS (P23, ISO 27001 A.8.21 och A.8.24): webbläsaren ska aldrig gå
         * över okrypterad http till appen, inte heller efter en nedgraderad
         * länk. Railways kant sätter inte rubriken (mätt 2026-11-18,
         * docs/compliance/bevis/tls-2026-11-18.txt). Två år, utan
         * includeSubDomains och preload: underdomänerna under up.railway.app
         * är inte våra, och för snajp.se är det ett eget beslut.
         */
        source: "/:path*",
        headers: [{ key: "Strict-Transport-Security", value: "max-age=63072000" }]
      },
      {
        /**
         * Service workern får ALDRIG cachas länge.
         *
         * Webbläsaren hämtar `/sw.js` för att upptäcka en ny version. Ligger
         * den i HTTP-cachen kan en gammal worker sitta kvar i upp till 24
         * timmar efter en deploy — och en gammal worker serverar en gammal
         * offline-sida och ett gammalt cachenamn. `no-cache` betyder inte
         * "cacha inte", utan "fråga servern varje gång", vilket är exakt det
         * som behövs.
         */
        source: "/sw.js",
        headers: [
          { key: "Cache-Control", value: "no-cache, must-revalidate" },
          { key: "Service-Worker-Allowed", value: "/" }
        ]
      },
      {
        /**
         * Chattwidgetens snippet ligger i kundernas HTML och pekar hit. Kort
         * cache: en fix ska nå kundens besökare inom minuter, inte efter en
         * CDN-dags eftertanke — men varje sidvisning hos kunden ska inte
         * heller kosta oss en förfrågan.
         */
        source: "/widget.js",
        headers: [{ key: "Cache-Control", value: "public, max-age=300" }]
      },
      {
        /**
         * Besöksraden för tillägget Spårad webbplatslänk (docs/crm/SPARAD-LANK.md),
         * också den i kundernas HTML. Samma korta cache som widgeten.
         */
        source: "/besok.js",
        headers: [{ key: "Cache-Control", value: "public, max-age=300" }]
      },
      {
        /**
         * Foton, produktbilder, ikoner och delningskort ur public/.
         *
         * Next serverar dem med `max-age=0` (uppmätt 2026-11-23 mot
         * produktionsbygget): varje besök, också ett återbesök en minut senare,
         * frågade servern om alla fyra foton på startsidan innan de fick visas.
         * Filerna har inget innehållshash i namnet, så `immutable` vore fel: en
         * utbytt bild skulle sitta kvar hos besökaren. En vecka, och därefter
         * visas den gamla medan en ny hämtas i bakgrunden.
         */
        source: "/:mapp(photos|produkt|images|icons|og|tenants)/:fil*",
        headers: [{ key: "Cache-Control", value: "public, max-age=604800, stale-while-revalidate=86400" }]
      },
      {
        /** Logotyperna i roten, samma skäl som ovan. */
        source: "/:fil(snajp-[a-z0-9-]+\\.svg)",
        headers: [{ key: "Cache-Control", value: "public, max-age=604800, stale-while-revalidate=86400" }]
      }
    ];
  },

  async redirects() {
    return [
      // The public demo URL that has already been shared.
      { source: "/snajp-support", destination: "/support", permanent: true },

      // Inställningar som flyttat in i inställningarna.
      //
      // "Målgrupp och autonomi" låg på en /dashboard-väg trots att den är en
      // inställning. Det gjorde att inställningsmenyns länk lämnade
      // inställningarna — och för en plattformsadmin skickar
      // app/dashboard/layout.tsx den vägen rakt till /admin, alltså till
      // Översikt. Den var därför omöjlig att öppna från menyn.
      { source: "/dashboard/leads/kontroll", destination: "/settings/leads", permanent: true },
      // Gamla namn på sidor som bytt adress i omstruktureringen. En inställning
      // som flyttas men försvinner är värre än en som ligger fel.
      { source: "/settings/general", destination: "/settings/affarskontext", permanent: true },

      // Legacy top-level workspace routes now live under /dashboard.
      ...workspaceSlugs.map((slug) => ({
        source: `/${slug}`,
        destination: `/dashboard/${slug}`,
        permanent: true
      })),
      ...workspaceSlugs.map((slug) => ({
        source: `/${slug}/:path*`,
        destination: `/dashboard/${slug}/:path*`,
        permanent: true
      }))

      // NOTE: /leads is deliberately absent. It is now a public product page, not a
      // redirect — signed-in users reach the workspace through the dashboard nav.
    ];
  }
};

export default nextConfig;
