import type { Metadata } from "next";
import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { losIn } from "@/lib/avregistrering";
import { Avregistrering } from "../../avregistrera/[token]/Avregistrering";

export const metadata: Metadata = {
  title: "Avregistrera dig från utskick",
  robots: { index: false, follow: false }
};

/**
 * Den korta adressen i mejlets fot (planen 2026-12-04, P3): samma sida och samma
 * bekräftelseknapp som `/avregistrera/<kod>`, som står kvar för länkar i mejl som
 * redan gått ut. Knappen och inte ett rent klick av samma skäl som där: e-postskydd
 * följer länkar i mejl, och en person som inte bad om det ska inte avregistreras.
 * Klicket utan bekräftelse finns bara som POST (`/api/avregistrera/<kod>`).
 */
async function avregistrera(formData: FormData): Promise<void> {
  "use server";

  const kod = String(formData.get("token") ?? "");
  const utfall = await losIn(kod);
  revalidatePath(`/a/${kod}`);
  redirect(`/a/${kod}?utfall=${utfall}`);
}

export default async function Page({
  params,
  searchParams
}: Readonly<{
  params: Promise<{ kod: string }>;
  searchParams: Promise<{ utfall?: string }>;
}>) {
  const { kod } = await params;
  const { utfall } = await searchParams;
  return <Avregistrering utfall={utfall} token={kod} action={avregistrera} />;
}
