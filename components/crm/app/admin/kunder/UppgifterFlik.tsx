"use client";

/**
 * Fliken Uppgifter och kontakter på kundens sida (steg 5.15, AD-061 till AD-066):
 * Snajps egna kontaktpersoner hos kunden (inte leads) och kundregistret som
 * faktureringen, utskicksspärren och avtalsgrinden läser.
 *
 * Beteendet är dagens (app/admin/kunder/[id]/data/page.tsx och components/admin/Kunddata.tsx):
 * - Registret läses genom adminproxyn (`GET /tenants/{id}/kunddata`) och skrivs med
 *   samma server actions (`sparaKunddata`, `skapaKontakt`, `uppdateraKontakt`,
 *   `taBortKontakt`). Bara ändrade fält skickas; tom sträng nollställer.
 * - Varje fält bär sitt källmärke (Manuellt ifylld, Auto: onboardingen, Auto:
 *   registreringsdatum) eller varningen Saknas.
 * - Varningen Trafiken är stoppad räknas ur det backenden senast svarade, inte ur rutan
 *   (AD-064): att bocka i grinden utan att spara ändrar den inte.
 * - En kontaktperson tas bort utan bekräftelse, som i dag; raden försvinner när registret
 *   lästs om, och fokus går till raden efter.
 *
 * Kontaktpersonerna läggs till och ändras i en dialog med fältfel vid fältet
 * (BolagFormular är förebilden), i stället för dagens redigerbara rader.
 */
import { useEffect, useRef, useState } from "react";
import { KeyRound, Pencil, Plus, Trash2, Users } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import type { ISODateString } from "@astryxdesign/core/Calendar";
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput";
import { DateInput } from "@astryxdesign/core/DateInput";
import { Dialog, DialogHeader } from "@astryxdesign/core/Dialog";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { IconButton } from "@astryxdesign/core/IconButton";
import { Layout, LayoutContent, LayoutFooter } from "@astryxdesign/core/Layout";
import { HStack } from "@astryxdesign/core/Stack";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Kopierbar, Lankpiller, Panelkort, Personchip, grannfokus } from "@/components/crm/app/kit";
import type { Konto } from "@/lib/actions/adminkonton";
import { Radskelett } from "@/components/crm/app/oversiktdelar";
import { Felruta } from "@/components/crm/app/Sida";
import type { Kontakt, Kunddata } from "@/lib/actions/kunddata";
import { ADMIN, ordagrant } from "@/lib/admin/sprak";
import type { Adminkundkalla } from "@/lib/crm/adminkundkalla";
import { KONTAKTTAK, KUNDDATAFALT, andradeKunduppgifter, trafikStoppad, type Kunddatanyckel } from "@/lib/crm/adminkunder";
import { adminAnrop } from "@/lib/crm/adminanrop";
import { useLocale, type Localized } from "@/lib/i18n";

const FALTNAMN: Record<Kunddatanyckel, Localized> = {
  orgnr: { sv: "Organisationsnummer", en: "Company registration number" },
  telefon: { sv: "Telefonnummer", en: "Phone number" },
  faktureringsmejl: { sv: "Faktureringsmejl", en: "Billing email" },
  kund_sedan: { sv: "Kund sedan", en: "Customer since" },
  faktureringsadress: { sv: "Faktureringsadress", en: "Billing address" },
  foretagsadress: { sv: "Företagets adress", en: "Company address" },
  policy_url: { sv: "Integritetspolicy (URL)", en: "Privacy policy (URL)" },
  avtal_signerat: { sv: "Avtal signerat", en: "Contract signed" }
};

/** Integritetspolicyn är obligatorisk i kallmejlens sidfot: saknas den stoppar utskicksspärren varje utskick (AD-062). */
const POLICYHJALP: Localized = {
  sv: "Saknas adressen stoppas varje utskick för kunden.",
  en: "Without the address every mailing for the customer is stopped."
};

