"use client";

import { useEffect, useRef, useState } from "react";
import { ExternalLink, Link2, LogIn, MessagesSquare } from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Collapsible } from "@astryxdesign/core/Collapsible";
import { Icon } from "@astryxdesign/core/Icon";
import { RadioList, RadioListItem } from "@astryxdesign/core/RadioList";
import { Spinner } from "@astryxdesign/core/Spinner";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import type { Skrivratt } from "@/components/crm/app/kit";
import { Stegguide } from "@/components/crm/app/Stegguide";
import { Stegrubrik } from "@/components/crm/app/Importguide";
import { KONTAKT_MEJL, mejlaOss } from "@/components/marketing/copy";
import { CrmFel } from "@/lib/crm/api";
import {
  EPOST,
  LOSENORDSGUIDE,
  LOSENORD_MIN,
  SYFTEN,
  hamtningsutfall,
  inkorgar,
  type Syfte,
  type Upptackt
} from "@/lib/crm/support";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Koppla inkorg (steg 5.3, IN-071 till IN-075, SU-161 till SU-163) i
 * `Stegguide`: Adressen, App-lösenordet och Koppla, och sedan utfallet. Facit för beteendet:
 * components/settings/Inkorgar.tsx (`Steg`, `LOSENORDSGUIDE`, `koppla`).
 *
 * - Adressen förifylls med kontots e-post när den inte redan är kopplad, och
 *   skriver aldrig över det man skrivit själv. 450 ms efter att en giltig adress
 *   skrivits slås leverantören upp (`/inbox/mailboxes/upptack`); känns den inte
 *   igen krävs IMAP-servern.
 * - App-lösenordet visar var det skapas för den leverantör som hittades.
 * - Koppla provar inloggningen innan något sparas. Lösenordsfältet fylls aldrig i
 *   från ett svar, töms när kopplingen lyckats och när guiden stängs, och står
 *   aldrig i adressen eller i lagringen. Serverns fel står vid fältet (422) eller
 *   i en felruta (400, 503), sägs upp i en statusregion som finns hela tiden, och
 *   fokus flyttas dit.
 * - Klart: den första hämtningen körs direkt (`/inbox/sync`), och utfallet står i
 *   steget och i sektionens statusrad. Guiden går att stänga medan hämtningen
 *   pågår. Inkorgens rad i listan bär sedan senaste hämtningen och ett eventuellt
 *   fel, också efter en omladdning.
 * - Öppnas guiden igen efter en lyckad koppling börjar den om helt (adress,
 *   syfte, server); efter Avbryt står det man skrivit kvar.
 * - Logga in med Google eller Microsoft (Buddy 2026-12-08): när adressens
 *   leverantör har inloggningen uppsatt (`upptackt.inloggning`) är den den enda
 *   vägen, i två steg: Adressen och Logga in. Steget för app-lösenord och länken
 *   till Googles sida för app-lösenord visas då inte (Anton 2026-12-10: Buddy
 *   skapade ett app-lösenord för Gmail, som bara kan ta emot och inte skicka).
 *   Mejlen går från inkorgens egen adress. Outlook och Microsoft 365 har inga
 *   app-lösenord längre. Tillbaka kommer kunden till sidan Mejl med utfallet
 *   (lib/crm/inkorgkoppling.ts).
 */

const STEG_ADRESS = 0;
const STEG_LOSENORD = 1;
/** Med inloggningen: det andra och sista steget. */
const STEG_LOGGA_IN = 1;
const STEG_KOPPLA = 2;
/** Efter det sista steget: framsteget står helt ifyllt och utfallet i steget. */
const STEG_KLART = 3;

