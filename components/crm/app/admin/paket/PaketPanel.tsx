"use client";

/**
 * En kunds paket, tillägg och kontoläge (steg 5.16, AD-102 till AD-105, IN-094, IN-095,
 * KV-171): panelen från höger i Paket och avtal, i bolagspanelens form. Tre grupper:
 *
 * 1. Paket: paketen som val, Kvittohanteraren som tillägg till Support. Valet säger vad
 *    som händer, och först knappen i panelens fot skriver (två steg, som i dag).
 * 2. Tillägg: en växel per tillägg som sparar direkt och säger utfallet. Misslyckas
 *    skrivningen står växeln kvar i sitt förra läge (dagens Tillaggsvaljare).
 * 3. Kontoläge: pausa eller avsluta i en dialog med obligatorisk orsak (den hamnar i
 *    händelseloggen), öppna igen med ett klick (det raderar inget och är själv ångervägen).
 *
 * Skrivningarna är dagens server actions (lib/crm/adminpaketkalla.ts). Panelen säger
 * utfallet i sin statusregion, och vyn bakom läser om listan efter varje skrivning,
 * så att raden visar det som står i databasen även efter en omladdning.
 */

import { useEffect, useId, useRef, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { Drawer, DrawerHeader } from "@astryxdesign/core/Drawer";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { RadioList, RadioListItem } from "@astryxdesign/core/RadioList";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { HStack } from "@astryxdesign/core/Stack";
import { Switch } from "@astryxdesign/core/Switch";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Avatar } from "@astryxdesign/core/Avatar";
import { KONTOLAGE, usePris } from "@/components/crm/app/admin/paket/delar";
import { tonFor, tonklass, utanBolagsform } from "@/components/crm/app/kit";
import { addonCatalog, type AddonKey } from "@/lib/addons";
import { a, ordagrant } from "@/lib/admin/sprak";
import {
  ATERAKTIVERING,
  KVITTO,
  ORSAK_MAX,
  bytesbesked,
  kontohandlingar,
  kontolage,
  orsakOk,
  paketval,
  vaxlaTillagg,
  type Kontolage,
  type Paketkalla
} from "@/lib/crm/adminpaket";
import type { TenantRow } from "@/lib/data/admin";
import { useLocale, type Localized } from "@/lib/i18n";
import { paketForProdukter } from "@/lib/paket";
import { KVITTO_TILLAGG, PAKET, PRODUKTER_FOR_PAKET } from "@/lib/pricing";

const produkterFor = (id: string): readonly string[] => PRODUKTER_FOR_PAKET[id as keyof typeof PRODUKTER_FOR_PAKET] ?? [];

/** Ett besked i en grupp: utfall (mossa) eller fel. */
type Besked = { typ: "ok" | "fel"; text: Localized } | null;

export function PaketPanel({
  kund,
  oppen,
  stang,
  oppnaKund,
  kalla,
  andrad,
  laddar
}: Readonly<{
  kund: TenantRow | null;
  oppen: boolean;
  stang: () => void;
  /** Öppnar en annan kund i panelen (en föräldralös kopia pekar på arbetsytans kund). */
  oppnaKund?: (id: string) => void;
  kalla: Paketkalla;
  /** Läser om kundlistan efter en skrivning. */
  andrad: () => void;
  /** Listan hämtas fortfarande: panelen visar skelett i stället för "finns inte". */
  laddar: boolean;
}>) {
  const { text } = useLocale();
  // En skrivning pågår någonstans i panelen: den stängs inte under tiden.
  const [upptagen, setUpptagen] = useState(false);
  const stangOmFri = () => {
    if (!upptagen) stang();
  };
  const titel = kund ? kund.name : text({ sv: "Kundens paket", en: "The customer's plan" });

  return (
    <Drawer isOpen={oppen} onOpenChange={(o) => !o && stangOmFri()} label={titel} width={520} hasScrim={false}>
      {kund ? (
        <Innehall key={kund.id} kund={kund} kalla={kalla} andrad={andrad} stang={stangOmFri} satt={setUpptagen} oppnaKund={oppnaKund} />
      ) : (
        <Layout
          header={<DrawerHeader hasDivider={false} title={laddar ? <Skeleton width={200} height={22} radius="rounded" /> : titel} onOpenChange={(o) => !o && stang()} />}
          content={
            <LayoutContent>
              {laddar ? (
                <div className="flex flex-col gap-4" role="status" aria-busy="true" aria-label={text({ sv: "Hämtar kunden", en: "Loading the customer" })}>
                  {Array.from({ length: 6 }, (_, i) => (
                    <Skeleton key={i} width={`${40 + ((i * 17) % 50)}%`} height={10} radius="rounded" index={i} />
                  ))}
                </div>
              ) : (
                <Banner status="warning" container="card" title={text({ sv: "Kunden finns inte i listan", en: "The customer is not in the list" })} description={text({ sv: "Den kan vara en testkund, som inte har något paket att hantera här.", en: "It may be a test customer, which has no plan to manage here." })} />
              )}
            </LayoutContent>
          }
        />
      )}
    </Drawer>
  );
}

