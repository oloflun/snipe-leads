"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@astryxdesign/core/Button";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Panelkort, useSkrivratt } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { meddelaBeredskapAndrad } from "@/components/crm/app/beredskap";
import { useOsparat } from "@/components/crm/app/installningar/Osparat";
import { Utfallsrad, useKortsparning } from "@/components/crm/app/installningar/iris/delar";
import { faltAttRatta, VisatVidFalt } from "@/lib/crm/sparfel";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { policyObekraftad, type Kunduppgifter } from "@/lib/crm/beredskap";
import { CrmFel } from "@/lib/crm/api";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Uppgifterna i utskicken (P1 Redo att skicka, planen 2026-12-04): företagsnamnet,
 * org.nr, postadressen och länken till integritetspolicyn, som foten under varje
 * leadsmejl visar. Sändspärren stoppar varje mejl utan namnet och varje mejl till
 * en namngiven person utan policylänken; före P1 fanns fälten bara i adminens
 * kundregister.
 *
 * En policylänk som sökningen hittade på kundens webbplats är märkt (`policy_url_kalla`):
 * fältet ber kunden kontrollera den, och Spara är öppen så att den går att bekräfta
 * oförändrad. När kunden sparat länken är den kundens och märkningen borta.
 *
 * `GET`/`PUT /api/kunduppgifter` (snajp-support/app/api/beredskap.py). Fälten har
 * id:n (`kund-foretagsnamn`, `kund-policy` …) så att länkarna ur beredskapen
 * (Kom igång, felraden, Godkänn) landar på rätt fält. Läsrollen och kundbesöket
 * ser fälten låsta med skälet (`useSkrivratt`).
 */

type Falt = "foretagsnamn" | "orgnr" | "foretagsadress" | "policy_url";
type Varden = Record<Falt, string>;

const ANKARE: Record<Falt, string> = {
  foretagsnamn: "kund-foretagsnamn",
  orgnr: "kund-orgnr",
  foretagsadress: "kund-adress",
  policy_url: "kund-policy"
};

const fran = (u: Kunduppgifter): Varden => ({
  foretagsnamn: u.foretagsnamn ?? "",
  orgnr: u.orgnr ?? "",
  foretagsadress: u.foretagsadress ?? "",
  policy_url: u.policy_url ?? ""
});

/** Backendens gränser (`KunduppgifterRequest`): ett längre värde säger fältet till här i stället för ett allmänt fel. */
const MAX: Record<Falt, number> = { foretagsnamn: 200, orgnr: 20, foretagsadress: 500, policy_url: 500 };

const FOR_LANGT = (max: number): Localized => ({ sv: `Högst ${max} tecken.`, en: `At most ${max} characters.` });

const HITTAD_LANK: Localized = {
  sv: "Hittad på er webbplats. Kontrollera att den stämmer och spara.",
  en: "Found on your website. Check that it is right and save."
};

const NAMN_SAKNAS: Localized = {
  sv: "Fyll i företagsnamnet. Mottagaren ska se vem som skriver.",
  en: "Enter the company name. The recipient must see who is writing."
};

/**
 * Företagsnamnet i foten (ss_tenants) och arbetsytans namn (kortet Arbetsytan,
 * uppstartens workspaces-rad) är två fält. Skiljer de sig åt säger beskrivningen
 * varför, så att sidan inte visar två namn utan förklaring.
 */
function namnbeskrivning(sparatNamn: string, arbetsyta: string | null): Localized {
  const bas: Localized = { sv: "Utan namnet stoppas varje utskick.", en: "Without the name every email is stopped." };
  const ett = (x: string) => x.split(/\s+/).filter(Boolean).join(" ").toLocaleLowerCase("sv");
  if (!arbetsyta || !sparatNamn.trim() || ett(sparatNamn) === ett(arbetsyta)) return bas;
  return {
    sv: `${bas.sv} Mottagaren ser det här namnet. Arbetsytan heter "${arbetsyta}" och det namnet syns bara för er.`,
    en: `${bas.en} The recipient sees this name. The workspace is called "${arbetsyta}", and that name is only shown to you.`
  };
}

