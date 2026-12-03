"use client";

import { CalendarClock, Clock, Fingerprint, KeyRound, MessagesSquare, Pencil, PlugZap, Power, Tag, Trash2, Building, type LucideIcon } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Drawer, DrawerHeader } from "@astryxdesign/core/Drawer";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { MetadataList, MetadataListItem } from "@astryxdesign/core/MetadataList";
import { HStack } from "@astryxdesign/core/Stack";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Kopierbar, Objektikon, useSmal } from "@/components/crm/app/kit";
import { Provrad, type Prov } from "@/components/crm/app/installningar/Provutfall";
import { arKanal, hemlighet, instruktion, kanalnamn, kravFor, lage, type Anslutning, type Kanalkrav } from "@/lib/crm/kanaler";
import { useLocale, type Localized } from "@/lib/i18n";

const ETIKETT_BRED = { position: "start" as const, width: 150 };
const ETIKETT_SMAL = { position: "start" as const, width: 128 };

const LAGESBADGE = {
  aktiv: { variant: "green" as const, etikett: { sv: "Aktiv", en: "Active" } },
  saknar_nycklar: { variant: "yellow" as const, etikett: { sv: "Saknar nycklar", en: "Missing keys" } },
  avstangd: { variant: "neutral" as const, etikett: { sv: "Avstängd", en: "Turned off" } }
};

/**
 * En kanalanslutning (steg 5.4, `?kanal=<id>`): uppgiftens panelform, en Drawer
 * från höger på 520 px. Gruppen Anslutning, webhookadressen att kopiera med
 * kanalens instruktion (adressen är inte hemlig men bär kundens och anslutningens
 * id, och visas bara när miljön har en publik adress, SU-212), nycklarnas läge
 * (Sparad eller Saknas, aldrig ett värde), och provet med förlopp och utfall.
 * Besluten står i foten: Ändra, Stäng av eller Aktivera, Ta bort.
 */
