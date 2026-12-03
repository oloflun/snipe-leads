"use client";

import { useEffect, useState } from "react";
import { AlertDialog } from "@astryxdesign/core/AlertDialog";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { HStack } from "@astryxdesign/core/Stack";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Nycklar } from "@/components/crm/app/installningar/Nycklar";
import { useOsparat } from "@/components/crm/app/installningar/Osparat";
import { CrmFel } from "@/lib/crm/api";
import { andringsKropp, arKanal, hemlighet, kanalfel, kanalnamn, kravFor, provaAndring, type Anslutning, type Kanalfaltfel, type Kanalkrav } from "@/lib/crm/kanaler";
import { felText, kanalanrop } from "@/lib/crm/kopplingar";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Ändra en kanalanslutning (steg 5.4, SU-105, SU-212): namnet, Teams Entra-id och
 * nya värden för nycklarna. `PATCH /kanaler/{id}` får bara det som ändrats;
 * nycklarna slås ihop med de sparade av backenden, så en nyckel som inte byts
 * ligger kvar. Anslutningens id går inte att ändra (backenden tar det inte): en
 * annan sida eller ett annat nummer är en ny anslutning. En nyckel kanalen kräver
 * går inte att ta bort härifrån, bara att byta.
 *
 * Portalen har ingen ändring alls (bara Stäng av, Prova och Koppla bort); backenden
 * har PATCH, och det här är dess formulär.
 *
 * En ändring som inte sparats rapporteras till sidans skydd (`useOsparat`), och
 * Avbryt, Escape och krysset frågar först; en orörd dialog stängs direkt (samma
 * fråga som `Stegguide` ställer med `andrad`).
 */
