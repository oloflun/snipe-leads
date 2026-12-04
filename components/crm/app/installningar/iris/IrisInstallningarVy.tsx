"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Radar } from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Selector } from "@astryxdesign/core/Selector";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Panelkort, Vyval, useSkrivratt, useSmal } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { OsparatSkydd, useLamna } from "@/components/crm/app/installningar/Osparat";
import { AutomationSektion } from "@/components/crm/app/installningar/iris/AutomationSektion";
import { IrisKonfigKontext, type IrisKonfigLage } from "@/components/crm/app/installningar/iris/delar";
import { OnskemalSektion } from "@/components/crm/app/installningar/iris/OnskemalSektion";
import { OverlamningSektion } from "@/components/crm/app/installningar/iris/OverlamningSektion";
import { ProfilSektion } from "@/components/crm/app/installningar/iris/ProfilSektion";
import { SaljerSektion } from "@/components/crm/app/installningar/iris/SaljerSektion";
import { UtskickSektion } from "@/components/crm/app/installningar/iris/UtskickSektion";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { installningsAnrop, type Konfig, type Konfigandring } from "@/lib/crm/iris/installningar";
import { useLocale, type Localized } from "@/lib/i18n";
// .crm-vaxelrad (delar.tsx) och de andra CRM-vyernas klasser, också när sidan öppnas direkt.
import "@/components/crm/app/crm-vyer.css";

/**
 * Iris inställningar (steg 4.5, `/dashboard/installningar/iris`): allt som styr Iris på
 * en sida (IN-100), i sex avsnitt som var och en är en egen komponent. Sedan steg
 * 5.1 står sidan i inställningsskalet som sektionen Målgrupp och automation under
 * gruppen Iris (`Sektion` i Installningsskal.tsx ger rubriken), med avsnitten som
 * flikar under rubriken och Körningar till höger om den. Sidan
 * hämtar konfigen en gång (`GET /leads/config`) och ger avsnitten den genom
 * `IrisKonfigKontext`; varje avsnitt sparar för sig och säger utfallet där.
 *
 * Avsnittet står i adressen (`?flik=automation`), så att en omladdning visar
 * samma. Osparade ändringar frågas om innan man byter avsnitt eller lämnar sidan
 * (`OsparatSkydd`). Sidan nås från skalets meny, från arbetsyteväxlarens meny
 * och från Körningar, inte som en egen post i sidofältet.
 *
 * Under ett kundbesök ändras ingenting: inställningarna har inget testläge, och en
 * sparning hade ändrat kundens riktiga Iris. I demon visas bara profilen och
 * målgruppen (IN-100).
 */

type Flik = "profil" | "saljer" | "automation" | "overlamning" | "utskick" | "onskemal";

const FLIKAR: { v: Flik; namn: Localized }[] = [
  { v: "profil", namn: { sv: "Profil och målgrupp", en: "Profile and target group" } },
  { v: "saljer", namn: { sv: "Vad ni säljer", en: "What you sell" } },
  { v: "automation", namn: { sv: "Automation", en: "Automation" } },
  { v: "overlamning", namn: { sv: "Överlämning", en: "Handover" } },
  { v: "utskick", namn: { sv: "Utskick", en: "Sending" } },
  { v: "onskemal", namn: { sv: "Önskemål", en: "Instructions" } }
];

