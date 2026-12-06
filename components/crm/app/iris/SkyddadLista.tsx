"use client";

import { useEffect, useState } from "react";
import { Button } from "@astryxdesign/core/Button";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { HStack } from "@astryxdesign/core/Stack";
import { TextInput } from "@astryxdesign/core/TextInput";
import type { Skrivratt } from "@/components/crm/app/kit";
import { CrmFel } from "@/lib/crm/api";
import { datumText, type Lista } from "@/lib/crm/iris/listor";
import { KUNDTEXT, starPaListan } from "@/lib/crm/iris/skyddad";
import { useLocale } from "@/lib/i18n";

/**
 * En skyddad kundlista, öppnad (planen P10, migration 200). Listan finns bara
 * som kontrollsummor, så här finns ingen tabell och ingen export: antalet, när
 * den laddades upp och en fråga om ETT bolag i taget. Frågan räknas om till
 * summor i webbläsaren (`starPaListan`), och svaret är ja eller nej.
 *
 * `fraga` stänger frågan för läsrollen och under ett kundbesök: den som tittar
 * som kunden ska inte kunna pröva bolag efter bolag (backenden nekar också).
 */
export function SkyddadLista({ lista, fraga, stang }: Readonly<{ lista: Lista | null; fraga: Skrivratt; stang: () => void }>) {
  const { text, locale } = useLocale();
  const [varde, setVarde] = useState("");
  const [fragar, setFragar] = useState(false);
  const [svar, setSvar] = useState<{ fragat: string; finns: boolean } | null>(null);
  const [fel, setFel] = useState<string | null>(null);
  const id = lista?.id;
  useEffect(() => {
    setVarde("");
    setSvar(null);
    setFel(null);
  }, [id]);

  async function skicka(e: React.FormEvent) {
    e.preventDefault();
    const v = varde.trim();
    if (!v || fragar || !fraga.far) return;
    setFragar(true);
    setFel(null);
    setSvar(null);
    try {
      setSvar({ fragat: v, finns: await starPaListan(v) });
    } catch (orsak) {
      setFel(orsak instanceof CrmFel ? text(orsak.text) : text({ sv: "Frågan gick inte att ställa. Försök igen.", en: "The question could not be asked. Try again." }));
    } finally {
      setFragar(false);
    }
  }

  const antal = typeof lista?.item_count === "number" ? lista.item_count : null;
  const tal = (n: number) => n.toLocaleString(locale === "en" ? "en-GB" : "sv-SE");
  const uppladdad = datumText(lista?.completed_at ?? lista?.created_at, locale);

  return (
    <Dialog isOpen={lista != null} onOpenChange={(o) => !o && stang()} purpose="form" width={560}>
      <Layout
        header={<DialogHeader title={lista?.titel ?? ""} subtitle={text({ sv: "Skyddad kundlista", en: "Protected customer list" })} onOpenChange={(o) => !o && stang()} />}
        content={
          <LayoutContent>
            <div className="flex flex-col gap-5">
              <dl className="crm-kallkort grid grid-cols-2 gap-x-6 rounded-[16px] px-4 py-3">
                <div className="flex flex-col gap-1">
                  <dt className="text-[0.8125rem] text-ink-muted">{text({ sv: "Bolag", en: "Companies" })}</dt>
                  <dd className="text-[0.9375rem] font-semibold tabular-nums text-ink">{antal == null ? "-" : tal(antal)}</dd>
                </div>
                <div className="flex flex-col gap-1">
                  <dt className="text-[0.8125rem] text-ink-muted">{text({ sv: "Uppladdad", en: "Uploaded" })}</dt>
                  <dd className="text-[0.9375rem] font-semibold tabular-nums text-ink">{uppladdad ?? "-"}</dd>
                </div>
              </dl>

              <form noValidate onSubmit={(e) => void skicka(e)} className="flex flex-col gap-2">
                <div className="flex items-end gap-2">
                  <div className="min-w-0 flex-1">
                    <TextInput
                      label={text({ sv: "Står bolaget på listan?", en: "Is the company on the list?" })}
                      placeholder={text({ sv: "Organisationsnummer, namn eller webbadress", en: "Organisation number, name or web address" })}
                      value={varde}
                      onChange={(v) => {
                        setVarde(v.slice(0, 200));
                        setSvar(null);
                        setFel(null);
                      }}
                      isDisabled={!fraga.far}
                      width="100%"
                    />
                  </div>
                  <Button type="submit" variant="secondary" label={text({ sv: "Fråga", en: "Ask" })} isLoading={fragar} isDisabled={!fraga.far || !varde.trim()} tooltip={fraga.skal ?? undefined} />
                </div>
                <div role="status" className="min-h-[1.5rem] text-[0.875rem]">
                  {fel ? (
                    <span className="text-danger">{fel}</span>
                  ) : svar ? (
                    svar.finns ? (
                      <span className="font-semibold text-ink">{text({ sv: `Ja. ${svar.fragat} står på era skyddade listor, och Iris hoppar över bolaget.`, en: `Yes. ${svar.fragat} is on your protected lists, and Iris skips the company.` })}</span>
                    ) : (
                      <span className="text-ink2">{text({ sv: `Nej. ${svar.fragat} står inte på era skyddade listor.`, en: `No. ${svar.fragat} is not on your protected lists.` })}</span>
                    )
                  ) : !fraga.far && fraga.skal ? (
                    <span className="text-ink-muted">{fraga.skal}</span>
                  ) : (
                    <span className="text-ink-muted">{text({ sv: "Det du skriver räknas om i din webbläsare och skickas aldrig i klartext.", en: "What you type is recalculated in your browser and is never sent in plain text." })}</span>
                  )}
                </div>
              </form>

              <p className="max-w-[75ch] text-[0.8125rem] leading-relaxed text-ink-muted">{text(KUNDTEXT)}</p>
            </div>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Stäng", en: "Close" })} variant="ghost" onClick={stang} />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}
