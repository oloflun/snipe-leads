"use client";

import { useCallback, useEffect, useState } from "react";
import { CircleDot, Eye, Lock, Pencil, RefreshCw, Send, Shield, Trash2, UserPlus, Users } from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { List, ListItem } from "@astryxdesign/core/List";
import { Selector } from "@astryxdesign/core/Selector";
import { HStack } from "@astryxdesign/core/Stack";
import { Table, pixel, proportional, type TableColumn } from "@astryxdesign/core/Table";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Kolumnrubrik, Objektikon, Prick, Tabellskelett, grannfokus, useMedel, useSkrivratt, useSmal } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { KONTAKT_MEJL } from "@/components/marketing/copy";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { Skalrad, useKontolage } from "@/components/crm/app/installningar/Kontodelar";
import { CrmFel } from "@/lib/crm/api";
import {
  ROLLER,
  ROLLFORKLARING,
  ROLLNAMN,
  STANDARDINSYN,
  arEpostfel,
  harInsyn,
  insynstext,
  kanAndras,
  kontobesked,
  normaliseraEpost,
  provaInbjudan,
  provaInsyn,
  rollAv,
  teamlage,
  teamrakning,
  teamratt,
  type Roll,
  type Teaminsyn,
  type Teamkalla,
  type Teammedlem,
  type Teamprodukt,
  type Text
} from "@/lib/crm/konto";
import { TEAMKALLA } from "@/lib/crm/kontokalla";
import { useLocale, type Localized } from "@/lib/i18n";
// .crm-uppgiftstitel och .crm-tabellram, också när sidan öppnas direkt.
import "@/components/crm/app/crm-vyer.css";

/**
 * Team (steg 5.5, IN-080 till IN-082): alla med åtkomst till arbetsytan,
 * medlemmar och väntande inbjudningar i samma lista, Bjud in i en dialog och Ta
 * bort inbjudan med en bekräftelse. Facit för beteendet:
 * components/settings/TeamSettings.tsx med SAMMA server actions
 * (lib/actions/team.ts: `listTeam`, `inviteMember`, `revokeInvite`), som själva
 * grindar inloggning, ägarskap och demo- eller kundvy. Vyn tar källan som ett
 * värde (`kalla`), så att förhandsvisningen svarar ur minnet.
 *
 * Planen P11: ägare och admin hanterar teamet (rolltabellens `team`). Rollerna
 * är admin, säljare och läsare (ingen bjuds in som ägare), och säljaren och
 * läsaren har en insyn: alla produkter eller valda, och valfritt bara leads där
 * hen är ansvarig. Säljaren kan få köra Iris. Inbjudan mejlas
 * (lib/inbjudan.ts). Ändra byter roll och insyn på en medlem
 * (`andraMedlem`), och insynen på en säljares eller läsares inbjudan. Ägaren
 * och den egna raden ändras inte. Att ta bort en medlem byggs inte (IN-083):
 * foten säger det.
 *
 * Avvikelser från facit, med skäl:
 * - Bjud in och Ta bort stängs av med skälet för läsrollen (servern säger ändå
 *   nej: en läsare är aldrig ägare) och i den publika demon. En medlem som inte
 *   är ägare får serverns besked, som i dag: vyn vet inte vem som är ägare.
 * - Under ett kundbesök hämtas ingenting: `listTeam` svarar då med en tom lista
 *   (servern läser adminens egen arbetsyta), och dagens sida sa "Du är ensam i
 *   arbetsytan", vilket inte är sant. Sektionen säger i stället varför.
 * - Ta bort frågar först, och kvittot syns (dagens sida visade det inte).
 */
