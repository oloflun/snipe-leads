"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { CheckCheck, Globe, RotateCcw } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Timestamp } from "@astryxdesign/core/Timestamp";
import { Panelkort, grannfokus, useSmal, type Skrivratt } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { Utfallsrad } from "@/components/crm/app/installningar/iris/delar";
import { Belagglista, Jamforelse, Kallank, Saljmarken } from "@/components/crm/app/installningar/kunskapsbas/Belagg";
import { Hamtutfall } from "@/components/crm/app/installningar/kunskapsbas/Hamtutfall";
import { startbesked } from "@/components/crm/app/installningar/kunskapsbas/LaggTillSida";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { KATEGORI, klartext, skanningsfel, vard, varning } from "@/components/settings/WebbplatsForslag";
import { CrmFel } from "@/lib/crm/api";
import { SKANNING_POLL_MS, kb, kbFeltext, type Forslag, type Forslagslage } from "@/lib/crm/foretaget";
import { feltextForKod, forloppstext, kraverNyAdress, startadeInte } from "@/lib/crm/saljfakta";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Webbplatsskanningen och dess förslag (steg 5.2, IN-034 till IN-037, SU-127 till
 * SU-130). Facit för beteendet: components/settings/WebbplatsForslag.tsx.
 *
 * Skanningen läser kundens egen webbplats och skriver UTKAST: de blir artiklar
 * först när kunden lägger till dem, och kundens egna texter ändras aldrig.
 * Läget hämtas av sektionen (`useSkanning`), så att antalet förslag står i
 * vyvalet och förloppet följs vidare medan man står på Artiklar. Det står i
 * backenden och finns kvar efter en omladdning.
 *
 * Två kort under varandra: Webbplatsen (läget, förloppet, felet och knappen som
 * läser in den igen) och Förslagen (en rad per förslag med Lägg till och
 * Avvisa, och Lägg till alla). Utfallen står i kortets statusrad.
 *
 * P7: förloppet räknar sidorna (`forlopp`), ett fel väljer text på `fel_kod`,
 * och ett startförsök som aldrig kom igång (`startadeInte`) visas som
 * "hämtningen startade inte" med knappen som startar den, inte som en
 * hämtning som misslyckades. En klar hämtning visar vad den gjorde
 * (`Hamtutfall`). Ett säljförslag bär slag, produkt och belägg, och ett som
 * ändrar en artikel står bredvid den gamla, jämfört på citaten.
 */

/** Skanningens läge och de väntande förslagen. Hämtas igen var fjärde sekund medan skanningen pågår. */
export function useSkanning() {
  const [lage, setLage] = useState<Forslagslage | null>(null);
  const [fel, setFel] = useState<unknown>(null);

  const ladda = useCallback(async () => {
    try {
      const svar = await kb.forslag();
      setLage({ skanning: svar.skanning ?? null, forslag: svar.forslag ?? [] });
      setFel(null);
    } catch (orsak) {
      setFel(orsak);
    }
  }, []);

  useEffect(() => {
    void ladda();
  }, [ladda]);

  const pagar = lage?.skanning?.status === "pagar";
  useEffect(() => {
    if (!pagar) return;
    const tid = window.setInterval(() => void ladda(), SKANNING_POLL_MS);
    return () => window.clearInterval(tid);
  }, [pagar, ladda]);

  return { lage, fel, ladda };
}

/** Backendens gränser för adressen (schemas.KbSkannaRequest). */
const ADRESS_MIN = 4;
const ADRESS_MAX = 300;

/** "{sajt}" och "{n}" i en mening. */
const fyll = (mall: string, varden: Record<string, string | number>) => mall.replace(/\{(\w+)\}/g, (_, k: string) => String(varden[k] ?? ""));

