"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Bold, Eraser, Image as ImageIcon, Italic, Link2, Paperclip, Send, Type, Underline } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { Icon } from "@astryxdesign/core/Icon";
import { Selector } from "@astryxdesign/core/Selector";
import { Switch } from "@astryxdesign/core/Switch";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Panelkort, useSkrivratt } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { Fotkort } from "@/components/crm/app/installningar/Fotkort";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { Mejlfot } from "@/components/crm/app/iris/Mejlfot";
import { OsparatSkydd, useLamna, useOsparat } from "@/components/crm/app/installningar/Osparat";
import { Utfallsrad, useKortsparning } from "@/components/crm/app/installningar/iris/delar";
import { CrmFel } from "@/lib/crm/api";
import {
  MAX_BREDD,
  MIN_BREDD,
  TOM,
  gallerUr,
  hamtaMedlemmar,
  hamtaSignaturer,
  harText,
  klampaBredd,
  krympBild,
  laddaUpp,
  nyaIkryssad,
  rensaHtml,
  skickaTestmejl,
  somBase64,
  sparaSignatur,
  uppfoljningarIkryssad,
  type Galler,
  type Medlem,
  type Signaturer,
  type Signaturvy
} from "@/lib/crm/signatur";
import { signaturerMedVisadLogga, sparadLogga, visadLogga } from "@/lib/crm/signaturlogga";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Inställningar › Mejl › Signatur (Sebbe 2026-12-10): signaturen som i Gmail.
 *
 * - Vems signatur: företagets (standard) eller en användares egen. Ägaren och
 *   admin väljer bland alla i arbetsytan; en säljare ser bara sin egen. En egen
 *   signatur läggs under mejlen till de leads användaren är ansvarig för, övriga
 *   får företagets (snajp-support/app/leads/signatur.py: `valj`).
 * - Editorn: fet, kursiv, understruken, storlek, färg, länk, bild och fil från
 *   datorn. En vald bild får ett storleksreglage. Det som klistras in rensas med
 *   samma lista som backenden sparar med (lib/crm/signatur.ts: `rensaHtml`).
 * - Vilka mejl: nya utskick, uppföljningar eller båda.
 * - Förhandsvisningen visar ett nytt utskick och en uppföljning som mottagaren ser dem,
 *   och Skicka testmejl skickar den osparade signaturen till den inloggades egen
 *   adress från arbetsytans avsändare.
 */

type Utkast = { aktiv: boolean; html: string; galler: Galler };

const STANDARD = "standard";

const STORLEKAR: { varde: string; namn: Localized }[] = [
  { varde: "11px", namn: { sv: "Liten", en: "Small" } },
  { varde: "13px", namn: { sv: "Normal", en: "Normal" } },
  { varde: "16px", namn: { sv: "Stor", en: "Large" } },
  { varde: "20px", namn: { sv: "Störst", en: "Huge" } }
];

/** Färgerna i paletten, med namn för skärmläsaren. */
const FARGER: { varde: string; namn: Localized }[] = [
  { varde: "#1a1a1a", namn: { sv: "Svart", en: "Black" } },
  { varde: "#5f6368", namn: { sv: "Grå", en: "Grey" } },
  { varde: "#1a56db", namn: { sv: "Blå", en: "Blue" } },
  { varde: "#0f7b6c", namn: { sv: "Grön", en: "Green" } },
  { varde: "#b45309", namn: { sv: "Orange", en: "Orange" } },
  { varde: "#b91c1c", namn: { sv: "Röd", en: "Red" } },
  { varde: "#7e22ce", namn: { sv: "Lila", en: "Purple" } },
  { varde: "#be185d", namn: { sv: "Rosa", en: "Pink" } }
];

const BILDSTORLEKAR: { bredd: number; namn: Localized }[] = [
  { bredd: 80, namn: { sv: "Liten", en: "Small" } },
  { bredd: 160, namn: { sv: "Mellan", en: "Medium" } },
  { bredd: 280, namn: { sv: "Stor", en: "Large" } }
];

const BILDTYPER = "image/png,image/jpeg,image/gif,image/webp";
const FILTYPER =
  ".pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.txt,.ics,.vcf,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const MAX_FIL = 5 * 1024 * 1024;

const PROVTEXT: Record<"ny" | "uppfoljning", { amne: Localized; text: Localized }> = {
  ny: {
    amne: { sv: "Snabb fråga om er offert", en: "Quick question about your quote" },
    text: {
      sv: "Hej Anna,\n\nJag såg att ni byggt ut verkstaden i höstas. Vi hjälper bolag i er storlek att svara snabbare på offertförfrågningar.\n\nPassar det med ett kort samtal nästa vecka?",
      en: "Hi Anna,\n\nI saw that you expanded the workshop this autumn. We help companies your size reply faster to quote requests.\n\nWould a short call next week work?"
    }
  },
  uppfoljning: {
    amne: { sv: "Sv: Snabb fråga om er offert", en: "Re: Quick question about your quote" },
    text: {
      sv: "Hej igen Anna,\n\nJag ville bara höra om mitt förra mejl kom fram. Säg gärna till om tiden inte passar.",
      en: "Hi again Anna,\n\nJust checking that my last email reached you. Let me know if the timing is off."
    }
  }
};

function utkastUr(v: Signaturvy): Utkast {
  return { aktiv: v.aktiv, html: v.html, galler: v.galler };
}