export function TeamSektion({ kalla = TEAMKALLA }: Readonly<{ kalla?: Teamkalla }>) {
  const { text, locale } = useLocale();
  const smal = useSmal();
  const medel = useMedel();
  const lasratt = useSkrivratt("stangt");
  const r = teamratt(useKontolage());
  const skal =
    r.skal === "lasare"
      ? lasratt.skal
      : r.skal === "besok"
        ? text({
            sv: "Du tittar som kunden. Under ett kundbesök visas inte kundens team och ingen bjuds in: servern läser och skriver då din egen arbetsyta, inte kundens.",
            en: "You are viewing as the customer. During a customer visit the customer's team is not shown and no one is invited: the server would read and write your own workspace, not the customer's."
          })
        : r.skal === "demo"
          ? text({ sv: "I demon ändras ingenting.", en: "Nothing is changed in the demo." })
          : r.skal === "roll"
            ? text({
                sv: "Teamet hanteras av ägaren och admin. Du ser vilka som är med, men bjuder inte in och ändrar inga roller.",
                en: "The team is managed by the owner and admins. You see who is in it, but you do not invite or change roles."
              })
            : null;
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");

  const [lista, setLista] = useState<Teammedlem[] | null>(null);
  const [laddfel, setLaddfel] = useState<Text | null>(null);
  const [laddar, setLaddar] = useState(false);
  const [dialog, setDialog] = useState(false);
  const [tasBort, setTasBort] = useState<Teammedlem | null>(null);
  const [andras, setAndras] = useState<Teammedlem | null>(null);
  const [produkter, setProdukter] = useState<Teamprodukt[] | null>(null);
  const [tarBort, setTarBort] = useState(false);
  const [skickarIgen, setSkickarIgen] = useState<string | null>(null);
  const [besked, setBesked] = useState<{ text: Localized; fel: boolean } | null>(null);

  const hamta = useCallback(async () => {
    if (!r.lasa) return;
    setLaddar(true);
    setLaddfel(null);
    try {
      setLista(await kalla.lista());
    } catch (orsak) {
      setLaddfel(orsak instanceof Error && orsak.message ? kontobesked(orsak.message) : { sv: "Kunde inte hämta teamet.", en: "Could not load the team." });
    } finally {
      setLaddar(false);
    }
  }, [kalla, r.lasa]);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  // Produkterna insynen väljs bland, en gång. Ett fel ger ingen lista: då går bara alla produkter att välja.
  useEffect(() => {
    if (!r.lasa || !kalla.produkter) {
      setProdukter([]);
      return;
    }
    let aktuell = true;
    kalla
      .produkter()
      .then((p) => aktuell && setProdukter(p))
      .catch(() => aktuell && setProdukter([]));
    return () => {
      aktuell = false;
    };
  }, [kalla, r.lasa]);

  async function taBort() {
    const m = tasBort;
    if (!m || !r.far) return;
    setTarBort(true);
    try {
      const svar = await kalla.taBort(m.id);
      if (!svar.success) {
        setTasBort(null);
        const f = kontobesked(svar.error ?? "");
        setBesked({
          text: svar.error
            ? { sv: `Inbjudan till ${m.label} togs inte bort: ${f.sv}`, en: `The invite to ${m.label} was not removed: ${f.en}` }
            : { sv: `Inbjudan till ${m.label} gick inte att ta bort.`, en: `The invite to ${m.label} could not be removed.` },
          fel: true
        });
        return;
      }
      const kvar = (lista?.length ?? 0) - 1;
      const fokusVidare = grannfokus(document.querySelector(`[data-medlem="${CSS.escape(m.id)}"]`), "button", kvar > 0 ? "#team-bjud-in button" : "#team-tomt button");
      setLista((l) => (l ? l.filter((x) => x.id !== m.id) : l));
      setTasBort(null);
      setBesked({ text: { sv: `Inbjudan till ${m.label} är borttagen.`, en: `The invite to ${m.label} is removed.` }, fel: false });
      fokusVidare();
      void hamta();
    } catch (orsak) {
      setTasBort(null);
      const f = orsak instanceof Error && orsak.message ? kontobesked(orsak.message) : { sv: "Det gick inte.", en: "It did not work." };
      setBesked({ text: { sv: `Inbjudan till ${m.label} togs inte bort: ${f.sv}`, en: `The invite to ${m.label} was not removed: ${f.en}` }, fel: true });
    } finally {
      setTarBort(false);
    }
  }

  /** En utgången inbjudan, eller en från före länkens token, får en ny länk (andra granskningen av P11). */
  async function skickaIgen(m: Teammedlem) {
    if (!kalla.skickaIgen || !r.far) return;
    setSkickarIgen(m.id);
    try {
      const svar = await kalla.skickaIgen(m.id);
      if (!svar.success) {
        const f = kontobesked(svar.error ?? "");
        setBesked({
          text: { sv: `Inbjudan till ${m.label} skickades inte igen: ${f.sv}`, en: `The invite to ${m.label} was not sent again: ${f.en}` },
          fel: true
        });
        return;
      }
      setBesked({ text: kontobesked(svar.message ?? ""), fel: svar.kod !== "mejlad" });
      void hamta();
    } catch (orsak) {
      const f = orsak instanceof Error && orsak.message ? kontobesked(orsak.message) : { sv: "Det gick inte.", en: "It did not work." };
      setBesked({ text: { sv: `Inbjudan till ${m.label} skickades inte igen: ${f.sv}`, en: `The invite to ${m.label} was not sent again: ${f.en}` }, fel: true });
    } finally {
      setSkickarIgen(null);
    }
  }

  const rollcell = (m: Teammedlem) => <span className="whitespace-nowrap text-[0.8125rem] text-ink2">{text(ROLLNAMN[rollAv(m.role)])}</span>;

  const insyncell = (m: Teammedlem) => (
    <span className="text-[0.8125rem] leading-5 text-ink2">{text(insynstext(rollAv(m.role), m.insyn, produkter ?? []))}</span>
  );

  const lagecell = (m: Teammedlem) => {
    const l = teamlage(m);
    return (
      <span className="inline-flex items-center gap-2 whitespace-nowrap text-[0.8125rem] text-ink2">
        <Prick ton={l.ton} />
        {text(l.text)}
      </span>
    );
  };

  const namncell = (m: Teammedlem) => (
    <span className="flex min-w-0 items-center gap-2.5 py-1">
      <Objektikon ikon={Users} ton={m.status === "invited" ? "ockra" : "mineral"} storlek={28} />
      <span data-medlem={m.id} tabIndex={-1} className="min-w-0 truncate text-[0.875rem] font-semibold text-ink">
        {m.label}
      </span>
    </span>
  );

  const andraKnapp = (m: Teammedlem) =>
    kalla.andra && kanAndras(m) ? (
      <Button
        variant="ghost"
        size="sm"
        isIconOnly
        label={text({ sv: `Ändra roll och insyn för ${m.label}`, en: `Change role and access for ${m.label}` })}
        icon={<Icon icon={Pencil} size="sm" />}
        isDisabled={!r.far || produkter == null}
        tooltip={skal ?? text({ sv: "Ändra roll och insyn", en: "Change role and access" })}
        onClick={() => setAndras(m)}
      />
    ) : null;

  const taBortKnapp = (m: Teammedlem) =>
    m.status === "invited" ? (
      <Button
        variant="ghost"
        size="sm"
        isIconOnly
        label={text({ sv: `Ta bort inbjudan till ${m.label}`, en: `Remove the invite to ${m.label}` })}
        icon={<Icon icon={Trash2} size="sm" />}
        isDisabled={!r.far}
        tooltip={skal ?? text({ sv: "Ta bort inbjudan", en: "Remove the invite" })}
        onClick={() => setTasBort(m)}
      />
    ) : null;

  const skickaIgenKnapp = (m: Teammedlem) =>
    kalla.skickaIgen && teamlage(m).skickaIgen ? (
      <Button
        variant="ghost"
        size="sm"
        isIconOnly
        label={text({ sv: `Skicka inbjudan till ${m.label} igen med en ny länk`, en: `Send the invite to ${m.label} again with a new link` })}
        icon={<Icon icon={Send} size="sm" />}
        isLoading={skickarIgen === m.id}
        isDisabled={!r.far}
        tooltip={skal ?? text({ sv: "Skicka igen", en: "Send again" })}
        onClick={() => void skickaIgen(m)}
      />
    ) : null;

  const atgardscell = (m: Teammedlem) => {
    const igen = skickaIgenKnapp(m);
    const andra = andraKnapp(m);
    const bort = taBortKnapp(m);
    return igen || andra || bort ? (
      <span className="inline-flex items-center gap-1">
        {igen}
        {andra}
        {bort}
      </span>
    ) : null;
  };

  const kolumner: TableColumn<Teammedlem>[] = [
    { key: "label", header: <Kolumnrubrik ikon={Users}>{text({ sv: "Person", en: "Person" })}</Kolumnrubrik>, width: proportional(1, { minWidth: 240 }), renderCell: namncell },
    { key: "role", header: <Kolumnrubrik ikon={Shield}>{text({ sv: "Roll", en: "Role" })}</Kolumnrubrik>, width: pixel(130), renderCell: rollcell },
    { key: "insyn", header: <Kolumnrubrik ikon={Eye}>{text({ sv: "Insyn", en: "Access" })}</Kolumnrubrik>, width: proportional(1, { minWidth: 200 }), renderCell: insyncell },
    { key: "status", header: <Kolumnrubrik ikon={CircleDot}>{text({ sv: "Läge", en: "Status" })}</Kolumnrubrik>, width: pixel(190), renderCell: lagecell },
    { key: "id", header: <span className="sr-only">{text({ sv: "Åtgärder", en: "Actions" })}</span>, width: pixel(120), renderCell: atgardscell }
  ];

  const rakning = teamrakning(lista ?? []);
  const fot = (
    <div className="crm-raknefot">
      <span>
        <span className="crm-raknefot-tal">{tal(rakning.medlemmar)}</span>
        <span className="crm-raknefot-etikett">{rakning.medlemmar === 1 ? text({ sv: " medlem", en: " member" }) : text({ sv: " medlemmar", en: " members" })}</span>
        <span className="crm-raknefot-etikett">{text({ sv: ", ", en: ", " })}</span>
        <span className="crm-raknefot-tal">{tal(rakning.inbjudna)}</span>
        <span className="crm-raknefot-etikett">
          {rakning.inbjudna === 1 ? text({ sv: " inbjudan väntar", en: " invite waiting" }) : text({ sv: " inbjudningar väntar", en: " invites waiting" })}
        </span>
      </span>
      <span className="crm-raknefot-etikett">
        {text({
          sv: `Den inbjudna får ett mejl och läggs till när hen skapar sitt konto genom länken i mejlet. Har hen redan ett Snajp-konto läggs hen inte till av inbjudan: skriv då till ${KONTAKT_MEJL}. Ägarens roll går inte att byta, och en medlem går inte att ta bort här.`,
          en: `The invited person gets an email and is added when they create their account through the link in the email. If they already have a Snajp account, the invite does not add them: write to ${KONTAKT_MEJL} instead. The owner's role cannot be changed, and a member cannot be removed here.`
        })}
      </span>
    </div>
  );

  const bjudInKnapp = (
    <Button
      variant="primary"
      label={text({ sv: "Bjud in", en: "Invite" })}
      icon={<Icon icon={UserPlus} size="sm" />}
      isDisabled={!r.far || lista == null}
      tooltip={skal ?? undefined}
      onClick={() => setDialog(true)}
    />
  );

  const innehall = !r.lasa ? (
    <div className="py-10">
      <EmptyState
        icon={<Icon icon={Lock} size="lg" color="secondary" />}
        title={text({ sv: "Teamet visas inte under ett kundbesök", en: "The team is not shown during a customer visit" })}
        description={text({
          sv: "Kundens medlemmar och inbjudningar ligger i kundens arbetsyta, och den läses inte härifrån. Kunden själv ser dem under Team.",
          en: "The customer's members and invites live in the customer's workspace, which is not read from here. The customer sees them under Team."
        })}
      />
    </div>
  ) : laddfel && !lista ? (
    <div className="pt-2">
      <Felruta fel={new CrmFel(laddfel, 0, null)} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
    </div>
  ) : !lista ? (
    <div className="crm-tabellram mt-2">
      <Tabellskelett rader={3} kolumner={smal ? 2 : 4} markering={false} label={text({ sv: "Hämtar teamet", en: "Loading the team" })} />
    </div>
  ) : lista.length === 0 ? (
    <div id="team-tomt" className="py-10">
      <EmptyState
        icon={<Icon icon={Users} size="lg" color="secondary" />}
        title={text({ sv: "Du är ensam i arbetsytan", en: "You are the only one in the workspace" })}
        description={text({
          sv: "Bjud in en kollega med adressen hen ska skapa sitt konto med. En säljare arbetar med leadsen inom sin insyn, och en läsare passar en extern kontakt som ska följa arbetet.",
          en: "Invite a colleague with the address they will create their account with. A sales user works the leads within their access, and read only suits an external contact who should follow the work."
        })}
        actions={<HStack justify="center">{bjudInKnapp}</HStack>}
      />
    </div>
  ) : smal ? (
    <div className="crm-tabellram mt-2">
      <List hasDividers density="balanced" edge="padded" aria-label={text({ sv: "Personer med åtkomst", en: "People with access" })}>
        {lista.map((m) => (
          <ListItem
            key={m.id}
            label={
              <span data-medlem={m.id} tabIndex={-1} className="break-all font-semibold text-ink">
                {m.label}
              </span>
            }
            description={
              <span className="flex flex-col gap-1">
                <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  {rollcell(m)}
                  {lagecell(m)}
                </span>
                {harInsyn(rollAv(m.role)) ? insyncell(m) : null}
              </span>
            }
            endContent={atgardscell(m) ?? undefined}
          />
        ))}
      </List>
      {fot}
    </div>
  ) : (
    <div className="crm-tabellram mt-2">
      <div className="crm-tabell crm-tabell-utan-val">
        <Table<Teammedlem> data={lista} columns={kolumner} idKey="id" density="balanced" dividers="rows" hasHover />
        {fot}
      </div>
    </div>
  );

  return (
    <Sektion
      atgarder={
        r.lasa ? (
          <>
            <Button
              variant="ghost"
              label={text({ sv: "Uppdatera", en: "Refresh" })}
              isIconOnly={medel && !smal}
              icon={<Icon icon={RefreshCw} size="sm" />}
              isLoading={laddar && lista != null}
              onClick={() => void hamta()}
            />
            {lista && lista.length > 0 ? <span id="team-bjud-in">{bjudInKnapp}</span> : null}
          </>
        ) : null
      }
    >
      <p role="status" className={besked ? `pb-1 pt-2 text-[0.8125rem] leading-5 ${besked.fel ? "text-danger" : "text-ink-muted"}` : "sr-only"}>
        {besked ? text(besked.text) : ""}
      </p>
      <Skalrad skal={skal} />
      {innehall}

      <AndraMedlem
        medlem={andras}
        kalla={kalla}
        produkter={produkter ?? []}
        stang={() => setAndras(null)}
        sparad={(meddelande) => {
          setAndras(null);
          setBesked({ text: meddelande, fel: false });
          void hamta();
        }}
      />
      <BjudIn
        oppen={dialog}
        kalla={kalla}
        produkter={produkter ?? []}
        stang={() => setDialog(false)}
        skapad={(meddelande) => {
          setDialog(false);
          setBesked({ text: meddelande, fel: false });
          void hamta();
        }}
      />
      <Bekraftelse
        oppen={tasBort != null}
        titel={text({ sv: "Ta bort inbjudan?", en: "Remove the invite?" })}
        poster={tasBort ? [{ id: tasBort.id, namn: tasBort.label, under: text(ROLLNAMN[rollAv(tasBort.role)]) }] : []}
        forklaring={text({
          sv: "Adressen läggs inte till i arbetsytan när ett konto skapas med den. Den går att bjuda in igen.",
          en: "The address is not added to the workspace when an account is created with it. It can be invited again."
        })}
        handling={text({ sv: "Ta bort inbjudan", en: "Remove invite" })}
        farlig
        upptagen={tarBort}
        bekrafta={() => void taBort()}
        stang={() => setTasBort(null)}
      />
    </Sektion>
  );
}

