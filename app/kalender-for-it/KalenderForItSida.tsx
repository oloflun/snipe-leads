"use client";

import Link from "next/link";
import { JuridiskSida } from "@/components/marketing/JuridiskSida";
import { KONTAKT_MEJL } from "@/components/marketing/copy";
import TEXT from "@/lib/crm/kalender-for-it.json";
import { useLocale, type Localized } from "@/lib/i18n";

type Sprakdel = (typeof TEXT)["sv"];

/** Samma fält på båda språken, som `Localized`. */
const par = (valj: (d: Sprakdel) => string): Localized => ({ sv: valj(TEXT.sv), en: valj(TEXT.en as Sprakdel) });

/**
 * Sidan för kundens IT-administratör (planen 2026-12-04, del F0 steg 17), på svenska och
 * engelska. Texten står i lib/crm/kalender-for-it.json; se page.tsx.
 */
export function KalenderForItSida({
  microsoftLank,
  microsoftId,
  googleId
}: Readonly<{ microsoftLank: string | null; microsoftId: string | null; googleId: string | null }>) {
  const { text } = useLocale();
  const saknas = (
    <p>
      {text(par((d) => d.saknas))} <a href={`mailto:${KONTAKT_MEJL}`}>{KONTAKT_MEJL}</a>.
    </p>
  );

  return (
    <JuridiskSida rubrik={text(par((d) => d.rubrik))} ingress={text(par((d) => d.ingress))}>
      <p>
        <strong>{text(par((d) => d.lage))}</strong>
      </p>
      {TEXT.sv.avsnitt.map((avsnitt, i) => (
        <section key={avsnitt.id} aria-labelledby={`it-${avsnitt.id}`}>
          <h2 id={`it-${avsnitt.id}`}>{text({ sv: avsnitt.rubrik, en: TEXT.en.avsnitt[i].rubrik })}</h2>
          {avsnitt.stycken.map((stycke, j) => (
            <p key={j}>{text({ sv: stycke, en: TEXT.en.avsnitt[i].stycken[j] })}</p>
          ))}
          {avsnitt.id === "microsoft" ? (
            microsoftLank ? (
              <>
                <p>
                  <a href={microsoftLank} rel="noreferrer">
                    {text(par((d) => d.lankMicrosoft))}
                  </a>
                </p>
                <p>
                  {text(par((d) => d.klientId))}: <code>{microsoftId}</code>
                </p>
              </>
            ) : (
              saknas
            )
          ) : null}
          {avsnitt.id === "google" ? (
            googleId ? (
              <p>
                {text(par((d) => d.klientId))}: <code>{googleId}</code>
              </p>
            ) : (
              saknas
            )
          ) : null}
          {avsnitt.id === "fragor" ? (
            <p>
              <Link href="/integritetspolicy#kalender">{text(par((d) => d.policy))}</Link> ·{" "}
              <a href={`mailto:${KONTAKT_MEJL}`}>{KONTAKT_MEJL}</a>
            </p>
          ) : null}
        </section>
      ))}
    </JuridiskSida>
  );
}
