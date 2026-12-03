"use client";

import { useEffect, useRef, useState } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import type { ISODateString } from "@astryxdesign/core/Calendar";
import { DateInput } from "@astryxdesign/core/DateInput";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { Selector } from "@astryxdesign/core/Selector";
import { HStack } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { useSkrivratt } from "@/components/crm/app/kit";
import { CrmFel } from "@/lib/crm/api";
import { kvittoAnrop } from "@/lib/crm/kvittoanrop";
import {
  GODKANN_KATEGORIER,
  KATEGORI,
  arIntakt,
  ejGodkant,
  faltForFel,
  godkannKropp,
  namnAv,
  saknadeFalt,
  type Godkannfalt,
  type Godkannvarden,
  type Kvitto
} from "@/lib/crm/kvitton";
import { useLocale, type Localized } from "@/lib/i18n";

/** Svaret på ett godkännande (kvitton.py: `godkann`). `godkand: false` bär grindens brister. */
type Godkannsvar = { godkand: boolean; brister?: string[] };

/**
 * Godkänn ett underlag (KV-35, KV-78): skickar det människan fyllt i och kör grinden.
 * Utan saknade fält skickas godkännandet direkt; annars öppnar panelen `Godkannande`.
 * Svarar null när underlaget gick igenom, och annars felet att visa.
 */
export async function godkannDirekt(kvitto: Kvitto, kropp: Record<string, string> = {}): Promise<{ fel: Localized; falt?: Godkannfalt | null } | null> {
  try {
    const svar = await kvittoAnrop<Godkannsvar>(`/${encodeURIComponent(kvitto.id)}/godkann`, { method: "POST", body: JSON.stringify(kropp) });
    if (svar && !svar.godkand) return { fel: ejGodkant(svar.brister) };
    return null;
  } catch (e) {
    const fel = e instanceof CrmFel ? e.text : { sv: "Godkännandet gick inte igenom. Försök igen.", en: "The approval did not go through. Try again." };
    return { fel, falt: e instanceof CrmFel && e.status === 422 ? faltForFel(e.text.sv) : null };
  }
}

const iso = (v: string | undefined): ISODateString | undefined => (v && /^\d{4}-\d{2}-\d{2}$/.test(v) ? (v as ISODateString) : undefined);

/**
 * Dialogen som frågar efter det som saknas innan ett underlag godkänns (KV-35), i
 * BolagFormulars form: fälten i en grupp, felet vid fältet, Avbryt och Godkänn i foten.
 * Bara de fält som saknas visas. Betalstatus har inget förval: den gissas aldrig, den
 * avgör om underlaget bokas mot banken eller som en obetald skuld. Dialogen stängs inte
 * medan den sparar.
 */
