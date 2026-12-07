import type { Metadata } from "next";
import type { Localized } from "@/lib/i18n";

/**
 * Provlänken (granskningen 2026-12-06, M1). Provmejlet och kopian av leadets svar går till
 * kunden själv men bär leadets fot. Länken med leadets kod byts där mot `/a/prov`
 * (snajp-support/app/leads/utskicksfot.py: `med_provlank`), så att ett klick i kundens
 * egen kopia aldrig avregistrerar leadet. Sidan avregistrerar ingen: ingen knapp, ingen
 * server action, ingen kod.
 *
 * En statisk väg går före `/a/[kod]`, och "prov" är aldrig en kod (16 eller 32 tecken).
 * Språket står i länken (`?l=en`) som på avregistreringssidan.
 */
const T = {
  titel: { sv: "Provlänk: ingen avregistreras", en: "Test link: no one is unsubscribed" },
  rubrik: { sv: "Det här är ett prov, ingen avregistreras.", en: "This is a test, no one is unsubscribed." },
  text: {
    sv: "Länken stod i ett provmejl eller i en kopia som gick till er själva. I mejlet som går till mottagaren leder den i stället till mottagarens egen avregistrering.",
    en: "The link was in a test email or in a copy sent to yourselves. In the email that goes to the recipient, it leads to the recipient's own unsubscribe page instead."
  }
} satisfies Record<string, Localized>;

type Sok = Promise<{ l?: string }>;

const sprakUr = (l: string | undefined): "sv" | "en" => (l === "en" ? "en" : "sv");

export async function generateMetadata({ searchParams }: Readonly<{ searchParams: Sok }>): Promise<Metadata> {
  const { l } = await searchParams;
  return { title: T.titel[sprakUr(l)], robots: { index: false, follow: false } };
}

export default async function Page({ searchParams }: Readonly<{ searchParams: Sok }>) {
  const sprak = sprakUr((await searchParams).l);
  return (
    <main lang={sprak} className="mx-auto flex min-h-screen max-w-[64ch] flex-col justify-center px-6 py-16">
      <h1 className="font-display text-[clamp(1.75rem,4vw,2.5rem)] font-semibold leading-tight tracking-[-0.02em]">
        {T.rubrik[sprak]}
      </h1>
      <p className="mt-5 text-[1.0625rem] leading-[1.7] text-ink-muted">{T.text[sprak]}</p>
    </main>
  );
}