const T = {
  pagar: {
    sv: "Vi läser {sajt} och skriver förslag till kunskapsbasen. Det brukar ta en till tre minuter, och ni kan lämna sidan under tiden.",
    en: "We are reading {sajt} and writing suggestions for the knowledge base. It usually takes one to three minutes, and you can leave this page meanwhile."
  },
  klarInget: {
    sv: "Skanningen av {sajt} är klar. Den läste {sidor} sidor men hittade inget som inte redan finns i kunskapsbasen.",
    en: "The scan of {sajt} is done. It read {sidor} pages but found nothing that is not already in the knowledge base."
  },
  klarIngetEnSida: {
    sv: "Skanningen av {sajt} är klar. Den läste 1 sida men hittade inget som inte redan finns i kunskapsbasen.",
    en: "The scan of {sajt} is done. It read 1 page but found nothing that is not already in the knowledge base."
  },
  klarIngetUtanAntal: {
    sv: "Skanningen av {sajt} är klar. Den hittade inget som inte redan finns i kunskapsbasen.",
    en: "The scan of {sajt} is done. It found nothing that is not already in the knowledge base."
  },
  klarAllt: { sv: "Alla förslag från {sajt} är hanterade.", en: "All suggestions from {sajt} have been handled." },
  klarVantar: { sv: "Skanningen av {sajt} är klar. Förslagen står nedanför.", en: "The scan of {sajt} is done. The suggestions are below." },
  felRubrik: { sv: "Webbplatsen gick inte att läsa: {sajt}", en: "The website could not be read: {sajt}" },
  ingress: {
    sv: "Skrivna ur {sajt}. De blir artiklar först när ni lägger till dem, och era egna texter ändras inte.",
    en: "Written from {sajt}. They become articles only when you add them, and your own texts are never changed."
  }
} satisfies Record<string, Localized>;

const INGRESS_UTAN_SKANNING: Localized = {
  sv: "De blir artiklar först när ni lägger till dem, och era egna texter ändras inte.",
  en: "They become articles only when you add them, and your own texts are never changed."
};

