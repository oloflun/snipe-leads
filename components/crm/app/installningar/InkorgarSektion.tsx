"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { AtSign, CircleDot, Inbox, Plus, RefreshCw, Server, Unplug, Download } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { List, ListItem } from "@astryxdesign/core/List";
import { HStack } from "@astryxdesign/core/Stack";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Kolumnrubrik, Panelkort, Prick, Tabellskelett, grannfokus, useMedel, useRollratt, useSmal, type Skrivratt } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { KopplaInkorg } from "@/components/crm/app/installningar/inkorgar/KopplaInkorg";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { LastITestlage } from "@/components/crm/app/testlage/Last";
import { useTestlage } from "@/components/crm/app/testlage/kalla";
import { CrmFel } from "@/lib/crm/api";
import { INKORGSLAGE, inkorgslage } from "@/lib/crm/inkorgslage";
import { hamtningsutfall, inkorgar as anrop, type Inkorg, type Syfte } from "@/lib/crm/support";
import { useLocale, type Localized } from "@/lib/i18n";
// .crm-tabellram och de andra CRM-vyernas klasser, också när sidan öppnas direkt.
import "@/components/crm/app/crm-vyer.css";

/**
 * Inkorgar (steg 5.3, IN-070 till IN-076, SU-160 till SU-164): kundens egna brevlådor
 * som supportagenten hämtar mejl ur, och dit svaren på leadsmejlen kommer. Facit
 * för beteendet: components/settings/Inkorgar.tsx.
 *
 * Sedan P2 (planen 2026-12-04) står inkorgarna på sidan Inställningar › Mejl
 * (MejlSektion.tsx), som ett kort bredvid avsändaren och svaren: `inbaddad` ritar
 * kortet i stället för en egen sektion, och `andrad` säger till sidan när en inkorg
 * kopplats eller kopplats ur, eftersom det ändrar vart svaren går. Den gamla adressen
 * `/dashboard/installningar/inkorgar` leder dit (lib/crm/vyregister.ts: SEKTIONSALIAS).
 *
 * Listan i Bolags form: tabell på bred skärm (inkorgen, leverantören och
 * servern, läget med prick, senaste hämtningen och Koppla ur), rader på
 * telefon, räknefot, och ett tomläge med vägen vidare. Senaste felet står i
 * varningsfärg under adressen. Lösenordet finns aldrig i svaret.
 *
 * I sektionens huvud: Uppdatera (läser om listan), Hämta nya mejl (`/inbox/sync`,
 * utfallet i statusraden; hämtningen skrivs sedan på varje inkorgs rad och står
 * kvar efter en omladdning) och Koppla inkorg (stegguiden, KopplaInkorg.tsx).
 * Koppla ur går genom `Bekraftelse`: hemligheten raderas med raden och lösenordet
 * måste skapas på nytt för att koppla igen.
 *
 * Läsrollen och kundbesöket stänger av det som skriver, med skälet; i demon
 * ändras ingenting.
 */
/** Backendens leverantörsnycklar (`ss_mailboxes.provider`) som namn. En okänd visas som den står. */
const LEVERANTORER: Record<string, string> = { gmail: "Gmail", outlook: "Outlook", imap: "IMAP" };

