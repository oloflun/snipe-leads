"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CalendarClock, FileText, Globe, KeyRound, ListChecks, Pencil, Play, Plug, Power, Radio, Shapes, Trash2, type LucideIcon } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Drawer, DrawerHeader } from "@astryxdesign/core/Drawer";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { MetadataList, MetadataListItem } from "@astryxdesign/core/MetadataList";
import { Selector } from "@astryxdesign/core/Selector";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { HStack } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Objektikon, useSmal } from "@/components/crm/app/kit";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { Provrad, type Prov } from "@/components/crm/app/installningar/Provutfall";
import { HANDELSENAMN } from "@/components/crm/app/installningar/integrationer/Forfragningar";
import { CrmFel } from "@/lib/crm/api";
import {
  argumentUrFalt,
  exempelvarden,
  integrationsfel,
  kontextFor,
  provutfall,
  skrivvagran,
  type Faltfel,
  type Integration,
  type Provsvar,
  type Verktyg
} from "@/lib/crm/integrationer";
import { felText, integrationsanrop } from "@/lib/crm/kopplingar";
import { statusklass } from "@/lib/crm/provutfall";
import { useLocale, type Localized } from "@/lib/i18n";

const ETIKETT_BRED = { position: "start" as const, width: 150 };
const ETIKETT_SMAL = { position: "start" as const, width: 128 };
/** MCP: provet utan verktyg frågar bara om servern svarar (`ansluten`). */
const BARA_ANSLUTNINGEN = "__anslutningen";

/**
 * Ett system (steg 5.4, `?integration=<id>`, IN-164, IN-165, SU-213): uppgiftens
 * panelform, en Drawer från höger på 520 px. Gruppen System, nycklarnas namn
 * (aldrig ett värde), Det agenten ser (`GET /verktyg`: verktygen med om de ändrar
 * data, är bundna till en händelse eller dolda för agenten; för en MCP-server
 * frågas servern live, 502 när den inte svarar), och Prova på riktigt.
 *
 * Provet gör ett RIKTIGT anrop mot kundens system (`POST /prova`). Ett verktyg som
 * ändrar data provas först efter en bekräftelse som säger det, och skickar då
 * `tillat_skrivning: true`; svarar backenden ändå 409 (servern räknar verktyget
 * som skrivande) visas samma bekräftelse. Svaret visas som agenten får det, med
 * hemligheterna tvättade av backenden. Svaret och provets besked (som för en
 * MCP-server bär verktygets egen feltext) finns bara i panelens minne medan den
 * står öppen; till raden och webbläsaren går bara lyckat eller inte, tiden och
 * statusklassen (Provutfall.tsx). Besluten står i foten: Ändra, Stäng av eller
 * Aktivera, Ta bort.
 *
 * Varje svar (verktygslistan, provet) vaktas mot systemet som står öppet NU: byter
 * man system innan ett långsamt svar kommit, hamnar det inte i fel panel.
 */