export function Webbplatsforslag({
  skanning: lage,
  skanningsfel: hamtfel,
  laddaOm,
  skriv,
  tillagt,
  visaArtiklar
}: Readonly<{
  skanning: Forslagslage | null;
  skanningsfel: unknown;
  laddaOm: () => Promise<void>;
  skriv: Skrivratt;
  /** Ett eller flera förslag blev artiklar: artikellistan hämtas om. */
  tillagt: () => void;
  /** Till artiklarna från webbplatsen (utfallets Granska dem). */
  visaArtiklar: () => void;
}>) {
  const { text } = useLocale();
  // Kundens produkter avgör vad hämtningen tar ut (lib/snajp/skanningsprofiler.ts).
  const { products } = useDashboard();
  const smal = useSmal();
  const [adress, setAdress] = useState("");
  const [adressfel, setAdressfel] = useState<Localized | null>(null);
  const [startar, setStartar] = useState(false);
  const [upptagen, setUpptagen] = useState<string | null>(null);
  const [skanutfall, setSkanutfall] = useState<{ text: Localized; fel: boolean } | null>(null);
  const [beslututfall, setBeslututfall] = useState<{ text: Localized; fel: boolean } | null>(null);

  const skanning = lage?.skanning ?? null;
  const forslag = lage?.forslag ?? [];
  const sajt = skanning ? vard(skanning.webbplats) : "";
  const sidor = skanning ? (skanning.lasbara_sidor ?? skanning.sidor) : null;

  async function skanna(webbplats: string) {
    const ren = webbplats.trim();
    if (!skriv.far || startar) return;
    if (!ren) {
      setAdressfel({ sv: "Skriv er webbplats, till exempel exempel.se.", en: "Enter your website, for example example.se." });
      return;
    }
    // Backendens gräns (KbSkannaRequest, 4 till 300 tecken). Ett avslag där sparas aldrig som en skanning, så det sägs här (IN-035).
    if (ren.length < ADRESS_MIN || ren.length > ADRESS_MAX) {
      setAdressfel(
        ren.length < ADRESS_MIN
          ? { sv: "Adressen är för kort. Skriv hela adressen, till exempel exempel.se.", en: "The address is too short. Enter the whole address, for example example.se." }
          : { sv: "Adressen är längre än 300 tecken. Skriv bara webbplatsens adress.", en: "The address is longer than 300 characters. Enter only the website address." }
      );
      return;
    }
    setAdressfel(null);
    setSkanutfall(null);
    setBeslututfall(null);
    setStartar(true);
    try {
      const svar = await kb.skanna(ren, products);
      // En hämtning pågår redan (202 `kod: pagar`): ingen ny startades, och kunden får veta det.
      if (svar.kod === "pagar") setSkanutfall(startbesked(svar, null));
      setAdress("");
    } catch (orsak) {
      // Ett avslag i handlern (422) sparas av backenden som en skanning med skälet, och syns i kortet efter hämtningen.
      // Ett avslag i schemat (fälten) sparas inte: det sägs vid fältet. `webbplats_saknas` sparas inte heller.
      if (orsak instanceof CrmFel && orsak.status === 422 && orsak.falt.length > 0) {
        setAdressfel({ sv: "Adressen går inte att läsa. Skriv bara webbplatsens adress, till exempel exempel.se.", en: "The address cannot be read. Enter only the website address, for example example.se." });
      } else if (orsak instanceof CrmFel && orsak.kod === "webbplats_saknas") setAdressfel(kbFeltext(orsak));
      else if (!(orsak instanceof CrmFel && orsak.status === 422 && startadeInte(orsak.kod ?? "adress_olaslig"))) setSkanutfall({ text: kbFeltext(orsak), fel: true });
    } finally {
      await laddaOm();
      setStartar(false);
    }
  }

  async function besluta(ids: string[], beslut: "lagg_till" | "avvisa", nyckel: string, rad?: Element | null) {
    if (!skriv.far || upptagen) return;
    setUpptagen(nyckel);
    setBeslututfall(null);
    // Tar beslutet de sista förslagen försvinner kortet med listan: fokus går då till webbplatskortets fält eller knapp.
    const tomNu = ids.length >= forslag.length;
    const fokusVidare = grannfokus(tomNu ? null : rad, "button", tomNu ? "#kb-webbplats-form input, #kb-webbplats-knapp button" : "#kb-forslag-lista");
    try {
      const svar = await kb.besluta(ids, beslut);
      const tillagda = svar.tillagda?.length ?? 0;
      const redan = svar.fanns_redan?.length ?? 0;
      const avvisade = svar.avvisade?.length ?? 0;
      const delar: Localized[] = [];
      if (tillagda === 1) delar.push({ sv: "Förslaget lades till i kunskapsbasen.", en: "The suggestion was added to the knowledge base." });
      else if (tillagda > 1) delar.push({ sv: `${tillagda} förslag lades till i kunskapsbasen.`, en: `${tillagda} suggestions were added to the knowledge base.` });
      if (redan === 1) delar.push({ sv: "Ett förslag fanns redan med samma rubrik och lades inte till.", en: "One suggestion already existed with the same title and was not added." });
      else if (redan > 1) delar.push({ sv: `${redan} förslag fanns redan med samma rubrik och lades inte till.`, en: `${redan} suggestions already existed with the same title and were not added.` });
      if (beslut === "avvisa" && avvisade === 1) delar.push({ sv: "Förslaget är avvisat.", en: "The suggestion was dismissed." });
      if (delar.length) setBeslututfall({ text: { sv: delar.map((d) => d.sv).join(" "), en: delar.map((d) => d.en).join(" ") }, fel: false });
      if (tillagda) tillagt();
      await laddaOm();
      fokusVidare?.();
    } catch (orsak) {
      setBeslututfall({ text: kbFeltext(orsak), fel: true });
    } finally {
      setUpptagen(null);
    }
  }

  if (!lage && hamtfel) {
    return (
      <div className="pt-2">
        <Felruta fel={hamtfel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void laddaOm()} />} />
      </div>
    );
  }

  if (!lage) {
    return (
      <div className="flex flex-col gap-4 pt-2" role="status" aria-busy="true" aria-label={text({ sv: "Hämtar förslagen", en: "Loading the suggestions" })}>
        <Skeleton width="100%" height={140} radius={4} />
        <Skeleton width="100%" height={220} radius={4} index={1} />
      </div>
    );
  }

  // Webbplatsens kort: läget och vad man kan göra. Formuläret står när ingen skanning körts, och efter ett fel.
  const formular = (
    <form
      id="kb-webbplats-form"
      noValidate
      className="flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        void skanna(adress);
      }}
    >
      <div className="min-w-0 flex-1 sm:max-w-[360px]">
        <TextInput
          // Efter ett fel läser knappen under samma webbplats igen; fältet är för en annan adress.
          label={skanning ? text({ sv: "Eller en annan adress", en: "Or another address" }) : text({ sv: "Webbplats", en: "Website" })}
          value={adress}
          onChange={(v) => {
            setAdress(v);
            if (adressfel) setAdressfel(null);
          }}
          placeholder={text({ sv: "exempel.se", en: "example.se" })}
          inputMode="url"
          autoComplete="url"
          width="100%"
          status={adressfel ? { type: "error", message: text(adressfel) } : undefined}
          isDisabled={!skriv.far || startar}
          disabledMessage={skriv.skal ?? undefined}
        />
      </div>
      <Button
        type="submit"
        variant={skanning ? "secondary" : "primary"}
        label={text({ sv: "Läs in webbplatsen", en: "Read the website" })}
        icon={<Icon icon={Globe} size="sm" />}
        isLoading={startar}
        isDisabled={!skriv.far}
        tooltip={skriv.skal ?? undefined}
      />
    </form>
  );

  // Ett startförsök som aldrig kom igång (onboardingens, eller ett nej som sparades) är inte en hämtning som föll.
  const startadeEj = skanning?.status === "fel" && startadeInte(skanning.fel_kod);
  // Ett nej som gällde adressen (granskningen S4): samma adress får samma nej, så knappen kräver en annan.
  const nyAdress = skanning?.status === "fel" && kraverNyAdress(skanning.fel_kod);
  function medNyAdress() {
    const ny = adress.trim();
    if (!ny || (skanning && vard(ny) === vard(skanning.webbplats))) {
      setAdressfel({
        sv: "Samma adress får samma svar. Skriv en annan adress i fältet, till exempel er egen webbplats.",
        en: "The same address gets the same answer. Enter another address in the field, for example your own website."
      });
      document.querySelector<HTMLInputElement>("#kb-webbplats-form input")?.focus();
      return;
    }
    void skanna(ny);
  }
  const forlopp = forloppstext(skanning?.forlopp);
  const felmening = skanning ? feltextForKod(skanning.fel_kod, skanning.fel ? skanningsfel(skanning.fel) : null) : null;
  const statusmarke = skanning ? (
    skanning.status === "pagar" ? (
      <Badge variant="yellow" label={text({ sv: "Läser", en: "Reading" })} />
    ) : startadeEj ? (
      <Badge variant="neutral" label={text({ sv: "Startade inte", en: "Did not start" })} />
    ) : skanning.status === "fel" ? (
      <Badge variant="red" label={text({ sv: "Gick inte", en: "Failed" })} />
    ) : (
      <Badge variant="green" label={text({ sv: "Klar", en: "Done" })} />
    )
  ) : undefined;

  const webbkort = (
    <Panelkort id="kb-webbplats-rubrik" titel={skanning ? sajt : text({ sv: "Läs in er webbplats", en: "Read your website" })} hoger={statusmarke}>
      <div className="flex flex-col gap-4">
        {!skanning ? (
          <p className="max-w-[70ch] text-[0.875rem] leading-6 text-ink2">
            {text({
              sv: "Vi läser er webbplats och skriver förslag till kunskapsbasen. De blir artiklar först när ni lägger till dem.",
              en: "We read your website and write suggestions for the knowledge base. They become articles only when you add them."
            })}
          </p>
        ) : skanning.status === "pagar" ? (
          <div className="flex flex-col gap-3">
            <p className="max-w-[70ch] text-[0.875rem] leading-6 text-ink2">
              {skanning.adresser?.length
                ? skanning.adresser.length === 1
                  ? text({ sv: "Vi läser sidan och skriver förslag till kunskapsbasen. Ni kan lämna sidan under tiden.", en: "We are reading the page and writing suggestions for the knowledge base. You can leave this page meanwhile." })
                  : text({ sv: `Vi läser ${skanning.adresser.length} sidor och skriver förslag till kunskapsbasen. Ni kan lämna sidan under tiden.`, en: `We are reading ${skanning.adresser.length} pages and writing suggestions for the knowledge base. You can leave this page meanwhile.` })
                : fyll(text(T.pagar), { sajt })}
            </p>
            {/* Förloppet ur backenden: sidorna räknas mot taket medan de läses, annars en mätare utan slut. */}
            <p className="text-[0.8125rem] text-ink-muted" role="status">
              {text(forlopp.text)}
            </p>
            {forlopp.max ? (
              <ProgressBar label={text({ sv: "Skanningen pågår", en: "The scan is running" })} isLabelHidden value={forlopp.varde ?? 0} max={forlopp.max} />
            ) : (
              <ProgressBar label={text({ sv: "Skanningen pågår", en: "The scan is running" })} isLabelHidden isIndeterminate />
            )}
          </div>
        ) : startadeEj ? (
          <div className="flex flex-col gap-1">
            <p className="text-[0.875rem] font-semibold text-ink">{text({ sv: "Hämtningen av webbplatsen startade inte", en: "The fetch of the website did not start" })}</p>
            {felmening ? <p className="max-w-[70ch] text-[0.875rem] leading-6 text-ink2">{text(felmening)}</p> : null}
          </div>
        ) : skanning.status === "fel" ? (
          <div className="flex flex-col gap-1">
            <p className="text-[0.875rem] font-semibold text-danger">{fyll(text(T.felRubrik), { sajt })}</p>
            {felmening ? <p className="max-w-[70ch] text-[0.875rem] leading-6 text-ink2">{text(felmening)}</p> : null}
          </div>
        ) : (
          <p className="max-w-[70ch] text-[0.875rem] leading-6 text-ink2">
            {forslag.length > 0
              ? fyll(text(T.klarVantar), { sajt })
              : skanning.forslag === 0
                ? fyll(text(sidor == null ? T.klarIngetUtanAntal : sidor === 1 ? T.klarIngetEnSida : T.klarInget), { sajt, sidor: sidor ?? "" })
                : fyll(text(T.klarAllt), { sajt })}
          </p>
        )}
        {skanning ? (
          <p className="text-[0.8125rem] text-ink-muted">
            {skanning.startad_av === "onboarding" ? text({ sv: "Startad av uppstarten ", en: "Started by the onboarding " }) : text({ sv: "Startad ", en: "Started " })}
            <Timestamp value={skanning.startad_at} format="relative" />
            {skanning.status === "klar" && sidor != null ? (sidor === 1 ? text({ sv: ", 1 sida läst", en: ", 1 page read" }) : text({ sv: `, ${sidor} sidor lästa`, en: `, ${sidor} pages read` })) : ""}
          </p>
        ) : null}
        {skanning?.status === "klar" && skanning.utfall ? <Hamtutfall utfall={skanning.utfall} visaArtiklar={visaArtiklar} /> : null}
        {!skanning || skanning.status === "fel" ? formular : null}
        {/* Utan förslagskortet står beslutens besked här, i en region som finns kvar när listan töms. */}
        <Utfallsrad utfall={forslag.length === 0 ? (beslututfall ?? skanutfall) : skanutfall}>
          {skanning && skanning.status !== "pagar" ? (
            <span id="kb-webbplats-knapp" className="contents">
              <Button
                variant={skanning.status === "fel" ? "primary" : "secondary"}
                label={
                  nyAdress
                    ? text({ sv: "Starta med en annan adress", en: "Start with another address" })
                    : startadeEj
                      ? text({ sv: "Starta hämtningen", en: "Start the fetch" })
                      : skanning.status === "fel"
                        ? text({ sv: "Försök igen", en: "Try again" })
                        : text({ sv: "Läs in igen", en: "Read again" })
                }
                icon={<Icon icon={RotateCcw} size="sm" />}
                isLoading={startar}
                isDisabled={!skriv.far}
                tooltip={
                  skriv.skal ??
                  (nyAdress
                    ? text({ sv: "Adressen fick ett nej. Skriv en annan adress i fältet och starta med den.", en: "The address was refused. Enter another address in the field and start with it." })
                    : text({
                        sv: "Läser webbplatsen på nytt. Förslag som redan finns eller har avvisats föreslås inte igen.",
                        en: "Reads the website again. Suggestions that already exist or were dismissed are not suggested again."
                      }))
                }
                onClick={() => (nyAdress ? medNyAdress() : void skanna(skanning.webbplats))}
              />
            </span>
          ) : null}
        </Utfallsrad>
      </div>
    </Panelkort>
  );

  const allaKnapp = (
    <Button
      size="sm"
      variant="primary"
      label={text({ sv: "Lägg till alla", en: "Add all" })}
      icon={<Icon icon={CheckCheck} size="sm" />}
      isLoading={upptagen === "alla"}
      isDisabled={!skriv.far || (upptagen != null && upptagen !== "alla")}
      tooltip={skriv.skal ?? undefined}
      onClick={() => void besluta(forslag.map((f) => f.id), "lagg_till", "alla")}
    />
  );

  return (
    <div className="flex flex-col gap-4 pt-2">
      {webbkort}
      {forslag.length > 0 ? (
        <Panelkort
          id="kb-forslag-rubrik"
          titel={skanning ? text({ sv: "Förslag från er webbplats", en: "Suggestions from your website" }) : text({ sv: "Förslag till kunskapsbasen", en: "Suggestions for the knowledge base" })}
          hoger={forslag.length > 1 && !smal ? allaKnapp : undefined}
        >
          <div className="flex flex-col gap-3">
            <p className="max-w-[70ch] text-[0.875rem] leading-6 text-ink-muted">{skanning ? fyll(text(T.ingress), { sajt }) : text(INGRESS_UTAN_SKANNING)}</p>
            {/* På telefon ryms knappen inte bredvid rubriken: den står under ingressen. */}
            {forslag.length > 1 && smal ? <div>{allaKnapp}</div> : null}
            {/* Utfallet överst: listan kan vara lång, och ett besked längst ned syns inte på telefon. */}
            <Utfallsrad utfall={beslututfall} />
            <ul id="kb-forslag-lista" tabIndex={-1} className="crm-autofokus flex flex-col" aria-labelledby="kb-forslag-rubrik">
              {forslag.map((f) => (
                <Forslagsrad key={f.id} f={f} upptagen={upptagen} skriv={skriv} besluta={besluta} />
              ))}
            </ul>
          </div>
        </Panelkort>
      ) : null}
    </div>
  );
}