export function UtskicksuppgifterKort() {
  const { text } = useLocale();
  const skriv = useSkrivratt();
  const { workspaceName } = useDashboard();
  const [sparat, setSparat] = useState<Kunduppgifter | null>(null);
  const [laddfel, setLaddfel] = useState<unknown>(null);
  const [forsok, setForsok] = useState(0);
  const [v, setV] = useState<Varden>({ foretagsnamn: "", orgnr: "", foretagsadress: "", policy_url: "" });
  const [faltfel, setFaltfel] = useState<Partial<Record<Falt, Localized>>>({});
  const { sparar, utfall, setUtfall, kor } = useKortsparning();
  const start = useMemo(() => (sparat ? fran(sparat) : null), [sparat]);
  const andrad = start ? (Object.keys(start) as Falt[]).some((k) => v[k].trim() !== start[k].trim()) : false;
  useOsparat("kund-uppgifter", { sv: "uppgifterna i utskicken", en: "the details in your emails" }, andrad);
  // Sökningens träff, orörd i fältet: kunden bekräftar den genom att spara.
  const obekraftad = Boolean(start) && policyObekraftad(sparat) && v.policy_url.trim() === start!.policy_url.trim();
  const las = !skriv.far;

  // `forsok` räknas upp av Försök igen i felrutan, så att hämtningen körs om.
  useEffect(() => {
    let levande = true;
    setLaddfel(null);
    irisAnrop<Kunduppgifter>("/kunduppgifter")
      .then((u) => {
        if (!levande) return;
        setSparat(u);
        setV(fran(u));
      })
      .catch((e: unknown) => levande && setLaddfel(e));
    return () => {
      levande = false;
    };
  }, [forsok]);

  // En länk ur beredskapen (`#kund-policy`) landar på fältet när det finns: hashen
  // scrollar inte av sig själv, eftersom fälten renderas först när uppgifterna hämtats.
  const landat = useRef(false);
  useEffect(() => {
    if (!sparat || landat.current) return;
    landat.current = true;
    const hash = window.location.hash.slice(1);
    if (!hash || !Object.values(ANKARE).includes(hash)) return;
    const mal = document.getElementById(hash);
    mal?.scrollIntoView({ block: "center" });
    mal?.querySelector<HTMLInputElement>("input")?.focus({ preventScroll: true });
  }, [sparat]);

  const satt = (k: Falt, x: string) => {
    setV((f) => ({ ...f, [k]: x }));
    if (faltfel[k]) setFaltfel((f) => ({ ...f, [k]: undefined }));
  };

  async function spara(e: React.FormEvent) {
    e.preventDefault();
    if (sparar || !(andrad || obekraftad) || !start) return;
    const fel: Partial<Record<Falt, Localized>> = Object.fromEntries(
      (Object.keys(MAX) as Falt[]).filter((k) => v[k].trim().length > MAX[k]).map((k) => [k, FOR_LANGT(MAX[k])])
    );
    if (!v.foretagsnamn.trim()) fel.foretagsnamn = NAMN_SAKNAS;
    if (Object.keys(fel).length) {
      setFaltfel(fel);
      setUtfall({ text: faltAttRatta(Object.keys(fel).length), fel: true });
      return;
    }
    setFaltfel({});
    // Bara det som ändrats skickas: ett orört fält rörs inte i backenden.
    // Den hittade länken skickas också oförändrad: sparad av kunden är den kundens.
    const kropp = Object.fromEntries(
      (Object.keys(v) as Falt[]).filter((k) => v[k].trim() !== start[k].trim() || (k === "policy_url" && obekraftad)).map((k) => [k, v[k].trim()])
    );
    await kor(
      async () => {
        try {
          const svar = await irisAnrop<Kunduppgifter>("/kunduppgifter", { method: "PUT", body: JSON.stringify(kropp) });
          setSparat(svar);
          setV(fran(svar));
          meddelaBeredskapAndrad();
        } catch (orsak) {
          if (orsak instanceof CrmFel && orsak.kod && orsak.kod in ANKARE) {
            // Felet står vid fältet; raden vid knappen säger bara att ändringen inte sparades.
            setFaltfel({ [orsak.kod as Falt]: orsak.text });
            throw new VisatVidFalt(orsak);
          }
          throw orsak;
        }
      },
      { sv: "Sparat. Foten i nästa mejl som godkänns har de nya uppgifterna.", en: "Saved. The footer in the next approved email has the new details." }
    );
  }

  const falt = (k: Falt, etikett: Localized, beskrivning: Localized, mer?: Partial<React.ComponentProps<typeof TextInput>>) => (
    <div id={ANKARE[k]} data-falt={k} className="scroll-mt-24">
      <TextInput
        label={text(etikett)}
        description={text(beskrivning)}
        value={v[k]}
        onChange={(x) => satt(k, x)}
        width="100%"
        status={
          faltfel[k]
            ? { type: "error", message: text(faltfel[k]!) }
            : k === "policy_url" && obekraftad
              ? { type: "warning", message: text(HITTAD_LANK) }
              : undefined
        }
        isDisabled={las}
        disabledMessage={skriv.skal ?? undefined}
        isRequired={k === "foretagsnamn"}
        // "Valfritt" bara på fält som aldrig stoppar något (org.nr och postadress, Antons beslut
        // 2026-10-10). Policylänkens villkor står först i beskrivningen.
        isOptional={k === "orgnr" || k === "foretagsadress"}
        {...mer}
      />
    </div>
  );

  return (
    <Panelkort id="kund-uppgifter" titel={text({ sv: "Uppgifter i utskicken", en: "Details in your emails" })}>
      {laddfel ? (
        <Felruta fel={laddfel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => setForsok((n) => n + 1)} />} />
      ) : !sparat ? (
        <Text type="supporting" color="secondary">
          {text({ sv: "Hämtar uppgifterna …", en: "Loading the details …" })}
        </Text>
      ) : (
        <form onSubmit={spara} noValidate className="flex flex-col gap-5">
          <Text type="supporting" color="secondary">
            {text({
              sv: "Foten under varje leadsmejl visar de här uppgifterna, så att mottagaren ser vem som skriver och hur ni hanterar personuppgifter.",
              en: "The footer below every lead email shows these details, so the recipient sees who is writing and how you handle personal data."
            })}
          </Text>
          {falt(
            "foretagsnamn",
            { sv: "Företagsnamn", en: "Company name" },
            namnbeskrivning(sparat?.foretagsnamn ?? "", workspaceName),
            { autoComplete: "organization" }
          )}
          {falt("orgnr", { sv: "Org.nr", en: "Org. no." }, { sv: "Visas i foten när det finns.", en: "Shown in the footer when filled in." }, { placeholder: "556677-8899" })}
          {falt(
            "foretagsadress",
            { sv: "Postadress", en: "Postal address" },
            { sv: "Visas i foten när den finns.", en: "Shown in the footer when filled in." },
            { autoComplete: "street-address", placeholder: text({ sv: "Gatan 1, 123 45 Orten", en: "Street 1, 123 45 Town" }) }
          )}
          {falt(
            "policy_url",
            { sv: "Integritetspolicy", en: "Privacy policy" },
            {
              sv: "Krävs för mejl till namngivna personer: utan länken stoppas de. Mejl till adresser som info@ går ut ändå. Länka till policyn på er webbplats.",
              en: "Required for emails to named people: without the link they are stopped. Emails to addresses like info@ still go out. Link to the policy on your website."
            },
            { type: "url", placeholder: "https://" }
          )}
          <Utfallsrad utfall={utfall}>
            <Button
              type="submit"
              variant="primary"
              label={text({ sv: "Spara uppgifterna", en: "Save the details" })}
              isLoading={sparar}
              isDisabled={las || !(andrad || obekraftad)}
              tooltip={skriv.skal ?? (!(andrad || obekraftad) ? text({ sv: "Inget är ändrat.", en: "Nothing has changed." }) : undefined)}
            />
          </Utfallsrad>
        </form>
      )}
    </Panelkort>
  );
}