export function IntegrationPanel({
  integration,
  kontextvarden,
  far,
  skal,
  prov,
  vaxlar,
  stang,
  provat,
  provBorjar,
  finnsInte,
  andra,
  vaxla,
  taBort
}: Readonly<{
  integration: Integration | null;
  kontextvarden: string[];
  far: { skriva: boolean; prova: boolean; fragaServern: boolean };
  skal: string | null;
  prov: { pagar: boolean; prov: Prov | null };
  vaxlar: boolean;
  stang: () => void;
  provat: (id: string, p: Prov | null) => void;
  provBorjar: (id: string) => void;
  /** Backenden svarade 404: systemet finns inte längre. */
  finnsInte: (i: Integration) => void;
  andra: (i: Integration) => void;
  vaxla: (i: Integration) => void;
  taBort: (i: Integration) => void;
}>) {
  const { text } = useLocale();
  const smal = useSmal();
  const ETIKETT = smal ? ETIKETT_SMAL : ETIKETT_BRED;
  const i = integration;
  const [verktyg, setVerktyg] = useState<Verktyg[] | null>(null);
  const [verktygsfel, setVerktygsfel] = useState<Localized | null>(null);
  const [valt, setValt] = useState("");
  const [falt, setFalt] = useState<Record<string, string>>({});
  const [kontext, setKontext] = useState<Record<string, string>>({});
  const [argfel, setArgfel] = useState<Faltfel>({});
  /** Provets svar och besked, bara i panelens minne. `id` är systemet det hör till. */
  const [svar, setSvar] = useState<{ id: string; ut: ReturnType<typeof provutfall>; text: Localized; latens: number | null; tid: string } | null>(null);
  const [bekrafta, setBekrafta] = useState(false);
  /** Systemet som står öppet just nu, för att vakta svar som kommer sent. */
  const oppetId = useRef<string | null>(i?.id ?? null);
  oppetId.current = i?.id ?? null;

  const lasVerktyg = useCallback(async (x: Integration) => {
    setVerktyg(null);
    setVerktygsfel(null);
    try {
      const data = await integrationsanrop.verktyg(x.id);
      if (oppetId.current !== x.id) return;
      const lista = data?.verktyg ?? [];
      setVerktyg(lista);
      const forsta = lista[0];
      setValt(forsta ? forsta.namn : x.typ === "mcp" ? BARA_ANSLUTNINGEN : "");
      setFalt(forsta ? exempelvarden(forsta.argument) : {});
    } catch (orsak) {
      if (oppetId.current !== x.id) return;
      if (orsak instanceof CrmFel && orsak.status === 404) {
        finnsInte(x);
        return;
      }
      setVerktyg([]);
      setValt(x.typ === "mcp" ? BARA_ANSLUTNINGEN : "");
      setVerktygsfel(felText(orsak, integrationsfel));
    }
  }, [finnsInte]);

  const nyckel = i ? `${i.id}:${i.updated_at ?? ""}` : "";
  useEffect(() => {
    setSvar(null);
    setArgfel({});
    setKontext({});
    setBekrafta(false);
    // Förra systemets verktyg och val får aldrig stå kvar medan det nya läses.
    setVerktyg(null);
    setValt("");
    setFalt({});
    if (!i) return;
    // Under ett kundbesök frågas inte kundens MCP-server: listan hade gått live mot kundens system.
    if (i.typ === "mcp" && !far.fragaServern) {
      setVerktyg([]);
      setValt(BARA_ANSLUTNINGEN);
      return;
    }
    void lasVerktyg(i);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nyckel, far.fragaServern]);

  const aktuellt = useMemo(() => verktyg?.find((v) => v.namn === valt) ?? null, [verktyg, valt]);
  const kontextnamn = i && aktuellt?.forfragan ? kontextFor(i, aktuellt.forfragan, kontextvarden) : [];

  async function kor(tillatSkrivning: boolean) {
    if (!i || !far.prova) return;
    const { argument, fel } = argumentUrFalt(aktuellt?.argument, falt);
    setArgfel(fel);
    if (Object.keys(fel).length > 0) return;
    if (aktuellt?.skrivande && !tillatSkrivning) {
      setBekrafta(true);
      return;
    }
    setBekrafta(false);
    setSvar(null);
    const id = i.id;
    provBorjar(id);
    const verktygsnamn = valt === BARA_ANSLUTNINGEN ? undefined : i.typ === "http" ? (aktuellt?.forfragan ?? aktuellt?.namn) : aktuellt?.namn;
    try {
      const data: Provsvar = await integrationsanrop.prova(id, {
        ...(verktygsnamn ? { verktyg: verktygsnamn } : {}),
        argument,
        kontext: Object.fromEntries(Object.entries(kontext).filter(([, v]) => v.trim() !== "")),
        tillat_skrivning: tillatSkrivning
      });
      const ut = provutfall(data);
      const tid = new Date().toISOString();
      const ok = ut.ton === "ok";
      // Till raden och webbläsaren: bara det fasta. Beskedet stannar i panelen.
      provat(id, { ok, tid, klass: statusklass(data.resultat?.status ?? data.logg?.status) });
      if (oppetId.current !== id) return;
      const vad = verktygsnamn ?? text({ sv: "Anslutningen", en: "The connection" });
      setSvar({ id, ut, text: { sv: `${vad}: ${ut.text.sv}`, en: `${vad}: ${ut.text.en}` }, latens: typeof data.logg?.latens_ms === "number" ? data.logg.latens_ms : null, tid });
    } catch (orsak) {
      if (orsak instanceof CrmFel && skrivvagran(orsak.status, orsak.text.sv)) {
        provat(id, null);
        if (oppetId.current === id) setBekrafta(true);
        return;
      }
      if (orsak instanceof CrmFel && orsak.status === 404) {
        provat(id, null);
        if (oppetId.current === id && i) finnsInte(i);
        return;
      }
      const tid = new Date().toISOString();
      provat(id, { ok: false, tid });
      if (oppetId.current !== id) return;
      const f = felText(orsak, integrationsfel);
      setSvar({ id, ut: { ton: "fel", text: f, data: null }, text: f, latens: null, tid });
    }
  }

  /** Provet i panelen: det egna beskedet medan panelen står öppen, annars det fasta från raden. */
  const visatProv = svar && i && svar.id === i.id ? { ok: svar.ut.ton === "ok", tid: svar.tid, text: svar.text } : prov.prov;

  const ikon = (x: LucideIcon) => <Icon icon={x} size="sm" color="inherit" />;
  const rad = (etikett: Localized, x: LucideIcon, innehall: React.ReactNode) => (
    <MetadataListItem label={text(etikett)} icon={ikon(x)}>
      {innehall ?? <span className="text-ink-muted">{text({ sv: "Saknas", en: "Missing" })}</span>}
    </MetadataListItem>
  );
  const antalForfragningar = i && Array.isArray(i.konfig.requests) ? i.konfig.requests.length : 0;
  const nycklar = Object.keys(i?.hemligheter ?? {});
  const mcpUrl = i?.typ === "mcp" && typeof i.konfig.url === "string" ? i.konfig.url : null;

  const verktygsval = [
    ...(i?.typ === "mcp" ? [{ value: BARA_ANSLUTNINGEN, label: text({ sv: "Bara anslutningen", en: "Only the connection" }) }] : []),
    ...(verktyg ?? []).map((v) => ({ value: v.namn, label: v.namn }))
  ];

  return (
    <Drawer isOpen={i != null} onOpenChange={(o) => !o && stang()} label={i?.namn ?? text({ sv: "Systemet", en: "The system" })} width={520} hasScrim={false}>
      <Layout
        header={
          <DrawerHeader
            hasDivider={false}
            startContent={<Objektikon ikon={Plug} ton="bla" storlek={32} />}
            title={<span className="crm-postnamn">{i?.namn}</span>}
            subtitle={
              i ? (
                <span className="mt-1 inline-flex flex-wrap items-center gap-2">
                  <Badge variant="neutral" label={i.typ === "http" ? text({ sv: "HTTP-anrop", en: "HTTP calls" }) : text({ sv: "MCP-server", en: "MCP server" })} />
                  <Badge variant={i.aktiv ? "green" : "neutral"} label={i.aktiv ? text({ sv: "Aktiv", en: "Active" }) : text({ sv: "Avstängd", en: "Turned off" })} />
                </span>
              ) : undefined
            }
            onOpenChange={(o) => !o && stang()}
          />
        }
        content={
          <LayoutContent padding={0}>
            <div data-autofocus tabIndex={-1} className="crm-autofokus">
              {i ? (
                <div className="crm-panelinnehall border-t border-ink/[0.08] px-5 pb-6 pt-5">
                  <div className="flex flex-col gap-6">
                    <MetadataList title={text({ sv: "System", en: "System" })} label={ETIKETT}>
                      {rad({ sv: "Typ", en: "Type" }, Shapes, <span className="text-ink2">{i.typ === "http" ? text({ sv: "HTTP-anrop", en: "HTTP calls" }) : text({ sv: "MCP-server", en: "MCP server" })}</span>)}
                      {rad({ sv: "Beskrivning", en: "Description" }, FileText, i.beskrivning ? <span className="break-words text-ink2">{i.beskrivning}</span> : <span className="text-ink-muted">{text({ sv: "Ingen beskrivning", en: "No description" })}</span>)}
                      {i.typ === "http"
                        ? rad(
                            { sv: "Förfrågningar", en: "Requests" },
                            ListChecks,
                            <span className="text-ink2">{antalForfragningar === 1 ? text({ sv: "1 förfrågan", en: "1 request" }) : text({ sv: `${antalForfragningar} förfrågningar`, en: `${antalForfragningar} requests` })}</span>
                          )
                        : rad({ sv: "Adress", en: "Address" }, Globe, mcpUrl ? <code className="crm-kod break-all">{mcpUrl}</code> : null)}
                      {i.typ === "mcp" ? rad({ sv: "Transport", en: "Transport" }, Radio, <span className="text-ink2">{i.konfig.transport === "sse" ? "SSE" : "Streamable HTTP"}</span>) : null}
                      {i.updated_at ? rad({ sv: "Ändrad", en: "Changed" }, CalendarClock, <Timestamp value={i.updated_at} format="relative" />) : null}
                    </MetadataList>

                    <section aria-labelledby="integration-nycklar" className="flex flex-col gap-2">
                      <h3 id="integration-nycklar" className="font-sans text-[0.875rem] font-semibold tracking-normal text-ink">
                        {text({ sv: "Nycklar", en: "Keys" })}
                      </h3>
                      {nycklar.length > 0 ? (
                        <ul className="flex flex-col">
                          {nycklar.map((n) => (
                            <li key={n} className="flex items-center justify-between gap-3 border-b border-ink/[0.06] py-2 last:border-b-0">
                              <span className="flex min-w-0 items-center gap-2">
                                <Icon icon={KeyRound} size="sm" color="secondary" />
                                <code className="crm-kod min-w-0 truncate">{`{{hemlighet.${n}}}`}</code>
                              </span>
                              <Badge variant="green" label={text({ sv: "Sparad", en: "Saved" })} />
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="text-[0.8125rem] text-ink-muted">{text({ sv: "Inga nycklar sparade.", en: "No keys saved." })}</p>
                      )}
                      <p className="text-[0.8125rem] leading-5 text-ink-muted">{text({ sv: "Nycklarna visas aldrig. Byt dem under Ändra.", en: "The keys are never shown. Replace them under Edit." })}</p>
                    </section>

                    <section aria-labelledby="integration-verktyg" className="flex flex-col gap-2">
                      <h3 id="integration-verktyg" className="font-sans text-[0.875rem] font-semibold tracking-normal text-ink">
                        {text({ sv: "Det agenten ser", en: "What the agent sees" })}
                      </h3>
                      {i.typ === "mcp" && !far.fragaServern ? (
                        <p className="text-[0.8125rem] leading-5 text-ink-muted">
                          {text({
                            sv: "Under ett kundbesök frågas inte kundens MCP-server: verktygslistan hämtas live från kundens system.",
                            en: "During a customer visit the customer's MCP server is not asked: the tool list is fetched live from the customer's system."
                          })}
                        </p>
                      ) : verktyg === null ? (
                        <div className="flex flex-col gap-2" aria-label={text({ sv: "Hämtar verktygen", en: "Loading the tools" })}>
                          <Skeleton width="70%" height={14} />
                          <Skeleton width="90%" height={14} />
                        </div>
                      ) : verktygsfel ? (
                        <Banner
                          status="error"
                          container="card"
                          title={text({ sv: "Verktygen gick inte att hämta", en: "The tools could not be loaded" })}
                          description={text(verktygsfel)}
                          endContent={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void lasVerktyg(i)} />}
                        />
                      ) : verktyg.length === 0 ? (
                        <p className="text-[0.8125rem] text-ink-muted">{text({ sv: "Inga verktyg.", en: "No tools." })}</p>
                      ) : (
                        <ul className="crm-kallkort flex flex-col rounded-[16px] px-3 py-1">
                          {verktyg.map((v) => {
                            const arg = Object.keys(v.argument?.properties ?? {});
                            const kravda = new Set(v.argument?.required ?? []);
                            return (
                              <li key={v.namn} className="flex flex-col gap-1 border-b border-ink/[0.07] py-2.5 last:border-b-0">
                                <span className="flex min-w-0 flex-wrap items-center gap-1.5">
                                  <code className="crm-kod min-w-0 truncate">{v.namn}</code>
                                  {v.skrivande ? <Badge variant="yellow" label={text({ sv: "Ändrar data", en: "Changes data" })} /> : null}
                                  {v.handelse ? <Badge variant="blue" label={HANDELSENAMN[v.handelse] ? text(HANDELSENAMN[v.handelse]) : v.handelse} /> : null}
                                  {!v.synligt_for_agenten && !v.handelse ? <Badge variant="neutral" label={text({ sv: "Dolt för agenten", en: "Hidden from the agent" })} /> : null}
                                </span>
                                {v.beskrivning ? <span className="text-[0.8125rem] leading-5 text-ink2">{v.beskrivning}</span> : null}
                                {arg.length > 0 ? (
                                  <span className="text-[0.8125rem] text-ink-muted">
                                    {text({ sv: "Argument: ", en: "Arguments: " })}
                                    {arg.map((a) => (kravda.has(a) ? a : `${a} (${text({ sv: "valfri", en: "optional" })})`)).join(", ")}
                                  </span>
                                ) : null}
                              </li>
                            );
                          })}
                        </ul>
                      )}
                    </section>

                    <section aria-labelledby="integration-prov" className="flex flex-col gap-3">
                      <h3 id="integration-prov" className="font-sans text-[0.875rem] font-semibold tracking-normal text-ink">
                        {text({ sv: "Prova på riktigt", en: "Test for real" })}
                      </h3>
                      <p className="text-[0.8125rem] leading-5 text-ink-muted">
                        {text({
                          sv: "Anropet görs mot ert riktiga system, och svaret visas som agenten får det. Ett verktyg som ändrar data provas först när ni bekräftat det.",
                          en: "The call is made to your real system, and the answer shows as the agent gets it. A tool that changes data is tested only once you have confirmed it."
                        })}
                      </p>
                      {verktygsval.length > 0 ? (
                        <>
                          <Selector
                            label={text({ sv: "Verktyg", en: "Tool" })}
                            value={valt}
                            onChange={(v) => {
                              if (!v) return;
                              setValt(v);
                              const nytt = verktyg?.find((x) => x.namn === v);
                              setFalt(nytt ? exempelvarden(nytt.argument) : {});
                              setArgfel({});
                              setSvar(null);
                            }}
                            options={verktygsval}
                            width="100%"
                            isDisabled={!far.prova}
                            disabledMessage={skal ?? undefined}
                          />
                          {Object.entries(aktuellt?.argument?.properties ?? {}).map(([k, s]) => {
                            const kravs = (aktuellt?.argument?.required ?? []).includes(k);
                            const status = argfel[k] ? { type: "error" as const, message: text(argfel[k]) } : undefined;
                            if (s.type === "boolean" || Array.isArray(s.enum)) {
                              const val = s.type === "boolean" ? ["true", "false"] : (s.enum ?? []).map(String);
                              return (
                                <Selector
                                  key={k}
                                  label={k}
                                  description={s.description || undefined}
                                  value={falt[k] || null}
                                  hasClear
                                  onChange={(v) => setFalt((f) => ({ ...f, [k]: v ?? "" }))}
                                  options={val.map((x) => ({ value: x, label: x === "true" ? text({ sv: "Ja", en: "Yes" }) : x === "false" ? text({ sv: "Nej", en: "No" }) : x }))}
                                  isRequired={kravs}
                                  width="100%"
                                  isDisabled={!far.prova}
                                  status={status}
                                />
                              );
                            }
                            return (
                              <TextInput
                                key={k}
                                label={k}
                                description={s.description || undefined}
                                value={falt[k] ?? ""}
                                onChange={(v) => setFalt((f) => ({ ...f, [k]: v }))}
                                isRequired={kravs}
                                hasSpellCheck={false}
                                width="100%"
                                isDisabled={!far.prova}
                                status={status}
                              />
                            );
                          })}
                          {kontextnamn.map((k) => (
                            <TextInput
                              key={k}
                              label={text({ sv: `Exempel för {{${k}}}`, en: `Example for {{${k}}}` })}
                              description={text({ sv: "I ett riktigt ärende fyller Snajp i det här.", en: "In a real case Snajp fills this in." })}
                              value={kontext[k] ?? ""}
                              onChange={(v) => setKontext((x) => ({ ...x, [k]: v }))}
                              placeholder={k === "kund.email" ? "kim@exempelbolaget.test" : undefined}
                              hasSpellCheck={false}
                              width="100%"
                              isDisabled={!far.prova}
                            />
                          ))}
                          <div className="flex flex-wrap items-start gap-3">
                            <Button
                              variant="secondary"
                              size="sm"
                              label={text({ sv: "Kör provet", en: "Run the test" })}
                              icon={<Icon icon={Play} size="sm" />}
                              isLoading={prov.pagar}
                              isDisabled={!far.prova}
                              tooltip={skal ?? undefined}
                              onClick={() => void kor(false)}
                            />
                            <div role="status" className="min-w-0 flex-1 pt-1">
                              <Provrad pagar={prov.pagar} prov={visatProv} />
                            </div>
                          </div>
                          {!far.prova && skal ? <p className="text-[0.8125rem] leading-5 text-ink-muted">{skal}</p> : null}
                          {svar && i && svar.id === i.id && svar.ut.data ? (
                            <div className="flex flex-col gap-1">
                              <pre className="crm-kallkort max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-[12px] px-3 py-2.5 font-mono text-[0.75rem] leading-5 text-ink">{svar.ut.data}</pre>
                              {svar.latens != null ? (
                                <Text type="supporting" color="secondary">
                                  {text({ sv: `Svarade på ${svar.latens} ms.`, en: `Answered in ${svar.latens} ms.` })}
                                </Text>
                              ) : null}
                            </div>
                          ) : null}
                        </>
                      ) : (
                        <p className="text-[0.8125rem] text-ink-muted">{text({ sv: "Det finns inget verktyg att prova.", en: "There is no tool to test." })}</p>
                      )}
                    </section>
                  </div>
                </div>
              ) : null}
            </div>
          </LayoutContent>
        }
        footer={
          i ? (
            <LayoutFooter>
              <HStack gap={2} justify="end" vAlign="center" wrap="wrap">
                <Button label={text({ sv: "Ta bort", en: "Remove" })} variant="ghost" icon={<Icon icon={Trash2} size="sm" />} isDisabled={!far.skriva} tooltip={skal ?? undefined} onClick={() => taBort(i)} />
                <Button
                  label={i.aktiv ? text({ sv: "Stäng av", en: "Turn off" }) : text({ sv: "Aktivera", en: "Turn on" })}
                  variant="secondary"
                  icon={<Icon icon={Power} size="sm" />}
                  isLoading={vaxlar}
                  isDisabled={!far.skriva}
                  tooltip={skal ?? (i.aktiv ? text({ sv: "Agenten slutar använda systemet tills det aktiveras.", en: "The agent stops using the system until it is turned on." }) : undefined)}
                  onClick={() => vaxla(i)}
                />
                <Button label={text({ sv: "Ändra", en: "Edit" })} variant="primary" icon={<Icon icon={Pencil} size="sm" />} isDisabled={!far.skriva} tooltip={skal ?? undefined} onClick={() => andra(i)} />
              </HStack>
            </LayoutFooter>
          ) : undefined
        }
      />
      <Bekraftelse
        oppen={bekrafta}
        titel={text({ sv: "Provet ändrar data i ert system", en: "The test changes data in your system" })}
        poster={i && aktuellt ? [{ id: aktuellt.namn, namn: aktuellt.namn, under: i.namn }] : []}
        kanBekrafta={far.prova}
        forklaring={text({
          sv: "Anropet görs på riktigt och ändrar data i ert system, till exempel skapar, ändrar eller avbokar något. Det går inte att ångra härifrån.",
          en: "The call is made for real and changes data in your system, for example creates, changes or cancels something. It cannot be undone from here."
        })}
        handling={text({ sv: "Kör provet ändå", en: "Run the test anyway" })}
        farlig
        upptagen={prov.pagar}
        bekrafta={() => void kor(true)}
        stang={() => setBekrafta(false)}
      />
    </Drawer>
  );
}
