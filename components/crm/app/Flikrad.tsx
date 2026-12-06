"use client";

import NextLink from "next/link";
import { ArrowLeft } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { OBJEKT, useSmal } from "@/components/crm/app/kit";
import { useNotiser, notistal } from "@/components/crm/app/Notiser";
import { adress, flikgrupp, type Raknare } from "@/lib/crm/navigering";
import { useLocale } from "@/lib/i18n";

/**
 * Flikraden för vyer som delar en menypost (Sebbes beställning 2026-12-06): Leads och Utkast under
 * Leads, Inkorg, Uppföljningar och Samtal under Konversationer. Gruppen kommer ur registret
 * (lib/crm/vyregister.ts: `under`), så en ny flik läggs till där och syns här av sig själv.
 *
 * Flikarna är länkar till vyernas egna adresser, så att mellanklick, tillbakaknappen och gamla
 * länkar (`leads/samtal`, `leads/utkast?...`) fungerar som förut. Talet på en flik är skalets räknare
 * (olästa på Inkorg, ring i dag på Samtal); vyns eget antal står i sidhuvudet som förut.
 */
export function Flikrad({ nyckel, bas }: Readonly<{ nyckel: string; bas: string }>) {
  const { text } = useLocale();
  const notiser = useNotiser();
  const grupp = flikgrupp(nyckel);
  if (grupp.length < 2) return null;
  const raknat = (r: Raknare | undefined) => {
    const t = r === "leadsnotiser" ? notiser.antal : r === "ringidag" ? notiser.ringIdag : 0;
    return t > 0 ? notistal(t) : undefined;
  };
  return (
    <nav aria-label={text({ sv: `${text(grupp[0].namn)}, flikar`, en: `${text(grupp[0].namn)}, tabs` })} className="crm-flikrad">
      {grupp.map((p) => {
        const vald = p.nyckel === nyckel;
        const tal = raknat(p.raknare);
        return (
          <NextLink key={p.nyckel} href={adress(bas, p.nyckel)} aria-current={vald ? "page" : undefined} className="crm-flik">
            <span>{text(p.fliknamn ?? p.kortnamn ?? p.namn)}</span>
            {tal ? <span className="crm-flik-antal-ny">{tal}</span> : null}
          </NextLink>
        );
      })}
    </nav>
  );
}

/**
 * Genvägen till Körningar i Leads sidhuvud (Sebbes beställning 2026-12-06), på samma plats och i samma
 * stil som Kör Iris i Körningars sidhuvud. Körningar står kvar som egen post i sidofältet.
 */
export function KorningarGenvag({ bas }: Readonly<{ bas: string }>) {
  const { text } = useLocale();
  const smal = useSmal();
  return (
    <Button
      variant="primary"
      label={text({ sv: "Körningar", en: "Runs" })}
      icon={<Icon icon={OBJEKT.korningar.ikon} size="sm" />}
      isIconOnly={smal}
      href={adress(bas, "leads/korningar")}
    />
  );
}

/**
 * Tillbaka från Körningar till Leads (Antons beställning 2026-12-07): motsatsen till KorningarGenvag, på
 * samma plats i Körningars sidhuvud, så att man kommer tillbaka med ett klick.
 */
export function LeadsGenvag({ bas }: Readonly<{ bas: string }>) {
  const { text } = useLocale();
  const smal = useSmal();
  return (
    <Button
      variant="secondary"
      label={text({ sv: "Leads", en: "Leads" })}
      aria-label={text({ sv: "Tillbaka till Leads", en: "Back to Leads" })}
      icon={<Icon icon={ArrowLeft} size="sm" />}
      isIconOnly={smal}
      href={adress(bas, "leads/alla")}
    />
  );
}
