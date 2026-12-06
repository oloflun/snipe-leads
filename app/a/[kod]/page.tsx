import type { Metadata } from "next";
import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { losIn } from "@/lib/avregistrering";
import type { Locale } from "@/lib/i18n";
import { Avregistrering } from "../../avregistrera/[token]/Avregistrering";

type Sok = Promise<{ utfall?: string; l?: string }>;

/** Språket i länken: foten skriver `?l=en` i ett engelskt utkast (utskicksfot.avregistreringsrad). */
const sprakUr = (l: unknown): Locale => (l === "en" ? "en" : "sv");

const TITEL = { sv: "Avregistrera dig från utskick", en: "Unsubscribe from mailings" };

export async function generateMetadata({ searchParams }: Readonly<{ searchParams: Sok }>): Promise<Metadata> {
  const { l } = await searchParams;
  return { title: TITEL[sprakUr(l)], robots: { index: false, follow: false } };
}

/**
 * Den korta adressen i mejlets fot (planen 2026-12-04, P3): samma sida och samma
 * bekräftelseknapp som `/avregistrera/<kod>`, som står kvar för länkar i mejl som
 * redan gått ut. Knappen och inte ett rent klick av samma skäl som där: e-postskydd
 * följer länkar i mejl, och en person som inte bad om det ska inte avregistreras.
 * Klicket utan bekräftelse finns bara som POST (`/api/avregistrera/<kod>`).
 *
 * Språket står i länken (`?l=en`, granskningen 2026-12-06 S5): förut renderades sidan
 * alltid på svenska först, och en engelsk mottagare mötte en svensk knapp.
 */
async function avregistrera(formData: FormData): Promise<void> {
  "use server";

  const kod = String(formData.get("token") ?? "");
  const sprak = sprakUr(formData.get("l"));
  const utfall = await losIn(kod);
  revalidatePath(`/a/${kod}`);
  redirect(`/a/${kod}?utfall=${utfall}${sprak === "en" ? "&l=en" : ""}`);
}

export default async function Page({
  params,
  searchParams
}: Readonly<{
  params: Promise<{ kod: string }>;
  searchParams: Sok;
}>) {
  const { kod } = await params;
  const { utfall, l } = await searchParams;
  const sprak = sprakUr(l);
  return <Avregistrering utfall={utfall} token={kod} action={avregistrera} sprak={sprak} />;
}