function lika(a: Utkast, b: Utkast): boolean {
  return a.aktiv === b.aktiv && a.galler === b.galler && rensaHtml(a.html) === rensaHtml(b.html);
}

export function SignaturSektion() {
  const { text } = useLocale();
  const [data, setData] = useState<Signaturer | null>(null);
  const [medlemmar, setMedlemmar] = useState<Medlem[]>([]);
  const [fel, setFel] = useState<unknown>(null);

  const hamta = useCallback(async () => {
    setFel(null);
    try {
      const [s, m] = await Promise.all([hamtaSignaturer(), hamtaMedlemmar().catch(() => [])]);
      setData(signaturerMedVisadLogga(s, window.location.origin));
      setMedlemmar(m);
    } catch (orsak) {
      setFel(orsak);
    }
  }, []);
  useEffect(() => {
    void hamta();
  }, [hamta]);

  // Skyddet frågar innan osparade ändringar går förlorade: vid byte av signatur och när man lämnar sidan.
  return (
    <OsparatSkydd>
      <Sektion>
        <div className="flex flex-col gap-4 pt-2">
          {fel && !data ? (
            <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
          ) : !data ? (
            <Panelkort id="sig-laddar" titel={text({ sv: "Signatur", en: "Signature" })}>
              <Text type="supporting" color="secondary">
                {text({ sv: "Hämtar signaturerna …", en: "Loading the signatures …" })}
              </Text>
            </Panelkort>
          ) : (
            <Signaturvyn data={data} medlemmar={medlemmar} uppdatera={setData} />
          )}
        </div>
      </Sektion>
    </OsparatSkydd>
  );
}