export function IrisInstallningarVy({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  return (
    <OsparatSkydd>
      <Innehall bas={bas} />
    </OsparatSkydd>
  );
}

function Innehall({ bas }: Readonly<{ bas: string }>) {
  const { text } = useLocale();
  const { products, vy } = useDashboard();
  const router = useRouter();
  const vag = usePathname();
  const params = useSearchParams();
  const smal = useSmal();
  const lamna = useLamna();
  // Bara adminens demovy: en testarbetsyta (isDemo) är ett konto med alla flikar, som dagens
  // <IrisInstallningar /> i WorkspaceViews (jfr LeadslistorView.tsx vid hamtaListor). Testläget låser
  // autopiloten och CRM-synken genom LastITestlage i AutomationSektion.
  const demo = vy === "demo";
  const harLeads = products.includes("leads");
  const skrivratt = useSkrivratt("stangt");
  const skriv = useMemo(
    () => (demo ? { far: false, skal: text({ sv: "I demon ändras ingenting.", en: "Nothing is changed in the demo." }) } : skrivratt),
    [demo, skrivratt.far, skrivratt.skal, text] // eslint-disable-line react-hooks/exhaustive-deps
  );

  const onskad = params?.get("flik") ?? "profil";
  const flikar = demo ? FLIKAR.filter((f) => f.v === "profil") : FLIKAR;
  const flik: Flik = flikar.find((f) => f.v === onskad)?.v ?? "profil";
  const byt = (ny: Flik) => {
    if (ny === flik) return;
    lamna(() => {
      const fraga = new URLSearchParams(params?.toString() ?? "");
      if (ny === "profil") fraga.delete("flik");
      else fraga.set("flik", ny);
      const q = fraga.toString();
      router.replace(q ? `${vag}?${q}` : (vag ?? ""), { scroll: false });
    });
  };

  const [konfig, setKonfig] = useState<Konfig | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const konfigRef = useRef(konfig);
  konfigRef.current = konfig;

  const hamta = useCallback(async () => {
    setFel(null);
    try {
      setKonfig(await installningsAnrop<Konfig>("/leads/config"));
    } catch (orsak) {
      setFel(orsak);
    }
  }, []);

  useEffect(() => {
    if (harLeads) void hamta();
  }, [hamta, harLeads]);

  // Utan produkten Leads finns inget att ställa in: samma skydd som skalets (SK-071).
  useEffect(() => {
    if (!harLeads) router.replace(`${bas}/oversikt`);
  }, [harLeads, router, bas]);

  const spara = useCallback(async (andring: Konfigandring, optimistiskt?: Partial<Konfig>) => {
    // Bara nycklarna i den här ändringen visas direkt och tas tillbaka om den faller, så att ett annat
    // korts sparning som landat under tiden står kvar (två kort kan spara samtidigt).
    const fore = konfigRef.current;
    const nycklar = (optimistiskt ? Object.keys(optimistiskt) : []) as (keyof Konfig)[];
    if (optimistiskt) setKonfig((k) => (k ? { ...k, ...optimistiskt } : k));
    try {
      const svar = await installningsAnrop<Partial<Konfig>>("/leads/config", { method: "PUT", body: JSON.stringify(andring) });
      // PUT svarar med autonomin, målgruppen, överlämningen, automationen, synken och signaturen.
      // Det andra (produkter, segment, kundval) står som det skickades.
      const skickat: Partial<Konfig> = {};
      if (andring.produkter) skickat.produkter = andring.produkter;
      if (andring.segment) skickat.segment = andring.segment;
      if (andring.offentlig_sektor != null) skickat.offentlig_sektor = andring.offentlig_sektor;
      if (andring.webbplats_kravs != null) skickat.webbplats_kravs = andring.webbplats_kravs;
      if (andring.behov != null) skickat.behov = andring.behov.trim();
      setKonfig((k) => (k ? { ...k, ...(svar ?? {}), ...skickat } : k));
    } catch (orsak) {
      if (optimistiskt && fore) {
        setKonfig((k) => {
          if (!k) return k;
          const tillbaka: Partial<Konfig> = {};
          // En nyckel som någon annan ändrat sedan dess (den är inte längre det vi visade) lämnas som den är.
          for (const n of nycklar) if (k[n] === optimistiskt[n]) Object.assign(tillbaka, { [n]: fore[n] });
          return { ...k, ...tillbaka };
        });
      }
      throw orsak;
    }
  }, []);

  const lage = useMemo<IrisKonfigLage | null>(() => (konfig ? { konfig, spara, skriv, bas } : null), [konfig, spara, skriv, bas]);

  if (!harLeads) return null;

  const vyval = smal ? (
    <Selector
      label={text({ sv: "Avsnitt", en: "Section" })}
      isLabelHidden
      variant="secondary"
      size="md"
      value={flik}
      onChange={(v) => v && byt(v as Flik)}
      options={flikar.map((f) => ({ value: f.v, label: text(f.namn) }))}
    />
  ) : (
    <Vyval value={flik} onChange={byt} label={text({ sv: "Avsnitt", en: "Section" })} val={flikar.map((f) => ({ v: f.v, namn: text(f.namn) }))} />
  );

  return (
    <Sektion
      atgarder={<Button variant="secondary" label={text({ sv: "Körningar", en: "Runs" })} icon={<Icon icon={Radar} size="sm" />} href={`${bas}/leads/korningar`} />}
      vyrad={vyval}
    >
      {fel && !konfig ? (
        // IN-106: utan hämtade inställningar visas inget formulär, så att tomma fält aldrig skriver över kundens.
        <div className="pt-2">
          <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
        </div>
      ) : !lage ? (
        <Laddar />
      ) : (
        <IrisKonfigKontext.Provider value={lage}>
          {demo ? (
            <div className="pt-2">
              <Banner
                status="info"
                container="card"
                title={text({ sv: "Demon visar profilen och målgruppen", en: "The demo shows the profile and the target group" })}
                description={text({ sv: "Överlämning och automation redigeras inte i demon.", en: "Handover and automation are not edited in the demo." })}
              />
            </div>
          ) : null}
          {flik === "profil" ? <ProfilSektion /> : null}
          {flik === "saljer" ? <SaljerSektion bas={bas} /> : null}
          {flik === "automation" ? <AutomationSektion /> : null}
          {flik === "overlamning" ? <OverlamningSektion /> : null}
          {flik === "utskick" ? <UtskickSektion /> : null}
          {flik === "onskemal" ? <OnskemalSektion /> : null}
        </IrisKonfigKontext.Provider>
      )}
    </Sektion>
  );
}

/** Laddning i sidans form: ett kort i full bredd, som profilens, med fältens skelett i två spalter. Ingen tom rubrik. */
function Laddar() {
  const { text } = useLocale();
  return (
    <div role="status" aria-busy="true" className="pt-2">
      <Panelkort titel={text({ sv: "Hämtar inställningarna", en: "Loading the settings" })}>
        <div className="grid grid-cols-1 gap-x-8 gap-y-4 lg:grid-cols-2">
          {[0, 1].map((k) => (
            <div key={k} className="flex flex-col gap-4">
              {[0, 1, 2, 3].map((i) => (
                <Skeleton key={i} width="100%" height={36} radius={2} index={i + k} />
              ))}
            </div>
          ))}
        </div>
      </Panelkort>
    </div>
  );
}
