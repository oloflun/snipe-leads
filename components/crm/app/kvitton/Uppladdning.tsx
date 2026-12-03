"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, FileText, X } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { IconButton } from "@astryxdesign/core/IconButton";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { Text } from "@astryxdesign/core/Text";
import { Filval, Importforlopp, Importguide, Stegrubrik } from "@/components/crm/app/Importguide";
import { useSkrivratt } from "@/components/crm/app/kit";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { CrmFel } from "@/lib/crm/api";
import { kvittoArbetsyta, laddaUppFil, sparaUppladdning } from "@/lib/crm/kvittoanrop";
import { uppladdningstext, type Riktning, type Uppladdningsutfall } from "@/lib/crm/kvitton";
import { useLocale } from "@/lib/i18n";

/**
 * Uppladdningen av kvitton och kundfakturor (KV-26, KV-27, KV-28) i importmönstret
 * (`Importguide`, steg 4.9): stegen Filer, Läser och Klart i en dialog.
 *
 * - Filer: vad som laddas upp (kvitton, eller kundfakturor som räknas som intäkt) och
 *   filerna, en eller flera. Typerna prövas av backenden (`kontrollera_fil`), inte här.
 * - Läser: filerna skickas en och en (`POST /kvitton/underlag`), med förlopp.
 * - Klart: hur många som kom in och, per fil som inte kom in, backendens skäl.
 *
 * Dialogen stängs inte medan filerna läses. Utfallet lämnas till vyn, som sparar det
 * så att det finns kvar efter en omladdning, och kan öppnas igen därifrån (`visa`).
 */