export function Godkannande({
  kvitto,
  stang,
  klart
}: Readonly<{ kvitto: Kvitto | null; stang: () => void; klart: () => void }>) {
  const { text } = useLocale();
  const skriv = useSkrivratt();
  const [v, setV] = useState<Godkannvarden>({});
  const [falt, setFalt] = useState<Partial<Record<Godkannfalt, Localized>>>({});
  const [allmant, setAllmant] = useState<Localized | null>(null);
  const [sparar, setSparar] = useState(false);
  const rot = useRef<HTMLFormElement>(null);
  const saknas = kvitto ? saknadeFalt(kvitto) : [];
  const intakt = kvitto ? arIntakt(kvitto) : false;

  useEffect(() => {
    setV({});
    setFalt({});
    setAllmant(null);
    setSparar(false);
  }, [kvitto?.id]);

  const satt = (k: Godkannfalt, varde: string) => {
    setV((nu) => ({ ...nu, [k]: varde }));
    setFalt((nu) => ({ ...nu, [k]: undefined }));
  };
  const status = (k: Godkannfalt) => (falt[k] ? { type: "error" as const, message: text(falt[k]!) } : undefined);
  const stangOmFri = () => {
    if (!sparar) stang();
  };

  async function spara(e?: React.FormEvent) {
    e?.preventDefault();
    if (!kvitto || sparar || !skriv.far) return;
    setAllmant(null);
    const ut = godkannKropp(saknas, v);
    if ("fel" in ut) {
      setFalt(ut.fel);
      const forsta = saknas.find((k) => ut.fel[k]);
      window.setTimeout(() => rot.current?.querySelector<HTMLElement>(`[data-falt="${forsta}"] input, [data-falt="${forsta}"] button`)?.focus(), 40);
      return;
    }
    setSparar(true);
    const fel = await godkannDirekt(kvitto, ut.kropp);
    setSparar(false);
    if (!fel) return klart();
    if (fel.falt) setFalt({ [fel.falt]: fel.fel });
    else setAllmant(fel.fel);
  }

  const antalFel = Object.values(falt).filter(Boolean).length;
  const satser = [
    { value: "25", label: "25 %" },
    { value: "12", label: "12 %" },
    { value: "6", label: "6 %" },
    { value: "0", label: "0 %" }
  ];
  const kategorier = GODKANN_KATEGORIER.map((k) => ({ value: k, label: text(KATEGORI[k]) }));
  const betalning = [
    { value: "betald", label: intakt ? text({ sv: "Betald av kunden", en: "Paid by the customer" }) : text({ sv: "Betald (kort, Swish, kontant)", en: "Paid (card, Swish, cash)" }) },
    { value: "obetald", label: intakt ? text({ sv: "Obetald (kundfordran)", en: "Unpaid (receivable)" }) : text({ sv: "Obetald faktura", en: "Unpaid invoice" }) }
  ];

  const faltet = (k: Godkannfalt) => {
    if (k === "brutto") {
      return (
        <TextInput
          label={text({ sv: "Belopp i kronor", en: "Amount in SEK" })}
          description={
            kvitto?.belopp_original
              ? text({ sv: `Underlaget är på ${kvitto.belopp_original}. Ange beloppet omräknat till kronor.`, en: `The document is for ${kvitto.belopp_original}. Enter the amount converted to SEK.` })
              : text({ sv: "Underlaget saknar läsbart belopp.", en: "The document has no readable amount." })
          }
          inputMode="decimal"
          placeholder="495,00"
          value={v.brutto ?? ""}
          onChange={(x) => satt("brutto", x)}
          width="100%"
          status={status("brutto")}
        />
      );
    }
    if (k === "momssats") {
      return <Selector label={text({ sv: "Momssats", en: "VAT rate" })} placeholder={text({ sv: "Välj momssats", en: "Choose VAT rate" })} value={v.momssats} onChange={(x) => x && satt("momssats", x)} options={satser} width="100%" status={status("momssats")} />;
    }
    if (k === "datum") {
      return (
        <DateInput
          label={text({ sv: "Köpdatum", en: "Purchase date" })}
          value={iso(v.datum)}
          onChange={(x) => satt("datum", x ?? "")}
          weekStartsOn="mon"
          format="date"
          width="100%"
          status={status("datum")}
        />
      );
    }
    if (k === "motpart") {
      return (
        <TextInput
          label={intakt ? text({ sv: "Kund", en: "Customer" }) : text({ sv: "Butik eller leverantör", en: "Shop or supplier" })}
          description={intakt ? text({ sv: "Vilken kund är fakturan till?", en: "Which customer is the invoice to?" }) : text({ sv: "Vilken butik eller leverantör är kvittot från?", en: "Which shop or supplier is the receipt from?" })}
          value={v.motpart ?? ""}
          onChange={(x) => satt("motpart", x)}
          width="100%"
          status={status("motpart")}
        />
      );
    }
    if (k === "kategori") {
      return <Selector label={text({ sv: "Kategori", en: "Category" })} placeholder={text({ sv: "Välj kategori", en: "Choose category" })} value={v.kategori} onChange={(x) => x && satt("kategori", x)} options={kategorier} width="100%" status={status("kategori")} />;
    }
    return (
      <Selector
        label={intakt ? text({ sv: "Har kunden betalat?", en: "Has the customer paid?" }) : text({ sv: "Är kvittot betalt?", en: "Is the receipt paid?" })}
        description={text({ sv: "Avgör om underlaget bokas mot banken eller som en obetald skuld.", en: "Decides whether the document is booked against the bank or as an unpaid debt." })}
        placeholder={text({ sv: "Välj", en: "Choose" })}
        value={v.betalstatus}
        onChange={(x) => x && satt("betalstatus", x)}
        options={betalning}
        width="100%"
        status={status("betalstatus")}
      />
    );
  };

  return (
    <Dialog isOpen={kvitto != null} onOpenChange={(o) => !o && stangOmFri()} purpose="form" width={560}>
      <Layout
        header={<DialogHeader title={text({ sv: "Godkänn underlaget", en: "Approve the document" })} subtitle={kvitto ? text(namnAv(kvitto)) : undefined} onOpenChange={(o) => !o && stangOmFri()} />}
        content={
          <LayoutContent>
            <form id="crm-kvittogodkannande" ref={rot} onSubmit={(e) => void spara(e)} noValidate className="flex flex-col gap-5">
              {allmant ? <Banner status="error" container="card" title={text({ sv: "Det gick inte att godkänna", en: "Could not approve" })} description={text(allmant)} /> : null}
              <div role="status" className="sr-only">
                {antalFel === 1
                  ? text({ sv: "Ett fält behöver rättas innan underlaget kan godkännas.", en: "One field needs fixing before the document can be approved." })
                  : antalFel > 1
                    ? text({ sv: `${antalFel} fält behöver rättas innan underlaget kan godkännas.`, en: `${antalFel} fields need fixing before the document can be approved.` })
                    : ""}
              </div>
              <Text color="secondary" type="supporting">
                {text({
                  sv: "Fyll i det som saknas. Grinden prövar underlaget igen, och ett godkänt underlag får ett verifikatförslag.",
                  en: "Fill in what is missing. The check runs on the document again, and an approved document gets a voucher suggestion."
                })}
              </Text>
              <fieldset className="crm-formgrupp">
                <legend className="mb-3 text-[0.8125rem] font-semibold text-ink-muted">{text({ sv: "Det som saknas", en: "What is missing" })}</legend>
                <div className="grid grid-cols-1 gap-x-4 gap-y-4 sm:grid-cols-2">
                  {saknas.map((k) => (
                    <div key={k} data-falt={k} className={k === "motpart" || k === "betalstatus" ? "sm:col-span-2" : undefined}>
                      {faltet(k)}
                    </div>
                  ))}
                </div>
              </fieldset>
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" onClick={stang} isDisabled={sparar} />
              <Button type="submit" form="crm-kvittogodkannande" variant="primary" label={text({ sv: "Godkänn", en: "Approve" })} isLoading={sparar} isDisabled={!skriv.far} tooltip={skriv.skal ?? undefined} />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}
