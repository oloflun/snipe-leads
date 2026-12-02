"use client";

import { useEffect, useState } from "react";
import { Link2, PlugZap } from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { RadioList, RadioListItem } from "@astryxdesign/core/RadioList";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Kopierbar } from "@/components/crm/app/kit";
import { Stegguide } from "@/components/crm/app/Stegguide";
import { Stegrubrik } from "@/components/crm/app/Importguide";
import { Nycklar } from "@/components/crm/app/installningar/Nycklar";
import { useOsparat } from "@/components/crm/app/installningar/Osparat";
import { Provrad, type useSenasteProv } from "@/components/crm/app/installningar/Provutfall";
import { CrmFel } from "@/lib/crm/api";
import {
  KANALER,
  NAMN_MAX,
  externId,
  hemlighet,
  instruktion,
  kanalfel,
  kanalnamn,
  kravFor,
  nyKropp,
  provaUtkast,
  provbesked,
  type Anslutning,
  type Kanalfaltfel,
  type Kanalkrav,
  type Kanalnamn
} from "@/lib/crm/kanaler";
import { felText, kanalanrop } from "@/lib/crm/kopplingar";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Anslut kanal (steg 5.4, SU-105) i `Stegguide`: Kanal, Uppgifter (kanalens
 * instruktion steg för steg och anslutningens id), Nycklar (Anslut), och sedan
 * webhookadressen att klistra in hos kanalen och provet. Facit för beteendet:
 * portalens Kanaler.tsx (`NyAnslutning`), där webhookadressen visas direkt efter
 * att anslutningen sparats.
 *
 * Nycklarna står i lösenordsfält, finns bara i guidens minne, töms när
 * anslutningen sparats och när guiden stängs, och visas aldrig igen. Serverns fel
 * (409 dubblett, 422 okänd inställning, 503 utan krypteringsnyckel) står i en
 * felruta i nyckelsteget och sägs upp i en statusregion.
 *
 * Det som fyllts i men inte anslutits rapporteras till sidans skydd
 * (`useOsparat`), och Avbryt, Escape och krysset frågar först (`Stegguide`,
 * `andrad`). Valet av kanal ensamt räknas inte: inget skrivet går förlorat.
 */

const STEG_KANAL = 0;
const STEG_UPPGIFTER = 1;
const STEG_NYCKLAR = 2;
const STEG_KLART = 3;

const BESKRIVNING: Record<Kanalnamn, Localized> = {
  whatsapp: { sv: "Ett nummer i WhatsApp Business via Meta.", en: "A number in WhatsApp Business through Meta." },
  messenger: { sv: "En Facebook-sida via Meta.", en: "A Facebook page through Meta." },
  slack: { sv: "En app i er Slack-arbetsyta.", en: "An app in your Slack workspace." },
  teams: { sv: "En bot i Azure Bot med kanalen Teams.", en: "A bot in Azure Bot with the Teams channel." }
};

