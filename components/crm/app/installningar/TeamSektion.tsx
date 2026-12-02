"use client";

import { useCallback, useEffect, useState } from "react";
import { CircleDot, Lock, RefreshCw, Shield, Trash2, UserPlus, Users } from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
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
  arEpostfel,
  kontobesked,
  normaliseraEpost,
  provaInbjudan,
  rollAv,
  teamrakning,
  teamratt,
  type Roll,
  type Teamkalla,
  type Teammedlem,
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
 * IN-083 (byta roll på en medlem, ta bort en medlem) byggs inte: det finns ingen
 * skrivväg för det, `profiles.role` sätts bara av inbjudan. Foten säger det.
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
          : null;
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");

  const [lista, setLista] = useState<Teammedlem[] | null>(null);
  const [laddfel, setLaddfel] = useState<Text | null>(null);
  const [laddar, setLaddar] = useState(false);
  const [dialog, setDialog] = useState(false);
  const [tasBort, setTasBort] = useState<Teammedlem | null>(null);
  const [tarBort, setTarBort] = useState(false);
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

  const rollcell = (m: Teammedlem) => <span className="whitespace-nowrap text-[0.8125rem] text-ink2">{text(ROLLNAMN[rollAv(m.role)])}</span>;

  const lagecell = (m: Teammedlem) => (
    <span className="inline-flex items-center gap-2 whitespace-nowrap text-[0.8125rem] text-ink2">
      <Prick ton={m.status === "invited" ? "ockra" : "mossa"} />
      {m.status === "invited" ? text({ sv: "Inbjuden, väntar", en: "Invited, waiting" }) : text({ sv: "Aktiv", en: "Active" })}
    </span>
  );

  const namncell = (m: Teammedlem) => (
    <span className="flex min-w-0 items-center gap-2.5 py-1">
      <Objektikon ikon={Users} ton={m.status === "invited" ? "ockra" : "mineral"} storlek={28} />
      <span data-medlem={m.id} tabIndex={-1} className="min-w-0 truncate text-[0.875rem] font-semibold text-ink">
        {m.label}
      </span>
    </span>
  );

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

  const kolumner: TableColumn<Teammedlem>[] = [
    { key: "label", header: <Kolumnrubrik ikon={Users}>{text({ sv: "Person", en: "Person" })}</Kolumnrubrik>, width: proportional(1, { minWidth: 240 }), renderCell: namncell },
    { key: "role", header: <Kolumnrubrik ikon={Shield}>{text({ sv: "Roll", en: "Role" })}</Kolumnrubrik>, width: pixel(170), renderCell: rollcell },
    { key: "status", header: <Kolumnrubrik ikon={CircleDot}>{text({ sv: "Läge", en: "Status" })}</Kolumnrubrik>, width: pixel(190), renderCell: lagecell },
    { key: "id", header: <span className="sr-only">{text({ sv: "Ta bort", en: "Remove" })}</span>, width: pixel(64), renderCell: taBortKnapp }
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
          sv: `Den inbjudna läggs till när hen skapar sitt konto med adressen. Har hen redan ett Snajp-konto läggs hen inte till av inbjudan: skriv då till ${KONTAKT_MEJL}. En medlems roll går inte att byta här, och en medlem går inte att ta bort här.`,
          en: `The invited person is added when they create their account with the address. If they already have a Snajp account, the invite does not add them: write to ${KONTAKT_MEJL} instead. A member's role cannot be changed here, and a member cannot be removed here.`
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
          sv: "Bjud in en kollega med adressen hen ska skapa sitt konto med. Läsbehörighet passar en extern kontakt som ska följa arbetet.",
          en: "Invite a colleague with the address they will create their account with. Read only suits an external contact who should follow the work."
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
              <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                {rollcell(m)}
                {lagecell(m)}
              </span>
            }
            endContent={taBortKnapp(m) ?? undefined}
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

      <BjudIn
        oppen={dialog}
        kalla={kalla}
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
 * Bjud in: adressen och rollen. Felen sägs vid fältet (samma regler som servern),
 * serverns övriga besked överst i dialogen. Dialogen stängs inte medan den sparar.
 */
function BjudIn({
  oppen,
  kalla,
  stang,
  skapad
}: Readonly<{ oppen: boolean; kalla: Teamkalla; stang: () => void; skapad: (meddelande: Localized) => void }>) {
  const { text } = useLocale();
  const [epost, setEpost] = useState("");
  const [roll, setRoll] = useState<Roll>("member");
  const [fel, setFel] = useState<{ epost?: Text; roll?: Text }>({});
  const [allmant, setAllmant] = useState<Text | null>(null);
  const [sparar, setSparar] = useState(false);

  useEffect(() => {
    if (!oppen) return;
    setEpost("");
    setRoll("member");
    setFel({});
    setAllmant(null);
  }, [oppen]);

  const avbryt = () => {
    if (!sparar) stang();
  };

  async function skicka(e?: React.FormEvent) {
    e?.preventDefault();
    if (sparar) return;
    const f = provaInbjudan(epost, roll);
    setFel(f);
    setAllmant(null);
    if (f.epost || f.roll) return;
    setSparar(true);
    try {
      const svar = await kalla.bjudIn(normaliseraEpost(epost), roll);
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
    <Dialog isOpen={oppen} onOpenChange={(o) => !o && avbryt()} purpose="form" width={520}>
      <Layout
        header={
          <DialogHeader
            title={text({ sv: "Bjud in till arbetsytan", en: "Invite to the workspace" })}
            subtitle={text({
              sv: `Personen läggs till när hen skapar sitt konto med adressen. Har hen redan ett Snajp-konto läggs hen inte till av inbjudan: skriv då till ${KONTAKT_MEJL}. Vi mejlar inte inbjudan, så säg till personen själv.`,
              en: `The person is added when they create their account with the address. If they already have a Snajp account, the invite does not add them: write to ${KONTAKT_MEJL} instead. We do not email the invite, so tell the person yourself.`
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
                options={ROLLER.map((r) => ({ value: r, label: text(ROLLNAMN[r]), description: text(ROLLFORKLARING[r]) }))}
                width="100%"
                isDisabled={sparar}
                status={fel.roll ? { type: "error", message: text(fel.roll) } : undefined}
              />
              <p className="text-[0.8125rem] leading-5 text-ink-muted">{text(ROLLFORKLARING[roll])}</p>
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
