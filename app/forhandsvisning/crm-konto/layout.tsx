/**
 * Förhandsvisningen av kontots sidor i CRM:ets form (steg 5.17). Samma grind som
 * /forhandsvisning/crm: aldrig i ett sökindex (metadata här), och app/robots.ts
 * stänger hela /forhandsvisning i produktionen. Sidorna visar bara påhittade svar
 * och når ingen databas och ingen inloggning. Dagens /login, /auth/reset och
 * /onboarding är oförändrade.
 */
export const metadata = { robots: { index: false, follow: false } };

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