export function KanalPanel({
  anslutning,
  kanaler,
  far,
  skal,
  prov,
  vaxlar,
  stang,
  prova,
  andra,
  vaxla,
  taBort
}: Readonly<{
  anslutning: Anslutning | null;
  kanaler: Record<string, Kanalkrav>;
  far: { skriva: boolean; prova: boolean };
  skal: string | null;
  prov: { pagar: boolean; prov: Prov | null };
  vaxlar: boolean;
  stang: () => void;
  prova: (a: Anslutning) => void;
  andra: (a: Anslutning) => void;
  vaxla: (a: Anslutning) => void;
  taBort: (a: Anslutning) => void;
}>) {
  const { text } = useLocale();
  const smal = useSmal();
  const ETIKETT = smal ? ETIKETT_SMAL : ETIKETT_BRED;
  const a = anslutning;
  const k = a ? kanalnamn(a.kanal) : null;
  const l = a ? LAGESBADGE[lage(a)] : null;
  const ikon = (i: LucideIcon) => <Icon icon={i} size="sm" color="inherit" />;
  const rad = (etikett: Localized, i: LucideIcon, innehall: React.ReactNode) => (
    <MetadataListItem label={text(etikett)} icon={ikon(i)}>
      {innehall ?? <span className="text-ink-muted">{text({ sv: "Saknas", en: "Missing" })}</span>}
    </MetadataListItem>
  );
  const krav = a && arKanal(a.kanal) ? kravFor(a.kanal, kanaler) : [];
  const nyckelnamn = a ? [...new Set([...krav, ...Object.keys(a.hemligheter ?? {})])] : [];
  const entra = a && typeof a.konfig?.app_tenant_id === "string" ? a.konfig.app_tenant_id : null;

  return (
    <Drawer isOpen={a != null} onOpenChange={(o) => !o && stang()} label={k ? text(k) : text({ sv: "Kanalen", en: "The channel" })} width={520} hasScrim={false}>
      <Layout
        header={
          <DrawerHeader
            hasDivider={false}
            startContent={<Objektikon ikon={MessagesSquare} ton="mineral" storlek={32} />}
            title={<span className="crm-postnamn">{k ? text(k) : ""}</span>}
            subtitle={
              a && l ? (
                <span className="mt-1 inline-flex flex-wrap items-center gap-2">
                  <Badge variant={l.variant} label={text(l.etikett)} />
                  {a.namn ? <span className="text-[0.8125rem] text-ink-muted">{a.namn}</span> : null}
                </span>
              ) : undefined
            }
            onOpenChange={(o) => !o && stang()}
          />
        }
        content={
          <LayoutContent padding={0}>
            <div data-autofocus tabIndex={-1} className="crm-autofokus">
              {a && k ? (
                <div className="crm-panelinnehall border-t border-ink/[0.08] px-5 pb-6 pt-5">
                  <div className="flex flex-col gap-6">
                    <MetadataList title={text({ sv: "Anslutning", en: "Connection" })} label={ETIKETT}>
                      {rad({ sv: "Kanal", en: "Channel" }, MessagesSquare, <span className="text-ink2">{text(k)}</span>)}
                      {rad({ sv: "Namn", en: "Name" }, Tag, a.namn ? <span className="text-ink2">{a.namn}</span> : <span className="text-ink-muted">{text({ sv: "Inget namn", en: "No name" })}</span>)}
                      {rad({ sv: "Anslutningens id", en: "Connection id" }, Fingerprint, <Kopierbar varde={a.extern_id} label={text({ sv: "Kopiera id:t", en: "Copy the id" })} />)}
                      {a.kanal === "teams" ? rad({ sv: "Entra-tenant", en: "Entra tenant" }, Building, entra ? <code className="crm-kod break-all">{entra}</code> : <span className="text-ink-muted">{text({ sv: "Multi-tenant", en: "Multi-tenant" })}</span>) : null}
                      {a.created_at ? rad({ sv: "Ansluten", en: "Connected" }, Clock, <Timestamp value={a.created_at} format="relative" />) : null}
                      {a.updated_at ? rad({ sv: "Ändrad", en: "Changed" }, CalendarClock, <Timestamp value={a.updated_at} format="relative" />) : null}
                    </MetadataList>

                    <section aria-labelledby="kanal-webhook" className="flex flex-col gap-2">
                      <h3 id="kanal-webhook" className="font-sans text-[0.875rem] font-semibold tracking-normal text-ink">
                        {text({ sv: "Webhookadressen", en: "The webhook address" })}
                      </h3>
                      {a.webhook_url ? (
                        <>
                          <span className="[&_code]:whitespace-normal [&_code]:break-all [&_code]:[overflow:visible]"><Kopierbar varde={a.webhook_url} label={text({ sv: "Kopiera webhookadressen", en: "Copy the webhook address" })} /></span>
                          <p className="text-[0.8125rem] leading-5 text-ink-muted">
                            {text({
                              sv: `Klistras in hos ${k.sv}. Adressen är inte hemlig, men den bär er och anslutningens id; varje meddelande prövas mot kanalens signatur.`,
                              en: `Pasted at ${k.en}. The address is not secret, but it carries your id and the connection's; each message is checked against the channel's signature.`
                            })}
                          </p>
                        </>
                      ) : (
                        <p className="text-[0.8125rem] leading-5 text-ink-muted">
                          {text({ sv: "Inte klar än: miljön saknar en publik adress.", en: "Not ready yet: the environment has no public address." })}
                        </p>
                      )}
                      {arKanal(a.kanal) ? (
                        <div className="crm-kallkort rounded-[12px] px-3.5 py-3">
                          <ol className="flex list-decimal flex-col gap-1 pl-5 text-[0.8125rem] leading-5 text-ink">
                            {instruktion(a.kanal).map((s) => (
                              <li key={s.sv}>{text(s)}</li>
                            ))}
                          </ol>
                        </div>
                      ) : null}
                    </section>

                    <section aria-labelledby="kanal-nycklar" className="flex flex-col gap-2">
                      <h3 id="kanal-nycklar" className="font-sans text-[0.875rem] font-semibold tracking-normal text-ink">
                        {text({ sv: "Nycklar", en: "Keys" })}
                      </h3>
                      <ul className="flex flex-col">
                        {nyckelnamn.map((n) => {
                          const sparad = Object.prototype.hasOwnProperty.call(a.hemligheter ?? {}, n);
                          const e = hemlighet(a.kanal, n).etikett;
                          return (
                            <li key={n} className="flex items-center justify-between gap-3 border-b border-ink/[0.06] py-2 last:border-b-0">
                              <span className="flex min-w-0 items-center gap-2">
                                <Icon icon={KeyRound} size="sm" color="secondary" />
                                <span className="text-[0.875rem] text-ink">{text(e)}</span>
                                <code className="crm-kod min-w-0 truncate">{n}</code>
                              </span>
                              {sparad ? <Badge variant="green" label={text({ sv: "Sparad", en: "Saved" })} /> : <Badge variant="yellow" label={text({ sv: "Saknas", en: "Missing" })} />}
                            </li>
                          );
                        })}
                      </ul>
                      <p className="text-[0.8125rem] leading-5 text-ink-muted">
                        {text({ sv: "Nycklarna visas aldrig. Byt dem under Ändra.", en: "The keys are never shown. Replace them under Edit." })}
                      </p>
                    </section>

                    <section aria-labelledby="kanal-prov" className="flex flex-col gap-2">
                      <h3 id="kanal-prov" className="font-sans text-[0.875rem] font-semibold tracking-normal text-ink">
                        {text({ sv: "Prova anslutningen", en: "Test the connection" })}
                      </h3>
                      <p className="text-[0.8125rem] leading-5 text-ink-muted">
                        {text({
                          sv: `Frågar ${k.sv} om nycklarna fungerar. Inget meddelande skickas till någon.`,
                          en: `Asks ${k.en} whether the keys work. No message is sent to anyone.`
                        })}
                      </p>
                      <div className="flex flex-wrap items-start gap-3">
                        <Button
                          variant="secondary"
                          size="sm"
                          label={text({ sv: "Prova anslutningen", en: "Test the connection" })}
                          icon={<Icon icon={PlugZap} size="sm" />}
                          isLoading={prov.pagar}
                          isDisabled={!far.prova}
                          tooltip={skal ?? undefined}
                          onClick={() => prova(a)}
                        />
                        <div role="status" className="min-w-0 flex-1 pt-1">
                          <Provrad pagar={prov.pagar} prov={prov.prov} />
                        </div>
                      </div>
                      {!far.prova && skal ? <p className="text-[0.8125rem] leading-5 text-ink-muted">{skal}</p> : null}
                    </section>
                  </div>
                </div>
              ) : null}
            </div>
          </LayoutContent>
        }
        footer={
          a ? (
            <LayoutFooter>
              <HStack gap={2} justify="end" vAlign="center" wrap="wrap">
                <Button
                  label={text({ sv: "Koppla bort", en: "Disconnect" })}
                  variant="ghost"
                  icon={<Icon icon={Trash2} size="sm" />}
                  isDisabled={!far.skriva}
                  tooltip={skal ?? undefined}
                  onClick={() => taBort(a)}
                />
                <Button
                  label={a.aktiv ? text({ sv: "Stäng av", en: "Turn off" }) : text({ sv: "Aktivera", en: "Turn on" })}
                  variant="secondary"
                  icon={<Icon icon={Power} size="sm" />}
                  isLoading={vaxlar}
                  isDisabled={!far.skriva}
                  tooltip={skal ?? (a.aktiv ? text({ sv: "Agenten slutar svara i kanalen tills den aktiveras.", en: "The agent stops answering in the channel until it is turned on." }) : undefined)}
                  onClick={() => vaxla(a)}
                />
                <Button
                  label={text({ sv: "Ändra", en: "Edit" })}
                  variant="primary"
                  icon={<Icon icon={Pencil} size="sm" />}
                  isDisabled={!far.skriva}
                  tooltip={skal ?? undefined}
                  onClick={() => andra(a)}
                />
              </HStack>
            </LayoutFooter>
          ) : undefined
        }
      />
    </Drawer>
  );
}
