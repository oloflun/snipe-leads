"use client";

import { useEffect, useState } from "react";
import { Save } from "lucide-react";
import { AlertDialog } from "@astryxdesign/core/AlertDialog";
import { Banner } from "@astryxdesign/core/Banner";
import { Icon } from "@astryxdesign/core/Icon";
import { RadioList, RadioListItem } from "@astryxdesign/core/RadioList";
import { Selector } from "@astryxdesign/core/Selector";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Stegguide } from "@/components/crm/app/Stegguide";
import { Stegrubrik } from "@/components/crm/app/Importguide";
import { Nycklar, type Nyckelrad } from "@/components/crm/app/installningar/Nycklar";
import { useOsparat } from "@/components/crm/app/installningar/Osparat";
import { Forfragningar } from "@/components/crm/app/installningar/integrationer/Forfragningar";
import { CrmFel } from "@/lib/crm/api";
import {
  GRANSER,
  KONTEXTNAMN,
  flyttaKlartextnycklar,
  forfragningarUrKonfig,
  integrationsfel,
  klartextnycklar,
  konfigUrForfragningar,
  konfigUrMcp,
  mcpUrKonfig,
  platshallareI,
  provaForfragningar,
  provaMcp,
  provaSystemet,
  saknadeHemligheter,
  tomForfragan,
  type Faltfel,
  type Forfraganutkast,
  type Integration,
  type Integrationstyp,
  type Mcputkast
} from "@/lib/crm/integrationer";
import { felText, integrationsanrop } from "@/lib/crm/kopplingar";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Lägg till eller ändra ett system (steg 5.4, SU-107, IN-161, IN-162) i
 * `Stegguide`: System (typ, namn, beskrivning), Förfrågningar eller Servern, och
 * Nycklar (Spara). Facit för beteendet: portalens System.tsx (`Formular`).
 *
 * - Nytt HTTP-system börjar med en förfrågan som exempel (portalens mall, med
 *   adresser på .test) och nyckeln `token`, som mallen använder.
 * - En ändring skickar namn, beskrivning och konfig, och bland nycklarna bara
 *   ändringarna (ett nytt värde sätter, Ta bort skickar null). Backenden slår ihop
 *   dem med de sparade och prövar konfigen mot det som blir kvar.
 * - Felen står vid fältet: guiden prövar som backenden (lib/crm/integrationer.ts),
 *   och backendens 409 (namnet finns) går till namnet, 422 till en felruta i steget.
 * - Nycklarna står i lösenordsfält, töms när guiden stängs och visas aldrig igen.
 * - Tar man bort en nyckel som konfigen använder står felet på den raden, i
 *   felrutan och i statusregionen, och ingenting skickas.
 * - En rubrik med en nyckel i klartext (Authorization utan `{{hemlighet.…}}`)
 *   varnas vid fältet med Flytta till nycklarna; sparas den ändå krävs ett ja.
 * - Osparat rapporteras till sidans skydd (`useOsparat`), och Avbryt, Escape och
 *   krysset frågar först när något är ändrat (`Stegguide`, `andrad`).
 */

const STEG_SYSTEM = 0;
const STEG_KONFIG = 1;
const STEG_NYCKLAR = 2;

/** Portalens mall (System.tsx, `MALL_HTTP`), med adresser på .test, på kundens språk. */
function mall(text: (t: Localized) => string): Forfraganutkast {
  return {
    ...tomForfragan(),
    name: text({ sv: "Orderstatus", en: "Order status" }),
    description: text({ sv: "Hämtar status och leveransdatum för en order.", en: "Gets the status and delivery date of an order." }),
    url: "https://api.exempel.test/v1/orders/{{ordernummer}}?email={{kund.email}}",
    headers: [{ namn: "Authorization", varde: "Bearer {{hemlighet.token}}" }],
    placeholders: [{ key: "ordernummer", type: "string", description: text({ sv: "Kundens ordernummer", en: "The customer's order number" }), standard: "" }],
    responsePath: "order"
  };
}

const TOM_MCP: Mcputkast = { url: "", transport: "streamable_http", authRubrik: "Authorization", headers: [], tillatna: "", skrivande: "" };

