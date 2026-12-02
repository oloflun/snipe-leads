"use client";

import "@/components/crm/app/crm-vyer.css";

/**
 * NYTT MÖNSTER (steg 5.8): chattvyn. Ett samtal med en agent i bladet: flödet
 * med bubblor och kort som rullar, och fältet att skriva i fast i bladets
 * nederkant, så att det aldrig hamnar under vecket. Testchatten i Kundtjänst
 * (`kundtjanst/TestchattVy.tsx`) bygger av den, och Kvittoassistenten ska
 * bygga av samma.
 *
 * Delen vet ingenting om agenten: vyn äger anropen, pollningen och flödet, och
 * lämnar hit vad som ska stå. Det som ritas:
 *
 * - **Inlägg** (`Chattinlagg`): den egna frågan (bläck, till höger, med en
 *   bifogad bild), agentens svar (tvättad yta med hårlinje), en kunds
 *   meddelande (`kund`, samma yta till vänster, för överlämnade samtal där en
 *   medarbetare svarar), en medarbetares svar (mossa, med etiketten
 *   Medarbetare), ett besked från systemet (tonat i varningsfärg) och ett fritt
 *   kort (förhandsvisning, förslag) i samma flöde, i den ordning det tillkom.
 *   Under agentens svar står det vyn lägger i `under` (tummarna).
 * - **Väntan** (`vantar`): en bubbla med det skede agenten är i, där frågan
 *   ställdes, som `role="status"`.
 * - **Tomt läge** (`tomt`): vad vyn vill, oftast en mening och startfrågor.
 * - **Fältet**: Enter skickar, Skift+Enter ger ny rad, tom text skickas inte och
 *   ingen ny fråga medan ett svar väntar. Etiketten och platshållaren är vyns
 *   (`faltEtikett`, `platshallare`). Bifoga en fil (`accept`, bilder om inget
 *   annat sägs) med en förhandsvisning och Ta bort bild, och vyns egna verktyg
 *   (`verktyg`) bredvid. `avstangd` stänger fältet och knapparna med skälet
 *   (läsrollen): de göms inte.
 * - **Rullningen**: till botten när ett inlägg tillkommer, och när innehållet
 *   längst ned växer (ett kort som blir klart, rättningsrutan som öppnas) om
 *   man redan stod vid botten. Den som rullat upp för att läsa lämnas i fred.
 *
 * - **Överlämnade samtal** (steg 5.9, `kundtjanst/OverlamnadeVy.tsx`): inläggen
 *   `kund`, `agent` och `medarbetare` bär en `meta` (vem och när) under bubblan,
 *   `skickaMed="ctrl"` gör att Ctrl+Enter skickar och Enter ger ny rad (ett längre
 *   svar till en kund), `rader` ger fältet fler rader och `tips` står under fältet.
 *
 * Svaren visas med `dir="auto"`, så att ett höger-till-vänster-språk fungerar.
 * Flödet är `role="log"` med `aria-live="polite"`: ett nytt svar läses upp utan
 * att man letar efter det. Bubblans färger står i crm-vyer.css (`.crm-bubbla`).
 */

import { useEffect, useLayoutEffect, useRef } from "react";
import { ImagePlus, Send, X } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Spinner } from "@astryxdesign/core/Spinner";
import { TextArea } from "@astryxdesign/core/TextArea";
import { useLocale } from "@/lib/i18n";

const klasser = (...delar: (string | false | null | undefined)[]) => delar.filter(Boolean).join(" ");

/** Ett inlägg i flödet. `kort` är fritt innehåll i flödets bredd. */
export type Chattinlagg =
  | { id: string; slag: "egen"; text: string; bild?: string | null }
  | { id: string; slag: "agent"; text: string; under?: React.ReactNode; meta?: React.ReactNode }
  /** En kunds meddelande i ett samtal som en medarbetare svarar i: till vänster, aldrig "Agenten svarade". */
  | { id: string; slag: "kund"; text: string; meta?: React.ReactNode }
  | { id: string; slag: "medarbetare"; text: string; meta?: React.ReactNode }
  | { id: string; slag: "system"; text: string }
  | { id: string; slag: "kort"; innehall: React.ReactNode };