function Signaturvyn({ data, medlemmar, uppdatera }: Readonly<{ data: Signaturer; medlemmar: Medlem[]; uppdatera: (d: Signaturer) => void }>) {
  const { text, locale } = useLocale();
  const lamna = useLamna();
  const skriv = useSkrivratt("skicka");
  // Ägaren och admin börjar i företagets signatur; en säljare i sin egen.
  const [vem, setVem] = useState<string>(data.far_andra ? STANDARD : (data.jag ?? STANDARD));
  const arStandard = vem === STANDARD;
  const sparad: Utkast = arStandard ? utkastUr(data.standard) : utkastUr(data.egna[vem] ?? TOM);
  // En användare utan egen signatur börjar med företagets text, så att den går att utgå från.
  const start: Utkast = !arStandard && !data.egna[vem]?.html ? { ...sparad, html: data.standard.html, galler: data.standard.galler } : sparad;
  const [v, setV] = useState<Utkast>(start);
  const [version, setVersion] = useState(0);
  const { sparar, utfall, setUtfall, kor } = useKortsparning();
  const [prov, setProv] = useState<{ text: Localized; fel: boolean } | null>(null);
  const [skickar, setSkickar] = useState(false);
  // Foten medan den ändras i fotkortet: förhandsvisningen visar den i stället för den sparade.
  const [fotUtkast, setFotUtkast] = useState<{ fot: { sv: string; en: string }; egen: boolean } | null>(null);

  const andrad = !lika(v, start);
  useOsparat("mejl-signatur", { sv: "signaturen", en: "the signature" }, andrad);

  const valj = (ny: string) => {
    if (ny === vem) return;
    lamna(() => {
      const s = ny === STANDARD ? utkastUr(data.standard) : utkastUr(data.egna[ny] ?? TOM);
      setVem(ny);
      setV(ny !== STANDARD && !data.egna[ny]?.html ? { ...s, html: data.standard.html, galler: data.standard.galler } : s);
      setVersion((x) => x + 1);
      setUtfall(null);
      setProv(null);
    });
  };

  const namnFor = (id: string) => medlemmar.find((m) => m.id === id)?.label ?? text({ sv: "Användaren", en: "The user" });
  const jagNamn = data.jag ? namnFor(data.jag) : null;
  const malnamn = arStandard ? text({ sv: "företagets signatur", en: "the company signature" }) : vem === data.jag ? text({ sv: "din signatur", en: "your signature" }) : namnFor(vem);

  // Vem som får ändra vad: företagets och andras kräver ägare eller admin.
  const farAndra = vem === data.jag || data.far_andra;
  const las = !skriv.far || !farAndra;
  const lasSkal = !skriv.far ? skriv.skal : !farAndra ? text({ sv: "Bara ägaren och admin kan ändra den här signaturen.", en: "Only the owner and admins can change this signature." }) : null;

  // Vilka mejl: kryssrutorna. Minst en ska vara ikryssad.
  const [nya, setNya] = useState(nyaIkryssad(start.galler));
  const [uppf, setUppf] = useState(uppfoljningarIkryssad(start.galler));
  useEffect(() => {
    setNya(nyaIkryssad(v.galler));
    setUppf(uppfoljningarIkryssad(v.galler));
    // Bara när målet byts: kryssrutorna äger annars sitt läge.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [version]);
  const kryssa = (n: boolean, u: boolean) => {
    setNya(n);
    setUppf(u);
    const g = gallerUr(n, u);
    if (g) setV((f) => ({ ...f, galler: g }));
  };
  const ingenKryssad = gallerUr(nya, uppf) == null;

  const tom = v.aktiv && !harText(v.html);

  async function spara() {
    if (las || sparar || !andrad) return;
    setProv(null);
    if (ingenKryssad) {
      setUtfall({ text: { sv: "Välj minst en sorts mejl som signaturen ska stå under.", en: "Choose at least one kind of email for the signature." }, fel: true });
      return;
    }
    if (tom) {
      setUtfall({ text: { sv: "Signaturen behöver minst en rad text.", en: "The signature needs at least one line of text." }, fel: true });
      return;
    }
    await kor(
      async () => {
        const sparad = await sparaSignatur(vem, { aktiv: v.aktiv, html: rensaHtml(sparadLogga(v.html)), galler: v.galler });
        const ny = { ...sparad, html: visadLogga(sparad.html ?? "", window.location.origin) };
        const nyData: Signaturer = arStandard ? { ...data, standard: ny } : { ...data, egna: { ...data.egna, [vem]: ny } };
        uppdatera(nyData);
        setV(utkastUr(ny));
        setVersion((x) => x + 1);
      },
      v.aktiv
        ? { sv: "Signaturen är sparad. Den läggs under mejlen som skrivs från och med nu.", en: "The signature is saved. It is added below the emails written from now on." }
        : arStandard
          ? { sv: "Signaturen är avstängd. Mejlen som skrivs från och med nu går utan den.", en: "The signature is turned off. Emails written from now on go without it." }
          : { sv: "Sparat. Mejlen får företagets signatur.", en: "Saved. The emails get the company signature." }
    );
  }

  // Signaturen som faktiskt gäller för målet just nu: den egna, eller företagets när den egna är av.
  const galler: Utkast = !arStandard && !v.aktiv ? utkastUr(data.standard) : v;

  async function testmejl() {
    if (skickar) return;
    setProv(null);
    setUtfall(null);
    if (!galler.aktiv || !harText(galler.html)) {
      setProv({ text: { sv: "Det finns ingen signatur att skicka. Slå på den och skriv något först.", en: "There is no signature to send. Turn it on and write something first." }, fel: true });
      return;
    }
    setSkickar(true);
    try {
      const svar = await skickaTestmejl({ html: rensaHtml(galler.html), galler: galler.galler, sprak: locale === "en" ? "en" : "sv" });
      setProv({
        text: svar.avsandare
          ? { sv: `Testmejlet är skickat till ${svar.till} från ${svar.avsandare}. Titta i inkorgen.`, en: `The test email was sent to ${svar.till} from ${svar.avsandare}. Check your inbox.` }
          : { sv: `Testmejlet är skickat till ${svar.till}. Titta i inkorgen.`, en: `The test email was sent to ${svar.till}. Check your inbox.` },
        fel: false
      });
    } catch (orsak) {
      setProv({ text: orsak instanceof CrmFel ? orsak.text : { sv: "Testmejlet gick inte att skicka. Försök igen.", en: "The test email could not be sent. Try again." }, fel: true });
    } finally {
      setSkickar(false);
    }
  }

  // Valet av vems signatur: ägaren och admin ser hela teamet, en säljare bara sin egen.
  const val = useMemo(() => {
    const ovriga = medlemmar.filter((m) => m.id !== data.jag);
    const rad = (m: { id: string; label: string }, du: boolean) => {
      const egen = data.egna[m.id]?.aktiv;
      const markering = egen ? text({ sv: "egen signatur", en: "own signature" }) : text({ sv: "företagets", en: "company's" });
      return { value: m.id, label: `${m.label}${du ? text({ sv: " (du)", en: " (you)" }) : ""} · ${markering}` };
    };
    const personer = [
      ...(data.jag ? [rad({ id: data.jag, label: jagNamn ?? text({ sv: "Du", en: "You" }) }, true)] : []),
      ...(data.far_andra ? ovriga.map((m) => rad(m, false)) : [])
    ];
    return [
      ...(data.far_andra
        ? [{ type: "section" as const, title: text({ sv: "Företaget", en: "Company" }), options: [{ value: STANDARD, label: text({ sv: "Företagets signatur (standard)", en: "Company signature (default)" }) }] }]
        : []),
      ...(personer.length ? [{ type: "section" as const, title: text({ sv: "Användare", en: "Users" }), options: personer }] : [])
    ];
  }, [medlemmar, data, jagNamn, text]);
  const kanValja = val.reduce((n, g) => n + g.options.length, 0) > 1;

  return (
    <>
      {kanValja ? (
        <Panelkort id="sig-vem" titel={text({ sv: "Vems signatur", en: "Whose signature" })}>
          <div className="flex flex-col gap-3">
            <div className="max-w-[420px]">
              <Selector
                label={text({ sv: "Signaturen du ändrar", en: "The signature you are editing" })}
                variant="secondary"
                size="md"
                value={vem}
                onChange={(x) => x && valj(String(x))}
                options={val}
              />
            </div>
            <Text type="supporting" color="secondary">
              {text({
                sv: "En användares egen signatur läggs under mejlen till de leads hen är ansvarig för. Alla andra mejl får företagets signatur.",
                en: "A user's own signature is added below the emails to the leads they are responsible for. All other emails get the company signature."
              })}
            </Text>
          </div>
        </Panelkort>
      ) : null}

      <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-4">
        <Panelkort id="sig-redigera" titel={arStandard ? text({ sv: "Företagets signatur", en: "Company signature" }) : vem === data.jag ? text({ sv: "Din signatur", en: "Your signature" }) : text({ sv: `Signatur för ${malnamn}`, en: `Signature for ${malnamn}` })}>
          <div className="flex flex-col gap-5" data-signatur-mal={arStandard ? "standard" : "anvandare"}>
            <Switch
              label={
                arStandard
                  ? text({ sv: "Lägg signaturen under mejlen", en: "Add the signature below the emails" })
                  : text({ sv: "Använd en egen signatur", en: "Use an own signature" })
              }
              description={
                arStandard
                  ? text({ sv: "Avstängd går mejlen utan signatur, om inte användaren har en egen.", en: "Switched off, emails go without a signature unless the user has an own." })
                  : text({ sv: "Avstängd får mejlen företagets signatur.", en: "Switched off, the emails get the company signature." })
              }
              value={v.aktiv}
              onChange={(x) => setV((f) => ({ ...f, aktiv: x }))}
              isDisabled={las}
            />

            {v.aktiv ? (
              <>
                <Signatureditor
                  key={`${vem}:${version}`}
                  html={v.html}
                  andra={(html) => setV((f) => ({ ...f, html }))}
                  las={las}
                  platshallare={text({ sv: "Skriv din signatur här. Börja med ditt namn.", en: "Write your signature here. Start with your name." })}
                />
                <fieldset className="flex flex-col gap-2" data-galler>
                  <legend className="mb-1 text-[0.875rem] font-semibold text-ink">{text({ sv: "Lägg signaturen under", en: "Add the signature below" })}</legend>
                  <CheckboxInput
                    label={text({ sv: "Nya utskick", en: "New outreach" })}
                    description={text({ sv: "Det första mejlet till ett lead.", en: "The first email to a lead." })}
                    value={nya}
                    onChange={(x) => kryssa(x, uppf)}
                    isDisabled={las}
                  />
                  <CheckboxInput
                    label={text({ sv: "Uppföljningar och svar", en: "Follow-ups and replies" })}
                    description={text({ sv: "Varje mejl i tråden efter det första.", en: "Every email in the thread after the first." })}
                    value={uppf}
                    onChange={(x) => kryssa(nya, x)}
                    isDisabled={las}
                  />
                  {ingenKryssad ? (
                    <span role="alert" className="text-[0.8125rem] text-danger">
                      {text({ sv: "Välj minst en. Vill du inte ha någon signatur, stäng av den ovan.", en: "Choose at least one. If you want no signature, switch it off above." })}
                    </span>
                  ) : null}
                </fieldset>
              </>
            ) : (
              <Text type="supporting" color="secondary">
                {arStandard
                  ? text({ sv: "Signaturen är avstängd. Mejlen slutar med texten och den lagstadgade foten.", en: "The signature is turned off. The emails end with the text and the legal footer." })
                  : text({ sv: "Mejlen till leads som den här användaren är ansvarig för får företagets signatur, som syns i förhandsvisningen nedan.", en: "Emails to leads this user is responsible for get the company signature, shown in the preview below." })}
              </Text>
            )}

            {(arStandard ? data.standard.fran_falt : data.egna[vem]?.fran_falt) ? (
              <Text type="supporting" color="secondary">
                {text({
                  sv: "Signaturen är omgjord från de gamla fälten. Den sparas i det nya formatet när du sparar.",
                  en: "The signature was converted from the old fields. It is stored in the new format when you save."
                })}
              </Text>
            ) : null}

            <div className="flex flex-col gap-2 border-t border-ink/[0.08] pt-4">
              {/* Sparningens och testmejlets besked står på samma rad: det senaste gäller. */}
              <Utfallsrad utfall={prov ?? utfall}>
                <Button
                  variant="secondary"
                  icon={<Icon icon={Send} size="sm" />}
                  label={text({ sv: "Skicka testmejl till mig", en: "Send a test email to me" })}
                  isLoading={skickar}
                  onClick={() => void testmejl()}
                  tooltip={text({ sv: "Går till din egen adress, från er avsändaradress. Osparade ändringar följer med.", en: "Goes to your own address, from your sender address. Unsaved changes are included." })}
                />
                <Button
                  variant="primary"
                  label={text({ sv: "Spara signaturen", en: "Save the signature" })}
                  isLoading={sparar}
                  isDisabled={las || !andrad}
                  tooltip={lasSkal ?? (!andrad ? text({ sv: "Inget är ändrat.", en: "Nothing has changed." }) : undefined)}
                  onClick={() => void spara()}
                />
              </Utfallsrad>
            </div>
          </div>
        </Panelkort>
        {/* Foten är företagets, vems signatur som än är vald: kortet står under signaturen, som i mejlet. */}
        <Fotkort data={data} uppdatera={(svar) => uppdatera({ ...data, fot: svar.fot, fot_minimal: svar.fot_minimal, fot_standard: svar.fot_standard, fot_standard_funktion: svar.fot_standard_funktion, fot_fullstandig: svar.fot_fullstandig, fotredigering: svar.fotredigering })} forhandsvisa={setFotUtkast} />
        </div>

        {/*
          Förhandsvisningen i en egen ruta med sin egen höjd: kortet fyller annars hela radens höjd (Card height
          100 %), och vänsterkolumnen har två kort. På bred skärm följer den med när man skrollar ner till foten,
          så att det man skriver syns bredvid.
        */}
        <div className="min-w-0 xl:sticky xl:top-4">
          <Panelkort id="sig-forhand" titel={text({ sv: "Så ser mottagaren det", en: "How the recipient sees it" })}>
            <Forhandsvisning
              signatur={galler}
              arAnnans={!arStandard && !v.aktiv}
              fot={fotUtkast?.fot ?? data.fot ?? null}
              minimal={fotUtkast ? fotUtkast.egen : data.fot_minimal === true}
            />
          </Panelkort>
        </div>
      </div>
    </>
  );
}

/** Mejlet som mottagaren ser det, som nytt utskick och som uppföljning. */
function Forhandsvisning({ signatur, arAnnans, fot, minimal }: Readonly<{ signatur: Utkast; arAnnans: boolean; fot: { sv: string; en: string } | null; minimal: boolean }>) {
  const { text } = useLocale();
  // Foten på det språk vyn visas på, som mejlet på det språket bär den.
  const fottext = fot ? text(fot) : "";
  const [slag, setSlag] = useState<"ny" | "uppfoljning">("ny");
  const ren = useMemo(() => (signatur.aktiv ? rensaHtml(signatur.html) : ""), [signatur.aktiv, signatur.html]);
  const med = signatur.aktiv && (slag === "ny" ? nyaIkryssad(signatur.galler) : uppfoljningarIkryssad(signatur.galler));
  const prov = PROVTEXT[slag];
  return (
    <div className="flex flex-col gap-3">
      <div role="tablist" aria-label={text({ sv: "Vilket mejl", en: "Which email" })} className="inline-flex w-fit gap-1 rounded-[10px] bg-ink/[0.05] p-1">
        {(["ny", "uppfoljning"] as const).map((s) => (
          <button
            key={s}
            type="button"
            role="tab"
            aria-selected={slag === s}
            onClick={() => setSlag(s)}
            className={`rounded-[8px] px-3 py-1.5 text-[0.8125rem] transition-colors ${slag === s ? "bg-paper text-ink shadow-sm" : "text-ink-muted hover:text-ink"}`}
          >
            {s === "ny" ? text({ sv: "Nytt utskick", en: "New outreach" }) : text({ sv: "Uppföljning", en: "Follow-up" })}
          </button>
        ))}
      </div>
      <article className="crm-sig-forhand" aria-label={text({ sv: "Mejlet som mottagaren ser det", en: "The email as the recipient sees it" })}>
        <div className="crm-sig-forhand-huvud">
          <span>{text({ sv: "Från", en: "From" })}</span>
          <b>{text({ sv: "Er avsändaradress", en: "Your sender address" })}</b>
          <span>{text({ sv: "Ämne", en: "Subject" })}</span>
          <b>{text(prov.amne)}</b>
        </div>
        <div className="crm-sig-forhand-kropp">
          {text(prov.text)
            .split("\n\n")
            .map((stycke, i) => (
              <p key={i}>{stycke}</p>
            ))}
          <p>{text({ sv: "Vänliga hälsningar,", en: "Best regards," })}</p>
          {med && ren ? (
            // Sanerad med samma lista som backenden sparar med (lib/crm/signatur.ts: rensaHtml).
            <div className="crm-sig-forhand-sig" dangerouslySetInnerHTML={{ __html: ren }} />
          ) : (
            <p className="crm-sig-forhand-tom">
              {!signatur.aktiv
                ? text({ sv: "Ingen signatur.", en: "No signature." })
                : slag === "ny"
                  ? text({ sv: "Signaturen står inte under nya utskick.", en: "The signature is not added to new outreach." })
                  : text({ sv: "Signaturen står inte under uppföljningar.", en: "The signature is not added to follow-ups." })}
            </p>
          )}
          {/* Hela mejlet: foten står sist i varje utskick, finstilt som här (signatur._fot_html). */}
          <Mejlfot fot={fottext} className="crm-sig-forhand-fot" />
        </div>
      </article>
      <Text type="supporting" color="secondary">
        {arAnnans ? text({ sv: "Företagets signatur, som de här mejlen får. ", en: "The company signature, which these emails get. " }) : null}
        {fottext && minimal
          ? text({
              sv: "Sist står foten med ert bolag, länken till er integritetspolicy och avregistreringen, som i varje utskick.",
              en: "Last comes the footer with your company, the link to your privacy policy and the unsubscribe link, as in every outreach email."
            })
          : fottext
          ? text({
              sv: "Sist står foten med era uppgifter och avregistreringen, som i varje utskick. Mejl till en funktionsadress, som info@, får den utan stycket om personuppgifter.",
              en: "Last comes the footer with your details and the unsubscribe link, as in every outreach email. Emails to a role address, such as info@, get it without the paragraph on personal data."
            })
          : text({
              sv: "Foten med era uppgifter och avregistreringen läggs till sist i varje utskick. Den går inte att visa här förrän företagets uppgifter är ifyllda.",
              en: "The footer with your details and the unsubscribe link is added last in every outreach email. It cannot be shown here until the company details are filled in."
            })}
      </Text>
    </div>
  );
}

/**
 * Editorn: en yta som går att skriva i (contentEditable), med verktygsraden ovanför och
 * bildens storleksreglage under när en bild är vald. Okontrollerad: HTML:en sätts när
 * komponenten skapas (nyckeln byts när målet byts) och rapporteras uppåt vid varje ändring.
 */
function Signatureditor({ html, andra, las, platshallare }: Readonly<{ html: string; andra: (html: string) => void; las: boolean; platshallare: string }>) {
  const { text } = useLocale();
  const yta = useRef<HTMLDivElement>(null);
  const markering = useRef<Range | null>(null);
  const bildval = useRef<HTMLInputElement>(null);
  const filval = useRef<HTMLInputElement>(null);
  const [vald, setVald] = useState<HTMLImageElement | null>(null);
  const [bredd, setBredd] = useState(0);
  const [meny, setMeny] = useState<"storlek" | "farg" | "lank" | null>(null);
  const [lank, setLank] = useState("");
  const [laddar, setLaddar] = useState<Localized | null>(null);
  const [fel, setFel] = useState<Localized | null>(null);
  const [aktiva, setAktiva] = useState({ bold: false, italic: false, underline: false });

  useEffect(() => {
    if (yta.current) yta.current.innerHTML = html;
    // Bara när editorn skapas: därefter äger ytan sin HTML.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const rapportera = useCallback(() => {
    if (yta.current) andra(yta.current.innerHTML);
  }, [andra]);

  const sparaMarkering = useCallback(() => {
    const sel = window.getSelection();
    if (sel && sel.rangeCount && yta.current?.contains(sel.anchorNode)) markering.current = sel.getRangeAt(0).cloneRange();
    setAktiva({ bold: document.queryCommandState("bold"), italic: document.queryCommandState("italic"), underline: document.queryCommandState("underline") });
  }, []);

  useEffect(() => {
    document.addEventListener("selectionchange", sparaMarkering);
    return () => document.removeEventListener("selectionchange", sparaMarkering);
  }, [sparaMarkering]);

  const aterstall = () => {
    yta.current?.focus();
    const sel = window.getSelection();
    if (markering.current && sel) {
      sel.removeAllRanges();
      sel.addRange(markering.current);
    } else if (yta.current && sel) {
      // Ingen markering än: sist i ytan.
      const r = document.createRange();
      r.selectNodeContents(yta.current);
      r.collapse(false);
      sel.removeAllRanges();
      sel.addRange(r);
    }
  };

  const kommando = (namn: string, varde?: string) => {
    if (las) return;
    aterstall();
    document.execCommand("styleWithCSS", false, "true");
    document.execCommand(namn, false, varde);
    rapportera();
    sparaMarkering();
  };

  const storlek = (px: string) => {
    if (las) return;
    aterstall();
    document.execCommand("styleWithCSS", false, "false");
    document.execCommand("fontSize", false, "7");
    // Webbläsaren ger <font size="7">: den blir en span med storleken i pixlar, som mejlklienter visar.
    yta.current?.querySelectorAll('font[size="7"]').forEach((f) => {
      const span = document.createElement("span");
      span.style.fontSize = px;
      span.innerHTML = f.innerHTML;
      f.replaceWith(span);
    });
    setMeny(null);
    rapportera();
  };

  // En bild eller fil får en egen rad när markören står mitt i en textrad: "Umeå" och filnamnet
  // ska inte klistras ihop till "UmeåPrislista.pdf".
  const mittIRad = () => {
    const r = window.getSelection()?.rangeCount ? window.getSelection()!.getRangeAt(0) : null;
    if (!r) return false;
    const { startContainer: n, startOffset: i } = r;
    if (n.nodeType === Node.TEXT_NODE) return i > 0 && !/\s/.test((n as Text).data[i - 1] ?? "");
    const fore = i > 0 ? n.childNodes[i - 1] : null;
    return !!fore && fore.nodeName !== "BR" && (fore.nodeName === "IMG" || !!fore.textContent?.trim());
  };
  const infoga = (stycke: string) => {
    aterstall();
    document.execCommand("insertHTML", false, (mittIRad() ? "<br>" : "") + stycke);
    rapportera();
  };

  const laggInLank = () => {
    const url = lank.trim();
    if (!url) return;
    const href = /^(https?:|mailto:|tel:)/i.test(url) ? url : url.includes("@") ? `mailto:${url}` : `https://${url}`;
    aterstall();
    const sel = window.getSelection();
    if (sel && !sel.isCollapsed) document.execCommand("createLink", false, href);
    else document.execCommand("insertHTML", false, `<a href="${href.replace(/"/g, "&quot;")}">${url.replace(/[<>&]/g, "")}</a>&nbsp;`);
    setMeny(null);
    setLank("");
    rapportera();
  };

  async function ladda(fil: File, somBild: boolean) {
    setFel(null);
    if (fil.size > MAX_FIL && !(somBild && fil.type !== "image/gif")) {
      setFel({ sv: "Filen är större än 5 MB.", en: "The file is larger than 5 MB." });
      return;
    }
    setLaddar(somBild ? { sv: "Laddar upp bilden …", en: "Uploading the image …" } : { sv: "Laddar upp filen …", en: "Uploading the file …" });
    try {
      if (somBild) {
        const { blob, mime, bredd: naturlig } = await krympBild(fil);
        if (blob.size > MAX_FIL) throw new CrmFel({ sv: "Bilden är större än 5 MB även förminskad.", en: "The image is larger than 5 MB even when reduced." }, 413, null);
        const svar = await laddaUpp({ filnamn: fil.name || "bild", mime, data: await somBase64(blob) });
        const b = klampaBredd(Math.min(naturlig, 200));
        infoga(`<img src="${svar.url}" alt="${(fil.name || "").replace(/["<>&]/g, "")}" width="${b}" style="width:${b}px;height:auto">`);
      } else {
        const svar = await laddaUpp({ filnamn: fil.name || "fil", mime: fil.type || "application/octet-stream", data: await somBase64(fil) });
        const namn = (svar.filnamn || "fil").replace(/[<>&]/g, "");
        infoga(`<a href="${svar.url}">${namn}</a>&nbsp;`);
      }
    } catch (orsak) {
      setFel(orsak instanceof CrmFel ? orsak.text : { sv: "Det gick inte att ladda upp. Försök igen.", en: "The upload failed. Try again." });
    } finally {
      setLaddar(null);
    }
  }

  const valjBild = (bild: HTMLImageElement | null) => {
    yta.current?.querySelectorAll("img[data-vald]").forEach((b) => b.removeAttribute("data-vald"));
    if (bild) {
      bild.setAttribute("data-vald", "true");
      setBredd(Number.parseInt(bild.getAttribute("width") ?? "", 10) || bild.width || 160);
    }
    setVald(bild);
  };

  const sattBredd = (n: number) => {
    if (!vald) return;
    const b = klampaBredd(n);
    vald.setAttribute("width", String(b));
    vald.style.width = `${b}px`;
    vald.style.height = "auto";
    setBredd(b);
    // Markeringen (data-vald) följer inte med: rensaHtml tar bort attributet vid sparningen.
    rapportera();
  };

  const knapp = (etikett: Localized, ikon: typeof Bold, gor: () => void, tryckt?: boolean) => (
    <button
      type="button"
      className="crm-sig-knapp"
      aria-label={text(etikett)}
      title={text(etikett)}
      aria-pressed={tryckt}
      disabled={las}
      onMouseDown={(e) => e.preventDefault()}
      onClick={gor}
    >
      <Icon icon={ikon} size="sm" color="inherit" />
    </button>
  );

  return (
    <div className="crm-sig-ram" data-las={las}>
      <div className="crm-sig-verktyg" role="toolbar" aria-label={text({ sv: "Formatering", en: "Formatting" })}>
        {knapp({ sv: "Fet", en: "Bold" }, Bold, () => kommando("bold"), aktiva.bold)}
        {knapp({ sv: "Kursiv", en: "Italic" }, Italic, () => kommando("italic"), aktiva.italic)}
        {knapp({ sv: "Understruken", en: "Underline" }, Underline, () => kommando("underline"), aktiva.underline)}
        <span className="crm-sig-skiljare" aria-hidden />
        <div className="relative">
          {knapp({ sv: "Textstorlek", en: "Text size" }, Type, () => setMeny(meny === "storlek" ? null : "storlek"), meny === "storlek")}
          {meny === "storlek" ? (
            <div className="absolute left-0 top-[36px] z-20 flex min-w-[140px] flex-col rounded-[10px] border border-ink/[0.1] bg-paper p-1 shadow-lg" role="menu">
              {STORLEKAR.map((s) => (
                <button key={s.varde} type="button" role="menuitem" className="rounded-[6px] px-3 py-1.5 text-left hover:bg-ink/[0.06]" style={{ fontSize: s.varde }} onMouseDown={(e) => e.preventDefault()} onClick={() => storlek(s.varde)}>
                  {text(s.namn)}
                </button>
              ))}
            </div>
          ) : null}
        </div>
        <div className="relative">
          <button
            type="button"
            className="crm-sig-knapp"
            aria-label={text({ sv: "Textfärg", en: "Text colour" })}
            title={text({ sv: "Textfärg", en: "Text colour" })}
            aria-pressed={meny === "farg"}
            disabled={las}
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => setMeny(meny === "farg" ? null : "farg")}
          >
            <span className="flex flex-col items-center leading-none">
              <span className="text-[0.8125rem] font-semibold">A</span>
              <span aria-hidden className="mt-[2px] block h-[3px] w-4 rounded-full bg-[#1a56db]" />
            </span>
          </button>
          {meny === "farg" ? (
            <div className="absolute left-0 top-[36px] z-20 grid w-[176px] grid-cols-4 gap-2 rounded-[10px] border border-ink/[0.1] bg-paper p-3 shadow-lg" role="menu">
              {FARGER.map(({ varde: f, namn }) => (
                <button
                  key={f}
                  type="button"
                  role="menuitem"
                  aria-label={text(namn)}
                  title={text(namn)}
                  className="h-7 w-7 rounded-full border border-ink/[0.12] transition-transform hover:scale-110"
                  style={{ background: f }}
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => {
                    kommando("foreColor", f);
                    setMeny(null);
                  }}
                />
              ))}
              <label className="col-span-4 mt-1 flex items-center justify-between gap-2 text-[0.75rem] text-ink-muted">
                {text({ sv: "Egen färg", en: "Custom colour" })}
                <input
                  type="color"
                  className="h-7 w-10 cursor-pointer rounded border-0 bg-transparent p-0"
                  onChange={(e) => {
                    kommando("foreColor", e.target.value);
                  }}
                />
              </label>
            </div>
          ) : null}
        </div>
        <span className="crm-sig-skiljare" aria-hidden />
        {/* Länkrutan förankras i verktygsraden (inte i knappen), så att den ryms i editorn på alla bredder. */}
        <div>
          {knapp({ sv: "Lägg in länk", en: "Insert link" }, Link2, () => setMeny(meny === "lank" ? null : "lank"), meny === "lank")}
          {meny === "lank" ? (
            <form
              className="absolute inset-x-2 top-[calc(100%+4px)] z-20 flex flex-col gap-2 rounded-[10px] border border-ink/[0.1] bg-paper p-3 shadow-lg"
              onSubmit={(e) => {
                e.preventDefault();
                laggInLank();
              }}
            >
              <TextInput label={text({ sv: "Adress", en: "Address" })} value={lank} onChange={setLank} placeholder="snajp.se" width="100%" hasAutoFocus />
              <div className="flex justify-end gap-2">
                <Button size="sm" variant="ghost" label={text({ sv: "Avbryt", en: "Cancel" })} onClick={() => setMeny(null)} />
                <Button size="sm" variant="primary" type="submit" label={text({ sv: "Lägg in", en: "Insert" })} isDisabled={!lank.trim()} />
              </div>
            </form>
          ) : null}
        </div>
        {knapp({ sv: "Lägg in bild från datorn", en: "Insert image from your computer" }, ImageIcon, () => bildval.current?.click())}
        {knapp({ sv: "Bifoga fil från datorn", en: "Attach file from your computer" }, Paperclip, () => filval.current?.click())}
        <span className="crm-sig-skiljare" aria-hidden />
        {knapp({ sv: "Ta bort formatering", en: "Clear formatting" }, Eraser, () => kommando("removeFormat"))}
        <input
          ref={bildval}
          type="file"
          accept={BILDTYPER}
          className="hidden"
          aria-hidden
          tabIndex={-1}
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (f) void ladda(f, true);
          }}
        />
        <input
          ref={filval}
          type="file"
          accept={FILTYPER}
          className="hidden"
          aria-hidden
          tabIndex={-1}
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (f) void ladda(f, f.type.startsWith("image/"));
          }}
        />
      </div>

      <div
        ref={yta}
        className="crm-sig-yta"
        contentEditable={!las}
        suppressContentEditableWarning
        role="textbox"
        aria-multiline="true"
        aria-label={text({ sv: "Signaturen", en: "The signature" })}
        data-platshallare={platshallare}
        onFocus={() => document.execCommand("defaultParagraphSeparator", false, "div")}
        onInput={rapportera}
        onKeyUp={sparaMarkering}
        onMouseUp={sparaMarkering}
        onClick={(e) => {
          setMeny(null);
          valjBild(e.target instanceof HTMLImageElement ? e.target : null);
        }}
        onPaste={(e) => {
          if (las) return;
          const filer = Array.from(e.clipboardData.files ?? []);
          const bild = filer.find((f) => f.type.startsWith("image/"));
          e.preventDefault();
          if (bild) {
            void ladda(bild, true);
            return;
          }
          const html = e.clipboardData.getData("text/html");
          if (html) document.execCommand("insertHTML", false, rensaHtml(html));
          else document.execCommand("insertText", false, e.clipboardData.getData("text/plain"));
          rapportera();
        }}
        onDragOver={(e) => {
          if (Array.from(e.dataTransfer.types).includes("Files")) e.preventDefault();
        }}
        onDrop={(e) => {
          const fil = e.dataTransfer.files?.[0];
          if (!fil || las) return;
          e.preventDefault();
          void ladda(fil, fil.type.startsWith("image/"));
        }}
        onKeyDown={(e) => {
          if (vald && (e.key === "Delete" || e.key === "Backspace")) {
            e.preventDefault();
            vald.remove();
            setVald(null);
            rapportera();
          }
        }}
      />

      {vald ? (
        <div className="crm-sig-bildrad" data-bildrad>
          <span className="font-medium text-ink">{text({ sv: "Bildens storlek", en: "Image size" })}</span>
          <div className="flex gap-1">
            {BILDSTORLEKAR.map((s) => (
              <Button key={s.bredd} size="sm" variant={bredd === s.bredd ? "primary" : "ghost"} label={text(s.namn)} onClick={() => sattBredd(s.bredd)} isDisabled={las} />
            ))}
          </div>
          <input
            type="range"
            min={MIN_BREDD}
            max={MAX_BREDD}
            step={2}
            value={bredd}
            onChange={(e) => sattBredd(Number(e.target.value))}
            aria-label={text({ sv: "Bredd i pixlar", en: "Width in pixels" })}
            disabled={las}
          />
          <span className="w-[56px] text-right tabular-nums text-ink-muted">{bredd} px</span>
          <Button
            size="sm"
            variant="ghost"
            label={text({ sv: "Ta bort bilden", en: "Remove the image" })}
            isDisabled={las}
            onClick={() => {
              vald.remove();
              setVald(null);
              rapportera();
            }}
          />
        </div>
      ) : null}

      {laddar || fel ? (
        <div className="crm-sig-bildrad" role={fel ? "alert" : "status"}>
          <span className={fel ? "text-danger" : "text-ink-muted"}>{text((fel ?? laddar) as Localized)}</span>
        </div>
      ) : null}
    </div>
  );
}