export function IntegrationGuide({
  oppen,
  befintlig,
  andraNamn,
  kontextvarden,
  handelser,
  skal,
  stang,
  sparad
}: Readonly<{
  oppen: boolean;
  /** Systemet som ändras, eller null för ett nytt. */
  befintlig: Integration | null;
  /** De andra systemens namn: namnet är unikt per kund oavsett skiftläge. */
  andraNamn: string[];
  kontextvarden: string[];
  handelser: Record<string, string[]>;
  /** Skälet när inget får sparas. */
  skal: string | null;
  stang: () => void;
  sparad: (i: Integration, ny: boolean) => void;
}>) {
  const { text } = useLocale();
  const [aktivt, setAktivt] = useState(STEG_SYSTEM);
  const [typ, setTyp] = useState<Integrationstyp>("http");
  const [namn, setNamn] = useState("");
  const [beskrivning, setBeskrivning] = useState("");
  const [forfragningar, setForfragningar] = useState<Forfraganutkast[]>([]);
  const [oppenForfragan, setOppenForfragan] = useState<number | null>(null);
  const [mcp, setMcp] = useState<Mcputkast>(TOM_MCP);
  const [nycklar, setNycklar] = useState<Record<string, string | null>>({});
  const [faltfel, setFaltfel] = useState<Faltfel>({});
  const [forfraganfel, setForfraganfel] = useState<Faltfel[]>([]);
  const [forfraganAllmant, setForfraganAllmant] = useState<Localized | null>(null);
  const [nyckelfel, setNyckelfel] = useState<Record<string, Localized>>({});
  const [allmant, setAllmant] = useState<Localized | null>(null);
  const [sparar, setSparar] = useState(false);
  const [rord, setRord] = useState(false);
  /** Frågan om en nyckel i klartext ska sparas ändå, och svaret (ett ja gäller tills guiden stängs). */
  const [fragaKlartext, setFragaKlartext] = useState(false);
  const [klartextJa, setKlartextJa] = useState(false);

  useOsparat("integration-guide", befintlig ? { sv: `ändringarna i ${befintlig.namn}`, en: `the changes to ${befintlig.namn}` } : { sv: "det nya systemet", en: "the new system" }, oppen && rord);

  useEffect(() => {
    if (oppen) {
      setAktivt(STEG_SYSTEM);
      setTyp(befintlig?.typ ?? "http");
      setNamn(befintlig?.namn ?? "");
      setBeskrivning(befintlig?.beskrivning ?? "");
      setForfragningar(befintlig?.typ === "http" ? forfragningarUrKonfig(befintlig.konfig) : befintlig ? [] : [mall(text)]);
      setOppenForfragan(null);
      setMcp(befintlig?.typ === "mcp" ? mcpUrKonfig(befintlig.konfig) : TOM_MCP);
      setNycklar(befintlig ? {} : { token: "" });
      setFaltfel({});
      setForfraganfel([]);
      setForfraganAllmant(null);
      setNyckelfel({});
      setAllmant(null);
      setRord(false);
      setFragaKlartext(false);
      setKlartextJa(false);
    } else {
      setNycklar({});
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [oppen]);

  const sparade = Object.keys(befintlig?.hemligheter ?? {});
  /** Nycklarna som finns efter sparandet: de sparade som inte tas bort, och de nya med ett värde. */
  const efter = [
    ...sparade.filter((n) => nycklar[n] !== null),
    ...Object.entries(nycklar)
      .filter(([n, v]) => typeof v === "string" && v !== "" && !sparade.includes(n))
      .map(([n]) => n)
  ];
  const allaNamn = [...new Set([...sparade, ...Object.keys(nycklar)])];
  // MCP-serverns övriga rubriker (`headers`) har inga fält här: de följer med som de är sparade.
  const konfig = typ === "http" ? konfigUrForfragningar(forfragningar).konfig : konfigUrMcp(mcp);
  const kontext = kontextvarden.length ? kontextvarden : KONTEXTNAMN;

  const andrat = <T,>(satt: (v: T) => void) => (v: T) => {
    setRord(true);
    satt(v);
  };

  function provaKonfig(): boolean {
    if (typ === "http") {
      const ut = provaForfragningar(forfragningar, allaNamn, handelser, kontext);
      setForfraganfel(ut.per);
      setForfraganAllmant(ut.allmant);
      const forsta = ut.per.findIndex((f) => Object.keys(f).length > 0);
      if (forsta >= 0) setOppenForfragan(forsta);
      return forsta < 0 && !ut.allmant;
    }
    const f = provaMcp(mcp);
    setFaltfel(f);
    return Object.keys(f).length === 0;
  }

  /** Klartextnycklarna flyttas till nycklarna: värdet till ett lösenordsfält, rubriken får `{{hemlighet.namn}}`. */
  function flytta(lista?: Forfraganutkast[]) {
    // Upptagna är de sparade och de ifyllda; ett tomt fält (mallens `token`) får ta emot värdet.
    const ifyllda = Object.entries(nycklar).filter(([, v]) => typeof v === "string" && v !== "").map(([n]) => n);
    const ut = flyttaKlartextnycklar(lista ?? forfragningar, [...sparade, ...ifyllda]);
    setRord(true);
    setForfragningar(ut.forfragningar);
    setNycklar((x) => ({ ...x, ...ut.nycklar }));
    setNyckelfel({});
  }

  function validera(steg: number): boolean {
    if (steg === STEG_SYSTEM) {
      const f = provaSystemet({ namn, beskrivning }, andraNamn);
      setFaltfel(f);
      return Object.keys(f).length === 0;
    }
    if (steg === STEG_KONFIG) return provaKonfig();
    return true;
  }

  async function spara(klartextGodkand = klartextJa) {
    if (skal) return;
    if (!validera(STEG_SYSTEM)) {
      setAktivt(STEG_SYSTEM);
      return;
    }
    if (!provaKonfig()) {
      setAktivt(STEG_KONFIG);
      return;
    }
    if (typ === "http" && !klartextGodkand && klartextnycklar(forfragningar).length > 0) {
      setFragaKlartext(true);
      return;
    }
    const saknas = saknadeHemligheter(typ, konfig, efter);
    if (saknas.length > 0) {
      const tasBort = saknas.filter((n) => sparade.includes(n) && nycklar[n] === null);
      setNyckelfel(
        Object.fromEntries(
          saknas.map((n) => [
            n,
            tasBort.includes(n)
              ? { sv: `Konfigurationen använder {{hemlighet.${n}}}. Ångra borttagningen, eller ta bort platshållaren ur konfigurationen.`, en: `The configuration uses {{hemlighet.${n}}}. Undo the removal, or remove the placeholder from the configuration.` }
              : { sv: `Konfigurationen använder {{hemlighet.${n}}}. Fyll i nyckeln.`, en: `The configuration uses {{hemlighet.${n}}}. Fill in the key.` }
          ])
        )
      );
      const namnlista = saknas.map((n) => `{{hemlighet.${n}}}`).join(", ");
      setAllmant({
        sv: `Konfigurationen använder ${namnlista}, som saknas när du sparar. Fyll i nyckeln eller ångra borttagningen, eller ta bort platshållaren ur konfigurationen.`,
        en: `The configuration uses ${namnlista}, which is missing when you save. Fill in the key or undo the removal, or remove the placeholder from the configuration.`
      });
      setAktivt(STEG_NYCKLAR);
      // En nyckel som saknas och inte står som rad läggs till, så att fältet finns.
      setNycklar((x) => ({ ...Object.fromEntries(saknas.filter((n) => !(n in x)).map((n) => [n, ""])), ...x }));
      return;
    }
    setNyckelfel({});
    setSparar(true);
    setAllmant(null);
    try {
      let ut: Integration;
      if (befintlig) {
        const andringar = Object.fromEntries(Object.entries(nycklar).filter(([, v]) => v === null || (typeof v === "string" && v !== "")));
        ut = await integrationsanrop.andra(befintlig.id, {
          namn: namn.trim(),
          beskrivning: beskrivning.trim(),
          konfig,
          ...(Object.keys(andringar).length > 0 ? { hemligheter: andringar } : {})
        });
      } else {
        ut = await integrationsanrop.skapa({
          typ,
          namn: namn.trim(),
          beskrivning: beskrivning.trim(),
          konfig,
          hemligheter: Object.fromEntries(Object.entries(nycklar).filter(([, v]) => typeof v === "string" && v !== ""))
        });
      }
      setNycklar({});
      setRord(false);
      sparad(ut, !befintlig);
    } catch (orsak) {
      const f = felText(orsak, integrationsfel);
      if (orsak instanceof CrmFel && orsak.status === 409 && /redan en integration/.test(orsak.text.sv)) {
        setFaltfel({ namn: f });
        setAktivt(STEG_SYSTEM);
      } else {
        setAllmant(f);
      }
    } finally {
      setSparar(false);
    }
  }

  // Nycklarna i steget: MCP-serverns auth, och de konfigurationen använder (`{{hemlighet.x}}`).
  const anvanda = platshallareI(typ === "http" ? konfig.requests : konfig.headers)
    .filter((n) => n.startsWith("hemlighet."))
    .map((n) => n.slice("hemlighet.".length));
  const rader: Nyckelrad[] =
    typ === "mcp"
      ? [
          {
            namn: "auth",
            etikett: { sv: "Auth-hemlighet", en: "Auth secret" },
            hjalp: { sv: `Hela värdet i rubriken ${mcp.authRubrik.trim() || "Authorization"}, till exempel Bearer och nyckeln. Tomt om servern är öppen.`, en: `The whole value of the header ${mcp.authRubrik.trim() || "Authorization"}, for example Bearer and the key. Empty if the server is open.` }
          },
          ...anvanda.filter((n) => n !== "auth").map((n) => ({ namn: n, etikett: { sv: n, en: n }, hjalp: { sv: `Används som {{hemlighet.${n}}}.`, en: `Used as {{hemlighet.${n}}}.` } }))
        ]
      : anvanda.map((n) => ({ namn: n, etikett: { sv: n, en: n }, hjalp: { sv: `Används som {{hemlighet.${n}}}.`, en: `Used as {{hemlighet.${n}}}.` } }));

  const titel = befintlig ? text({ sv: `Ändra ${befintlig.namn}`, en: `Edit ${befintlig.namn}` }) : text({ sv: "Lägg till ett system", en: "Add a system" });
  const fel = (nyckel: string) => (faltfel[nyckel] ? { type: "error" as const, message: text(faltfel[nyckel]) } : undefined);

  const klartext = typ === "http" ? klartextnycklar(forfragningar) : [];
  const klartextRubriker = [...new Set(klartext.map((k) => k.namn))].join(", ");

  return (
    <>
      <Stegguide
        oppen={oppen}
        titel={titel}
        undertitel={text({
          sv: "Supportagenten får systemet som verktyg när ett ärende behöver uppgifter som inte står i kunskapsbasen.",
          en: "The support agent gets the system as a tool when a case needs details that are not in the knowledge base."
        })}
        steg={[text({ sv: "System", en: "System" }), typ === "http" ? text({ sv: "Förfrågningar", en: "Requests" }) : text({ sv: "Servern", en: "Server" }), text({ sv: "Nycklar", en: "Keys" })]}
        aktivt={aktivt}
        onSteg={(i) => {
          setAllmant(null);
          setAktivt(i);
        }}
        validera={validera}
        upptagen={sparar}
        andrad={rord}
        stang={() => {
          setNycklar({});
          stang();
        }}
        handling={
          aktivt === STEG_NYCKLAR
            ? {
                label: sparar ? text({ sv: "Sparar …", en: "Saving …" }) : befintlig ? text({ sv: "Spara ändringarna", en: "Save the changes" }) : text({ sv: "Lägg till systemet", en: "Add the system" }),
                icon: <Icon icon={Save} size="sm" />,
                onClick: () => void spara(),
                isLoading: sparar,
                isDisabled: skal != null,
                tooltip: skal ?? undefined
              }
            : undefined
        }
      >
        {aktivt === STEG_SYSTEM ? (
          <div className="flex flex-col gap-4">
            <Stegrubrik rubrik={befintlig ? text({ sv: "Systemet", en: "The system" }) : text({ sv: "Vilket slags system?", en: "What kind of system?" })} />
            {!befintlig ? (
              <RadioList
                label={text({ sv: "Typ", en: "Type" })}
                isLabelHidden
                value={typ}
                onChange={andrat((v: string) => {
                  setTyp(v as Integrationstyp);
                  setNycklar(v === "http" ? { token: "" } : {});
                  setFaltfel({});
                })}
                size="sm"
              >
                <RadioListItem value="http" label={text({ sv: "HTTP-anrop", en: "HTTP calls" })} description={text({ sv: "Anrop mot ert API, till exempel orderstatus eller kontot. Samma format som Ebbots http_request.", en: "Calls to your API, for example order status or the account. The same format as Ebbot's http_request." })} />
                <RadioListItem value="mcp" label={text({ sv: "MCP-server", en: "MCP server" })} description={text({ sv: "En fjärrserver som erbjuder verktyg, till exempel ert CRM.", en: "A remote server that offers tools, for example your CRM." })} />
              </RadioList>
            ) : (
              <Text type="supporting" color="secondary">
                {typ === "http" ? text({ sv: "HTTP-anrop. Typen går inte att ändra.", en: "HTTP calls. The type cannot be changed." }) : text({ sv: "MCP-server. Typen går inte att ändra.", en: "MCP server. The type cannot be changed." })}
              </Text>
            )}
            <TextInput
              label={text({ sv: "Namn", en: "Name" })}
              value={namn}
              onChange={andrat((v: string) => {
                setNamn(v);
                if (faltfel.namn)
                  setFaltfel((x) => {
                    const kvar = { ...x };
                    delete kvar.namn;
                    return kvar;
                  });
              })}
              isRequired
              placeholder={typ === "http" ? text({ sv: "Webbutiken", en: "Web shop" }) : text({ sv: "CRM", en: "CRM" })}
              width="100%"
              status={fel("namn")}
            />
            <TextInput
              label={text({ sv: "Beskrivning", en: "Description" })}
              description={text({ sv: `Valfritt, högst ${GRANSER.beskrivning} tecken.`, en: `Optional, at most ${GRANSER.beskrivning} characters.` })}
              value={beskrivning}
              onChange={andrat((v: string) => setBeskrivning(v))}
              placeholder={text({ sv: "Ordrar och leveranser", en: "Orders and deliveries" })}
              width="100%"
              status={fel("beskrivning")}
            />
          </div>
        ) : null}

        {aktivt === STEG_KONFIG && typ === "http" ? (
          <div className="flex flex-col gap-4">
            <Stegrubrik
              rubrik={text({ sv: "Förfrågningarna", en: "The requests" })}
              rad={text({ sv: "Varje förfrågan blir ett verktyg agenten kan använda, eller anropas av Snajp vid en händelse.", en: "Each request becomes a tool the agent can use, or is called by Snajp at an event." })}
            />
            <Forfragningar
              lista={forfragningar}
              satt={andrat((v: Forfraganutkast[]) => setForfragningar(v))}
              fel={forfraganfel}
              allmant={forfraganAllmant}
              handelser={handelser}
              kontextvarden={kontext}
              hemlighetsnamn={allaNamn}
              oppen={oppenForfragan}
              setOppen={setOppenForfragan}
              flytta={flytta}
              avstangd={skal}
            />
          </div>
        ) : null}

        {aktivt === STEG_KONFIG && typ === "mcp" ? (
          <div className="flex flex-col gap-4">
            <Stegrubrik rubrik={text({ sv: "Servern", en: "The server" })} rad={text({ sv: "Bara fjärrservrar över https.", en: "Only remote servers over https." })} />
            <TextInput
              type="url"
              label={text({ sv: "Serverns adress", en: "Server address" })}
              value={mcp.url}
              onChange={andrat((v: string) => setMcp((m) => ({ ...m, url: v })))}
              isRequired
              hasSpellCheck={false}
              autoCapitalize="off"
              placeholder="https://mcp.exempel.test/mcp"
              width="100%"
              status={fel("url")}
            />
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Selector
                label={text({ sv: "Transport", en: "Transport" })}
                value={mcp.transport}
                onChange={andrat((v: string | null) => v && setMcp((m) => ({ ...m, transport: v === "sse" ? "sse" : "streamable_http" })))}
                options={[
                  { value: "streamable_http", label: text({ sv: "Streamable HTTP (standard)", en: "Streamable HTTP (default)" }) },
                  { value: "sse", label: text({ sv: "SSE (äldre servrar)", en: "SSE (older servers)" }) }
                ]}
                width="100%"
              />
              <TextInput
                label={text({ sv: "Rubriken för nyckeln", en: "Header for the key" })}
                value={mcp.authRubrik}
                onChange={andrat((v: string) => setMcp((m) => ({ ...m, authRubrik: v })))}
                hasSpellCheck={false}
                width="100%"
                status={fel("authRubrik")}
              />
            </div>
            <TextInput
              label={text({ sv: "Tillåtna verktyg", en: "Allowed tools" })}
              description={text({ sv: "Kommaseparerade. Tomt: alla som servern inte själv märker som destruktiva.", en: "Comma separated. Empty: all that the server does not itself mark as destructive." })}
              value={mcp.tillatna}
              onChange={andrat((v: string) => setMcp((m) => ({ ...m, tillatna: v })))}
              hasSpellCheck={false}
              width="100%"
              status={fel("tillatna")}
            />
            <TextInput
              label={text({ sv: "Verktyg som ändrar data", en: "Tools that change data" })}
              description={text({
                sv: "Högst ett anrop per ärende, och i testchatten simuleras de. Verktyg som servern märker som ändrande räknas in automatiskt.",
                en: "At most one call per case, and in the test chat they are simulated. Tools the server marks as changing are counted automatically."
              })}
              value={mcp.skrivande}
              onChange={andrat((v: string) => setMcp((m) => ({ ...m, skrivande: v })))}
              hasSpellCheck={false}
              placeholder={text({ sv: "avboka_order, uppdatera_adress", en: "cancel_order, update_address" })}
              width="100%"
              status={fel("skrivande")}
            />
          </div>
        ) : null}

        {aktivt === STEG_NYCKLAR ? (
          <div className="flex flex-col gap-4">
            <Stegrubrik
              rubrik={text({ sv: "Nycklarna", en: "The keys" })}
              rad={text({ sv: "De sparas krypterade, sätts in av Snajp och visas aldrig, varken för agenten eller för er.", en: "They are stored encrypted, inserted by Snajp and never shown, neither to the agent nor to you." })}
            />
            <Nycklar
              rader={rader}
              sparade={sparade}
              andringar={nycklar}
              onAndra={andrat((v: Record<string, string | null>) => {
                setNycklar(v);
                setNyckelfel({});
                setAllmant(null);
              })}
              friaNamn={typ === "http"}
              fel={nyckelfel}
              avstangd={skal}
            />
            {allmant ? <Banner status="error" container="card" title={text({ sv: "Systemet sparades inte", en: "The system was not saved" })} description={text(allmant)} /> : null}
            <p role="status" className="sr-only">
              {allmant ? text({ sv: `Systemet sparades inte. ${allmant.sv}`, en: `The system was not saved. ${allmant.en}` }) : ""}
            </p>
          </div>
        ) : null}
      </Stegguide>
      <AlertDialog
        isOpen={fragaKlartext}
        onOpenChange={(o) => {
          if (o || !fragaKlartext) return;
          // Tillbaka: till rubriken med nyckeln, där varningen och flytten står.
          setFragaKlartext(false);
          if (klartext[0]) {
            setOppenForfragan(klartext[0].forfragan);
            setAktivt(STEG_KONFIG);
          }
        }}
        title={text({ sv: "Spara en nyckel i klartext?", en: "Save a key in plain text?" })}
        description={text({
          sv: `Rubriken ${klartextRubriker} bär ett värde utan {{hemlighet.namn}}. Det sparas i konfigurationen och syns för alla som kan öppna inställningarna. Flyttar du det till nycklarna sparas det krypterat och visas aldrig.`,
          en: `The header ${klartextRubriker} has a value without {{hemlighet.name}}. It is saved in the configuration and visible to anyone who can open the settings. If you move it to the keys it is stored encrypted and never shown.`
        })}
        actionLabel={text({ sv: "Spara i klartext ändå", en: "Save in plain text anyway" })}
        actionVariant="destructive"
        cancelLabel={text({ sv: "Tillbaka till rubriken", en: "Back to the header" })}
        onAction={() => {
          setFragaKlartext(false);
          setKlartextJa(true);
          void spara(true);
        }}
      />
    </>
  );
}