function Innehall({
  kund,
  kalla,
  andrad,
  stang,
  satt,
  oppnaKund
}: Readonly<{ kund: TenantRow; kalla: Paketkalla; andrad: () => void; stang: () => void; satt: (b: boolean) => void; oppnaKund?: (id: string) => void }>) {
  const { text, locale } = useLocale();
  const pris = usePris();
  const harArbetsyta = kund.products != null;

  // ---- Paketet ---------------------------------------------------------------------------
  const [aktuellt, setAktuellt] = useState(() => paketForProdukter(kund.products));
  const [aktuelltKvitto, setAktuelltKvitto] = useState(() => Boolean(kund.products?.includes(KVITTO.produkt)));
  const [valt, setValt] = useState<string | null>(null);
  const [kvittoVal, setKvittoVal] = useState(aktuelltKvitto);
  const [byter, setByter] = useState(false);
  const [paketbesked, setPaketbesked] = useState<Besked>(null);
  const val = paketval({ aktuellt, valt, kvittoVal, aktuelltKvitto }, PAKET, produkterFor);

  async function skrivPaket() {
    if (!val.kandidat || byter) return;
    setByter(true);
    satt(true);
    setPaketbesked(null);
    try {
      const svar = await kalla.bytPaket(kund.id, val.kandidat.id, val.kvittoEfter);
      if (!svar.success) {
        setPaketbesked({ typ: "fel", text: svar.error ? ordagrant(svar.error) : { sv: "Paketet kunde inte bytas.", en: "The plan could not be changed." } });
        return;
      }
      // Det som står i kolumnen efter skrivningen, inte det som skickades.
      const nytt = paketForProdukter(svar.products) ?? val.kandidat;
      const medKvitto = Boolean(svar.products?.includes(KVITTO.produkt));
      setAktuellt(PAKET.find((p) => p.id === nytt.id) ?? aktuellt);
      setAktuelltKvitto(medKvitto);
      setKvittoVal(medKvitto);
      setValt(null);
      setPaketbesked({ typ: "ok", text: bytesbesked(kund.name, nytt.namn, medKvitto) });
      andrad();
    } catch {
      setPaketbesked({ typ: "fel", text: { sv: "Nätverksfel. Paketet bytte inte. Försök igen.", en: "Network error. The plan did not change. Try again." } });
    } finally {
      setByter(false);
      satt(false);
    }
  }

  // ---- Tilläggen -------------------------------------------------------------------------
  const [tillagg, setTillagg] = useState<{ addons: AddonKey[]; lasfel: Localized | null; saknas: boolean } | null>(null);
  const [sparar, setSparar] = useState<AddonKey | null>(null);
  const [tillaggsbesked, setTillaggsbesked] = useState<Besked>(null);
  useEffect(() => {
    let avbruten = false;
    void kalla
      .hamtaTillagg(kund.id)
      .then((svar) => {
        if (!avbruten) setTillagg({ addons: svar.addons ?? [], lasfel: svar.error ? ordagrant(svar.error) : null, saknas: Boolean(svar.migrationSaknas) });
      })
      .catch(() => {
        if (!avbruten) setTillagg({ addons: [], lasfel: { sv: "Tilläggen gick inte att hämta.", en: "The add-ons could not be loaded." }, saknas: false });
      });
    return () => {
      avbruten = true;
    };
  }, [kalla, kund.id]);

  async function vaxla(nyckel: AddonKey, pa: boolean) {
    // Ingen ny skrivning medan en pågår, och ingen alls utan migration 063: beskedet står redan kvar.
    if (!tillagg || sparar !== null || tillagg.saknas) return;
    const fore = tillagg.addons;
    const nasta = vaxlaTillagg(fore, nyckel, pa);
    setTillagg({ ...tillagg, addons: nasta });
    setSparar(nyckel);
    satt(true);
    setTillaggsbesked(null);
    try {
      const svar = await kalla.sattTillagg(kund.id, nasta);
      if (!svar.success) {
        setTillagg((t) => (t ? { ...t, addons: fore, saknas: t.saknas || Boolean(svar.migrationSaknas) } : t));
        setTillaggsbesked({ typ: "fel", text: svar.error ? ordagrant(svar.error) : { sv: "Tillägget kunde inte sparas.", en: "The add-on could not be saved." } });
        return;
      }
      setTillagg((t) => (t ? { ...t, addons: svar.addons ?? nasta } : t));
      const spec = addonCatalog.find((s) => s.key === nyckel);
      const namn = spec ? spec.name : { sv: nyckel, en: nyckel };
      setTillaggsbesked({
        typ: "ok",
        text: pa
          ? { sv: `${namn.sv} är påslaget. Kunden ser vyn direkt.`, en: `${namn.en} is on. The customer sees the view right away.` }
          : { sv: `${namn.sv} är avstängt. Vyn är borta ur kundens meny.`, en: `${namn.en} is off. The view is gone from the customer's menu.` }
      });
    } catch {
      setTillagg((t) => (t ? { ...t, addons: fore } : t));
      setTillaggsbesked({ typ: "fel", text: { sv: "Nätverksfel. Tillägget sparades inte.", en: "Network error. The add-on was not saved." } });
    } finally {
      setSparar(null);
      satt(false);
    }
  }

  // ---- Kontoläget ------------------------------------------------------------------------
  const [lage, setLage] = useState<Kontolage>(() => kontolage(kund));
  const [bekraftar, setBekraftar] = useState<"pausad" | "avstangd" | null>(null);
  const [orsak, setOrsak] = useState("");
  const [orsakfel, setOrsakfel] = useState<string | null>(null);
  const [skriverLage, setSkriverLage] = useState(false);
  const [lagesbesked, setLagesbesked] = useState<Besked>(null);
  const orsakRef = useRef<HTMLDivElement>(null);

  async function skrivLage(nytt: Kontolage, orsakstext: string) {
    if (skriverLage) return;
    setSkriverLage(true);
    satt(true);
    setLagesbesked(null);
    try {
      const svar = await kalla.sattStatus(kund.id, nytt, orsakstext);
      if (svar.error) {
        const fel = ordagrant(svar.error);
        if (bekraftar) setOrsakfel(text(fel));
        else setLagesbesked({ typ: "fel", text: fel });
        return;
      }
      const efter = svar.status ?? nytt;
      setLage(efter);
      setBekraftar(null);
      setOrsak("");
      setLagesbesked({
        typ: "ok",
        text:
          efter === "aktiv"
            ? { sv: `${kund.name} är öppet igen.`, en: `${kund.name} is open again.` }
            : efter === "pausad"
              ? { sv: `${kund.name} är pausat. Orsaken står i händelseloggen.`, en: `${kund.name} is paused. The reason is in the event log.` }
              : { sv: `${kund.name} är avslutat. Orsaken står i händelseloggen.`, en: `${kund.name} is closed. The reason is in the event log.` }
      });
      andrad();
    } catch {
      const fel: Localized = { sv: "Nätverksfel. Kontoläget ändrades inte.", en: "Network error. The account status did not change." };
      if (bekraftar) setOrsakfel(text(fel));
      else setLagesbesked({ typ: "fel", text: fel });
    } finally {
      setSkriverLage(false);
      satt(false);
    }
  }

  function bekrafta() {
    if (!bekraftar) return;
    if (!orsakOk(orsak)) {
      setOrsakfel(
        orsak.trim()
          ? text({ sv: `Högst ${ORSAK_MAX} tecken. Du har skrivit ${orsak.length}.`, en: `At most ${ORSAK_MAX} characters. You have written ${orsak.length}.` })
          : text({ sv: "Skriv orsaken. Den hamnar i händelseloggen.", en: "Write the reason. It goes into the event log." })
      );
      orsakRef.current?.querySelector("input")?.focus();
      return;
    }
    void skrivLage(bekraftar, orsak.trim());
  }

  const avatar = (
    <Avatar name={utanBolagsform(kund.name)} size={48} shape="rounded" tooltip={false} className={`crm-avatar crm-avatar-stor ${tonklass(tonFor(utanBolagsform(kund.name)))}`} />
  );
  const lageNamn = KONTOLAGE[lage];
  const lagetext: Localized =
    lage === "aktiv"
      ? { sv: "Kontot är öppet. Agenterna arbetar och kunden kan logga in.", en: "The account is open. The agents work and the customer can sign in." }
      : lage === "pausad"
        ? { sv: "Kontot är pausat. Kunden når inte arbetsytan och agenterna står still tills kontot öppnas igen.", en: "The account is paused. The customer cannot reach the workspace and the agents stand still until the account is reopened." }
        : { sv: "Kontot är avslutat. Kunden når inte arbetsytan och agenterna står still. Inget är raderat.", en: "The account is closed. The customer cannot reach the workspace and the agents stand still. Nothing is deleted." };

  const statusrad = (b: Besked) =>
    b ? <p className={b.typ === "ok" ? "text-[0.875rem] text-moss" : "max-w-[62ch] break-words text-[0.875rem] text-danger"}>{text(b.text)}</p> : null;

  return (
    <>
      <Layout
        header={
          <DrawerHeader
            hasDivider={false}
            startContent={avatar}
            title={<span className="crm-postnamn">{kund.name}</span>}
            subtitle={
              <span className="mt-1 inline-flex flex-wrap items-center gap-2">
                {kund.slug ? <span className="text-[0.8125rem] text-ink-muted">{kund.slug}</span> : null}
                <Badge variant={lageNamn.badge} label={text(lageNamn.namn)} />
                {aktuellt ? <Badge variant="neutral" label={`${aktuellt.namn}${aktuelltKvitto ? text({ sv: " + Kvitto", en: " + Receipts" }) : ""}`} /> : null}
              </span>
            }
            onOpenChange={(o) => !o && stang()}
          />
        }
        content={
          <LayoutContent padding={0}>
            <div data-autofocus tabIndex={-1} className="crm-autofokus">
              <div className="flex flex-col gap-7 border-t border-ink/[0.08] px-5 pb-6 pt-5">
                {/* 1. Paketet (AD-102, AD-103, IN-095, KV-171) */}
                <section aria-labelledby="paket-val" className="flex flex-col gap-3">
                  <h3 id="paket-val" className="crm-delrubrik">
                    {a("paketEtt", locale)}
                  </h3>
                  {!harArbetsyta && kund.arbetsytans_kund ? (
                    <Banner
                      status="info"
                      container="card"
                      title={text({ sv: `Arbetsytan ligger under ${kund.arbetsytans_kund.namn}`, en: `The workspace is under ${kund.arbetsytans_kund.namn}` })}
                      description={text({
                        sv: `Den här kunden är en kopia utan arbetsyta. Paketet och tilläggen ändras under ${kund.arbetsytans_kund.namn}.`,
                        en: `This customer is a copy without a workspace. The plan and add-ons are changed under ${kund.arbetsytans_kund.namn}.`
                      })}
                      endContent={
                        oppnaKund ? (
                          <Button
                            size="sm"
                            variant="secondary"
                            label={text({ sv: `Öppna ${kund.arbetsytans_kund.namn}`, en: `Open ${kund.arbetsytans_kund.namn}` })}
                            onClick={() => kund.arbetsytans_kund && oppnaKund(kund.arbetsytans_kund.id)}
                          />
                        ) : undefined
                      }
                    />
                  ) : !harArbetsyta ? (
                    <p className="max-w-[62ch] text-[0.875rem] text-ink2">{a("ingenKoppladArbetsyta", locale)}</p>
                  ) : (
                    <>
                      <RadioList
                        label={text({ sv: "Kundens paket", en: "The customer's plan" })}
                        isLabelHidden
                        value={valt ?? aktuellt?.id ?? ""}
                        isDisabled={byter}
                        onChange={(v) => {
                          // Ett klick på det nuvarande väljer av, som i dag.
                          setValt(v === aktuellt?.id ? null : v);
                          setPaketbesked(null);
                        }}
                      >
                        {PAKET.map((p) => (
                          <RadioListItem
                            key={p.id}
                            value={p.id}
                            label={p.namn}
                            endContent={
                              <span className="flex items-center gap-2">
                                {aktuellt?.id === p.id ? <Badge variant="neutral" label={a("nuvarande", locale)} /> : valt === p.id ? <Badge variant="yellow" label={a("valt", locale)} /> : null}
                                <span className="text-[0.8125rem] tabular-nums text-ink-muted">{pris(p.prisPerManad, true)}</span>
                              </span>
                            }
                          />
                        ))}
                      </RadioList>
                      {/* Kvittohanteraren är ett tillägg till Support, inte ett paket, och står på is. */}
                      <CheckboxInput
                        label={text(KVITTO_TILLAGG.namn)}
                        description={
                          val.kandidatHarSupport
                            ? text({ sv: "Står på is och syns mörklagd för kunden även när den är påslagen. Bara admin använder den.", en: "On hold and shown dimmed to the customer even when enabled. Only admins use it." })
                            : text({ sv: "Kräver ett paket med Support.", en: "Requires a plan with Support." })
                        }
                        value={val.kvittoEfter}
                        isDisabled={!val.kandidatHarSupport || byter}
                        onChange={(v) => {
                          setKvittoVal(v);
                          setPaketbesked(null);
                        }}
                      />
                    </>
                  )}
                  <div role="status" aria-live="polite">
                    {statusrad(paketbesked)}
                  </div>
                </section>

                {/* 2. Tilläggen (AD-104, IN-094) */}
                <section aria-labelledby="paket-tillagg" className="flex flex-col gap-3">
                  <h3 id="paket-tillagg" className="crm-delrubrik">
                    {a("tillagg", locale)}
                  </h3>
                  {!tillagg ? (
                    <div className="flex flex-col gap-3" role="status" aria-busy="true" aria-label={a("hamtarTillaggen", locale)}>
                      {Array.from({ length: 4 }, (_, i) => (
                        <Skeleton key={i} width={`${50 + ((i * 13) % 40)}%`} height={10} radius="rounded" index={i} />
                      ))}
                    </div>
                  ) : (
                    <>
                      {tillagg.lasfel && !kund.arbetsytans_kund ? <Banner status={tillagg.saknas ? "warning" : "error"} container="card" title={text({ sv: "Tilläggen går inte att ändra", en: "The add-ons cannot be changed" })} description={text(tillagg.lasfel)} /> : null}
                      <ul className="flex flex-col divide-y divide-ink/[0.08]">
                        {addonCatalog.map((spec) => (
                          <li key={spec.key} className="py-3" title={text(spec.why)}>
                            <Switch
                              label={sparar === spec.key ? `${text(spec.name)} (${text({ sv: "sparar", en: "saving" })})` : text(spec.name)}
                              description={text(spec.what)}
                              value={tillagg.addons.includes(spec.key)}
                              isLoading={sparar === spec.key}
                              isDisabled={tillagg.saknas || Boolean(tillagg.lasfel)}
                              labelPosition="start"
                              labelSpacing="spread"
                              width="100%"
                              onChange={(pa) => void vaxla(spec.key, pa)}
                            />
                          </li>
                        ))}
                      </ul>
                    </>
                  )}
                  <div role="status" aria-live="polite">
                    {statusrad(tillaggsbesked)}
                  </div>
                </section>

                {/* 3. Kontoläget (AD-105) */}
                <section aria-labelledby="paket-lage-rubrik" className="flex flex-col gap-3">
                  <h3 id="paket-lage-rubrik" className="crm-delrubrik">
                    {a("kontolage", locale)}
                  </h3>
                  <p className="max-w-[62ch] text-[0.875rem] leading-relaxed text-ink2">{text(lagetext)}</p>
                  <HStack gap={2} wrap="wrap">
                    {kontohandlingar(lage).map((h) =>
                      h === "oppna" ? (
                        <Button
                          key={h}
                          size="sm"
                          variant="secondary"
                          label={skriverLage ? a("oppnar", locale) : a("oppnaKontotIgen", locale)}
                          isDisabled={skriverLage}
                          onClick={() => void skrivLage("aktiv", ATERAKTIVERING[lage === "pausad" ? "pausad" : "avstangd"])}
                        />
                      ) : (
                        <Button
                          key={h}
                          size="sm"
                          variant="secondary"
                          className={h === "avsluta" ? "crm-farlig" : undefined}
                          label={h === "pausa" ? text({ sv: "Pausa kontot", en: "Pause the account" }) : text({ sv: "Avsluta kontot", en: "Close the account" })}
                          isDisabled={skriverLage}
                          onClick={() => {
                            setOrsak("");
                            setOrsakfel(null);
                            setBekraftar(h === "pausa" ? "pausad" : "avstangd");
                          }}
                        />
                      )
                    )}
                  </HStack>
                  <div role="status" aria-live="polite">
                    {statusrad(lagesbesked)}
                  </div>
                </section>
              </div>
            </div>
          </LayoutContent>
        }
        footer={
          harArbetsyta && val.andrat && val.kandidat ? (
            <LayoutFooter hasDivider>
              <div className="flex flex-col gap-2">
                <Text type="supporting" color="secondary">
                  {text({ sv: "Bytet gäller direkt: kundens meny och vyer följer med.", en: "The change applies immediately: the customer's menu and views follow." })}
                </Text>
                <HStack gap={2} justify="end">
                  <Button
                    variant="ghost"
                    label={a("avbryt", locale)}
                    isDisabled={byter}
                    onClick={() => {
                      setValt(null);
                      setKvittoVal(aktuelltKvitto);
                    }}
                  />
                  <Button
                    variant="primary"
                    label={byter ? a("byterPaket", locale) : val.byter ? text({ sv: `Byt till ${val.kandidat.namn}`, en: `Change to ${val.kandidat.namn}` }) : text({ sv: "Spara tillägget", en: "Save the add-on" })}
                    isLoading={byter}
                    onClick={() => void skrivPaket()}
                  />
                </HStack>
              </div>
            </LayoutFooter>
          ) : undefined
        }
      />

      <Kontodialog
        lage={bekraftar}
        namn={kund.name}
        orsak={orsak}
        setOrsak={(v) => {
          setOrsak(v);
          if (orsakfel) setOrsakfel(null);
        }}
        fel={orsakfel}
        skriver={skriverLage}
        bekrafta={bekrafta}
        avbryt={() => {
          if (!skriverLage) setBekraftar(null);
        }}
        refen={orsakRef}
      />
    </>
  );
}

