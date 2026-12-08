"use client";

import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { AtSign, CornerUpLeft, Eye, Send } from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { MetadataList, MetadataListItem } from "@astryxdesign/core/MetadataList";
import { Switch } from "@astryxdesign/core/Switch";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Krocklank, Panelkort, Prick, useSmal, type Skrivratt } from "@/components/crm/app/kit";
import { useFarValjaMejlvag } from "@/components/crm/app/Kravlankar";
import { Felruta } from "@/components/crm/app/Sida";
import { InkorgarSektion } from "@/components/crm/app/installningar/InkorgarSektion";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { useOsparat } from "@/components/crm/app/installningar/Osparat";
import { Utfallsrad, useKortsparning } from "@/components/crm/app/installningar/iris/delar";
import { EgenDoman } from "@/components/crm/app/mejl/EgenDoman";
import { Mejlval, useMejlval } from "@/components/crm/app/mejl/Mejlval";
import { mejlanrop, useMejloversikt, useMejlratt } from "@/components/crm/app/mejl/kalla";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { CrmFel } from "@/lib/crm/api";
import {
  BE_AGAREN,
  HINDERTEXT,
  SVARSADRESS_FEL,
  VALT,
  adressdelar,
  aktivAvsandare,
  avsandarandring,
  franrad,
  svarsadressfel,
  svarstext,
  type Avsandare,
  type Mejloversikt
} from "@/lib/crm/mejl";
import { useLocale, type Localized } from "@/lib/i18n";
import { inkorgAterkomstUtfall } from "@/lib/crm/inkorgkoppling";
import { inkorgar } from "@/lib/crm/support";

/**
 * Inställningar › Mejl (planen 2026-12-04, P2 och tillägg A): varifrån kundens
 * mejl går, vart svaren kommer och vilka inkorgar som är kopplade. Sidan tar
 * över Inkorgar (som var en egen sektion under Support) och avsändaren i
 * Målgrupp och automation › Utskick.
 *
 * Fyra kort, vart och ett med ett id som kraven i beredskapen länkar till:
 *
 * - `mejl-idag`: Så går era mejl i dag. Avsändaren, vart svaren går och om de
 *   syns i Snajp, eller varför inget utskick går.
 * - `mejl-satt`: Hur ni skickar. De tre sätten (Snajp-adress, kopplad inkorg,
 *   egen domän) med läge, och guiden för egen domän med Kontrollera.
 * - `mejl-svar`: Namn och svar. Namnet mottagaren ser och adressen svaren
 *   skickas vidare till.
 * - `mejl-inkorgar`: Inkorgar (InkorgarSektion.tsx).
 *
 * En arbetsyta utan Leads skickar inga utskick: den ser bara inkorgarna. Valet
 * gör arbetsytans ägare (tillägg A punkt 2): en säljare, läsrollen och ett
 * kundbesök ser allt men fälten är låsta med skälet. Spärren sitter i proxyn
 * (app/api/snajp-support/mejl/[[...path]]/route.ts).
 */

const ANKARE = ["mejl-idag", "mejl-satt", "mejl-svar", "mejl-inkorgar", "mejl-svarsadress"];