export function AnslutKanal({
  oppen,
  stang,
  forsta,
  kanaler,
  far,
  skal,
  prov,
  ansluten
}: Readonly<{
  oppen: boolean;
  stang: () => void;
  /** Ingen kanal är ansluten än: guiden heter då Anslut er första kanal. */
  forsta: boolean;
  kanaler: Record<string, Kanalkrav>;
  far: { skriva: boolean; prova: boolean };
  skal: string | null;
  prov: ReturnType<typeof useSenasteProv>;
  ansluten: (a: Anslutning) => void;
}>) {
  const { text } = useLocale();
  const [aktivt, setAktivt] = useState(STEG_KANAL);
  const [kanal, setKanal] = useState<Kanalnamn>("whatsapp");
  const [namn, setNamn] = useState("");
  const [externIdVarde, setExternId] = useState("");
  const [entraTenant, setEntraTenant] = useState("");
  const [nycklar, setNycklar] = useState<Record<string, string | null>>({});
  const [faltfel, setFaltfel] = useState<Kanalfaltfel>({});
  const [allmantFel, setAllmantFel] = useState<Localized | null>(null);
  const [sparar, setSparar] = useState(false);
  const [ny, setNy] = useState<Anslutning | null>(null);

  // Ny guide varje gång den öppnas; nycklarna lämnar minnet när den stängs.
  useEffect(() => {
    if (oppen) {
      setAktivt(STEG_KANAL);
      setKanal("whatsapp");
      setNamn("");
      setExternId("");
      setEntraTenant("");
      setFaltfel({});
      setAllmantFel(null);
      setNy(null);
    }
    setNycklar({});
  }, [oppen]);

  const ifyllt =
    aktivt !== STEG_KLART &&
    (namn.trim() !== "" || externIdVarde.trim() !== "" || entraTenant.trim() !== "" || Object.values(nycklar).some((v) => typeof v === "string" && v !== ""));
  useOsparat("kanal-anslut", { sv: "den nya kanalen", en: "the new channel" }, oppen && ifyllt);

  const krav = kravFor(kanal, kanaler);
  const k = kanalnamn(kanal);
  const utkast = () => ({
    kanal,
    namn,
    externId: externIdVarde,
    entraTenant,
    hemligheter: Object.fromEntries(Object.entries(nycklar).filter(([, v]) => typeof v === "string")) as Record<string, string>
  });

  function validera(steg: number): boolean {
    if (steg === STEG_KANAL) {
      const f = provaUtkast(utkast(), krav, "uppgifter");
      setFaltfel(f.namn ? { namn: f.namn } : {});
      return !f.namn;
    }
    if (steg === STEG_UPPGIFTER) {
      const f = provaUtkast(utkast(), krav, "uppgifter");
      setFaltfel(f);
      return Object.keys(f).length === 0;
    }
    return true;
  }

  async function anslut() {
    if (!far.skriva) return;
    const f = provaUtkast(utkast(), krav, "alla");
    setFaltfel(f);
    if (f.namn || f.externId || f.entraTenant) {
      setAktivt(f.namn ? STEG_KANAL : STEG_UPPGIFTER);
      return;
    }
    if (Object.keys(f).length > 0) return;
    setSparar(true);
    setAllmantFel(null);
    try {
      const a = await kanalanrop.skapa(nyKropp(utkast()));
      setNycklar({});
      setNy(a);
      setAktivt(STEG_KLART);
      ansluten(a);
    } catch (orsak) {
      // 409: kanalen med det id:t är redan ansluten (här eller hos en annan kund). Det hör till id:t.
      if (orsak instanceof CrmFel && orsak.status === 409 && !orsak.kod) {
        setFaltfel({ externId: felText(orsak, kanalfel) });
        setAktivt(STEG_UPPGIFTER);
      } else {
        setAllmantFel(felText(orsak, kanalfel));
      }
    } finally {
      setSparar(false);
    }
  }

  async function prova() {
    if (!ny || !far.prova) return;
    prov.borja(ny.id);
    try {
      const ut = provbesked(await kanalanrop.prova(ny.id));
      prov.klart(ny.id, { ok: ut.ok, text: ut.text, tid: new Date().toISOString() });
    } catch (orsak) {
      prov.klart(ny.id, { ok: false, text: felText(orsak, kanalfel), tid: new Date().toISOString() });
    }
  }

  const titel = forsta ? text({ sv: "Anslut er första kanal", en: "Connect your first channel" }) : text({ sv: "Anslut en kanal", en: "Connect a channel" });
  const provlage = ny ? prov.lage[ny.id] : undefined;
  const rensa = (nyckel: string) =>
    setFaltfel((x) => {
      if (!x[nyckel]) return x;
      const kvar = { ...x };
      delete kvar[nyckel];
      return kvar;
    });
  const fel = (nyckel: string) => (faltfel[nyckel] ? { type: "error" as const, message: text(faltfel[nyckel]) } : undefined);

  return (
    <Stegguide
      oppen={oppen}
      titel={titel}
      undertitel={text({ sv: "Supportagenten svarar kunderna i kanalen, med samma kunskapsbas och regler som i chatten.", en: "The support agent answers customers in the channel, with the same knowledge base and rules as in the chat." })}
      steg={[text({ sv: "Kanal", en: "Channel" }), text({ sv: "Uppgifter", en: "Details" }), text({ sv: "Nycklar", en: "Keys" })]}
      aktivt={aktivt}
      onSteg={(i) => {
        setAllmantFel(null);
        setAktivt(i);
      }}
      validera={validera}
      sista={aktivt === STEG_KLART}
      upptagen={sparar}
      andrad={ifyllt}
      stang={() => {
        setNycklar({});
        stang();
      }}
      handling={
        aktivt === STEG_NYCKLAR
          ? {
              label: sparar ? text({ sv: "Ansluter …", en: "Connecting …" }) : text({ sv: `Anslut ${k.sv}`, en: `Connect ${k.en}` }),
              icon: <Icon icon={Link2} size="sm" />,
              onClick: () => void anslut(),
              isLoading: sparar,
              isDisabled: !far.skriva,
              tooltip: skal ?? undefined
            }
          : undefined
      }
    >
      {aktivt === STEG_KANAL ? (
        <div className="flex flex-col gap-4">
          <Stegrubrik rubrik={text({ sv: "Var ska agenten svara?", en: "Where should the agent answer?" })} />
          <RadioList
            label={text({ sv: "Kanal", en: "Channel" })}
            isLabelHidden
            value={kanal}
            onChange={(v) => {
              setKanal(v as Kanalnamn);
              setNycklar({});
              setFaltfel({});
            }}
            size="sm"
          >
            {KANALER.map((x) => (
              <RadioListItem key={x} value={x} label={text(kanalnamn(x))} description={text(BESKRIVNING[x])} />
            ))}
          </RadioList>
          <TextInput
            label={text({ sv: "Namn", en: "Name" })}
            description={text({ sv: "Valfritt. Skiljer anslutningarna åt i listan.", en: "Optional. Tells the connections apart in the list." })}
            value={namn}
            onChange={(v) => {
              setNamn(v);
              rensa("namn");
            }}
            placeholder={text({ sv: "Kundtjänst", en: "Customer service" })}
            width="100%"
            status={fel("namn")}
          />
          <Text type="supporting" color="secondary">
            {text({ sv: `Högst ${NAMN_MAX} tecken.`, en: `At most ${NAMN_MAX} characters.` })}
          </Text>
        </div>
      ) : null}

      {aktivt === STEG_UPPGIFTER ? (
        <div className="flex flex-col gap-4">
          <Stegrubrik rubrik={text({ sv: `Så kopplar ni ${k.sv}`, en: `How to connect ${k.en}` })} rad={text({ sv: "Gör det här hos kanalen, och fyll i id:t nedan.", en: "Do this at the channel, and fill in the id below." })} />
          <div className="crm-kallkort rounded-[12px] px-3.5 py-3">
            <ol className="flex list-decimal flex-col gap-1 pl-5 text-[0.875rem] leading-6 text-ink">
              {instruktion(kanal).map((s) => (
                <li key={s.sv}>{text(s)}</li>
              ))}
              <li>{text({ sv: "Spara här först. Webhookadressen visas direkt efteråt.", en: "Save here first. The webhook address shows right after." })}</li>
            </ol>
          </div>
          <TextInput
            label={text(externId(kanal).etikett)}
            description={text(externId(kanal).hjalp)}
            value={externIdVarde}
            onChange={(v) => {
              setExternId(v);
              rensa("externId");
            }}
            isRequired
            hasSpellCheck={false}
            autoCapitalize="off"
            width="100%"
            status={fel("externId")}
          />
          {kanal === "teams" ? (
            <TextInput
              label={text({ sv: "Entra-tenantens id", en: "Entra tenant id" })}
              description={text({ sv: "För en single-tenant-bot. Lämna tomt för en äldre multi-tenant-bot.", en: "For a single-tenant bot. Leave empty for an older multi-tenant bot." })}
              value={entraTenant}
              onChange={(v) => {
                setEntraTenant(v);
                rensa("entraTenant");
              }}
              hasSpellCheck={false}
              autoCapitalize="off"
              width="100%"
              status={fel("entraTenant")}
            />
          ) : null}
        </div>
      ) : null}

      {aktivt === STEG_NYCKLAR ? (
        <div className="flex flex-col gap-4">
          <Stegrubrik
            rubrik={text({ sv: `Nycklarna från ${k.sv}`, en: `The keys from ${k.en}` })}
            rad={text({ sv: "De sparas krypterade och visas aldrig igen, inte heller för er.", en: "They are stored encrypted and never shown again, not even to you." })}
          />
          <Nycklar
            rader={krav.map((n) => ({ namn: n, ...hemlighet(kanal, n) }))}
            sparade={[]}
            andringar={nycklar}
            onAndra={(v) => {
              setNycklar(v);
              setFaltfel((f) => Object.fromEntries(Object.entries(f).filter(([nyckel]) => !nyckel.startsWith("hemlighet."))));
            }}
            taBortTillaten={false}
            fel={Object.fromEntries(Object.entries(faltfel).filter(([n]) => n.startsWith("hemlighet.")).map(([n, v]) => [n.slice("hemlighet.".length), v]))}
            avstangd={far.skriva ? null : skal}
          />
          {allmantFel ? <Banner status="error" container="card" title={text({ sv: "Kanalen anslöts inte", en: "The channel was not connected" })} description={text(allmantFel)} /> : null}
          <p role="status" className="sr-only">
            {allmantFel ? text({ sv: `Kanalen anslöts inte. ${allmantFel.sv}`, en: `The channel was not connected. ${allmantFel.en}` }) : ""}
          </p>
        </div>
      ) : null}

      {aktivt === STEG_KLART && ny ? (
        <div className="flex flex-col gap-4">
          <Stegrubrik rubrik={text({ sv: `${k.sv} är ansluten`, en: `${k.en} is connected` })} rad={ny.namn || ny.extern_id} />
          {ny.webhook_url ? (
            <div className="flex flex-col gap-1.5">
              <span className="text-[0.875rem] font-semibold text-ink">{text({ sv: "Webhookadressen", en: "The webhook address" })}</span>
              <span className="[&_code]:whitespace-normal [&_code]:break-all [&_code]:[overflow:visible]"><Kopierbar varde={ny.webhook_url} label={text({ sv: "Kopiera webhookadressen", en: "Copy the webhook address" })} /></span>
              <Text type="supporting" color="secondary">
                {text({
                  sv: `Klistra in den hos ${k.sv} enligt instruktionen, och prova sedan anslutningen. Adressen är inte hemlig, men den bär er och anslutningens id.`,
                  en: `Paste it at ${k.en} as the instructions say, then test the connection. The address is not secret, but it carries your id and the connection's.`
                })}
              </Text>
            </div>
          ) : (
            <Text type="supporting" color="secondary">
              {text({
                sv: "Webhookadressen är inte klar än: miljön saknar en publik adress. Anslutningen är sparad och får sin adress så fort den finns.",
                en: "The webhook address is not ready yet: the environment has no public address. The connection is saved and gets its address as soon as it exists."
              })}
            </Text>
          )}
          <div className="flex flex-wrap items-center gap-3">
            <Button
              variant="secondary"
              size="sm"
              label={text({ sv: "Prova anslutningen", en: "Test the connection" })}
              icon={<Icon icon={PlugZap} size="sm" />}
              isLoading={provlage?.pagar === true}
              isDisabled={!far.prova}
              tooltip={skal ?? undefined}
              onClick={() => void prova()}
            />
            <div role="status" className="min-w-0 flex-1">
              {provlage?.pagar || provlage?.prov ? <Provrad pagar={provlage?.pagar === true} prov={provlage?.prov ?? null} /> : null}
            </div>
          </div>
        </div>
      ) : null}
    </Stegguide>
  );
}