export function KopplaInkorg({
  oppen,
  stang,
  forsta,
  forifyll,
  redanKopplade,
  skriv,
  kopplad,
  bas,
  standardSyfte = "support"
}: Readonly<{
  oppen: boolean;
  stang: () => void;
  /** Ingen inkorg är kopplad än: guiden heter då Koppla er inkorg i tre steg (IN-071). */
  forsta: boolean;
  /** Kontots e-post. */
  forifyll: string | null;
  redanKopplade: string[];
  skriv: Skrivratt;
  /** Kopplingen lyckades: listan hämtas om och utfallet sägs i sektionen. */
  kopplad: (utfall: { text: Localized; fel: boolean } | null) => void;
  bas: string;
  /** Det förvalda svaret på Vad ska brevlådan användas till. En arbetsyta utan Support föreslår leads. */
  standardSyfte?: Syfte;
}>) {
  const { text } = useLocale();
  const [aktivt, setAktivt] = useState(STEG_ADRESS);
  const [adress, setAdress] = useState("");
  const [syfte, setSyfte] = useState<Syfte>(standardSyfte);
  const [imapVard, setImapVard] = useState("");
  const [losenord, setLosenord] = useState("");
  const [upptackt, setUpptackt] = useState<Upptackt | null>(null);
  const [soker, setSoker] = useState(false);
  const [faltfel, setFaltfel] = useState<Partial<Record<"adress" | "vard" | "losenord", Localized>>>({});
  const [allmantFel, setAllmantFel] = useState<Localized | null>(null);
  const [kopplar, setKopplar] = useState(false);
  const [utfall, setUtfall] = useState<{ text: Localized; fel: boolean } | null>(null);
  const [hamtar, setHamtar] = useState(false);
  const [startar, setStartar] = useState(false);
  const [inloggningsfel, setInloggningsfel] = useState<Localized | null>(null);
  const egenInmatning = useRef(false);
  /** Stegets yta: fokus går hit tillbaka efter ett fel (lösenordsfältet eller felrutan). */
  const stegYta = useRef<HTMLDivElement>(null);
  const [fokusMal, setFokusMal] = useState<"losenord" | "fel" | null>(null);

  // Ny guide varje gång den öppnas; lösenordet lämnar minnet när den stängs.
  useEffect(() => {
    if (oppen) {
      setAktivt(STEG_ADRESS);
      setFaltfel({});
      setAllmantFel(null);
      setUtfall(null);
      setLosenord("");
      setFokusMal(null);
      if (!egenInmatning.current) {
        // Efter en lyckad koppling (eller första gången) börjar guiden om helt:
        // förra inkorgens syfte och server ska inte följa med till nästa.
        const konto = forifyll?.toLowerCase() ?? "";
        setAdress(konto && !redanKopplade.includes(konto) ? konto : "");
        setSyfte(standardSyfte);
        setImapVard("");
        setUpptackt(null);
      }
    } else {
      setLosenord("");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [oppen]);

  // Fältet är avstängt medan kopplingen pågår, så fokus faller bort ur det. När
  // svaret kommit och fältet går att nå igen flyttas fokus till felets plats.
  useEffect(() => {
    if (!fokusMal || kopplar) return;
    const id = window.setTimeout(() => {
      const mal =
        fokusMal === "losenord"
          ? stegYta.current?.querySelector<HTMLElement>('input[type="password"]')
          : stegYta.current?.querySelector<HTMLElement>("[data-kopplingsfel]");
      mal?.focus();
      setFokusMal(null);
    }, 40);
    return () => window.clearTimeout(id);
  }, [fokusMal, kopplar]);

  // Vem driver adressens mejl? Frågas efter en kort paus i skrivandet (IN-072).
  useEffect(() => {
    const ren = adress.trim().toLowerCase();
    if (!oppen || !EPOST.test(ren)) {
      setUpptackt(null);
      setSoker(false);
      return;
    }
    let avbruten = false;
    setSoker(true);
    const timer = window.setTimeout(async () => {
      try {
        const svar = await inkorgar.upptack(ren);
        if (!avbruten) setUpptackt(svar ?? { provider: null, host: null, leverantor: null, guide: "annan" });
      } catch {
        if (!avbruten) setUpptackt({ provider: null, host: null, leverantor: null, guide: "annan" });
      } finally {
        if (!avbruten) setSoker(false);
      }
    }, 450);
    return () => {
      avbruten = true;
      window.clearTimeout(timer);
    };
  }, [adress, oppen]);

  const behoverVard = upptackt !== null && !upptackt.host;
  const inloggning = upptackt?.inloggning ?? null;
  const levNamn = inloggning === "microsoft" ? "Microsoft" : "Google";
  /** Inloggningen finns för adressen: den är då den enda vägen, inget app-lösenord. */
  const baraInloggning = inloggning !== null;

  /** Till leverantörens inloggning. Tillbaka kommer kunden via /api/inkorg/aterkomst. */
  async function loggaIn(lev: "google" | "microsoft") {
    if (!skriv.far || startar) return;
    setStartar(true);
    setInloggningsfel(null);
    try {
      const { adress: dit } = await inkorgar.startaInloggning(lev, { syfte, adress: adress.trim() || undefined });
      window.location.assign(dit);
    } catch (orsak) {
      setInloggningsfel(orsak instanceof CrmFel ? orsak.text : { sv: "Inloggningen gick inte att starta. Försök igen.", en: "The sign-in could not be started. Try again." });
      setStartar(false);
    }
  }
  const guide = upptackt ? LOSENORDSGUIDE[upptackt.guide] : null;
  const doman = adress.split("@")[1]?.trim() || text({ sv: "erforetag.se", en: "yourcompany.com" });

  function validera(steg: number): boolean {
    if (steg !== STEG_ADRESS) return true;
    const fel: typeof faltfel = {};
    const ren = adress.trim();
    if (!ren) fel.adress = { sv: "Skriv adressen dit kundmailen kommer.", en: "Enter the address customer email goes to." };
    else if (!EPOST.test(ren)) fel.adress = { sv: "Adressen ser inte ut som en e-postadress.", en: "The address does not look like an email address." };
    else if (soker) fel.adress = { sv: "Vänta tills leverantören har letats upp.", en: "Wait until the provider has been looked up." };
    if (behoverVard && !imapVard.trim()) fel.vard = { sv: "Ange mejlservern för IMAP.", en: "Enter the IMAP mail server." };
    setFaltfel(fel);
    return Object.keys(fel).length === 0;
  }

  async function koppla() {
    if (!skriv.far) return;
    if (losenord.length < LOSENORD_MIN) {
      setFaltfel({ losenord: { sv: `Lösenordet är minst ${LOSENORD_MIN} tecken.`, en: `The password is at least ${LOSENORD_MIN} characters.` } });
      setFokusMal("losenord");
      return;
    }
    setKopplar(true);
    setFaltfel({});
    setAllmantFel(null);
    try {
      const svar = await inkorgar.koppla({
        address: adress.trim(),
        app_losenord: losenord,
        syfte,
        ...(behoverVard && imapVard.trim() ? { imap_host: imapVard.trim() } : {})
      });
      if (!svar?.connected) throw new CrmFel({ sv: "Kopplingen misslyckades. Försök igen.", en: "Connecting failed. Try again." }, 500, null);
    } catch (orsak) {
      const f: Localized = orsak instanceof CrmFel ? orsak.text : { sv: "Kopplingen misslyckades.", en: "Connecting failed." };
      // 422: inloggningen nekades eller lösenordet har fel längd. Det hör till lösenordsfältet.
      if (orsak instanceof CrmFel && orsak.status === 422) {
        setFaltfel({ losenord: f });
        setFokusMal("losenord");
      } else {
        setAllmantFel(f);
        setFokusMal("fel");
      }
      setKopplar(false);
      return;
    }
    // Lösenordet har gjort sitt och ska inte ligga kvar i minnet.
    setLosenord("");
    egenInmatning.current = false;
    setKopplar(false);
    setAktivt(STEG_KLART);
    // Första hämtningen direkt; sedan hämtar backenden nya mail själv (IN-075).
    // Guiden går att stänga medan den pågår: utfallet hamnar då ändå i sektionens
    // statusrad genom `kopplad`.
    const hamtarNu: { text: Localized; fel: boolean } = {
      text: { sv: "Inkorgen är kopplad. Hämtar era olästa mail …", en: "The mailbox is connected. Fetching your unread email …" },
      fel: false
    };
    setHamtar(true);
    setUtfall(hamtarNu);
    kopplad(hamtarNu);
    let ut: { text: Localized; fel: boolean };
    try {
      ut = hamtningsutfall(await inkorgar.hamtaNu(), true);
    } catch (orsak) {
      // Svaret kom men var inte ok: hämtningen föll. Nådde anropet inte fram alls
      // (nätfel) vet vi inget om den, bara att backenden hämtar själv sedan.
      ut =
        orsak instanceof CrmFel
          ? hamtningsutfall(null, true)
          : { text: { sv: "Inkorgen är kopplad. Nya mail hämtas automatiskt.", en: "The mailbox is connected. New email is fetched automatically." }, fel: false };
    }
    setUtfall(ut);
    setHamtar(false);
    kopplad(ut);
  }

  const titel = forsta
    ? baraInloggning
      ? text({ sv: "Koppla er inkorg i två steg", en: "Connect your mailbox in two steps" })
      : text({ sv: "Koppla er inkorg i tre steg", en: "Connect your mailbox in three steps" })
    : text({ sv: "Koppla en inkorg till", en: "Connect another mailbox" });
  const steg = baraInloggning
    ? [text({ sv: "Adressen", en: "Address" }), text({ sv: `Logga in hos ${levNamn}`, en: `Sign in with ${levNamn}` })]
    : [text({ sv: "Adressen", en: "Address" }), text({ sv: "App-lösenord", en: "App password" }), text({ sv: "Koppla", en: "Connect" })];

  return (
    <Stegguide
      oppen={oppen}
      titel={titel}
      undertitel={text({ sv: "Agenten hämtar era olästa kundmail och svarar enligt reglerna.", en: "The agent fetches your unread customer email and replies according to the rules." })}
      steg={steg}
      aktivt={aktivt}
      onSteg={(i) => {
        setAllmantFel(null);
        setAktivt(i);
      }}
      validera={validera}
      sista={aktivt === STEG_KLART}
      upptagen={kopplar}
      stang={() => {
        setLosenord("");
        stang();
      }}
      handling={
        baraInloggning && inloggning && aktivt === STEG_LOGGA_IN
          ? {
              label: text({ sv: `Logga in med ${levNamn}`, en: `Sign in with ${levNamn}` }),
              icon: <Icon icon={LogIn} size="sm" />,
              onClick: () => void loggaIn(inloggning),
              isLoading: startar,
              isDisabled: !skriv.far,
              tooltip: skriv.skal ?? undefined
            }
          : !baraInloggning && aktivt === STEG_KOPPLA
          ? {
              label: kopplar ? text({ sv: "Provar inloggningen …", en: "Testing the sign-in …" }) : text({ sv: "Koppla inkorgen", en: "Connect mailbox" }),
              icon: <Icon icon={Link2} size="sm" />,
              onClick: () => void koppla(),
              isLoading: kopplar,
              isDisabled: !skriv.far,
              tooltip: skriv.skal ?? undefined
            }
          : undefined
      }
    >
      {aktivt === STEG_ADRESS ? (
        <div className="flex flex-col gap-4">
          <Stegrubrik rubrik={text({ sv: "Adressen dit kundmailen kommer", en: "The address customer email goes to" })} />
          <TextInput
            type="email"
            label={text({ sv: "E-postadress", en: "Email address" })}
            value={adress}
            onChange={(v) => {
              egenInmatning.current = true;
              setAdress(v);
              if (faltfel.adress) setFaltfel((x) => ({ ...x, adress: undefined }));
            }}
            isRequired
            autoComplete="email"
            placeholder={text({ sv: "info@erforetag.se", en: "info@yourcompany.com" })}
            width="100%"
            status={faltfel.adress ? { type: "error", message: text(faltfel.adress) } : undefined}
          />
          {/* Uppslaget i en region som finns hela tiden och bara byter text. */}
          <div aria-live="polite" className="flex min-h-5 items-center gap-2 text-[0.8125rem] leading-5 text-ink-muted">
            {soker ? (
              <>
                <Spinner size="sm" label={text({ sv: "Letar", en: "Looking" })} />
                {text({ sv: "Letar upp er mejlleverantör …", en: "Looking up your email provider …" })}
              </>
            ) : upptackt?.host ? (
              <span>
                <strong className="font-semibold text-ink">{upptackt.leverantor}</strong>
                {text({ sv: ", servern hittades automatiskt.", en: ", the server was found automatically." })}
                {/* Sägs där adressen skrivs, inte först när kopplingen faller (KOPPLINGAR-VERIFIERING-2026-12-03). */}
                {upptackt.guide === "microsoft" && !inloggning
                  ? ` ${text({ sv: "Outlook och Microsoft 365 går oftast inte att koppla på det här sättet än: Microsoft har stängt inloggning med app-lösenord.", en: "Outlook and Microsoft 365 usually cannot be connected this way yet: Microsoft has turned off sign-in with app passwords." })}`
                  : null}
              </span>
            ) : upptackt ? (
              text({ sv: "Vi känner inte igen leverantören. Ange mejlservern nedan.", en: "We do not recognise the provider. Enter the mail server below." })
            ) : null}
          </div>
          {inloggning ? (
            <div data-inloggning={inloggning} className="crm-kallkort flex flex-col gap-2.5 rounded-[12px] px-3.5 py-3">
              <Text type="supporting">
                {text({
                  sv: `Adressen kopplas genom att logga in hos ${levNamn}, i nästa steg. Mejlen går då från er egen adress och svaren kommer till inkorgen. Inget app-lösenord behövs.`,
                  en: `The address is connected by signing in with ${levNamn}, in the next step. The emails then go from your own address and replies arrive in the mailbox. No app password is needed.`
                })}
              </Text>
            </div>
          ) : null}
          {baraInloggning ? null : <VanligaProblem lage="losenord" />}
          {behoverVard ? (
            <div className="flex flex-col gap-1.5">
              <TextInput
                label={text({ sv: "IMAP-server", en: "IMAP server" })}
                value={imapVard}
                onChange={(v) => {
                  setImapVard(v);
                  if (faltfel.vard) setFaltfel((x) => ({ ...x, vard: undefined }));
                }}
                isRequired
                placeholder={`mail.${doman}`}
                width="100%"
                status={faltfel.vard ? { type: "error", message: text(faltfel.vard) } : undefined}
              />
              <Text type="supporting" color="secondary">
                {text({ sv: "Står i er mejlleverantörs inställningar för IMAP, eller ", en: "It is in your email provider's IMAP settings, or " })}
                <a href={mejlaOss(text({ sv: "Koppla vår inkorg", en: "Connect our mailbox" }))} className="underline underline-offset-4">
                  {text({ sv: `skriv till ${KONTAKT_MEJL}`, en: `write to ${KONTAKT_MEJL}` })}
                </a>
                {text({ sv: " så hjälper vi till.", en: " and we will help." })}
              </Text>
            </div>
          ) : null}
          <RadioList label={text({ sv: "Vad ska brevlådan användas till?", en: "What is the mailbox used for?" })} value={syfte} onChange={(v) => setSyfte(v as Syfte)} size="sm">
            {SYFTEN.map((s) => (
              <RadioListItem key={s.varde} value={s.varde} label={text(s.etikett)} description={text(s.forklaring)} />
            ))}
          </RadioList>
        </div>
      ) : null}

      {baraInloggning && aktivt === STEG_LOGGA_IN ? (
        <div data-logga-in-steg className="flex flex-col gap-4">
          <Stegrubrik rubrik={text({ sv: `Logga in hos ${levNamn}`, en: `Sign in with ${levNamn}` })} rad={adress.trim()} />
          <div className="crm-kallkort flex flex-col gap-3 rounded-[12px] px-3.5 py-3">
            <ol className="flex list-decimal flex-col gap-1 pl-5 text-[0.875rem] leading-6 text-ink">
              {(inloggning === "google" ? INLOGGNING_GOOGLE : INLOGGNING_MICROSOFT).map((rad) => (
                <li key={rad.sv}>{text({ sv: rad.sv.replace("{adress}", adress.trim()), en: rad.en.replace("{adress}", adress.trim()) })}</li>
              ))}
            </ol>
          </div>
          {inloggningsfel ? (
            <p role="alert" className="text-[0.8125rem] leading-5 text-danger">
              {text(inloggningsfel)}
            </p>
          ) : null}
          <VanligaProblem lage={inloggning === "google" ? "google" : "microsoft"} />
        </div>
      ) : null}

      {!baraInloggning && aktivt === STEG_LOSENORD ? (
        <div className="flex flex-col gap-4">
          <Stegrubrik
            rubrik={text({ sv: "Skapa ett app-lösenord", en: "Create an app password" })}
            rad={upptackt?.leverantor ? text({ sv: `Så gör ni hos ${upptackt.leverantor}.`, en: `How to do it with ${upptackt.leverantor}.` }) : null}
          />
          {guide ? (
            <div className="crm-kallkort flex flex-col gap-3 rounded-[12px] px-3.5 py-3">
              <ol className="flex list-decimal flex-col gap-1 pl-5 text-[0.875rem] leading-6 text-ink">
                {guide.steg.map((rad) => (
                  <li key={rad.sv}>{text(rad)}</li>
                ))}
              </ol>
              {guide.not ? <Text type="supporting" color="secondary">{text(guide.not)}</Text> : null}
              {guide.lank ? (
                <span>
                  <Button
                    variant="secondary"
                    size="sm"
                    label={text(guide.lank.text)}
                    icon={<Icon icon={ExternalLink} size="sm" />}
                    href={guide.lank.href}
                    target="_blank"
                    rel="noopener noreferrer"
                  />
                </span>
              ) : null}
            </div>
          ) : (
            <Text type="supporting" color="secondary">
              {text({ sv: "Fyll i adressen först, så visar vi exakt var lösenordet skapas.", en: "Fill in the address first and we show exactly where the password is created." })}
            </Text>
          )}
          <Text type="supporting" color="secondary">
            {text({
              sv: "App-lösenordet gäller bara för Snajp och kan återkallas när som helst, utan att ert vanliga lösenord ändras.",
              en: "The app password only works for Snajp and can be revoked at any time, without changing your regular password."
            })}
          </Text>
        </div>
      ) : null}

      {!baraInloggning && aktivt === STEG_KOPPLA ? (
        <div ref={stegYta} className="flex flex-col gap-4">
          <Stegrubrik rubrik={text({ sv: "Klistra in och koppla", en: "Paste and connect" })} rad={adress.trim()} />
          <TextInput
            type="password"
            label={text({ sv: "App-lösenord", en: "App password" })}
            description={text({
              sv: "Vi provar inloggningen direkt och sparar lösenordet krypterat. Det visas aldrig igen.",
              en: "We test the sign-in right away and store the password encrypted. It is never shown again."
            })}
            value={losenord}
            onChange={(v) => {
              setLosenord(v);
              if (faltfel.losenord) setFaltfel((x) => ({ ...x, losenord: undefined }));
            }}
            isRequired
            autoComplete="new-password"
            hasSpellCheck={false}
            autoCapitalize="off"
            placeholder="abcd efgh ijkl mnop"
            width="100%"
            isDisabled={!skriv.far || kopplar}
            disabledMessage={skriv.skal ?? undefined}
            status={faltfel.losenord ? { type: "error", message: text(faltfel.losenord) } : undefined}
          />
          <Text type="supporting" color="secondary">
            {text({
              sv: "Olästa mail hämtas direkt och sedan automatiskt, och markeras som lästa i er inkorg när Snajp har tagit emot dem.",
              en: "Unread email is fetched right away and then automatically, and marked as read in your mailbox once Snajp has received it."
            })}
          </Text>
          {allmantFel ? (
            // Fokus flyttas hit vid 400 och 503 (Banner har ingen egen live-roll).
            <div data-kopplingsfel tabIndex={-1} className="rounded-[12px] outline-none focus-visible:ring-2 focus-visible:ring-ink/20">
              <Banner status="error" container="card" title={text({ sv: "Inkorgen kopplades inte", en: "The mailbox was not connected" })} description={text(allmantFel)} />
            </div>
          ) : null}
          {/* Kopplingens fel sägs upp i en region som finns hela tiden och bara byter text. */}
          <p role="status" className="sr-only">
            {faltfel.losenord
              ? text({ sv: `Inkorgen kopplades inte. ${faltfel.losenord.sv}`, en: `The mailbox was not connected. ${faltfel.losenord.en}` })
              : allmantFel
                ? text({ sv: `Inkorgen kopplades inte. ${allmantFel.sv}`, en: `The mailbox was not connected. ${allmantFel.en}` })
                : ""}
          </p>
        </div>
      ) : null}

      {aktivt === STEG_KLART ? (
        <div className="flex flex-col gap-4">
          <Stegrubrik rubrik={adress.trim()} />
          <div role="status" className="flex items-start gap-2 text-[0.875rem] leading-6 text-ink">
            {hamtar ? <Spinner size="sm" label={text({ sv: "Hämtar", en: "Fetching" })} /> : null}
            <span>{utfall ? text(utfall.text) : ""}</span>
          </div>
          {hamtar ? null : (
            <span>
              <Button variant="secondary" size="sm" label={text({ sv: "Gå till Kundtjänst", en: "Go to Support" })} icon={<Icon icon={MessagesSquare} size="sm" />} href={`${bas}/support`} />
            </span>
          )}
        </div>
      ) : null}
    </Stegguide>
  );
}

/** Inloggningsstegets punkter. `{adress}` byts mot adressen från första steget. */
const INLOGGNING_GOOGLE: Localized[] = [
  { sv: "Tryck Logga in med Google och välj kontot {adress}.", en: "Press Sign in with Google and pick the account {adress}." },
  {
    sv: "Säger Google att appen inte är verifierad: tryck Avancerat längst ned och sedan länken till Snajp.",
    en: "If Google says the app is not verified: press Advanced at the bottom, then the link to Snajp."
  },
  { sv: "Kryssa i rutan för Gmail när Google frågar vad Snajp får komma åt.", en: "Tick the Gmail box when Google asks what Snajp may access." },
  { sv: "Ni kommer tillbaka hit, och inkorgen står i listan.", en: "You come back here, and the mailbox is in the list." }
];
const INLOGGNING_MICROSOFT: Localized[] = [
  { sv: "Tryck Logga in med Microsoft och välj kontot {adress}.", en: "Press Sign in with Microsoft and pick the account {adress}." },
  { sv: "Godkänn det Snajp ber om att få komma åt.", en: "Accept what Snajp asks to access." },
  { sv: "Ni kommer tillbaka hit, och inkorgen står i listan.", en: "You come back here, and the mailbox is in the list." }
];

/**
 * "Fungerar det inte?" under kopplingen (Antons beställning 2026-12-09), stängd från början.
 * Stegen är de som löste Antons egen Gmail 2026-12-08: Google nekade varje app-lösenord från
 * Snajps servrar, och inloggningen med Google gick bara igenom via Avancerat och med rutan
 * för Gmail ikryssad.
 */
const PROBLEM: { rubrik: Localized; text: Localized }[] = [
  {
    rubrik: { sv: "Inloggningen nekas fast app-lösenordet stämmer", en: "Sign-in is refused although the app password is right" },
    text: {
      sv: "Google stoppar ofta app-lösenord från servrar som Snajps. Koppla Gmail och Google Workspace med Logga in med Google i stället.",
      en: "Google often blocks app passwords from servers like Snajp's. Connect Gmail and Google Workspace with Sign in with Google instead."
    }
  },
  {
    rubrik: { sv: "Google säger att appen inte är verifierad", en: "Google says the app is not verified" },
    text: {
      sv: "Tryck Avancerat längst ned och sedan länken som öppnar Snajp. Varningen försvinner när Google har granskat Snajp.",
      en: "Press Advanced at the bottom, then the link that opens Snajp. The warning goes away once Google has reviewed Snajp."
    }
  },
  {
    rubrik: { sv: "Inkorgen kopplas inte efter inloggningen", en: "The mailbox is not connected after signing in" },
    text: {
      sv: "Kryssa i rutan för Gmail när Google frågar vad Snajp får komma åt. Utan den kan Snajp varken läsa eller skicka.",
      en: "Tick the Gmail box when Google asks what Snajp may access. Without it Snajp can neither read nor send."
    }
  },
  {
    rubrik: { sv: "Fel konto blev kopplat", en: "The wrong account was connected" },
    text: {
      sv: "Är du inloggad i flera Google-konton, välj samma konto som adressen ovan i Googles lista.",
      en: "If you are signed in to several Google accounts, pick the same account as the address above in Google's list."
    }
  },
  {
    rubrik: { sv: "App-lösenord för iCloud och andra brevlådor", en: "App passwords for iCloud and other mailboxes" },
    text: {
      sv: "Slå på tvåstegsverifiering, skapa lösenordet i samma konto som adressen och kopiera hela koden.",
      en: "Turn on two-step verification, create the password in the same account as the address and copy the whole code."
    }
  },
  {
    rubrik: { sv: "Inkorgen står kvar med ett fel", en: "The mailbox still shows an error" },
    text: {
      sv: "Koppla ur den i listan över inkorgar och koppla den igen. Redan hämtade mejl ligger kvar.",
      en: "Disconnect it in the list of mailboxes and connect it again. Emails already fetched stay."
    }
  }
];

/** Vilka problem som hör till vägen: Googles inloggning, Microsofts, eller app-lösenordet. */
const PROBLEM_FOR: Record<"google" | "microsoft" | "losenord", number[]> = { google: [1, 2, 3, 5], microsoft: [5], losenord: [4, 5] };

function VanligaProblem({ lage }: Readonly<{ lage: "google" | "microsoft" | "losenord" }>) {
  const { text } = useLocale();
  return (
    <Collapsible
      defaultIsOpen={false}
      chevronPosition="start"
      trigger={<span className="text-[0.8125rem] font-semibold text-ink-muted">{text({ sv: "Fungerar det inte? Vanliga problem", en: "Not working? Common problems" })}</span>}
    >
      <div className="flex flex-col gap-3 pb-1 pl-6 pt-2">
        {PROBLEM.filter((_, i) => PROBLEM_FOR[lage].includes(i)).map((p) => (
          <div key={p.rubrik.sv} className="flex flex-col gap-0.5">
            <Text type="supporting" weight="semibold">{text(p.rubrik)}</Text>
            <Text type="supporting" color="secondary">{text(p.text)}</Text>
          </div>
        ))}
        <Text type="supporting" color="secondary">
          {text({ sv: "Går det ändå inte, ", en: "If it still does not work, " })}
          <a href={mejlaOss(text({ sv: "Inkorgen går inte att koppla", en: "The mailbox will not connect" }))} className="underline underline-offset-4">
            {text({ sv: `skriv till ${KONTAKT_MEJL}`, en: `write to ${KONTAKT_MEJL}` })}
          </a>
          .
        </Text>
      </div>
    </Collapsible>
  );
}