/**
 * Insynen för en säljare eller läsare: alla produkter eller valda, bara leads där
 * personen är ansvarig, och för säljaren om hen får köra Iris. Utan produkter att
 * välja bland (ingen Leads, eller listan gick inte att hämta) gäller alla produkter.
 */
function InsynFalt({
  roll,
  insyn,
  satt,
  produkter,
  fel,
  avstangd
}: Readonly<{
  roll: Roll;
  insyn: Teaminsyn;
  satt: (i: Teaminsyn) => void;
  produkter: readonly Teamprodukt[];
  fel: Text | null;
  avstangd: boolean;
}>) {
  const { text } = useLocale();
  const valda = new Set(insyn.produkter ?? []);
  const vaxla = (id: string) => {
    const nya = new Set(valda);
    if (nya.has(id)) nya.delete(id);
    else nya.add(id);
    satt({ ...insyn, produkter: produkter.filter((p) => nya.has(p.id)).map((p) => p.id) });
  };
  return (
    <fieldset className="flex flex-col gap-3 border-t border-ink/[0.07] pt-4">
      <legend className="pb-1 text-[0.875rem] font-semibold text-ink">{text({ sv: "Insyn", en: "Access" })}</legend>
      {produkter.length > 0 ? (
        <Selector
          label={text({ sv: "Produkter", en: "Products" })}
          size="md"
          value={insyn.produkter == null ? "alla" : "valda"}
          onChange={(v) => satt({ ...insyn, produkter: v === "valda" ? (insyn.produkter ?? []) : null })}
          options={[
            { value: "alla", label: text({ sv: "Alla produkter", en: "All products" }) },
            { value: "valda", label: text({ sv: "Valda produkter", en: "Chosen products" }) }
          ]}
          width="100%"
          isDisabled={avstangd}
        />
      ) : (
        <p className="text-[0.8125rem] leading-5 text-ink-muted">
          {text({
            sv: "Personen ser alla produkter. När arbetsytan har produkter i Leads går insynen att begränsa till några av dem.",
            en: "The person sees all products. Once the workspace has products in Leads, access can be limited to some of them."
          })}
        </p>
      )}
      {insyn.produkter != null ? (
        <div className="flex flex-col gap-2 pl-1" role="group" aria-label={text({ sv: "Valda produkter", en: "Chosen products" })}>
          {produkter.map((p) => (
            <CheckboxInput key={p.id} label={p.namn} value={valda.has(p.id)} onChange={() => vaxla(p.id)} isDisabled={avstangd} />
          ))}
          {fel ? (
            <p role="alert" className="text-[0.8125rem] leading-5 text-danger">
              {text(fel)}
            </p>
          ) : null}
        </div>
      ) : null}
      <CheckboxInput
        label={text({ sv: "Bara leads där personen är ansvarig", en: "Only leads the person is responsible for" })}
        description={text({
          sv: "Och bara körningar personen själv startat. Den som lägger till ett lead eller startar en körning blir ansvarig.",
          en: "And only runs the person started. Whoever adds a lead or starts a run becomes responsible."
        })}
        value={insyn.tilldelade}
        onChange={(v) => satt({ ...insyn, tilldelade: v })}
        isDisabled={avstangd}
      />
      {roll === "saljare" ? (
        <CheckboxInput
          label={text({ sv: "Får köra Iris", en: "May run Iris" })}
          description={text({ sv: "Starta och styra körningar inom insynen.", en: "Start and steer runs within the access." })}
          value={insyn.korIris}
          onChange={(v) => satt({ ...insyn, korIris: v })}
          isDisabled={avstangd}
        />
      ) : null}
    </fieldset>
  );
}