export function Uppladdning({
  oppen,
  visa,
  stang,
  klar
}: Readonly<{
  oppen: boolean;
  /** Ett sparat utfall att visa (öppnad från räknefoten), i stället för en ny uppladdning. */
  visa: Uppladdningsutfall | null;
  stang: () => void;
  klar: (u: Uppladdningsutfall) => void;
}>) {
  const { text } = useLocale();
  const skriv = useSkrivratt();
  const arbetsyta = kvittoArbetsyta(useDashboard());
  const [riktning, setRiktning] = useState<Riktning>("kostnad");
  const [filer, setFiler] = useState<File[]>([]);
  const [steg, setSteg] = useState(0);
  const [klara, setKlara] = useState(0);
  const [utfall, setUtfall] = useState<Uppladdningsutfall | null>(null);
  const laser = steg === 1;

  useEffect(() => {
    if (!oppen) return;
    if (visa) {
      setUtfall(visa);
      setSteg(2);
    } else {
      setFiler([]);
      setUtfall(null);
      setKlara(0);
      setSteg(0);
    }
  }, [oppen, visa]);

  async function ladda() {
    if (!filer.length || !skriv.far) return;
    setSteg(1);
    setKlara(0);
    const fel: Uppladdningsutfall["fel"] = [];
    let inne = 0;
    const nar = new Date().toISOString();
    // Utfallet sparas före första filen och efter varje fil, med filerna som ännu inte fått
    // svar i `kvar`: avbryts uppladdningen (omladdning, stängd flik) visar räknefoten vad som
    // hann in och vad som inte gjorde det (CLAUDE.md, förlopp och utfall).
    const delutfall = (kvar: string[]): Uppladdningsutfall => ({ riktning, in: inne, fel: [...fel], nar, kvar });
    sparaUppladdning(arbetsyta, delutfall(filer.map((f) => f.name)));
    for (let i = 0; i < filer.length; i += 1) {
      const fil = filer[i];
      try {
        await laddaUppFil(fil, riktning);
        inne += 1;
      } catch (e) {
        fel.push({ filnamn: fil.name, skal: e instanceof CrmFel ? e.text : { sv: "Filen kom inte fram. Försök igen.", en: "The file did not arrive. Try again." } });
      }
      sparaUppladdning(arbetsyta, delutfall(filer.slice(i + 1).map((f) => f.name)));
      setKlara((n) => n + 1);
    }
    const u: Uppladdningsutfall = { riktning, in: inne, fel, nar };
    sparaUppladdning(arbetsyta, u);
    setUtfall(u);
    setSteg(2);
    klar(u);
  }

  const slag = riktning === "intakt" ? text({ sv: "kundfakturor", en: "customer invoices" }) : text({ sv: "kvitton", en: "receipts" });
  const fot =
    steg === 0 ? (
      <>
        <Button variant="ghost" label={text({ sv: "Avbryt", en: "Cancel" })} onClick={stang} />
        <Button
          variant="primary"
          label={
            filer.length === 1
              ? text({ sv: "Ladda upp 1 fil", en: "Upload 1 file" })
              : text({ sv: `Ladda upp ${filer.length} filer`, en: `Upload ${filer.length} files` })
          }
          isDisabled={!filer.length || !skriv.far}
          tooltip={skriv.skal ?? undefined}
          onClick={() => void ladda()}
        />
      </>
    ) : steg === 1 ? (
      <Button variant="primary" label={text({ sv: "Läser filerna", en: "Reading the files" })} isLoading isDisabled />
    ) : (
      <>
        {visa ? null : (
          <Button
            variant="ghost"
            label={text({ sv: "Ladda upp fler", en: "Upload more" })}
            onClick={() => {
              setFiler([]);
              setUtfall(null);
              setSteg(0);
            }}
          />
        )}
        <Button variant="primary" label={text({ sv: "Klar", en: "Done" })} onClick={stang} />
      </>
    );

  return (
    <Importguide
      oppen={oppen}
      titel={text({ sv: "Ladda upp underlag", en: "Upload documents" })}
      undertitel={text({ sv: "Kvitton, leverantörsfakturor och kundfakturor", en: "Receipts, supplier invoices and customer invoices" })}
      steg={[text({ sv: "Filer", en: "Files" }), text({ sv: "Läser", en: "Reading" }), text({ sv: "Klart", en: "Done" })]}
      aktivt={steg}
      upptagen={laser}
      stang={stang}
      fot={fot}
    >
      {steg === 0 ? (
        <div className="flex flex-col gap-5">
          <Stegrubrik
            rubrik={text({ sv: "Vad laddar du upp?", en: "What are you uploading?" })}
            rad={
              riktning === "intakt"
                ? text({ sv: "En faktura ni skickat till en kund. Den räknas som intäkt, inte som utlägg.", en: "An invoice you sent to a customer. It counts as income, not as an expense." })
                : text({ sv: "Kvitton och leverantörsfakturor. De räknas som utlägg.", en: "Receipts and supplier invoices. They count as expenses." })
            }
          />
          <div className="self-start">
            <SegmentedControl value={riktning} onChange={(v) => setRiktning(v as Riktning)} label={text({ sv: "Vad som laddas upp", en: "What is uploaded" })} size="md">
              <SegmentedControlItem value="kostnad" label={text({ sv: "Kvitton", en: "Receipts" })} />
              <SegmentedControlItem value="intakt" label={text({ sv: "Kundfakturor", en: "Customer invoices" })} />
            </SegmentedControl>
          </div>
          <Filval
            label={text({ sv: "Filerna", en: "The files" })}
            beskrivning={text({ sv: "PDF, JPEG, PNG, WEBP eller HEIC. En eller flera. Filen läses av och kastas; bara fälten sparas.", en: "PDF, JPEG, PNG, WEBP or HEIC. One or more. The file is read and discarded; only the fields are kept." })}
            laser={false}
            fel={null}
            isDisabled={!skriv.far}
            disabledMessage={skriv.skal ?? undefined}
            onFiler={(nya) => setFiler((nu) => [...nu, ...nya.filter((n) => !nu.some((f) => f.name === n.name && f.size === n.size))])}
          />
          {filer.length ? (
            <ul className="crm-kallkort flex max-h-[14rem] flex-col overflow-y-auto rounded-[16px] px-3 py-1.5" aria-label={text({ sv: "Valda filer", en: "Selected files" })}>
              {filer.map((f) => (
                <li key={`${f.name}-${f.size}`} className="flex min-w-0 items-center gap-2 border-b border-ink/[0.07] py-1.5 last:border-b-0">
                  <span className="inline-flex shrink-0 text-ink-muted">
                    <Icon icon={FileText} size="sm" color="inherit" />
                  </span>
                  <span className="min-w-0 flex-1 truncate text-[0.875rem] text-ink">{f.name}</span>
                  <IconButton
                    variant="ghost"
                    size="sm"
                    label={text({ sv: `Ta bort ${f.name}`, en: `Remove ${f.name}` })}
                    icon={<Icon icon={X} size="sm" />}
                    onClick={() => setFiler((nu) => nu.filter((x) => x !== f))}
                  />
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : steg === 1 ? (
        <div className="flex flex-col gap-4">
          <Stegrubrik
            rubrik={text({ sv: `Läser ${slag}`, en: `Reading ${slag}` })}
            rad={text({ sv: "Varje fil läses av och kontrolleras. Det tar några sekunder per fil.", en: "Each file is read and checked. It takes a few seconds per file." })}
          />
          <Importforlopp
            klara={klara}
            totalt={filer.length}
            etikett={text({ sv: `Läser fil ${Math.min(klara + 1, filer.length)} av ${filer.length}`, en: `Reading file ${Math.min(klara + 1, filer.length)} of ${filer.length}` })}
          />
        </div>
      ) : utfall ? (
        <div className="flex flex-col gap-4">
          <Stegrubrik rubrik={text(uppladdningstext(utfall))} rad={utfall.in ? text({ sv: "Underlagen står i listan. De som väntar på dig är märkta Granska.", en: "The documents are in the list. Those waiting for you are marked Review." }) : null} />
          <div role="status" className="crm-kallkort flex items-center gap-3 rounded-[16px] p-4">
            <span className={`inline-flex shrink-0 ${utfall.fel.length || utfall.kvar?.length ? "text-warning" : "text-moss"}`}>
              <Icon icon={utfall.fel.length || utfall.kvar?.length ? AlertTriangle : CheckCircle2} size="md" color="inherit" />
            </span>
            <Text>{text(uppladdningstext(utfall))}</Text>
          </div>
          {utfall.fel.length ? (
            <ul className="flex flex-col divide-y divide-ink/[0.08] border-y border-ink/[0.08]" aria-label={text({ sv: "Filer som inte kom in", en: "Files that did not get in" })}>
              {utfall.fel.map((f, i) => (
                <li key={`${f.filnamn}-${i}`} className="flex flex-col gap-0.5 py-2.5">
                  <code className="crm-kod self-start">{f.filnamn}</code>
                  {/* Backendens skäl är svenska; det står som det kom. */}
                  <span className="text-[0.875rem] leading-6 text-ink2">{text(f.skal)}</span>
                </li>
              ))}
            </ul>
          ) : null}
          {utfall.kvar?.length ? (
            <div className="flex flex-col gap-2">
              <Text>{text({ sv: "Uppladdningen avbröts innan de här filerna fick svar. Kontrollera listan och ladda upp dem igen om de saknas.", en: "The upload was interrupted before these files got a reply. Check the list and upload them again if they are missing." })}</Text>
              <ul className="flex flex-col divide-y divide-ink/[0.08] border-y border-ink/[0.08]" aria-label={text({ sv: "Filer utan svar", en: "Files without a reply" })}>
                {utfall.kvar.map((namn, i) => (
                  <li key={`${namn}-${i}`} className="py-2.5">
                    <code className="crm-kod">{namn}</code>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      ) : null}
    </Importguide>
  );
}