export function MejlSektion({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text } = useLocale();
  const { products } = useDashboard();
  const harLeads = products.includes("leads");
  const { oversikt, fel, hamta, satt } = useMejloversikt(harLeads);
  const skriv = useMejlratt();

  // Utfallet av inloggningen hos Google eller Microsoft (`?inkorg=`, app/api/inkorg/aterkomst):
  // står i adressen, så att det finns kvar efter en omladdning. En lyckad koppling
  // hämtar inkorgen direkt; sedan hämtar backenden själv.
  const [inkorgsutfall, setInkorgsutfall] = useState<{ text: Localized; fel: boolean } | null>(null);
  useEffect(() => {
    const varde = new URLSearchParams(window.location.search).get("inkorg");
    setInkorgsutfall(inkorgAterkomstUtfall(varde));
    if (varde === "kopplad") void inkorgar.hamtaNu().catch(() => undefined).finally(() => void hamta());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // En länk ur beredskapen (`#mejl-satt`) landar på kortet när det finns: korten ritas först när översikten hämtats.
  const landat = useRef(false);
  const klar = !harLeads || oversikt != null;
  useEffect(() => {
    if (!klar || landat.current) return;
    landat.current = true;
    const hash = window.location.hash.slice(1);
    if (!ANKARE.includes(hash)) return;
    // Inkorgarnas kort ritas i samma varv: vänta en bildruta så att det finns.
    window.requestAnimationFrame(() => document.getElementById(hash)?.scrollIntoView({ block: "start" }));
  }, [klar]);

  return (
    <Sektion>
      <div className="flex flex-col gap-4 pt-2">
        {inkorgsutfall ? (
          <div role={inkorgsutfall.fel ? "alert" : "status"} data-inkorgsutfall={inkorgsutfall.fel ? "fel" : "kopplad"}>
            <Banner
              status={inkorgsutfall.fel ? "error" : "success"}
              container="card"
              title={inkorgsutfall.fel ? text({ sv: "Inkorgen kopplades inte", en: "The mailbox was not connected" }) : text({ sv: "Inkorgen är kopplad", en: "The mailbox is connected" })}
              description={text(inkorgsutfall.text)}
            />
          </div>
        ) : null}
        {!harLeads ? null : fel && !oversikt ? (
          <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
        ) : !oversikt ? (
          <Panelkort id="mejl-idag" titel={text({ sv: "Så går era mejl i dag", en: "How your emails go today" })}>
            <Text type="supporting" color="secondary">
              {text({ sv: "Hämtar mejlinställningarna …", en: "Loading the email settings …" })}
            </Text>
          </Panelkort>
        ) : (
          <>
            <IdagKort o={oversikt} />
            <SattKort o={oversikt} skriv={skriv} satt={satt} hamta={() => void hamta()} bas={bas} />
            <SvarKort o={oversikt} skriv={skriv} satt={satt} />
          </>
        )}
        <div className="scroll-mt-24">
          <InkorgarSektion bas={bas} inbaddad standardSyfte={products.includes("support") ? "support" : "leads"} andrad={() => void hamta()} />
        </div>
      </div>
    </Sektion>
  );
}

// ---------------------------------------------------------------------------
// Så går era mejl i dag
// ---------------------------------------------------------------------------

/** Var på sidan varje hinder åtgärdas. */
const HINDERVAG: Record<"mejlval" | "saknas" | "svarsvag", { etikett: Localized; ankare: string }> = {
  mejlval: { etikett: { sv: "Välj hur ni skickar", en: "Choose how you send" }, ankare: "mejl-satt" },
  saknas: { etikett: { sv: "Gör klart avsändaren", en: "Finish setting up the sender" }, ankare: "mejl-satt" },
  svarsvag: { etikett: { sv: "Ange vart svaren går", en: "Set where replies go" }, ankare: "mejl-svar" }
};

function IdagKort({ o }: Readonly<{ o: Mejloversikt }>) {
  const { text } = useLocale();
  const smal = useSmal();
  const ikon = (i: typeof AtSign) => <Icon icon={i} size="sm" color="inherit" />;
  const hinder = o.idag.hinder ? HINDERTEXT[o.idag.hinder] : null;
  const fran = franrad(o.idag.fran_namn, o.idag.fran_adress);
  // Den som inte får välja (säljaren) får ingen länk till låsta val, bara vem som gör det (bildfynd B6).
  const far = useFarValjaMejlvag();
  return (
    <Panelkort id="mejl-idag" titel={text({ sv: "Så går era mejl i dag", en: "How your emails go today" })}>
      <div className="flex flex-col gap-4 scroll-mt-24">
        {hinder ? (
          <Banner
            status="warning"
            container="card"
            title={text(hinder.rubrik)}
            description={far ? text(hinder.text) : `${text(hinder.text)} ${text(BE_AGAREN[o.idag.hinder ?? "mejlval"])}`}
            endContent={far ? <Krocklank etikett={text(HINDERVAG[o.idag.hinder ?? "mejlval"].etikett)} href={`#${HINDERVAG[o.idag.hinder ?? "mejlval"].ankare}`} /> : undefined}
          />
        ) : null}
        <MetadataList label={{ position: smal ? "top" : "start", width: 160 }}>
          <MetadataListItem label={text({ sv: "Från", en: "From" })} icon={ikon(Send)}>
            <span data-mejl="fran" className={fran ? "break-words font-semibold text-ink" : "text-ink-muted"}>
              {fran ? <Adress text={fran} /> : text({ sv: "Ingen avsändare än", en: "No sender yet" })}
            </span>
          </MetadataListItem>
          <MetadataListItem label={text({ sv: "Svaren går", en: "Replies go" })} icon={ikon(CornerUpLeft)}>
            <span data-mejl="svar" className="break-words">
              {text(svarstext(o))}
            </span>
          </MetadataListItem>
          <MetadataListItem label={text({ sv: "Syns i Snajp", en: "Shows in Snajp" })} icon={ikon(Eye)}>
            <span className="inline-flex items-baseline gap-2">
              <span className="relative top-[-1px]">
                <Prick ton={o.idag.svar_syns ? "mossa" : null} />
              </span>
              {o.idag.svar_syns
                ? text({ sv: "Ja, svaren står under Konversationer.", en: "Yes, replies show under Conversations." })
                : text({ sv: "Nej. Koppla en inkorg så syns svaren i Snajp.", en: "No. Connect a mailbox and replies show in Snajp." })}
            </span>
          </MetadataListItem>
        </MetadataList>
      </div>
    </Panelkort>
  );
}

// ---------------------------------------------------------------------------
// Hur ni skickar
// ---------------------------------------------------------------------------

function SattKort({
  o,
  skriv,
  satt,
  hamta,
  bas
}: Readonly<{ o: Mejloversikt; skriv: Skrivratt; satt: (o: Mejloversikt) => void; hamta: () => void; bas: string }>) {
  const { text } = useLocale();
  const { userEmail, workspaceName } = useDashboard();
  // Före det första valet frågar valet efter svarsadressen. Därefter står den i Namn och svar.
  const lage = useMejlval(o, userEmail, o.mejlval == null);
  // Beskedet gäller avsändaren det skrevs för: blir domänen klar efteråt står det inte kvar med den gamla adressen.
  const [utfall, setUtfall] = useState<{ text: Localized; fel: boolean; fran: string | null } | null>(null);
  useOsparat("mejl-satt", { sv: "hur ni skickar", en: "how you send" }, skriv.far && lage.val !== o.mejlval && o.mejlval != null);

  async function spara(e: React.FormEvent) {
    e.preventDefault();
    if (!skriv.far || !lage.andrad) return;
    setUtfall(null);
    const ny = await lage.spara();
    if (!ny) return;
    satt(ny);
    setUtfall({
      text: ny.idag.fran_adress
        ? { sv: `Sparat. Mejlen går från ${ny.idag.fran_adress}.`, en: `Saved. The emails go from ${ny.idag.fran_adress}.` }
        : { sv: "Sparat. Gör klart sättet nedan, så går mejlen ut.", en: "Saved. Finish setting it up below, and the emails will go out." },
      fel: false,
      fran: ny.idag.fran_adress
    });
  }

  const visatUtfall = lage.fel ? { text: lage.fel, fel: true } : utfall && utfall.fran === o.idag.fran_adress ? utfall : null;
  return (
    <Panelkort id="mejl-satt" titel={text({ sv: "Hur ni skickar", en: "How you send" })}>
      <div className="flex flex-col gap-5 scroll-mt-24">
        <form onSubmit={spara} noValidate className="flex flex-col gap-4">
          <Text type="supporting" color="secondary">
            {o.mejlval
              ? text({ sv: `Ni har valt ${VALT[o.mejlval].sv}. Valet går att byta när som helst.`, en: `You have chosen ${VALT[o.mejlval].en}. You can change the choice at any time.` })
              : text({
                  sv: "Välj ett av tre sätt. Inget mejl går ut förrän valet är gjort, och det går att byta när som helst.",
                  en: "Choose one of three ways. No email goes out until the choice is made, and you can change it at any time."
                })}
          </Text>
          {/* Den som inte får välja ser skälet i klartext, inte bara som en hjälptext på en låst knapp. */}
          {!skriv.far && skriv.skal ? (
            <p data-mejl="skal" className="crm-kallkort rounded-[12px] px-4 py-3 text-[0.875rem] leading-relaxed text-ink2">
              {skriv.skal}
            </p>
          ) : null}
          <Mejlval oversikt={o} lage={lage} skriv={skriv} etikett={text({ sv: "Hur ni skickar", en: "How you send" })} />
          <Utfallsrad utfall={visatUtfall}>
            <Button
              type="submit"
              variant="primary"
              label={text({ sv: "Spara valet", en: "Save the choice" })}
              isLoading={lage.sparar}
              isDisabled={!skriv.far || !lage.andrad}
              tooltip={skriv.skal ?? (!lage.andrad ? text({ sv: "Inget är ändrat.", en: "Nothing has changed." }) : undefined)}
            />
          </Utfallsrad>
        </form>

        {lage.val === "egen_doman" ? (
          <div className="flex flex-col gap-3 border-t border-ink/[0.08] pt-4" data-mejl="guide-doman">
            <Text as="h3" weight="semibold">
              {text({ sv: "Er domän", en: "Your domain" })}
            </Text>
            <EgenDoman skriv={skriv} forifyll={userEmail} foretagsnamn={workspaceName} andrad={hamta} />
          </div>
        ) : null}
        {lage.val === "inkorg" && !o.satt.inkorg.klar ? (
          <div className="flex flex-col items-start gap-2 border-t border-ink/[0.08] pt-4" data-mejl="guide-inkorg">
            <Text type="supporting" color="secondary">
              {text({
                sv: "Koppla inkorgen under Inkorgar längre ner på sidan. Det tar ungefär fem minuter och kräver ett app-lösenord.",
                en: "Connect the mailbox under Mailboxes further down the page. It takes about five minutes and needs an app password."
              })}
            </Text>
            <Krocklank etikett={text({ sv: "Till Inkorgar", en: "Go to Mailboxes" })} href={`${bas}/installningar/mejl#mejl-inkorgar`} onClick={() => document.getElementById("mejl-inkorgar")?.scrollIntoView({ block: "start" })} />
          </div>
        ) : null}
      </div>
    </Panelkort>
  );
}

// ---------------------------------------------------------------------------
// Namn och svar
// ---------------------------------------------------------------------------

/** Backendens gräns för avsändarnamnet (`AvsandareRequest`, felet `namn`). */
const NAMN_MAX = 120;
const NAMN_FEL: Localized = { sv: `Namnet får vara högst ${NAMN_MAX} tecken.`, en: `The name can be at most ${NAMN_MAX} characters.` };

const SLAGNAMN: Record<Avsandare["slag"], Localized> = {
  egen: { sv: "Egen domän", en: "Custom domain" },
  inkorg: { sv: "Kopplad inkorg", en: "Connected mailbox" },
  snajp: { sv: "Snajp-adress", en: "Snajp address" }
};

function SvarKort({ o, skriv, satt }: Readonly<{ o: Mejloversikt; skriv: Skrivratt; satt: (o: Mejloversikt) => void }>) {
  const { text } = useLocale();
  const { workspaceName } = useDashboard();
  const rad = aktivAvsandare(o);
  const start = useMemo(() => ({ namn: rad?.namn ?? "", vidare: rad?.vidare_till ?? "", viaSnajp: rad?.svarslage === "via_snajp" }), [rad?.namn, rad?.vidare_till, rad?.svarslage]);
  const [v, setV] = useState(start);
  const [vidarefel, setVidarefel] = useState<Localized | null>(null);
  const [namnfel, setNamnfel] = useState<Localized | null>(null);
  const annarsNamn = workspaceName ?? text({ sv: "företagsnamnet", en: "the company name" });
  const { sparar, utfall, kor } = useKortsparning();
  const [gorStandard, setGorStandard] = useState<string | null>(null);
  useEffect(() => setV(start), [start]);

  const medInkorg = o.satt.inkorg.klar;
  // Snajp-adressen har ingen brevlåda: utan inkorg måste svaren ha en adress.
  const vidareKravs = !medInkorg && rad?.slag === "snajp";
  // Bara synliga fält räknas: ett dolt fält ger aldrig ett tomt PUT (lib/crm/mejl.ts).
  const falt = avsandarandring(v, start, { medInkorg, mottagning: o.mottagning });
  const andrad = Object.keys(falt).length > 0;
  useOsparat("mejl-svar", { sv: "namn och svar", en: "name and replies" }, skriv.far && andrad);
  const las = !skriv.far;

  // Före valet finns inget att ställa in: svarsadressen frågas i valet ovanför.
  if (!rad || o.mejlval == null) {
    return (
      <Panelkort id="mejl-svar" titel={text({ sv: "Namn och svar", en: "Name and replies" })}>
        <Text type="supporting" color="secondary">
          {text({
            sv: "Här ställer ni in namnet mottagaren ser och vart svaren går, när ni valt hur ni skickar.",
            en: "Here you set the name the recipient sees and where replies go, once you have chosen how you send."
          })}
        </Text>
      </Panelkort>
    );
  }

  async function spara(e: React.FormEvent) {
    e.preventDefault();
    if (!rad || sparar || !andrad || las) return;
    const f = medInkorg ? null : svarsadressfel(v.vidare, vidareKravs);
    const n = v.namn.trim().length > NAMN_MAX ? NAMN_FEL : null;
    setVidarefel(f);
    setNamnfel(n);
    if (f || n) return;
    await kor(
      async () => {
        try {
          satt(await mejlanrop.andra(rad.id, falt));
        } catch (orsak) {
          if (orsak instanceof CrmFel && orsak.kod === "vidare_till") setVidarefel(SVARSADRESS_FEL);
          // Snajps egna domäner (plattformen, avsändar- och svarsdomänen): backendens text på båda språken.
          else if (orsak instanceof CrmFel && orsak.kod === "vidare_reserverad") setVidarefel(orsak.text);
          throw orsak;
        }
      },
      { sv: "Sparat. Nästa mejl som godkänns går med de nya uppgifterna.", en: "Saved. The next approved email goes with the new details." }
    );
  }

  async function standard(id: string) {
    if (las || gorStandard) return;
    setGorStandard(id);
    await kor(async () => satt(await mejlanrop.andra(id, { standard: true })), { sv: "Sparat. Adressen är nu standard.", en: "Saved. The address is now the default." });
    setGorStandard(null);
  }

  const valetsSlag = o.mejlval === "egen_doman" ? "egen" : o.mejlval === "inkorg" ? "inkorg" : o.mejlval === "snajp_adress" ? "snajp" : null;
  return (
    <Panelkort id="mejl-svar" titel={text({ sv: "Namn och svar", en: "Name and replies" })}>
      <form onSubmit={spara} noValidate className="flex flex-col gap-5 scroll-mt-24">
        <TextInput
          label={text({ sv: "Namn som mottagaren ser", en: "Name the recipient sees" })}
          description={text({
            sv: `Står före adressen i mottagarens inkorg. Lämnas det tomt står ${annarsNamn}.`,
            en: `Shows before the address in the recipient's inbox. Left empty, ${annarsNamn} is shown.`
          })}
          value={v.namn}
          onChange={(x) => {
            setV((f) => ({ ...f, namn: x }));
            if (namnfel) setNamnfel(null);
          }}
          width="100%"
          status={namnfel ? { type: "error", message: text(namnfel) } : undefined}
          isOptional
          isDisabled={las}
          disabledMessage={skriv.skal ?? undefined}
        />
        {medInkorg ? (
          <p data-mejl="svar-inkorg" className="crm-kallkort rounded-[12px] px-4 py-3 text-[0.875rem] leading-relaxed text-ink2">
            {text({
              sv: `Svaren kommer till er inkorg ${o.satt.inkorg.inkorgar[0] ?? ""} och syns i Snajp. Vill ni ha dem någon annanstans, koppla en annan inkorg nedan.`,
              en: `Replies come to your mailbox ${o.satt.inkorg.inkorgar[0] ?? ""} and show in Snajp. If you want them elsewhere, connect another mailbox below.`
            })}
          </p>
        ) : (
          <>
            <TextInput
              type="email"
              label={text({ sv: "Skicka svaren till", en: "Send replies to" })}
              description={
                o.mottagning && v.viaSnajp
                  ? text({ sv: "Snajp tar emot svaren, visar dem under Konversationer och skickar en kopia hit.", en: "Snajp receives the replies, shows them under Conversations and sends a copy here." })
                  : text({ sv: "Svaren går direkt hit. De syns inte i Snajp förrän en inkorg är kopplad.", en: "Replies go straight here. They do not show in Snajp until a mailbox is connected." })
              }
              value={v.vidare}
              onChange={(x) => {
                setV((f) => ({ ...f, vidare: x }));
                if (vidarefel) setVidarefel(null);
              }}
              width="100%"
              autoComplete="email"
              placeholder={text({ sv: "namn@bolaget.se", en: "name@company.com" })}
              status={vidarefel ? { type: "error", message: text(vidarefel) } : undefined}
              isRequired={vidareKravs}
              isOptional={!vidareKravs}
              isDisabled={las}
              disabledMessage={skriv.skal ?? undefined}
            />
            {o.mottagning ? (
              <Switch
                label={text({ sv: "Visa svaren i Snajp", en: "Show replies in Snajp" })}
                description={text({
                  sv: "Snajp tar emot svaren och skickar en kopia till adressen ovan. Avstängt går svaren bara till adressen.",
                  en: "Snajp receives the replies and sends a copy to the address above. Switched off, replies only go to the address."
                })}
                value={v.viaSnajp}
                onChange={(x) => setV((f) => ({ ...f, viaSnajp: x }))}
                isDisabled={las}
                disabledMessage={skriv.skal ?? undefined}
              />
            ) : null}
          </>
        )}

        {o.avsandare.length > 1 ? (
          <div className="flex flex-col gap-2">
            <Text as="h3" weight="semibold">
              {text({ sv: "Era avsändare", en: "Your senders" })}
            </Text>
            <ul className="flex flex-col divide-y divide-ink/[0.08]" data-mejl="avsandare">
              {o.avsandare.map((a) => (
                <li key={a.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-[0.875rem]">
                  {/* Egen rad över hela bredden på smal skärm, etiketterna under (bildfynd B3). */}
                  <span className="min-w-0 basis-full break-words text-ink sm:basis-0 sm:flex-1">
                    <Adress text={a.adress} />
                  </span>
                  <span className="text-ink-muted">{text(SLAGNAMN[a.slag])}</span>
                  {a.standard ? (
                    <span className="inline-flex items-baseline gap-2 text-ink2">
                      <span className="relative top-[-1px]">
                        <Prick ton="mossa" />
                      </span>
                      {text({ sv: "Standard", en: "Default" })}
                    </span>
                  ) : a.slag === valetsSlag ? (
                    <Button
                      size="sm"
                      variant="ghost"
                      label={text({ sv: "Gör till standard", en: "Make default" })}
                      isLoading={gorStandard === a.id}
                      isDisabled={las || (gorStandard != null && gorStandard !== a.id)}
                      tooltip={skriv.skal ?? undefined}
                      onClick={() => void standard(a.id)}
                    />
                  ) : null}
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        <Utfallsrad utfall={utfall}>
          <Button
            type="submit"
            variant="primary"
            label={text({ sv: "Spara", en: "Save" })}
            isLoading={sparar && gorStandard == null}
            isDisabled={las || !andrad}
            tooltip={skriv.skal ?? (!andrad ? text({ sv: "Inget är ändrat.", en: "Nothing has changed." }) : undefined)}
          />
        </Utfallsrad>
      </form>
    </Panelkort>
  );
}

/**
 * En adress som bara bryts före `<` och `@` (lib/crm/mejl.ts: adressdelar). Förut
 * bröt break-all den mitt i domänen på mobil (bildfynd B3, granskningen av P2).
 */
function Adress({ text }: Readonly<{ text: string }>) {
  return (
    <>
      {adressdelar(text).map((del, i) => (
        <Fragment key={i}>
          {i > 0 ? <wbr /> : null}
          {del}
        </Fragment>
      ))}
    </>
  );
}