const rollval = (text: (t: Localized) => string) =>
  ROLLER.map((r) => ({ value: r, label: text(ROLLNAMN[r]), description: text(ROLLFORKLARING[r]) }));

/**
 * Bjud in: adressen, rollen och för en säljare eller läsare insynen. Felen sägs vid
 * fältet (samma regler som servern), serverns övriga besked överst i dialogen.
 * Dialogen stängs inte medan den sparar.
 */
function BjudIn({
  oppen,
  kalla,
  produkter,
  stang,
  skapad
}: Readonly<{
  oppen: boolean;
  kalla: Teamkalla;
  produkter: readonly Teamprodukt[];
  stang: () => void;
  skapad: (meddelande: Localized) => void;
}>) {
  const { text } = useLocale();
  const [epost, setEpost] = useState("");
  const [roll, setRoll] = useState<Roll>("saljare");
  const [insyn, setInsyn] = useState<Teaminsyn>(STANDARDINSYN);
  const [fel, setFel] = useState<{ epost?: Text; roll?: Text; insyn?: Text }>({});
  const [allmant, setAllmant] = useState<Text | null>(null);
  const [sparar, setSparar] = useState(false);

  useEffect(() => {
    if (!oppen) return;
    setEpost("");
    setRoll("saljare");
    setInsyn(STANDARDINSYN);
    setFel({});
    setAllmant(null);
  }, [oppen]);

  const avbryt = () => {
    if (!sparar) stang();
  };

  async function skicka(e?: React.FormEvent) {
    e?.preventDefault();
    if (sparar) return;
    const f: { epost?: Text; roll?: Text; insyn?: Text } = provaInbjudan(epost, roll);
    const insynsfel = harInsyn(roll) ? provaInsyn(insyn) : null;
    if (insynsfel) f.insyn = insynsfel;
    setFel(f);
    setAllmant(null);
    if (f.epost || f.roll || f.insyn) return;
    setSparar(true);
    try {
      const svar = await kalla.bjudIn(normaliseraEpost(epost), roll, harInsyn(roll) ? insyn : undefined);
      if (!svar.success) {
        const sv = svar.error ?? "";
        if (arEpostfel(sv)) setFel({ epost: kontobesked(sv) });
        else setAllmant(sv ? kontobesked(sv) : { sv: "Inbjudan gick inte att skapa.", en: "The invite could not be created." });
        return;
      }
      skapad(svar.message ? kontobesked(svar.message) : { sv: "Inbjudan skapad.", en: "Invite created." });
    } catch (orsak) {
      setAllmant(orsak instanceof Error && orsak.message ? kontobesked(orsak.message) : { sv: "Inbjudan gick inte att skapa.", en: "The invite could not be created." });
    } finally {
      setSparar(false);
    }
  }

  return (
    <Dialog isOpen={oppen} onOpenChange={(o) => !o && avbryt()} purpose="form" width={560}>
      <Layout
        header={
          <DialogHeader
            title={text({ sv: "Bjud in till arbetsytan", en: "Invite to the workspace" })}
            subtitle={text({
              sv: `Personen får ett mejl och läggs till när hen skapar sitt konto genom länken i mejlet. Har hen redan ett Snajp-konto läggs hen inte till av inbjudan: skriv då till ${KONTAKT_MEJL}.`,
              en: `The person gets an email and is added when they create their account through the link in the email. If they already have a Snajp account, the invite does not add them: write to ${KONTAKT_MEJL} instead.`
            })}
            onOpenChange={(o) => !o && avbryt()}
          />
        }
        content={
          <LayoutContent>
            <form id="team-bjud-in-form" onSubmit={(e) => void skicka(e)} noValidate className="flex flex-col gap-5">
              {allmant ? <Banner status="error" container="card" title={text({ sv: "Inbjudan skapades inte", en: "The invite was not created" })} description={text(allmant)} /> : null}
              <TextInput
                type="email"
                label={text({ sv: "E-post", en: "Email" })}
                value={epost}
                onChange={(v) => {
                  setEpost(v);
                  if (fel.epost) setFel((x) => ({ ...x, epost: undefined }));
                }}
                isRequired
                autoComplete="off"
                placeholder={text({ sv: "kollega@bolag.se", en: "colleague@company.com" })}
                width="100%"
                isDisabled={sparar}
                status={fel.epost ? { type: "error", message: text(fel.epost) } : undefined}
              />
              <Selector
                label={text({ sv: "Roll", en: "Role" })}
                size="md"
                value={roll}
                onChange={(v) => v && setRoll(v as Roll)}
                options={rollval(text)}
                width="100%"
                isDisabled={sparar}
                status={fel.roll ? { type: "error", message: text(fel.roll) } : undefined}
              />
              <p className="text-[0.8125rem] leading-5 text-ink-muted">{text(ROLLFORKLARING[roll])}</p>
              {harInsyn(roll) ? (
                <InsynFalt
                  roll={roll}
                  insyn={insyn}
                  satt={(i) => {
                    setInsyn(i);
                    if (fel.insyn) setFel((x) => ({ ...x, insyn: undefined }));
                  }}
                  produkter={produkter}
                  fel={fel.insyn ?? null}
                  avstangd={sparar}
                />
              ) : null}
              <p role="status" className="sr-only">
                {allmant ? text({ sv: `Inbjudan skapades inte. ${allmant.sv}`, en: `The invite was not created. ${allmant.en}` }) : ""}
              </p>
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={sparar} onClick={avbryt} />
              <Button label={text({ sv: "Bjud in", en: "Invite" })} variant="primary" type="submit" form="team-bjud-in-form" isLoading={sparar} />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}

/**
 * Ändra en medlems roll och insyn, eller en säljares eller läsares inbjudan (bara
 * insynen: en inbjudans roll byts genom att bjuda in igen). Servern prövar samma
 * sak i databasen: ägaren och den egna rollen byts inte.
 */
function AndraMedlem({
  medlem,
  kalla,
  produkter,
  stang,
  sparad
}: Readonly<{
  medlem: Teammedlem | null;
  kalla: Teamkalla;
  produkter: readonly Teamprodukt[];
  stang: () => void;
  sparad: (meddelande: Localized) => void;
}>) {
  const { text } = useLocale();
  const [roll, setRoll] = useState<Roll>("saljare");
  const [insyn, setInsyn] = useState<Teaminsyn>(STANDARDINSYN);
  const [insynsfel, setInsynsfel] = useState<Text | null>(null);
  const [allmant, setAllmant] = useState<Text | null>(null);
  const [sparar, setSparar] = useState(false);

  useEffect(() => {
    if (!medlem) return;
    const r = rollAv(medlem.role);
    setRoll(r === "owner" ? "admin" : r);
    setInsyn(medlem.insyn ?? STANDARDINSYN);
    setInsynsfel(null);
    setAllmant(null);
  }, [medlem]);

  const inbjudan = medlem?.status === "invited";
  const avbryt = () => {
    if (!sparar) stang();
  };

  async function spara(e?: React.FormEvent) {
    e?.preventDefault();
    if (!medlem || !kalla.andra || sparar) return;
    const f = harInsyn(roll) ? provaInsyn(insyn) : null;
    setInsynsfel(f);
    setAllmant(null);
    if (f) return;
    setSparar(true);
    try {
      const svar = await kalla.andra(medlem.id, { ...(inbjudan ? {} : { roll }), ...(harInsyn(roll) ? { insyn } : {}) });
      if (!svar.success) {
        const sv = svar.error ?? "";
        if (svar.kod === "tom_insyn") setInsynsfel(kontobesked(sv));
        else setAllmant(sv ? kontobesked(sv) : { sv: "Kunde inte spara.", en: "Could not save." });
        return;
      }
      sparad({
        sv: `${medlem.label}: ${kontobesked(svar.message ?? "Rollen och insynen är sparade.").sv}`,
        en: `${medlem.label}: ${kontobesked(svar.message ?? "Rollen och insynen är sparade.").en}`
      });
    } catch (orsak) {
      setAllmant(orsak instanceof Error && orsak.message ? kontobesked(orsak.message) : { sv: "Kunde inte spara.", en: "Could not save." });
    } finally {
      setSparar(false);
    }
  }

  return (
    <Dialog isOpen={medlem != null} onOpenChange={(o) => !o && avbryt()} purpose="form" width={560}>
      <Layout
        header={
          <DialogHeader
            title={text({ sv: "Ändra roll och insyn", en: "Change role and access" })}
            subtitle={
              medlem
                ? inbjudan
                  ? text({
                      sv: `${medlem.label} är inbjuden. Insynen gäller när kontot skapas; rollen byts genom att ta bort inbjudan och bjuda in igen.`,
                      en: `${medlem.label} is invited. The access applies once the account is created; the role is changed by removing the invite and inviting again.`
                    })
                  : text({
                      sv: `${medlem.label}. Ändringen gäller inom en halv minut, också för det som redan är öppet.`,
                      en: `${medlem.label}. The change applies within half a minute, also for what is already open.`
                    })
                : undefined
            }
            onOpenChange={(o) => !o && avbryt()}
          />
        }
        content={
          <LayoutContent>
            <form id="team-andra-form" onSubmit={(e) => void spara(e)} noValidate className="flex flex-col gap-5">
              {allmant ? <Banner status="error" container="card" title={text({ sv: "Inget sparades", en: "Nothing was saved" })} description={text(allmant)} /> : null}
              {inbjudan ? null : (
                <>
                  <Selector
                    label={text({ sv: "Roll", en: "Role" })}
                    size="md"
                    value={roll}
                    onChange={(v) => v && setRoll(v as Roll)}
                    options={rollval(text)}
                    width="100%"
                    isDisabled={sparar}
                  />
                  <p className="text-[0.8125rem] leading-5 text-ink-muted">{text(ROLLFORKLARING[roll])}</p>
                </>
              )}
              {harInsyn(roll) ? (
                <InsynFalt
                  roll={roll}
                  insyn={insyn}
                  satt={(i) => {
                    setInsyn(i);
                    setInsynsfel(null);
                  }}
                  produkter={produkter}
                  fel={insynsfel}
                  avstangd={sparar}
                />
              ) : (
                <p className="text-[0.8125rem] leading-5 text-ink-muted">
                  {text({ sv: "Admin ser alltid hela arbetsytan.", en: "Admins always see the whole workspace." })}
                </p>
              )}
              <p role="status" className="sr-only">
                {allmant ? text({ sv: `Inget sparades. ${allmant.sv}`, en: `Nothing was saved. ${allmant.en}` }) : ""}
              </p>
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={sparar} onClick={avbryt} />
              <Button label={text({ sv: "Spara", en: "Save" })} variant="primary" type="submit" form="team-andra-form" isLoading={sparar} />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}