const KALLA: Record<string, Localized> = {
  manuell: { sv: "Manuellt ifylld", en: "Entered manually" },
  onboarding: { sv: "Auto: onboardingen", en: "Auto: onboarding" },
  system: { sv: "Auto: registreringsdatum", en: "Auto: registration date" }
};

const iso = (v: string): ISODateString | undefined => (/^\d{4}-\d{2}-\d{2}$/.test(v) ? (v as ISODateString) : undefined);

export function UppgifterFlik({ id, kalla }: Readonly<{ id: string; kalla: Adminkundkalla }>) {
  const { text } = useLocale();
  const [data, setData] = useState<Kunddata | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [forsok, setForsok] = useState(0);

  useEffect(() => {
    let avbruten = false;
    adminAnrop<Kunddata>(`/tenants/${encodeURIComponent(id)}/kunddata`, "kunddata")
      .then((d) => {
        if (avbruten) return;
        setData(d);
        setFel(null);
      })
      .catch((e) => !avbruten && setFel(e));
    return () => {
      avbruten = true;
    };
  }, [id, forsok]);

  const lasOm = () => setForsok((f) => f + 1);

  if (fel && !data) {
    return <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={lasOm} />} />;
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <Kontaktpersoner id={id} kontakter={data?.kontakter ?? null} kalla={kalla} lasOm={lasOm} />
      {data ? (
        <Kunduppgifter data={data} kalla={kalla} lasOm={lasOm} />
      ) : (
        <Panelkort id="kund-kunduppgifter" titel={text({ sv: "Kunduppgifter", en: "Customer details" })}>
          <Radskelett antal={6} />
        </Panelkort>
      )}
      <div className="lg:col-span-2">
        <Inloggningar id={id} kalla={kalla} />
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Inloggningarna (Anton 2026-12-04: admin ska kunna hjälpa en kund som inte kommer in)
// ---------------------------------------------------------------------------

const ROLLNAMN: Record<string, Localized> = {
  owner: { sv: "Ägare", en: "Owner" },
  admin: { sv: "Admin", en: "Admin" },
  member: { sv: "Medlem", en: "Member" },
  viewer: { sv: "Läsare", en: "Viewer" }
};

/**
 * Arbetsytans konton: inloggningsmejl, roll och om lösenord finns. Admin kan byta ett kontos
 * inloggningsmejl (en riktig adress i stället för en påhittad) och skapa en engångslänk för att sätta
 * lösenord (`/auth/reset`, 60 minuter), som öppnas i ett privat fönster eller skickas till kunden.
 * Inget lösenord passerar adminpanelen, och en plattformsadmins konto ändras aldrig härifrån
 * (lib/actions/adminkonton.ts).
 */
function Inloggningar({ id, kalla }: Readonly<{ id: string; kalla: Adminkundkalla }>) {
  const { text } = useLocale();
  const [konton, setKonton] = useState<Konto[] | null>(null);
  const [fel, setFel] = useState<string | null>(null);
  const [andrar, setAndrar] = useState<Konto | null>(null);
  const [lank, setLank] = useState<{ kontoId: string; lank: string; minuter: number } | null>(null);
  const [arbetar, setArbetar] = useState<string | null>(null);
  const [besked, setBesked] = useState<{ fel: boolean; text: string } | null>(null);

  useEffect(() => {
    let avbruten = false;
    kalla
      .hamtaKonton(id)
      .then((s) => {
        if (avbruten) return;
        if (s.error) setFel(s.error);
        else setKonton(s.konton ?? []);
      })
      .catch(() => !avbruten && setFel(text({ sv: "Inloggningarna gick inte att läsa.", en: "The sign-ins could not be loaded." })));
    return () => {
      avbruten = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `text` byter identitet med språket, inte med kunden.
  }, [id, kalla]);

  async function skapaLank(k: Konto) {
    setArbetar(k.id);
    setBesked(null);
    const s = await kalla.skapaLosenordslank(id, k.id).catch(() => ({ success: false, error: text({ sv: "Länken gick inte att skapa.", en: "The link could not be created." }), lank: undefined, giltigMinuter: undefined }));
    setArbetar(null);
    if (s.success && s.lank) setLank({ kontoId: k.id, lank: s.lank, minuter: s.giltigMinuter ?? 60 });
    else setBesked({ fel: true, text: s.error ? ordagrant(s.error).sv : text({ sv: "Länken gick inte att skapa.", en: "The link could not be created." }) });
  }

  return (
    <Panelkort id="kund-inloggningar" titel={text({ sv: "Inloggning", en: "Sign-in" })}>
      <div className="crm-panelinnehall flex flex-col gap-3">
        <p className="text-[0.8125rem] text-ink-muted">
          {text({
            sv: "Arbetsytans konton. Byt inloggningsmejl till kundens riktiga adress, eller skapa en länk där lösenordet sätts. Öppna länken i ett privat fönster, annars loggas du ut som admin, eller skicka den till kunden.",
            en: "The workspace's accounts. Change the sign-in email to the customer's real address, or create a link where the password is set. Open the link in a private window, or you will be signed out as admin, or send it to the customer."
          })}
        </p>
        {fel ? (
          <p role="alert" className="text-[0.875rem] text-danger">{fel}</p>
        ) : !konton ? (
          <Radskelett antal={2} />
        ) : konton.length === 0 ? (
          <p className="text-[0.875rem] text-ink-muted">{text({ sv: "Arbetsytan har inga konton.", en: "The workspace has no accounts." })}</p>
        ) : (
          <ul className="flex flex-col divide-y divide-ink/[0.08]">
            {konton.map((k) => (
              <li key={k.id} className="flex flex-col gap-2 py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex min-w-0 flex-col gap-0.5">
                    <span className="truncate text-[0.9375rem] font-semibold text-ink">{k.email ?? text({ sv: "Ingen e-post", en: "No email" })}</span>
                    <span className="flex flex-wrap items-center gap-1.5 text-[0.8125rem] text-ink-muted">
                      {k.namn ? <span>{k.namn}</span> : null}
                      {k.roll ? <Badge variant="neutral" label={text(ROLLNAMN[k.roll] ?? { sv: k.roll, en: k.roll })} /> : null}
                      <Badge variant={k.harLosenord ? "green" : "yellow"} label={k.harLosenord ? text({ sv: "Har lösenord", en: "Has a password" }) : text({ sv: "Inget lösenord", en: "No password" })} />
                      {k.plattformsadmin ? <Badge variant="neutral" label={text({ sv: "Plattformsadmin", en: "Platform admin" })} /> : null}
                    </span>
                  </div>
                  {k.plattformsadmin ? null : (
                    <HStack gap={2}>
                      <Button size="sm" variant="secondary" label={text({ sv: "Ändra e-post", en: "Change email" })} icon={<Icon icon={Pencil} size="sm" />} onClick={() => setAndrar(k)} />
                      <Button
                        size="sm"
                        variant="secondary"
                        label={k.harLosenord ? text({ sv: "Länk för nytt lösenord", en: "Link for a new password" }) : text({ sv: "Länk för att sätta lösenord", en: "Link to set a password" })}
                        icon={<Icon icon={KeyRound} size="sm" />}
                        isLoading={arbetar === k.id}
                        onClick={() => void skapaLank(k)}
                      />
                    </HStack>
                  )}
                </div>
                {lank?.kontoId === k.id ? (
                  <div className="flex flex-col gap-1 rounded-[10px] bg-ink/[0.04] px-3 py-2.5">
                    <span className="text-[0.8125rem] text-ink2">
                      {text({ sv: `Gäller en gång i ${lank.minuter} minuter. Öppna den i ett privat fönster eller skicka den till kunden.`, en: `Valid once for ${lank.minuter} minutes. Open it in a private window or send it to the customer.` })}
                    </span>
                    <Kopierbar varde={lank.lank} bryt label={text({ sv: "Kopiera länken", en: "Copy the link" })} />
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        )}
        {besked ? (
          <p role="status" className={besked.fel ? "text-[0.8125rem] text-danger" : "text-[0.8125rem] text-ink-muted"}>{besked.text}</p>
        ) : null}
      </div>
      <AndraEpost
        konto={andrar}
        stang={() => setAndrar(null)}
        spara={async (epost) => {
          if (!andrar) return null;
          const s = await kalla.andraInloggningsmejl(id, andrar.id, epost).catch(() => ({ success: false, error: text({ sv: "Adressen gick inte att spara.", en: "The address could not be saved." }), konto: undefined }));
          if (!s.success || !s.konto) return s.error ?? text({ sv: "Adressen gick inte att spara.", en: "The address could not be saved." });
          const ny = s.konto;
          setKonton((alla) => (alla ?? []).map((x) => (x.id === ny.id ? ny : x)));
          if (lank?.kontoId === ny.id) setLank(null);
          setBesked({ fel: false, text: text({ sv: `Inloggningsmejlet är nu ${ny.email}.`, en: `The sign-in email is now ${ny.email}.` }) });
          setAndrar(null);
          return null;
        }}
      />
    </Panelkort>
  );
}

function AndraEpost({ konto, stang, spara }: Readonly<{ konto: Konto | null; stang: () => void; spara: (epost: string) => Promise<string | null> }>) {
  const { text } = useLocale();
  const [epost, setEpost] = useState("");
  const [fel, setFel] = useState<string | null>(null);
  const [sparar, setSparar] = useState(false);
  useEffect(() => {
    if (konto) {
      setEpost("");
      setFel(null);
    }
  }, [konto]);
  async function skicka(e: React.FormEvent) {
    e.preventDefault();
    if (sparar) return;
    setSparar(true);
    const svar = await spara(epost);
    setSparar(false);
    if (svar) setFel(svar);
  }
  return (
    <Dialog isOpen={konto != null} onOpenChange={(o) => !o && !sparar && stang()} purpose="form" width={480}>
      <Layout
        header={<DialogHeader title={text({ sv: "Ändra inloggningsmejl", en: "Change sign-in email" })} onOpenChange={(o) => !o && !sparar && stang()} />}
        content={
          <LayoutContent>
            <form id="kund-andra-epost" onSubmit={skicka} noValidate className="flex flex-col gap-4">
              <p className="text-[0.875rem] text-ink2">
                {text({ sv: `Nu: ${konto?.email ?? "ingen e-post"}. Kontot loggar in med den nya adressen, och en tidigare lösenordslänk slutar gälla.`, en: `Now: ${konto?.email ?? "no email"}. The account signs in with the new address, and an earlier password link stops working.` })}
              </p>
              <TextInput
                label={text({ sv: "Ny e-postadress", en: "New email address" })}
                type="email"
                value={epost}
                onChange={(v) => {
                  setEpost(v);
                  setFel(null);
                }}
                isRequired
                hasAutoFocus
                width="100%"
                status={fel ? { type: "error", message: fel } : undefined}
              />
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" isDisabled={sparar} onClick={stang} />
              <Button type="submit" form="kund-andra-epost" variant="primary" label={text({ sv: "Spara", en: "Save" })} isLoading={sparar} isDisabled={!epost.trim()} />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}

// ---------------------------------------------------------------------------
// Kontaktpersonerna (AD-061, AD-066)
// ---------------------------------------------------------------------------

type Kontaktvarden = { namn: string; roll: string; mejl: string; telefon: string };
const TOM: Kontaktvarden = { namn: "", roll: "", mejl: "", telefon: "" };

function Kontaktpersoner({ id, kontakter, kalla, lasOm }: Readonly<{ id: string; kontakter: Kontakt[] | null; kalla: Adminkundkalla; lasOm: () => void }>) {
  const { text } = useLocale();
  const [dialog, setDialog] = useState<{ kontakt: Kontakt | null } | null>(null);
  const [tarBort, setTarBort] = useState<string | null>(null);
  const [besked, setBesked] = useState<{ text: string; fel: boolean } | null>(null);
  const fokus = useRef<(() => void) | null>(null);

  // Raden är borta först när registret lästs om: då flyttas fokus till raden efter.
  useEffect(() => {
    if (fokus.current && kontakter && !kontakter.some((k) => k.id === tarBort)) {
      fokus.current();
      fokus.current = null;
      setTarBort(null);
    }
  }, [kontakter, tarBort]);

  async function taBort(k: Kontakt, knapp: Element | null) {
    if (tarBort) return;
    setTarBort(k.id);
    setBesked(null);
    const svar = await kalla.taBortKontakt(id, k.id).catch(() => ({ success: false, error: undefined }));
    if (!svar.success) {
      setTarBort(null);
      setBesked({ text: text(svar.error ? ordagrant(svar.error) : ADMIN.kundeInteTaBortKontakt), fel: true });
      return;
    }
    fokus.current = grannfokus(knapp, "[data-kontakt-andra]", "[data-kontakt-ny]");
    setBesked({ text: text({ sv: `${k.namn} är borttagen.`, en: `${k.namn} is removed.` }), fel: false });
    lasOm();
  }

  return (
    <Panelkort
      id="kund-kontakter"
      titel={text({ sv: "Kontaktpersoner", en: "Contacts" })}
      hoger={
        <span data-kontakt-ny className="contents">
          <Button size="sm" variant="secondary" icon={<Icon icon={Plus} size="sm" />} label={text({ sv: "Lägg till kontaktperson", en: "Add contact" })} onClick={() => setDialog({ kontakt: null })}>
            {text({ sv: "Lägg till", en: "Add" })}
          </Button>
        </span>
      }
      fot={text({ sv: "Snajps egna kontakter hos kunden, inte leads.", en: "Snajp's own contacts at the customer, not leads." })}
    >
      <div className="flex flex-col gap-2">
        {!kontakter ? (
          <Radskelett antal={3} />
        ) : kontakter.length === 0 ? (
          <EmptyState
            isCompact
            icon={<Icon icon={Users} size="lg" color="secondary" />}
            title={text({ sv: "Inga kontaktpersoner", en: "No contacts" })}
            actions={<Button variant="secondary" label={text({ sv: "Lägg till kontaktperson", en: "Add contact" })} onClick={() => setDialog({ kontakt: null })} />}
          />
        ) : (
          <ul className="flex flex-col divide-y divide-ink/[0.07]">
            {kontakter.map((k) => (
              <li key={k.id} className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1.5 py-2.5">
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <Personchip namn={k.namn} />
                  {k.roll ? <span className="pl-7 text-[0.8125rem] text-ink-muted">{k.roll}</span> : null}
                </span>
                <span className="flex flex-wrap items-center gap-1.5">
                  {k.mejl ? <Lankpiller slag="epost" varde={k.mejl} etikett={text({ sv: `Mejla ${k.namn}`, en: `Email ${k.namn}` })} /> : null}
                  {k.telefon ? <Lankpiller slag="telefon" varde={k.telefon} etikett={text({ sv: `Ring ${k.namn}`, en: `Call ${k.namn}` })} /> : null}
                </span>
                <span className="flex items-center gap-1">
                  <span data-kontakt-andra className="contents">
                    <IconButton variant="ghost" label={text({ sv: `Ändra ${k.namn}`, en: `Edit ${k.namn}` })} icon={<Icon icon={Pencil} size="sm" />} onClick={() => setDialog({ kontakt: k })} />
                  </span>
                  <IconButton
                    variant="ghost"
                    label={text({ sv: `Ta bort ${k.namn}`, en: `Remove ${k.namn}` })}
                    icon={<Icon icon={Trash2} size="sm" />}
                    isLoading={tarBort === k.id}
                    isDisabled={tarBort !== null && tarBort !== k.id}
                    onClick={(e) => void taBort(k, e.currentTarget)}
                  />
                </span>
              </li>
            ))}
          </ul>
        )}
        <p role="status" className={besked?.fel ? "text-[0.8125rem] text-danger" : "text-[0.8125rem] text-ink-muted"}>
          {besked?.text ?? ""}
        </p>
      </div>
      <Kontaktdialog
        oppen={dialog !== null}
        kontakt={dialog?.kontakt ?? null}
        id={id}
        kalla={kalla}
        stang={() => setDialog(null)}
        sparat={(namn, ny) => {
          setDialog(null);
          setBesked({ text: ny ? text({ sv: `${namn} är tillagd.`, en: `${namn} is added.` }) : text(ADMIN.sparatPunkt), fel: false });
          lasOm();
        }}
      />
    </Panelkort>
  );
}

function Kontaktdialog({
  oppen,
  kontakt,
  id,
  kalla,
  stang,
  sparat
}: Readonly<{ oppen: boolean; kontakt: Kontakt | null; id: string; kalla: Adminkundkalla; stang: () => void; sparat: (namn: string, ny: boolean) => void }>) {
  const { text } = useLocale();
  const [v, setV] = useState<Kontaktvarden>(TOM);
  const [namnfel, setNamnfel] = useState(false);
  const [fel, setFel] = useState<string | null>(null);
  const [sparar, setSparar] = useState(false);

  useEffect(() => {
    if (!oppen) return;
    setV(kontakt ? { namn: kontakt.namn, roll: kontakt.roll ?? "", mejl: kontakt.mejl ?? "", telefon: kontakt.telefon ?? "" } : TOM);
    setNamnfel(false);
    setFel(null);
  }, [oppen, kontakt]);

  const avbryt = () => {
    if (!sparar) stang();
  };

  async function spara(e: React.FormEvent) {
    e.preventDefault();
    // Ett andra klick eller Enter medan det sparas gör ingenting.
    if (sparar) return;
    if (!v.namn.trim()) {
      setNamnfel(true);
      return;
    }
    setSparar(true);
    setFel(null);
    const falt = { namn: v.namn.trim(), roll: v.roll.trim(), mejl: v.mejl.trim(), telefon: v.telefon.trim() };
    const svar = await (kontakt ? kalla.uppdateraKontakt(id, kontakt.id, falt) : kalla.skapaKontakt(id, falt)).catch(() => ({ success: false, error: text(ADMIN.sparandetNaddeInteFram) }));
    setSparar(false);
    if (!svar.success) {
      setFel(svar.error ?? text(kontakt ? ADMIN.kundeInteSparaKontakt : ADMIN.kundeInteLaggaTillKontakt));
      return;
    }
    sparat(falt.namn, !kontakt);
  }

  const falt = (k: keyof Kontaktvarden, etikett: Localized, typ?: "email" | "tel") => (
    <TextInput
      label={text(etikett)}
      type={typ}
      value={v[k]}
      onChange={(x) => {
        setV((y) => ({ ...y, [k]: x.slice(0, KONTAKTTAK[k]) }));
        if (k === "namn") setNamnfel(false);
      }}
      width="100%"
      isRequired={k === "namn"}
      status={k === "namn" && namnfel ? { type: "error", message: text(ADMIN.kontaktBehoverNamn) } : undefined}
    />
  );

  return (
    <Dialog isOpen={oppen} onOpenChange={(o) => !o && avbryt()} purpose="form" width={560}>
      <Layout
        header={<DialogHeader title={kontakt ? text({ sv: "Ändra kontaktperson", en: "Edit contact" }) : text({ sv: "Lägg till kontaktperson", en: "Add contact" })} onOpenChange={(o) => !o && avbryt()} />}
        content={
          <LayoutContent>
            <form id="crm-kontaktformular" onSubmit={(e) => void spara(e)} className="flex flex-col gap-4">
              {fel ? <Banner status="error" container="card" title={text({ sv: "Det gick inte att spara", en: "Could not save" })} description={fel} /> : null}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {falt("namn", { sv: "Namn", en: "Name" })}
                {falt("roll", { sv: "Roll", en: "Role" })}
                {falt("mejl", { sv: "Mejl", en: "Email" }, "email")}
                {falt("telefon", { sv: "Direktnummer", en: "Direct number" }, "tel")}
              </div>
              <div role="status" className="sr-only">
                {namnfel ? text(ADMIN.kontaktBehoverNamn) : ""}
              </div>
            </form>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack justify="end" gap={2}>
              <Button label={text({ sv: "Avbryt", en: "Cancel" })} variant="ghost" onClick={avbryt} isDisabled={sparar} />
              <Button type="submit" form="crm-kontaktformular" variant="primary" label={kontakt ? text({ sv: "Spara ändringarna", en: "Save changes" }) : text({ sv: "Lägg till", en: "Add" })} isLoading={sparar} />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );
}

// ---------------------------------------------------------------------------
// Kunduppgifterna och avtalsgrinden (AD-062 till AD-064)
// ---------------------------------------------------------------------------

function Kunduppgifter({ data, kalla, lasOm }: Readonly<{ data: Kunddata; kalla: Adminkundkalla; lasOm: () => void }>) {
  const { text } = useLocale();
  const sparade = (d: Kunddata): Record<string, string> => Object.fromEntries(KUNDDATAFALT.map((f) => [f.nyckel, d.falt[f.nyckel]?.varde ?? ""]));
  const [utgang, setUtgang] = useState<Record<string, string>>(() => sparade(data));
  const [varden, setVarden] = useState(utgang);
  const [kraverFran, setKraverFran] = useState(Boolean(data.tenant.kraver_avtal));
  const [kraver, setKraver] = useState(kraverFran);
  const forra = useRef({ utgang, kraverFran });

  // Registret lästes om (efter ett sparande eller en ändrad kontakt): utgångsläget blir det sparade,
  // och ett fält som inte rörts sedan förra läsningen följer med. Det man skrivit men inte sparat står kvar.
  useEffect(() => {
    const ny = sparade(data);
    const nyKraver = Boolean(data.tenant.kraver_avtal);
    const fore = forra.current;
    setVarden((v) => Object.fromEntries(Object.keys(ny).map((k) => [k, (v[k] ?? "") === (fore.utgang[k] ?? "") ? ny[k] : v[k]])));
    setKraver((k) => (k === fore.kraverFran ? nyKraver : k));
    setUtgang(ny);
    setKraverFran(nyKraver);
    forra.current = { utgang: ny, kraverFran: nyKraver };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data]);
  const [sparar, setSparar] = useState(false);
  const [besked, setBesked] = useState<{ text: string; fel: boolean } | null>(null);
  const stoppad = trafikStoppad(data);

  async function spara() {
    // Ett andra klick eller Enter medan det sparas gör ingenting.
    if (sparar) return;
    const andrade = andradeKunduppgifter(varden, utgang, kraver, kraverFran);
    if (!andrade) {
      setBesked({ text: text(ADMIN.ingetAndrat), fel: false });
      return;
    }
    setSparar(true);
    setBesked(null);
    try {
      const svar = await kalla.sparaKunddata(data.tenant.id, andrade);
      if (svar.success) {
        setBesked({ text: text(ADMIN.sparatPunkt), fel: false });
        // Källmärkena och varningen om trafiken räknas ur det sparade: läs om registret.
        lasOm();
      } else setBesked({ text: text(svar.error ? ordagrant(svar.error) : ADMIN.kundeInteSpara), fel: true });
    } catch {
      setBesked({ text: text(ADMIN.sparandetNaddeInteFram), fel: true });
    } finally {
      setSparar(false);
    }
  }

  const markning = (nyckel: Kunddatanyckel) => {
    const kalla_ = data.falt[nyckel]?.kalla ?? null;
    return kalla_ ? <Badge variant="neutral" label={KALLA[kalla_] ? text(KALLA[kalla_]) : kalla_} /> : <Badge variant="warning" label={text({ sv: "Saknas", en: "Missing" })} />;
  };

  return (
    <Panelkort id="kund-kunduppgifter" titel={text({ sv: "Kunduppgifter", en: "Customer details" })} fot={text({ sv: "Fakturering, kontaktvägar och avtalet. Agentens beteende ställs in under Agentprofil och tillägg.", en: "Billing, contact routes and the contract. The agent's behaviour is set under Agent profile and add-ons." })}>
      <div className="flex flex-col gap-4">
        {/* AD-064: varningen gäller det sparade läget, inte rutan nedan. */}
        {stoppad ? (
          <Banner
            status="error"
            container="card"
            title={text({ sv: "Trafiken är stoppad", en: "Traffic is stopped" })}
            description={text({ sv: "Chatt, inkommande mejl och kanaler vägras tills ett datum står i Avtal signerat.", en: "Chat, inbound email and channels are refused until Contract signed has a date." })}
          />
        ) : null}
        <div className="grid grid-cols-1 gap-x-4 gap-y-3 sm:grid-cols-2">
          {KUNDDATAFALT.map((f) => {
            const brett = f.nyckel === "faktureringsadress" || f.nyckel === "foretagsadress" || f.nyckel === "policy_url";
            return (
              <div key={f.nyckel} className={brett ? "flex min-w-0 flex-col gap-1.5 sm:col-span-2" : "flex min-w-0 flex-col gap-1.5"}>
                <span className="flex min-h-5 items-center">{markning(f.nyckel)}</span>
                {f.typ === "datum" ? (
                  <DateInput
                    label={text(FALTNAMN[f.nyckel])}
                    value={iso(varden[f.nyckel] ?? "")}
                    onChange={(x) => {
                      setVarden((y) => ({ ...y, [f.nyckel]: x ?? "" }));
                      setBesked(null);
                    }}
                    weekStartsOn="mon"
                    format="date"
                    hasClear
                    isOptional
                    width="100%"
                  />
                ) : (
                  <TextInput
                    label={text(FALTNAMN[f.nyckel])}
                    description={f.nyckel === "policy_url" ? text(POLICYHJALP) : undefined}
                    type={f.nyckel === "faktureringsmejl" ? "email" : f.nyckel === "telefon" ? "tel" : f.nyckel === "policy_url" ? "url" : undefined}
                    value={varden[f.nyckel] ?? ""}
                    onChange={(x) => {
                      setVarden((y) => ({ ...y, [f.nyckel]: x.slice(0, f.max) }));
                      setBesked(null);
                    }}
                    width="100%"
                  />
                )}
              </div>
            );
          })}
        </div>
        <CheckboxInput
          label={text({ sv: "Kräv signerat avtal innan trafik släpps fram", en: "Require a signed contract before traffic is let through" })}
          description={text({ sv: "Standard för nya kunder. Grinden släpper trafiken när Avtal signerat har ett datum.", en: "The default for new customers. The gate lets traffic through once Contract signed has a date." })}
          value={kraver}
          onChange={(x) => {
            setKraver(x);
            setBesked(null);
          }}
        />
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="primary" label={text({ sv: "Spara kunduppgifter", en: "Save customer details" })} isLoading={sparar} onClick={() => void spara()} />
          <span role="status" className={besked?.fel ? "text-[0.8125rem] text-danger" : "text-[0.8125rem] text-ink-muted"}>
            {besked?.text ?? ""}
          </span>
        </div>
      </div>
    </Panelkort>
  );
}