export function Chattvy({
  etikett,
  inlagg,
  vantar,
  tomt,
  varde,
  onVarde,
  onSkicka,
  upptagen,
  avstangd = null,
  maxLangd,
  bild,
  onValjBild,
  onTaBortBild,
  accept = "image/*",
  faltEtikett,
  platshallare,
  verktyg,
  ovanfor,
  skickaMed = "enter",
  rader = 1,
  tips
}: Readonly<{
  /** Flödets namn för skärmläsare ("Samtal med supportagenten"). */
  etikett: string;
  inlagg: Chattinlagg[];
  /** Skedet medan ett svar väntar ("Söker efter svaret"); null när inget väntar. */
  vantar: string | null;
  /** Det som står när flödet är tomt. */
  tomt: React.ReactNode;
  varde: string;
  onVarde: (v: string) => void;
  onSkicka: (text: string) => void;
  /** Ett svar väntar: ingen ny fråga. */
  upptagen: boolean;
  /** Skälet till att man inte får skriva (läsrollen). Stänger fältet och knapparna. */
  avstangd?: string | null;
  maxLangd: number;
  /** Den bifogade bildens data-URL, som förhandsvisning ovanför fältet. Utan `onValjBild` finns ingen bildknapp. */
  bild?: string | null;
  onValjBild?: (fil: File) => void;
  onTaBortBild?: () => void;
  /** Filtyperna bildknappen tar (`accept` på filfältet). Bilder om inget annat sägs. */
  accept?: string;
  /** Fältets etikett för skärmläsare; "Skriv ditt meddelande" om inget annat sägs. */
  faltEtikett?: string;
  /** Fältets platshållare; "Skriv här…" om inget annat sägs. */
  platshallare?: string;
  /** Vyns egna knappar bredvid bildknappen (dokument till kunskapsbasen). */
  verktyg?: React.ReactNode;
  /** Något som står fast ovanför flödet (inget i testchatten). */
  ovanfor?: React.ReactNode;
  /** `enter` (standard): Enter skickar, Skift+Enter ger ny rad. `ctrl`: Ctrl+Enter (Cmd+Enter) skickar, Enter ger ny rad. */
  skickaMed?: "enter" | "ctrl";
  /** Fältets höjd i rader. */
  rader?: number;
  /** En rad under fältet ("Ctrl+Enter skickar."), när fältet inte är avstängt. */
  tips?: string;
}>) {
  const { text } = useLocale();
  const rulla = useRef<HTMLDivElement>(null);
  const filRef = useRef<HTMLInputElement>(null);
  const formRef = useRef<HTMLFormElement>(null);

  const innehall = useRef<HTMLDivElement>(null);
  // Står läsaren vid botten? Uppdateras när hen rullar, så att växande innehåll inte drar iväg den som läser längre upp.
  const vidBotten = useRef(true);
  const antal = inlagg.length;
  const harFlode = useRef(false);
  harFlode.current = antal > 0 || Boolean(vantar);

  // Till botten när något nytt kommer. Inte på ett tomt flöde: då rullade introt bort på smala skärmar.
  useEffect(() => {
    if (antal === 0) return;
    const el = rulla.current;
    vidBotten.current = true;
    el?.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [antal, vantar]);

  // Innehållet längst ned växer utan att antalet ändras (ett kort blir klart, rättningsrutan öppnas).
  useLayoutEffect(() => {
    const el = rulla.current;
    const inre = innehall.current;
    if (!el || !inre || typeof ResizeObserver === "undefined") return;
    const nara = () => el.scrollHeight - el.scrollTop - el.clientHeight < 96;
    const paRulla = () => {
      vidBotten.current = nara();
    };
    const iakttagare = new ResizeObserver(() => {
      if (harFlode.current && vidBotten.current) el.scrollTo({ top: el.scrollHeight });
    });
    el.addEventListener("scroll", paRulla, { passive: true });
    iakttagare.observe(inre);
    return () => {
      el.removeEventListener("scroll", paRulla);
      iakttagare.disconnect();
    };
  }, []);

  const kanSkicka = !avstangd && !upptagen && varde.trim().length > 0;
  const skicka = () => {
    if (kanSkicka) onSkicka(varde);
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {ovanfor}
      <div ref={rulla} role="log" aria-live="polite" aria-label={etikett} className="min-h-0 flex-1 overflow-y-auto">
        <div ref={innehall} className="mx-auto flex min-h-full w-full max-w-3xl flex-col gap-4 px-4 py-6 sm:px-6">
          {antal === 0 && !vantar ? tomt : null}
          {inlagg.map((i) => (
            <Inlagg key={i.id} inlagg={i} />
          ))}
          {vantar ? (
            <div className="flex justify-start">
              <div role="status" className="crm-bubbla crm-bubbla-agent inline-flex items-center gap-2 text-ink2">
                {/* Texten bredvid säger skedet; snurran läses inte upp en gång till. */}
                <span aria-hidden className="inline-flex">
                  <Spinner size="sm" aria-label={vantar} />
                </span>
                <span>{vantar}</span>
              </div>
            </div>
          ) : null}
        </div>
      </div>

      <div className="border-t border-ink/[0.08]">
        <form
          ref={formRef}
          className="mx-auto flex w-full max-w-3xl flex-col gap-2 px-4 pb-1 pt-3 sm:px-6"
          onSubmit={(e) => {
            e.preventDefault();
            skicka();
          }}
        >
          {bild ? (
            <div className="crm-kallkort inline-flex items-center gap-2 self-start rounded-[10px] py-1 pl-1 pr-1.5">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={bild} alt={text({ sv: "Förhandsvisning av bilden", en: "Preview of the image" })} className="size-10 rounded-[6px] object-cover" />
              <span className="text-[0.8125rem] text-ink2">{text({ sv: "Bild bifogad", en: "Image attached" })}</span>
              <Button
                variant="ghost"
                size="sm"
                isIconOnly
                label={text({ sv: "Ta bort bild", en: "Remove image" })}
                icon={<Icon icon={X} size="sm" />}
                onClick={() => onTaBortBild?.()}
              />
            </div>
          ) : null}
          <div
            className="flex items-end gap-2"
            onKeyDown={(e) => {
              // Enter skickar, Skift+Enter ger ny rad (`skickaMed="ctrl"`: Ctrl+Enter skickar). Inte mitt i en teckenkomposition (IME).
              const tangent = skickaMed === "ctrl" ? e.ctrlKey || e.metaKey : !e.shiftKey;
              if (e.key === "Enter" && tangent && !e.nativeEvent.isComposing && (e.target as HTMLElement).tagName === "TEXTAREA") {
                e.preventDefault();
                skicka();
              }
            }}
          >
            {onValjBild ? (
              <>
                <input
                  ref={filRef}
                  type="file"
                  accept={accept}
                  hidden
                  onChange={(e) => {
                    const fil = e.target.files?.[0];
                    e.target.value = "";
                    if (fil) onValjBild(fil);
                  }}
                />
                <Button
                  variant="secondary"
                  isIconOnly
                  label={text({ sv: "Bifoga bild", en: "Attach image" })}
                  tooltip={avstangd ?? text({ sv: "Bifoga bild", en: "Attach image" })}
                  icon={<Icon icon={ImagePlus} size="sm" />}
                  isDisabled={Boolean(avstangd || upptagen)}
                  onClick={() => filRef.current?.click()}
                />
              </>
            ) : null}
            {verktyg}
            <div className="min-w-0 flex-1">
              <TextArea
                label={faltEtikett ?? text({ sv: "Skriv ditt meddelande", en: "Write your message" })}
                isLabelHidden
                value={varde}
                onChange={(v) => onVarde(v)}
                rows={rader}
                htmlMaxLength={maxLangd}
                placeholder={platshallare ?? text({ sv: "Skriv här…", en: "Type here…" })}
                isDisabled={Boolean(avstangd)}
                disabledMessage={avstangd ?? undefined}
                // Med Ctrl+Enter ger Enter ny rad: telefonens tangent säger det, och sändknappen skickar.
                enterKeyHint={skickaMed === "ctrl" ? "enter" : "send"}
                controlClassName="crm-chattfalt"
              />
            </div>
            <Button
              type="submit"
              variant="primary"
              isIconOnly
              label={text({ sv: "Skicka", en: "Send" })}
              tooltip={avstangd ?? undefined}
              icon={<Icon icon={Send} size="sm" />}
              isDisabled={!kanSkicka}
            />
          </div>
          {avstangd ? <p className="text-[0.8125rem] leading-5 text-ink-muted">{avstangd}</p> : tips ? <p className="text-[0.8125rem] leading-5 text-ink-muted">{tips}</p> : null}
        </form>
      </div>
    </div>
  );
}

/** Ett inlägg i flödet. Den egna frågan till höger, allt annat till vänster. */
function Inlagg({ inlagg: i }: Readonly<{ inlagg: Chattinlagg }>) {
  const { text } = useLocale();
  if (i.slag === "kort") return <div className="flex justify-start">{i.innehall}</div>;
  if (i.slag === "egen") {
    return (
      <div className="flex justify-end">
        <div className="crm-bubbla crm-bubbla-egen">
          <span className="sr-only">{text({ sv: "Du skrev: ", en: "You wrote: " })}</span>
          {i.bild ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={i.bild} alt={text({ sv: "Bifogad bild", en: "Attached image" })} className="mb-2 max-h-40 rounded-[10px]" />
          ) : null}
          <div dir="auto" className="whitespace-pre-wrap break-words">
            {i.text}
          </div>
        </div>
      </div>
    );
  }
  if (i.slag === "medarbetare") {
    return (
      <div className="flex flex-col items-start gap-1">
        <div className="crm-bubbla crm-bubbla-medarbetare flex flex-col items-start gap-1.5">
          <Badge variant="green" label={text({ sv: "Medarbetare", en: "Team member" })} />
          <div dir="auto" className="whitespace-pre-wrap break-words">
            {i.text}
          </div>
        </div>
        <Meta meta={i.meta} />
      </div>
    );
  }
  if (i.slag === "system") {
    return (
      <div className="flex justify-start">
        <div className={klasser("crm-bubbla crm-bubbla-system")} data-chatt-roll="system">
          <div dir="auto" className="whitespace-pre-wrap break-words">
            {i.text}
          </div>
        </div>
      </div>
    );
  }
  if (i.slag === "kund") {
    return (
      <div className="flex flex-col items-start gap-1">
        <div className="crm-bubbla crm-bubbla-agent" data-chatt-roll="kund">
          <span className="sr-only">{text({ sv: "Kunden skrev: ", en: "The customer wrote: " })}</span>
          <div dir="auto" className="whitespace-pre-wrap break-words">
            {i.text}
          </div>
        </div>
        <Meta meta={i.meta} />
      </div>
    );
  }
  return (
    <div className="flex flex-col items-start gap-1">
      <div className="crm-bubbla crm-bubbla-agent" data-chatt-roll="agent">
        <span className="sr-only">{text({ sv: "Agenten svarade: ", en: "The agent answered: " })}</span>
        <div dir="auto" className="whitespace-pre-wrap break-words">
          {i.text}
        </div>
      </div>
      <Meta meta={i.meta} />
      {i.under}
    </div>
  );
}

/** Vem och när, under bubblan (överlämnade samtal). Inget när vyn inte lämnar något. */
function Meta({ meta }: Readonly<{ meta?: React.ReactNode }>) {
  return meta ? <div className="px-1 text-[0.75rem] leading-5 text-ink-muted">{meta}</div> : null;
}