export function AndraKanal({
  anslutning,
  kanaler,
  skal,
  stang,
  sparad
}: Readonly<{
  anslutning: Anslutning | null;
  kanaler: Record<string, Kanalkrav>;
  /** Skälet när inget får sparas. */
  skal: string | null;
  stang: () => void;
  sparad: (a: Anslutning) => void;
}>) {
  const { text } = useLocale();
  const [namn, setNamn] = useState("");
  const [entra, setEntra] = useState("");
  const [nycklar, setNycklar] = useState<Record<string, string | null>>({});
  const [fel, setFel] = useState<Kanalfaltfel>({});
  const [allmant, setAllmant] = useState<Localized | null>(null);
  const [sparar, setSparar] = useState(false);
  const [fragaStang, setFragaStang] = useState(false);

  useEffect(() => {
    setNamn(anslutning?.namn ?? "");
    setEntra(typeof anslutning?.konfig?.app_tenant_id === "string" ? anslutning.konfig.app_tenant_id : "");
    setNycklar({});
    setFel({});
    setAllmant(null);
    setFragaStang(false);
  }, [anslutning]);

  const andring = { namn, entraTenant: entra, hemligheter: Object.fromEntries(Object.entries(nycklar).filter(([, v]) => typeof v === "string")) as Record<string, string> };
  // Null när ingenting är ändrat: då finns inget osparat, och dialogen stängs direkt.
  const kropp = anslutning ? andringsKropp(anslutning, andring) : null;
  const k = anslutning ? kanalnamn(anslutning.kanal) : null;
  const kanalSv = k ? k.sv : "kanalen";
  const kanalEn = k ? k.en : "the channel";
  useOsparat("kanal-andra", { sv: `ändringarna i ${kanalSv}`, en: `the changes to ${kanalEn}` }, kropp != null);

  if (!anslutning || !k) return null;

  const a = anslutning;
  const krav = arKanal(a.kanal) ? kravFor(a.kanal, kanaler) : [];
  const stangNu = () => {
    setFragaStang(false);
    setNycklar({});
    stang();
  };
  const stangOmFri = () => {
    if (sparar) return;
    if (kropp) setFragaStang(true);
    else stangNu();
  };

  async function spara(e?: React.FormEvent) {
    e?.preventDefault();
    if (skal) return;
    const f = provaAndring(a, andring);
    setFel(f);
    if (Object.keys(f).length > 0 || !kropp) return;
    setSparar(true);
    setAllmant(null);
    try {
      const ny = await kanalanrop.andra(a.id, kropp);
      setNycklar({});
      sparad(ny);
    } catch (orsak) {
      setAllmant(orsak instanceof CrmFel && orsak.status === 404 ? { sv: "Anslutningen finns inte längre.", en: "The connection no longer exists." } : felText(orsak, kanalfel));
    } finally {
      setSparar(false);
    }
  }

  return (
    <>
      <Dialog isOpen onOpenChange={(o) => !o && stangOmFri()} purpose="form" width={600}>
        <Layout
          header={
            <DialogHeader
              title={text({ sv: `Ändra ${k.sv}`, en: `Edit ${k.en}` })}
              subtitle={text({ sv: `Anslutningens id ${a.extern_id} går inte att ändra.`, en: `The connection id ${a.extern_id} cannot be changed.` })}
              onOpenChange={(o) => !o && stangOmFri()}
            />
          }
          content={
            <LayoutContent>
              <form id="kanal-andra" onSubmit={(e) => void spara(e)} noValidate className="flex flex-col gap-5">
                {allmant ? <Banner status="error" container="card" title={text({ sv: "Det gick inte att spara", en: "Could not save" })} description={text(allmant)} /> : null}
                <TextInput
                  label={text({ sv: "Namn", en: "Name" })}
                  description={text({ sv: "Valfritt. Skiljer anslutningarna åt i listan.", en: "Optional. Tells the connections apart in the list." })}
                  value={namn}
                  onChange={setNamn}
                  width="100%"
                  isDisabled={skal != null}
                  disabledMessage={skal ?? undefined}
                  status={fel.namn ? { type: "error", message: text(fel.namn) } : undefined}
                />
                {a.kanal === "teams" ? (
                  <TextInput
                    label={text({ sv: "Entra-tenantens id", en: "Entra tenant id" })}
                    description={text({ sv: "För en single-tenant-bot. Tomt för en äldre multi-tenant-bot.", en: "For a single-tenant bot. Empty for an older multi-tenant bot." })}
                    value={entra}
                    onChange={setEntra}
                    hasSpellCheck={false}
                    width="100%"
                    isDisabled={skal != null}
                    disabledMessage={skal ?? undefined}
                    status={fel.entraTenant ? { type: "error", message: text(fel.entraTenant) } : undefined}
                  />
                ) : null}
                <div className="flex flex-col gap-1">
                  <span className="text-[0.875rem] font-semibold text-ink">{text({ sv: "Nycklar", en: "Keys" })}</span>
                  <span className="text-[0.8125rem] leading-5 text-ink-muted">
                    {text({ sv: "En sparad nyckel visas aldrig. Byt den genom att klistra in ett nytt värde; de du inte rör ligger kvar.", en: "A saved key is never shown. Replace it by pasting a new value; the ones you do not touch stay." })}
                  </span>
                  <Nycklar
                    rader={krav.map((n) => ({ namn: n, ...hemlighet(a.kanal, n) }))}
                    sparade={Object.keys(a.hemligheter ?? {})}
                    andringar={nycklar}
                    onAndra={setNycklar}
                    taBortTillaten={false}
                    avstangd={skal}
                  />
                </div>
                <p role="status" className="sr-only">
                  {allmant ? text({ sv: `Det gick inte att spara. ${allmant.sv}`, en: `Could not save. ${allmant.en}` }) : ""}
                </p>
              </form>
            </LayoutContent>
          }
          footer={
            <LayoutFooter>
              <HStack justify="end" gap={2}>
                <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={sparar} onClick={stangOmFri} />
                <Button
                  label={text({ sv: "Spara", en: "Save" })}
                  variant="primary"
                  type="submit"
                  form="kanal-andra"
                  isLoading={sparar}
                  isDisabled={skal != null || !kropp}
                  tooltip={skal ?? (!kropp ? text({ sv: "Inget är ändrat.", en: "Nothing has changed." }) : undefined)}
                />
              </HStack>
            </LayoutFooter>
          }
        />
      </Dialog>
      <AlertDialog
        isOpen={fragaStang}
        onOpenChange={(o) => !o && setFragaStang(false)}
        title={text({ sv: "Stäng utan att spara?", en: "Close without saving?" })}
        description={text({ sv: "Det du fyllt i är inte sparat och försvinner om du stänger.", en: "What you have filled in is not saved and is lost if you close." })}
        actionLabel={text({ sv: "Stäng utan att spara", en: "Close without saving" })}
        actionVariant="destructive"
        cancelLabel={text({ sv: "Fortsätt fylla i", en: "Keep editing" })}
        onAction={stangNu}
      />
    </>
  );
}