function Forslagsrad({
  f,
  upptagen,
  skriv,
  besluta
}: Readonly<{
  f: Forslag;
  upptagen: string | null;
  skriv: Skrivratt;
  besluta: (ids: string[], beslut: "lagg_till" | "avvisa", nyckel: string, rad?: Element | null) => Promise<void>;
}>) {
  const { text } = useLocale();
  const rad = useRef<HTMLLIElement>(null);
  const kategori = KATEGORI[f.category];
  return (
    <li ref={rad} className="flex flex-col gap-3 border-b border-ink/[0.07] py-3.5 first:pt-1 last:border-b-0 sm:flex-row sm:items-start sm:justify-between">
      <div className="flex min-w-0 flex-col gap-1.5">
        <span className="flex min-w-0 flex-wrap items-center gap-2">
          <span className="min-w-0 break-words text-[0.875rem] font-semibold text-ink">{f.title}</span>
          {f.slag ? <Saljmarken slag={f.slag} produkt={f.produkt} /> : kategori ? <Badge variant="neutral" label={text(kategori)} /> : null}
          {f.ersatter ? <Badge variant="yellow" label={text({ sv: "Ändring", en: "Change" })} /> : null}
          {f.kalla === "chatt" ? <Badge variant="blue" label={text({ sv: "Från Hjälprutan", en: "From the help panel" })} /> : null}
        </span>
        {/* Säljförslag: faktan och citaten ur sidan, och vid en ändring jämförda med artikeln den ändrar. */}
        {f.belagg?.length && f.ersatter ? (
          <Jamforelse nytt={f.belagg} gammal={f.ersatter} />
        ) : f.belagg?.length ? (
          <Belagglista belagg={f.belagg} />
        ) : (
          <p className="line-clamp-3 max-w-[80ch] text-[0.875rem] leading-6 text-ink2">{klartext(f.content)}</p>
        )}
        {f.varningar.length ? (
          <p className="max-w-[80ch] text-[0.8125rem] leading-5 text-warning">
            {text({ sv: "Kontrollera: ", en: "Check: " })}
            {f.varningar.map((v) => text(varning(v))).join(" ")}
          </p>
        ) : null}
        {f.source_url && !f.belagg?.length ? <Kallank url={f.source_url} /> : null}
      </div>
      <div className="flex shrink-0 gap-2">
        <Button
          size="sm"
          variant="secondary"
          label={text({ sv: "Lägg till", en: "Add" })}
          aria-label={text({ sv: `Lägg till ${f.title}`, en: `Add ${f.title}` })}
          isLoading={upptagen === f.id}
          isDisabled={!skriv.far || (upptagen != null && upptagen !== f.id)}
          tooltip={skriv.skal ?? undefined}
          onClick={() => void besluta([f.id], "lagg_till", f.id, rad.current)}
        />
        <Button
          size="sm"
          variant="ghost"
          label={text({ sv: "Avvisa", en: "Dismiss" })}
          aria-label={text({ sv: `Avvisa ${f.title}`, en: `Dismiss ${f.title}` })}
          isLoading={upptagen === `${f.id}-avvisa`}
          isDisabled={!skriv.far || (upptagen != null && upptagen !== `${f.id}-avvisa`)}
          tooltip={skriv.skal ?? undefined}
          onClick={() => void besluta([f.id], "avvisa", `${f.id}-avvisa`, rad.current)}
        />
      </div>
    </li>
  );
}