export function InkorgarSektion({
  bas = "/dashboard",
  inbaddad = false,
  inloggning = [],
  standardSyfte,
  andrad
}: Readonly<{
  bas?: string;
  /**
   * `true`: ett kort på sidan Mejl (`#mejl-inkorgar`), inte en egen sektion. `"punkt"`: en
   * punkt direkt under de tre sätten i kortet Hur ni skickar, utan eget kort och utan den stora
   * tomrutan (Sebbe 2026-12-08: knappen Koppla inkorg ska vara lätt att hitta).
   */
  inbaddad?: boolean | "punkt";
  /** Leverantörerna kunden kan logga in hos (mejlöversikten, inkorg_oauth.py). */
  inloggning?: readonly string[];
  /** Vad en ny brevlåda föreslås användas till. Utan Support: leads. */
  standardSyfte?: Syfte;
  /** En inkorg kopplades eller kopplades ur. */
  andrad?: () => void;
}>) {
  const { text, locale } = useLocale();
  const { userEmail, vy, products } = useDashboard();
  const harSupport = products.includes("support");
  const harLeads = products.includes("leads");
  const smal = useSmal();
  const medel = useMedel();
  // Inkorgarna hör till handlingen mejl (ägare och admin, lib/auth/roller.ts) som backenden prövar
  // (roller.py, /api/inbox/mailboxes). Sidan Mejl ser alla roller, så knapparna säger det i förväg.
  const skrivratt = useRollratt("mejl");
  // Testläget (docs/crm/TESTLAGE.md § 1.3): ingen brevlåda kopplas, synkas eller hämtas.
  const { last } = useTestlage();
  // Bara adminens demovy: en testarbetsyta (isDemo) är ett konto med egna inställningar, som i dagens
  // app (components/settings har ingen isDemo-låsning; jfr LeadslistorView.tsx vid hamtaListor).
  const demo = vy === "demo";
  const skriv = useMemo<Skrivratt>(
    () => (demo ? { far: false, skal: text({ sv: "I demon ändras ingenting.", en: "Nothing is changed in the demo." }) } : skrivratt),
    [demo, skrivratt.far, skrivratt.skal, text] // eslint-disable-line react-hooks/exhaustive-deps
  );
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");

  const [lista, setLista] = useState<Inkorg[] | null>(null);
  const [laddfel, setLaddfel] = useState<unknown>(null);
  const [laddar, setLaddar] = useState(false);
  const [hamtar, setHamtar] = useState(false);
  const [guide, setGuide] = useState(false);
  // Guidens rubrik räknas när den öppnas och står still: listan hämtas om direkt
  // efter kopplingen, och rubriken ska inte byta medan utfallet står i dialogen.
  const [guideForsta, setGuideForsta] = useState(false);
  const [urkoppling, setUrkoppling] = useState<Inkorg | null>(null);
  const [kopplarUr, setKopplarUr] = useState(false);
  const [besked, setBesked] = useState<{ text: Localized; fel: boolean } | null>(null);
  const [loggarIn, setLoggarIn] = useState<string | null>(null);

  const hamta = useCallback(async () => {
    setLaddar(true);
    setLaddfel(null);
    try {
      setLista(await anrop.lista());
    } catch (orsak) {
      setLaddfel(orsak);
    } finally {
      setLaddar(false);
    }
  }, []);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  const kopplade = (lista ?? []).filter((m) => m.kan_synka).length;
  // Fotens tal räknar som läget: en inkorg som behöver kopplas om är inte "kopplad" (bildfynd B8).
  const iDrift = (lista ?? []).filter((m) => inkorgslage(m) === "kopplad").length;

  async function hamtaNu() {
    if (!skriv.far) return;
    setHamtar(true);
    setBesked({ text: { sv: "Hämtar nya mejl …", en: "Fetching new email …" }, fel: false });
    try {
      setBesked(hamtningsutfall(await anrop.hamtaNu(), false));
    } catch (orsak) {
      const f = orsak instanceof CrmFel ? orsak.text : { sv: "Det gick inte. Försök igen.", en: "It did not work. Try again." };
      setBesked({ text: { sv: `Hämtningen gick inte igenom: ${f.sv}`, en: `The fetch did not go through: ${f.en}` }, fel: true });
    } finally {
      setHamtar(false);
      void hamta();
    }
  }

  async function kopplaUr() {
    const m = urkoppling;
    if (!m?.id || !skriv.far) return;
    const adress = m.address ?? "";
    setKopplarUr(true);
    try {
      await anrop.kopplaUr(m.id);
      lamna(m);
      andrad?.();
      setBesked({ text: { sv: `${adress} är urkopplad. Redan hämtade mail ligger kvar som ärenden.`, en: `${adress} is disconnected. Email already fetched stays as tickets.` }, fel: false });
    } catch (orsak) {
      if (orsak instanceof CrmFel && orsak.status === 404) {
        lamna(m);
        setBesked({ text: { sv: `${adress} fanns inte längre bland inkorgarna och är borttagen ur listan.`, en: `${adress} was no longer among the mailboxes and has been removed from the list.` }, fel: false });
        void hamta();
        return;
      }
      setUrkoppling(null);
      const f = orsak instanceof CrmFel ? orsak.text : { sv: "Det gick inte. Försök igen.", en: "It did not work. Try again." };
      setBesked({ text: { sv: `${adress} kopplades inte ur: ${f.sv}`, en: `${adress} was not disconnected: ${f.en}` }, fel: true });
    } finally {
      setKopplarUr(false);
    }
  }

  /** Raden lämnar listan: fokus går till grannraden, eller till tomlägets knapp. */
  function lamna(m: Inkorg) {
    const kvar = (lista?.length ?? 0) - 1;
    const fokusVidare = grannfokus(document.querySelector(`[data-inkorg="${CSS.escape(m.id ?? "")}"]`), "button", kvar > 0 ? "#inkorgar-koppla button" : "#inkorgar-tomt button");
    setLista((x) => (x ? x.filter((r) => r.id !== m.id) : x));
    setUrkoppling(null);
    fokusVidare();
  }

  // Läget ur hämtningen också: en nekad inkorg behöver kopplas om (bildfynd B8, lib/crm/inkorgslage.ts).
  const lageEtikett = (m: Inkorg) => text(INKORGSLAGE[inkorgslage(m)].etikett);
  const leverantorsnamn = (p: string | null) => (p ? (LEVERANTORER[p] ?? p) : "-");
  const leverantor = (m: Inkorg) => [m.provider ? leverantorsnamn(m.provider) : null, m.host].filter(Boolean).join(" · ");

  const lage = (m: Inkorg) => (
    <span className="inline-flex items-center gap-2 whitespace-nowrap text-[0.8125rem] text-ink2">
      <Prick ton={INKORGSLAGE[inkorgslage(m)].ton} />
      {lageEtikett(m)}
    </span>
  );

  // Raden bär knappen som ikon med namnet som tips, så att tabellen ryms i bladet.
  const kopplaUrKnapp = (m: Inkorg) =>
    m.id ? (
      <Button
        variant="ghost"
        size="sm"
        isIconOnly
        label={text({ sv: `Koppla ur ${m.address ?? ""}`, en: `Disconnect ${m.address ?? ""}` })}
        icon={<Icon icon={Unplug} size="sm" />}
        isDisabled={!skriv.far}
        tooltip={skriv.skal ?? text({ sv: "Koppla ur", en: "Disconnect" })}
        onClick={() => setUrkoppling(m)}
      />
    ) : null;

  /** Till leverantörens inloggning för samma adress: den ersätter app-lösenordet (Buddy 2026-12-10). */
  async function loggaIn(m: Inkorg) {
    if (!m.kan_logga_in || !skriv.far || loggarIn) return;
    setLoggarIn(m.id ?? m.address);
    setBesked(null);
    try {
      const { adress: dit } = await anrop.startaInloggning(m.kan_logga_in, { syfte: m.syfte ?? "leads", adress: m.address ?? undefined });
      window.location.assign(dit);
    } catch (orsak) {
      setBesked({ text: orsak instanceof CrmFel ? orsak.text : { sv: "Inloggningen gick inte att starta. Försök igen.", en: "The sign-in could not be started. Try again." }, fel: true });
      setLoggarIn(null);
    }
  }

  /**
   * En inkorg för leads som tar emot svaren men inte kan skicka: det sägs på raden, med steget som
   * saknas. Förut stod den bara som "Kopplad", och utskicken stoppades med "inte klar än".
   */
  const kanInteSkicka = (m: Inkorg) => {
    if (!harLeads || m.syfte === "support" || m.status !== "active" || m.skickar_fran !== false) return null;
    const lev = m.kan_logga_in ? (m.kan_logga_in === "microsoft" ? "Microsoft" : "Google") : null;
    return (
      <span data-kan-inte-skicka className="flex flex-col items-start gap-1.5 pt-0.5">
        <span className="text-[0.8125rem] leading-5 text-ink2">
          {lev
            ? text({
                sv: `Tar emot svaren men kan inte skicka, eftersom den är kopplad med app-lösenord. Logga in med ${lev} så går utskicken från adressen.`,
                en: `Receives the replies but cannot send, because it is connected with an app password. Sign in with ${lev} and the emails go from the address.`
              })
            : text({ sv: "Tar emot svaren men kan inte skicka från adressen.", en: "Receives the replies but cannot send from the address." })}
        </span>
        {lev ? (
          <Button
            size="sm"
            variant="secondary"
            label={text({ sv: `Logga in med ${lev}`, en: `Sign in with ${lev}` })}
            isLoading={loggarIn === (m.id ?? m.address)}
            isDisabled={!skriv.far || (loggarIn !== null && loggarIn !== (m.id ?? m.address))}
            tooltip={skriv.skal ?? undefined}
            onClick={() => void loggaIn(m)}
          />
        ) : null}
      </span>
    );
  };

  const adresscell = (m: Inkorg) => (
    <span data-inkorg={m.id ?? ""} className="flex min-w-0 flex-col gap-0.5 py-1">
      <span className="break-all text-[0.875rem] font-semibold text-ink">{m.address ?? "-"}</span>
      {/* Senaste felet i backendens ord, helt utskrivet: det säger vad kunden ska göra. */}
      {m.last_error ? <span className="text-[0.8125rem] leading-5 text-danger">{m.last_error}</span> : null}
    </span>
  );

  const kolumner: TableColumn<Inkorg>[] = [
    { key: "address", header: <Kolumnrubrik ikon={AtSign}>{text({ sv: "Inkorg", en: "Mailbox" })}</Kolumnrubrik>, width: proportional(1.3, { minWidth: 210 }), renderCell: adresscell },
    {
      key: "host",
      header: <Kolumnrubrik ikon={Server}>{text({ sv: "Leverantör och server", en: "Provider and server" })}</Kolumnrubrik>,
      width: proportional(1, { minWidth: 200 }),
      renderCell: (m) => (
        <span className="flex min-w-0 flex-col gap-0.5 py-1">
          <span className="text-ink2">{leverantorsnamn(m.provider)}</span>
          {m.host ? <span className="break-all text-[0.8125rem] text-ink-muted">{m.host}</span> : null}
          {m.inloggning ? (
            <span data-inloggning={m.inloggning} className="text-[0.8125rem] text-ink-muted">
              {text({ sv: `Inloggad med ${m.inloggning === "microsoft" ? "Microsoft" : "Google"}`, en: `Signed in with ${m.inloggning === "microsoft" ? "Microsoft" : "Google"}` })}
            </span>
          ) : null}
          {m.skickar_fran ? (
            <span className="text-[0.8125rem] text-ink-muted">{text({ sv: "Kan skicka från den här adressen", en: "Can send from this address" })}</span>
          ) : null}
          {kanInteSkicka(m)}
        </span>
      )
    },
    { key: "status", header: <Kolumnrubrik ikon={CircleDot}>{text({ sv: "Läge", en: "Status" })}</Kolumnrubrik>, width: pixel(180), renderCell: lage },
    {
      key: "last_sync_at",
      header: <Kolumnrubrik ikon={RefreshCw}>{text({ sv: "Senast hämtad", en: "Last fetched" })}</Kolumnrubrik>,
      width: pixel(160),
      renderCell: (m) =>
        m.last_sync_at ? (
          <span className="whitespace-nowrap text-ink2">
            <Timestamp value={m.last_sync_at} format="relative" />
          </span>
        ) : (
          <span className="text-ink-muted">{text({ sv: "Aldrig", en: "Never" })}</span>
        )
    },
    { key: "id", header: <span className="sr-only">{text({ sv: "Åtgärd", en: "Action" })}</span>, width: pixel(64), renderCell: kopplaUrKnapp }
  ];

  const fot = (
    <div className="crm-raknefot">
      <span>
        <span className="crm-raknefot-tal">{tal(lista?.length ?? 0)}</span>
        <span className="crm-raknefot-etikett">{lista?.length === 1 ? text({ sv: " inkorg", en: " mailbox" }) : text({ sv: " inkorgar", en: " mailboxes" })}</span>
        <span className="crm-raknefot-etikett">{text({ sv: ", ", en: ", " })}</span>
        <span className="crm-raknefot-tal">{tal(iDrift)}</span>
        <span className="crm-raknefot-etikett">{iDrift === 1 ? text({ sv: " kopplad", en: " connected" }) : text({ sv: " kopplade", en: " connected" })}</span>
      </span>
      <span className="crm-raknefot-etikett">
        {harSupport
          ? text({
              sv: "Nya mejl hämtas automatiskt ur de kopplade inkorgarna och blir ärenden. Ett fel vid hämtningen står under adressen.",
              en: "New email is fetched automatically from the connected mailboxes and becomes cases. An error during fetching shows under the address."
            })
          : text({
              sv: "Nya mejl hämtas automatiskt ur de kopplade inkorgarna, och svaren på era leadsmejl syns under Konversationer. Ett fel vid hämtningen står under adressen.",
              en: "New email is fetched automatically from the connected mailboxes, and replies to your lead emails show under Conversations. An error during fetching shows under the address."
            })}
      </span>
    </div>
  );

  const kopplaKnapp = (
    <Button
      variant="primary"
      label={text({ sv: "Koppla inkorg", en: "Connect mailbox" })}
      icon={<Icon icon={Plus} size="sm" />}
      isDisabled={!skriv.far}
      tooltip={skriv.skal ?? undefined}
      onClick={() => {
        setGuideForsta((lista?.length ?? 0) === 0);
        setGuide(true);
      }}
    />
  );

  const innehall =
    laddfel && !lista ? (
      // Fel utan data (IN-070): serverns besked, och ett sätt att försöka igen.
      <div className="pt-2">
        <Felruta fel={laddfel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
      </div>
    ) : !lista ? (
      <div className="crm-tabellram mt-2">
        <Tabellskelett rader={2} kolumner={smal ? 2 : 4} markering={false} label={text({ sv: "Hämtar inkorgarna", en: "Loading the mailboxes" })} />
      </div>
    ) : lista.length === 0 && inbaddad === "punkt" ? null : lista.length === 0 ? (
      <div id="inkorgar-tomt" className="py-2">
        {/* Byggstenen har sin egen luft; en egen py-10 gjorde tomrummet mycket högt i kortet (bildfynd B9). */}
        <EmptyState
          icon={<Icon icon={Inbox} size="lg" color="secondary" />}
          title={text({ sv: "Ingen inkorg är kopplad ännu", en: "No mailbox is connected yet" })}
          description={
            harSupport
              ? text({
                  sv: "Koppla Gmail, iCloud eller en annan brevlåda med IMAP och app-lösenord, så hämtar agenten era olästa kundmail automatiskt.",
                  en: "Connect Gmail, iCloud or another mailbox with IMAP and an app password, and the agent fetches your unread customer email automatically."
                })
              : text({
                  sv: "Koppla Gmail, iCloud eller en annan brevlåda med IMAP och app-lösenord, så kommer svaren på era leadsmejl in i Snajp.",
                  en: "Connect Gmail, iCloud or another mailbox with IMAP and an app password, and replies to your lead emails come into Snajp."
                })
          }
          actions={<HStack justify="center">{kopplaKnapp}</HStack>}
        />
      </div>
    ) : smal || inbaddad === "punkt" ? (
      // Raderna också i punkten under de tre sätten: tabellen är för bred för den spalten.
      <div className="crm-tabellram mt-2">
        <List hasDividers density="balanced" edge="padded">
          {lista.map((m) => (
            <ListItem
              key={m.id ?? m.address ?? "-"}
              label={
                <span data-inkorg={m.id ?? ""} className="break-all font-semibold text-ink">
                  {m.address ?? "-"}
                </span>
              }
              description={
                <span className="flex flex-col gap-0.5">
                  <span className="text-[0.8125rem] text-ink-muted">{[lageEtikett(m), leverantor(m)].filter(Boolean).join(" · ")}</span>
                  {m.inloggning || m.skickar_fran ? (
                    <span data-inloggning={m.inloggning ?? ""} className="text-[0.8125rem] text-ink-muted">
                      {[
                        m.inloggning ? text({ sv: `Inloggad med ${m.inloggning === "microsoft" ? "Microsoft" : "Google"}`, en: `Signed in with ${m.inloggning === "microsoft" ? "Microsoft" : "Google"}` }) : null,
                        m.skickar_fran ? text({ sv: "kan skicka från adressen", en: "can send from the address" }) : null
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                  ) : null}
                  {m.last_error ? <span className="text-[0.8125rem] leading-5 text-danger">{m.last_error}</span> : null}
                  {kanInteSkicka(m)}
                </span>
              }
              endContent={kopplaUrKnapp(m) ?? undefined}
            />
          ))}
        </List>
        {fot}
      </div>
    ) : (
      <div className="crm-tabellram mt-2">
        <div className="crm-tabell crm-tabell-utan-val">
          <Table<Inkorg> data={lista} columns={kolumner} idKey="address" density="balanced" dividers="rows" hasHover />
          {fot}
        </div>
      </div>
    );

  // I testläget står inga knappar i huvudet: allt under är låst med skälet.
  const atgarder = last ? null : (
        <>
          <Button
            variant="ghost"
            label={text({ sv: "Uppdatera", en: "Refresh" })}
            isIconOnly={medel && !smal}
            icon={<Icon icon={RefreshCw} size="sm" />}
            isLoading={laddar && lista != null}
            onClick={() => void hamta()}
          />
          {lista && lista.length > 0 ? (
            <Button
              variant="secondary"
              label={text({ sv: "Hämta nya mejl", en: "Fetch new email" })}
              icon={<Icon icon={Download} size="sm" />}
              isLoading={hamtar}
              isDisabled={!skriv.far || kopplade === 0}
              tooltip={skriv.skal ?? (kopplade === 0 ? text({ sv: "Ingen inkorg är kopplad.", en: "No mailbox is connected." }) : undefined)}
              onClick={() => void hamtaNu()}
            />
          ) : null}
          {lista && lista.length > 0 ? <span id="inkorgar-koppla">{kopplaKnapp}</span> : null}
        </>
  );

  const kropp = (
      <LastITestlage
        bas={bas}
        vad={{
          sv: "I testläget kopplas ingen inkorg, och inga mejl hämtas eller skickas.",
          en: "In test mode no mailbox is connected, and no email is fetched or sent."
        }}
      >
      {/* Utfallen av det man gjort här, i en region som finns hela tiden och bara byter text. */}
      <p role="status" className={besked ? `pb-1 pt-2 text-[0.8125rem] leading-5 ${besked.fel ? "text-danger" : "text-ink-muted"}` : "sr-only"}>
        {besked ? text(besked.text) : ""}
      </p>
      {innehall}

      <KopplaInkorg
        oppen={guide}
        stang={() => setGuide(false)}
        forsta={guideForsta}
        forifyll={userEmail}
        redanKopplade={(lista ?? []).map((m) => (m.address ?? "").toLowerCase())}
        skriv={skriv}
        bas={bas}
        standardSyfte={standardSyfte}
        kopplad={(ut) => {
          void hamta();
          andrad?.();
          if (ut) setBesked(ut);
        }}
      />
      <Bekraftelse
        oppen={urkoppling != null}
        titel={text({ sv: "Koppla ur inkorgen?", en: "Disconnect the mailbox?" })}
        poster={urkoppling ? [{ id: urkoppling.id ?? "", namn: urkoppling.address ?? "", under: leverantor(urkoppling) || null }] : []}
        forklaring={text({
          sv: "Agenten slutar hämta mejl ur inkorgen, och inloggningen eller app-lösenordet raderas. Redan hämtade mail ligger kvar som ärenden. För att koppla igen loggar ni in på nytt eller skapar ett nytt app-lösenord.",
          en: "The agent stops fetching email from the mailbox, and the sign-in or app password is deleted. Email already fetched stays as cases. To connect again, sign in again or create a new app password."
        })}
        handling={text({ sv: "Koppla ur", en: "Disconnect" })}
        farlig
        upptagen={kopplarUr}
        bekrafta={() => void kopplaUr()}
        stang={() => setUrkoppling(null)}
      />
      </LastITestlage>
  );

  if (inbaddad === "punkt") {
    const medInloggning = inloggning.length > 0;
    const leverantorer = inloggning.includes("google") && inloggning.includes("microsoft") ? "Google eller Microsoft" : inloggning.includes("microsoft") ? "Microsoft" : "Google";
    const leverantorerEn = inloggning.includes("google") && inloggning.includes("microsoft") ? "Google or Microsoft" : inloggning.includes("microsoft") ? "Microsoft" : "Google";
    const vad = harSupport
      ? { sv: "kundmejlen och svaren på era leadsmejl", en: "customer email and replies to your lead emails" }
      : { sv: "svaren på era leadsmejl", en: "replies to your lead emails" };
    // Knapparna i punkten: Koppla inkorg först. Uppdatera och Hämta nya mejl bara när det finns en inkorg.
    const punktknappar = last ? null : (
      <div className="flex flex-wrap items-center gap-2 pt-1">
        <span id="inkorgar-koppla">{kopplaKnapp}</span>
        {lista && lista.length > 0 ? (
          <>
            <Button
              variant="secondary"
              label={text({ sv: "Hämta nya mejl", en: "Fetch new email" })}
              icon={<Icon icon={Download} size="sm" />}
              isLoading={hamtar}
              isDisabled={!skriv.far || kopplade === 0}
              tooltip={skriv.skal ?? (kopplade === 0 ? text({ sv: "Ingen inkorg är kopplad.", en: "No mailbox is connected." }) : undefined)}
              onClick={() => void hamtaNu()}
            />
            <Button variant="ghost" label={text({ sv: "Uppdatera", en: "Refresh" })} icon={<Icon icon={RefreshCw} size="sm" />} isLoading={laddar} onClick={() => void hamta()} />
          </>
        ) : null}
      </div>
    );
    // En punkt som de tre sätten ovanför: ikonen i radioknapparnas kolumn, samma rubrik- och textstorlek.
    return (
      <div id="mejl-inkorgar" data-mejl="koppla-inkorg" className="flex scroll-mt-24 gap-2">
        <span aria-hidden className="grid h-6 w-6 shrink-0 place-items-center rounded-full border border-ink/25 text-ink2">
          <Inbox className="h-3.5 w-3.5" />
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <h3 className="pt-[3px] font-sans text-[14px] font-normal leading-[18px] tracking-normal text-ink">{text({ sv: "Koppla inkorg", en: "Connect mailbox" })}</h3>
          <p className="max-w-[68ch] text-[13px] leading-[1.667] text-ink-muted">
            {medInloggning
              ? text({
                  sv: `Logga in med ${leverantorer}, så går mejlen från er egen adress och ${vad.sv} kommer in i Snajp. Andra brevlådor kopplas med IMAP och ett app-lösenord.`,
                  en: `Sign in with ${leverantorerEn}, and the emails go from your own address and ${vad.en} come into Snajp. Other mailboxes connect with IMAP and an app password.`
                })
              : text({
                  sv: `Koppla Gmail, iCloud eller en annan brevlåda med IMAP och ett app-lösenord, så kommer ${vad.sv} in i Snajp.`,
                  en: `Connect Gmail, iCloud or another mailbox with IMAP and an app password, and ${vad.en} come into Snajp.`
                })}
          </p>
          {punktknappar}
          {kropp}
        </div>
      </div>
    );
  }

  if (inbaddad) {
    return (
      <Panelkort id="mejl-inkorgar" titel={text({ sv: "Inkorgar", en: "Mailboxes" })}>
        <div className="flex flex-col gap-2">
          <p className="max-w-[68ch] text-[0.875rem] leading-relaxed text-ink-muted">
            {harSupport && harLeads
              ? text({
                  sv: "Brevlådorna Snajp hämtar mejl ur: kundmejlen till supportagenten och svaren på era leadsmejl.",
                  en: "The mailboxes Snajp fetches email from: customer email for the support agent and replies to your lead emails."
                })
              : harSupport
                ? text({ sv: "Brevlådorna Snajp hämtar kundmejlen till supportagenten ur.", en: "The mailboxes Snajp fetches customer email for the support agent from." })
                : text({ sv: "Brevlådorna Snajp hämtar svaren på era leadsmejl ur.", en: "The mailboxes Snajp fetches replies to your lead emails from." })}
          </p>
          {atgarder ? <div className="flex flex-wrap items-center justify-end gap-2">{atgarder}</div> : null}
          {kropp}
        </div>
      </Panelkort>
    );
  }

  return <Sektion atgarder={atgarder}>{kropp}</Sektion>;
}