/** Pausa eller avsluta: vad som händer, orsaken och den namngivna knappen. Stängs inte medan den skriver. */
function Kontodialog({
  lage,
  namn,
  orsak,
  setOrsak,
  fel,
  skriver,
  bekrafta,
  avbryt,
  refen
}: Readonly<{
  lage: "pausad" | "avstangd" | null;
  namn: string;
  orsak: string;
  setOrsak: (v: string) => void;
  fel: string | null;
  skriver: boolean;
  bekrafta: () => void;
  avbryt: () => void;
  refen: React.RefObject<HTMLDivElement | null>;
}>) {
  const { text, locale } = useLocale();
  const formId = useId();
  const paus = lage === "pausad";
  return (
    <Dialog isOpen={lage != null} onOpenChange={(o) => !o && avbryt()} purpose="form" width={520}>
      <Layout
        header={
          <DialogHeader
            title={paus ? text({ sv: `Pausa ${namn}`, en: `Pause ${namn}` }) : text({ sv: `Avsluta ${namn}`, en: `Close ${namn}` })}
            onOpenChange={(o) => !o && avbryt()}
          />
        }
        content={
          <LayoutContent>
            <form
              id={formId}
              noValidate
              onSubmit={(e) => {
                e.preventDefault();
                bekrafta();
              }}
              className="flex flex-col gap-5"
            >
              <Banner
                status={paus ? "warning" : "error"}
                container="card"
                title={paus ? text({ sv: "Kunden låses ute tills kontot öppnas igen", en: "The customer is locked out until the account is reopened" }) : text({ sv: "Kunden låses ute och kontot är avslutat", en: "The customer is locked out and the account is closed" })}
                description={
                  paus
                    ? text({ sv: "Agenterna slutar arbeta och faktureringen pausas. Inget raderas, och kontot går att öppna igen härifrån.", en: "The agents stop working and billing is paused. Nothing is deleted, and the account can be reopened from here." })
                    : text({ sv: "Agenterna slutar arbeta och kunden når inte arbetsytan. Inget raderas, och kontot går att öppna igen härifrån.", en: "The agents stop working and the customer cannot reach the workspace. Nothing is deleted, and the account can be reopened from here." })
                }
              />
              <div ref={refen}>
                <TextInput
                  label={a("orsakHandelseloggen", locale)}
                  value={orsak}
                  onChange={setOrsak}
                  placeholder={paus ? a("platsPausa", locale) : a("platsAvsluta", locale)}
                  isRequired
                  width="100%"
                  isDisabled={skriver}
                  status={fel ? { type: "error", message: fel } : undefined}
                />
              </div>
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack gap={2} justify="end">
              <Button variant="ghost" label={a("avbryt", locale)} isDisabled={skriver} onClick={avbryt} />
              <Button
                variant={paus ? "primary" : "destructive"}
                label={skriver ? (paus ? a("pausar", locale) : a("avslutar", locale)) : paus ? text({ sv: `Pausa ${namn}`, en: `Pause ${namn}` }) : text({ sv: `Avsluta ${namn}`, en: `Close ${namn}` })}
                isLoading={skriver}
                type="submit"
                form={formId}
              />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}
