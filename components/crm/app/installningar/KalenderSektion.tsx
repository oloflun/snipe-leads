"use client";

import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { CalendarOff, CalendarCheck2, FileText, ShieldCheck } from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Icon } from "@astryxdesign/core/Icon";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Panelkort } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { Skalrad, useKontolage } from "@/components/crm/app/installningar/Kontodelar";
import { Utfallsrad } from "@/components/crm/app/installningar/iris/delar";
import { LastITestlage } from "@/components/crm/app/testlage/Last";
import { installningsAnrop } from "@/lib/crm/iris/installningar";
import {
  BEHORIGHETER,
  IT_ADMIN_SIDA,
  POLICYLANK,
  UPPLYSNING,
  aterkomstUtfall,
  kalenderlage,
  type Franskopplingssvar,
  type Kalenderleverantor,
  type Kopplingssvar
} from "@/lib/crm/kalenderkoppling";
import { notisratt } from "@/lib/crm/konto";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Kalender (planen 2026-12-04, del F steg 10 och F0 steg 10 till 12), under Kontot
 * bredvid Notiser: gäller bara den inloggade. Användaren kopplar sin egen kalender
 * (antagande 7), ser vilket konto som är kopplat och vad Snajp får göra, och kopplar
 * från. Backenden: `GET /api/kalender/kopplingar`, `POST …/{leverantör}/start`,
 * `DELETE …/{id}` (snajp-support/app/api/kalenderkoppling.py).
 *
 * Upplysningen före samtycket: innan användaren skickas till Microsoft eller Google
 * står det i klartext vad Snajp läser, skapar och varför, med länk till
 * integritetspolicyn (samma löften som policyns avsnitt, lib/crm/kalenderkoppling.ts).
 * Kopplingen startar först när användaren tryckt Fortsätt i upplysningen.
 *
 * Utfallet av återanropet står i adressen (`?kalender=`, app/api/kalender/aterkomst),
 * så att det finns kvar efter en omladdning. Under ett kundbesök och i demovyn hämtas
 * ingenting: kopplingen hade varit plattformsadminens egen. I testläget är sektionen
 * låst med förklaring, som Kanaler.
 */
export function KalenderSektion({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  return (
    <Sektion>
      <Innehall bas={bas} />
    </Sektion>
  );
}

const STYCKE = "max-w-[62ch] text-[0.875rem] leading-relaxed text-ink2";

const KOPPLA: Record<Kalenderleverantor, Localized> = {
  microsoft: { sv: "Koppla Microsoft 365", en: "Connect Microsoft 365" },
  google: { sv: "Koppla Google Kalender", en: "Connect Google Calendar" },
  pahittad: { sv: "Koppla exempelkalendern", en: "Connect the example calendar" }
};

function Innehall({ bas }: Readonly<{ bas: string }>) {
  const { text } = useLocale();
  const r = notisratt(useKontolage());
  const params = useSearchParams();
  const [svar, setSvar] = useState<Kopplingssvar | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const [upptagen, setUpptagen] = useState(false);
  const [valjer, setValjer] = useState<Kalenderleverantor | null>(null);
  const [frankoppla, setFrankoppla] = useState(false);
  const [utfall, setUtfall] = useState<{ text: Localized; fel: boolean } | null>(() => aterkomstUtfall(params?.get("kalender")));
  const [microsoftAtkomst, setMicrosoftAtkomst] = useState<string[]>([]);

  const hamta = useCallback(async () => {
    if (!r.lasa) return;
    setFel(null);
    try {
      setSvar(await installningsAnrop<Kopplingssvar>("/kalender/kopplingar"));
    } catch (orsak) {
      setFel(orsak);
    }
  }, [r.lasa]);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  if (!r.lasa) {
    return (
      <div className="py-10">
        <EmptyState
          icon={<Icon icon={CalendarOff} size="lg" color="secondary" />}
          title={text({ sv: "Kalendern visas inte under ett kundbesök", en: "The calendar is not shown during a customer visit" })}
          description={text({
            sv: "Kalenderkopplingen gäller den som är inloggad. Under ett kundbesök är det du, så sektionen hade kopplat din egen kalender till kundens arbetsyta. Kundens användare kopplar sina själva.",
            en: "The calendar connection applies to whoever is signed in. During a customer visit that is you, so the section would have connected your own calendar to the customer's workspace. The customer's users connect their own."
          })}
        />
      </div>
    );
  }

  const skal = r.skal === "demo" ? text({ sv: "I demon kopplas ingen kalender.", en: "No calendar is connected in the demo." }) : null;
  const far = r.far && !upptagen;

  async function starta(namn: Kalenderleverantor) {
    if (!far) return;
    setUpptagen(true);
    setUtfall(null);
    try {
      const { adress } = await installningsAnrop<{ adress: string }>(`/kalender/kopplingar/${namn}/start`, { method: "POST" });
      // Till leverantörens samtyckesruta. Tillbaka kommer användaren via /api/kalender/aterkomst.
      window.location.assign(adress);
    } catch (orsak) {
      setUtfall({ text: felText(orsak), fel: true });
      setUpptagen(false);
    }
  }

  async function kopplaFran(id: string) {
    if (!far) return;
    setUpptagen(true);
    setUtfall(null);
    try {
      const ut = await installningsAnrop<Franskopplingssvar>(`/kalender/kopplingar/${encodeURIComponent(id)}`, { method: "DELETE" });
      setMicrosoftAtkomst(ut.ta_bort_atkomst_hos ?? []);
      setUtfall({
        text: ut.aterkallad
          ? { sv: "Kalendern är frånkopplad, och åtkomsten är återkallad hos leverantören.", en: "The calendar is disconnected, and access is revoked at the provider." }
          : { sv: "Kalendern är frånkopplad. Snajps nycklar är raderade.", en: "The calendar is disconnected. Snajp's keys are deleted." },
        fel: false
      });
      setFrankoppla(false);
      await hamta();
    } catch (orsak) {
      setUtfall({ text: felText(orsak), fel: true });
    } finally {
      setUpptagen(false);
    }
  }

  if (fel && !svar) {
    return (
      <div className="pt-2">
        <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
      </div>
    );
  }

  if (!svar) {
    return (
      <div className="pt-2" role="status" aria-busy="true" aria-label={text({ sv: "Hämtar kalenderkopplingen", en: "Loading the calendar connection" })}>
        <Panelkort titel={text({ sv: "Din kalender", en: "Your calendar" })}>
          <div className="flex flex-col gap-3">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} width={`${70 - i * 12}%`} height={12} radius="rounded" index={i} />
            ))}
          </div>
        </Panelkort>
      </div>
    );
  }

  const { lage, koppling } = kalenderlage(svar);
  const leverantorer = svar.leverantorer;

  const upplysning = (
    <div className="flex flex-col gap-3">
      <p className="text-[0.875rem] font-semibold text-ink">{text(UPPLYSNING.rubrik)}</p>
      <ul className="flex list-disc flex-col gap-2 pl-5 text-[0.875rem] leading-relaxed text-ink2 marker:text-ink-muted">
        {UPPLYSNING.punkter.map((p, i) => (
          <li key={i}>{text(p)}</li>
        ))}
      </ul>
    </div>
  );

  const lankar = (
    <div className="flex flex-wrap gap-2">
      <Button variant="ghost" size="sm" label={text({ sv: "Integritetspolicyn om kalendern", en: "The privacy policy on the calendar" })} icon={<Icon icon={FileText} size="sm" />} href={POLICYLANK} />
      <Button variant="ghost" size="sm" label={text({ sv: "För er IT-administratör", en: "For your IT administrator" })} icon={<Icon icon={ShieldCheck} size="sm" />} href={IT_ADMIN_SIDA} />
    </div>
  );

  const behorigheter = (namn: Kalenderleverantor) => (
    <div className="flex flex-col gap-2">
      <p className="text-[0.875rem] font-semibold text-ink">{text({ sv: "Vad Snajp får göra", en: "What Snajp may do" })}</p>
      <ul className="flex flex-col gap-2">
        {BEHORIGHETER[namn].map((b) => (
          <li key={b.namn} className="flex flex-col gap-0.5 text-[0.875rem] leading-relaxed text-ink2">
            <span>{text(b.text)}</span>
            <code className="text-[0.75rem] text-ink-muted">{b.namn}</code>
          </li>
        ))}
      </ul>
    </div>
  );

  const franknapp = koppling ? (
    frankoppla ? (
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[0.8125rem] text-ink-muted">
          {text({ sv: "Nycklarna raderas, och inga fler möten skapas i kalendern.", en: "The keys are deleted, and no more meetings are created in the calendar." })}
        </span>
        <Button variant="secondary" size="sm" label={text({ sv: "Avbryt", en: "Cancel" })} onClick={() => setFrankoppla(false)} isDisabled={upptagen} />
        <Button variant="destructive" size="sm" label={text({ sv: "Koppla från nu", en: "Disconnect now" })} isLoading={upptagen} onClick={() => void kopplaFran(koppling.id)} />
      </div>
    ) : (
      <Button variant="secondary" size="sm" label={text({ sv: "Koppla från", en: "Disconnect" })} isDisabled={!far} tooltip={skal ?? undefined} onClick={() => setFrankoppla(true)} />
    )
  ) : null;

  return (
    <LastITestlage
      bas={bas}
      vad={{
        sv: "I testläget kopplas ingen kalender, och inga möten skapas i någon kalender. Bekräftelsen av ett möte bär kalenderfilen som vanligt.",
        en: "In test mode no calendar is connected, and no meetings are created in any calendar. A meeting confirmation carries the calendar file as usual."
      }}
    >
      <div className="flex flex-col gap-4 pt-2">
        <Skalrad skal={skal} />
        {lage === "behover_kopplas_om" && koppling ? (
          <Banner
            status="warning"
            container="card"
            title={text({ sv: "Kalendern behöver kopplas om", en: "The calendar needs to be reconnected" })}
            description={text({
              sv: `Snajp kommer inte längre åt ${koppling.leverantor_namn}. Det händer när åtkomsten tagits bort hos leverantören eller gått ut. Tills du kopplar om skapas inga möten i kalendern, och bekräftelserna bär kalenderfilen som förut.`,
              en: `Snajp can no longer reach ${koppling.leverantor_namn}. This happens when access was removed at the provider or expired. Until you reconnect, no meetings are created in the calendar, and confirmations carry the calendar file as before.`
            })}
          />
        ) : null}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Panelkort titel={text({ sv: "Din kalender", en: "Your calendar" })}>
            <div className="flex flex-col gap-4">
              {lage === "kopplad" && koppling ? (
                <>
                  <p className="flex items-start gap-2 text-[0.875rem] leading-relaxed text-ink">
                    <span className="mt-0.5 shrink-0 text-success">
                      <Icon icon={CalendarCheck2} size="sm" color="inherit" />
                    </span>
                    <span>
                      {koppling.konto_epost
                        ? text({ sv: `Kopplad till ${koppling.leverantor_namn}, kontot ${koppling.konto_epost}.`, en: `Connected to ${koppling.leverantor_namn}, account ${koppling.konto_epost}.` })
                        : text({ sv: `Kopplad till ${koppling.leverantor_namn}.`, en: `Connected to ${koppling.leverantor_namn}.` })}
                    </span>
                  </p>
                  <p className={STYCKE}>
                    {text({
                      sv: "När ett möte med ett lead bekräftas och du håller mötena skapas det i din kalender, och inbjudan går därifrån till leadet. Iris föreslår bara tider då du är ledig.",
                      en: "When a meeting with a lead is confirmed and you host the meetings, it is created in your calendar, and the invitation goes from there to the lead. Iris only suggests times when you are free."
                    })}
                  </p>
                  {franknapp}
                </>
              ) : lage === "behover_kopplas_om" && koppling ? (
                <>
                  <p className={STYCKE}>
                    {text({ sv: "Koppla om för att Snajp ska skapa mötena i din kalender igen.", en: "Reconnect for Snajp to create the meetings in your calendar again." })}
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {leverantorer.some((l) => l.namn === koppling.leverantor) ? (
                      <Button variant="primary" size="sm" label={text({ sv: "Koppla om", en: "Reconnect" })} isDisabled={!far} tooltip={skal ?? undefined} onClick={() => setValjer(koppling.leverantor)} />
                    ) : null}
                    {franknapp}
                  </div>
                </>
              ) : leverantorer.length === 0 ? (
                <p className={STYCKE}>
                  {text({
                    sv: "Kalenderkopplingen är inte påslagen här ännu. Tills dess bär bekräftelsen av ett möte en kalenderfil som leadet lägger in själv.",
                    en: "The calendar connection is not switched on here yet. Until then, a meeting confirmation carries a calendar file the lead adds themselves."
                  })}
                </p>
              ) : (
                <>
                  <p className={STYCKE}>
                    {text({
                      sv: "Koppla din egen kalender, så skapar Snajp de möten du håller med leads där, med länk och inbjudan. Utan koppling bär bekräftelsen en kalenderfil.",
                      en: "Connect your own calendar, and Snajp creates the meetings you hold with leads there, with a link and an invitation. Without a connection the confirmation carries a calendar file."
                    })}
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {leverantorer.map((l) => (
                      <Button
                        key={l.namn}
                        variant={valjer === l.namn ? "primary" : "secondary"}
                        size="sm"
                        label={text(KOPPLA[l.namn])}
                        isDisabled={!far}
                        tooltip={skal ?? undefined}
                        onClick={() => setValjer(l.namn)}
                      />
                    ))}
                  </div>
                </>
              )}
              {microsoftAtkomst.length > 0 ? (
                <p className={STYCKE}>
                  {text({
                    sv: "Microsoft har ingen återkallelse per koppling. Ta bort Snajps åtkomst själv under Mina appar (jobbkonto) eller Appar och tjänster (privat konto):",
                    en: "Microsoft has no revocation per connection. Remove Snajp's access yourself under My Apps (work account) or Apps and services (personal account):"
                  })}{" "}
                  {microsoftAtkomst.map((a, i) => (
                    <span key={a}>
                      {i > 0 ? ", " : ""}
                      <a className="underline" href={a} rel="noreferrer" target="_blank">{a.replace(/^https:\/\//, "")}</a>
                    </span>
                  ))}
                </p>
              ) : null}
              <Utfallsrad utfall={utfall} />
            </div>
          </Panelkort>
          <Panelkort titel={text(lage === "inte_kopplad" ? UPPLYSNING.rubrik : { sv: "Det Snajp läser och skapar", en: "What Snajp reads and creates" })}>
            <div className="flex flex-col gap-4">
              {lage === "inte_kopplad" ? (
                <ul className="flex list-disc flex-col gap-2 pl-5 text-[0.875rem] leading-relaxed text-ink2 marker:text-ink-muted">
                  {UPPLYSNING.punkter.map((p, i) => (
                    <li key={i}>{text(p)}</li>
                  ))}
                </ul>
              ) : koppling ? (
                behorigheter(koppling.leverantor)
              ) : null}
              {lankar}
            </div>
          </Panelkort>
        </div>
        {valjer ? (
          <Panelkort titel={text({ sv: "Innan du fortsätter", en: "Before you continue" })}>
            <div className="flex flex-col gap-4">
              {upplysning}
              {behorigheter(valjer)}
              <p className={STYCKE}>
                {text({
                  sv: "Du skickas nu till leverantörens inloggning och godkänner där. Sedan kommer du tillbaka hit.",
                  en: "You are now sent to the provider's sign-in, where you approve. Then you come back here."
                })}
              </p>
              <div className="flex flex-wrap gap-2">
                <Button variant="secondary" size="sm" label={text({ sv: "Avbryt", en: "Cancel" })} onClick={() => setValjer(null)} isDisabled={upptagen} />
                <Button
                  variant="primary"
                  size="sm"
                  label={text({ sv: "Fortsätt till inloggningen", en: "Continue to sign-in" })}
                  isLoading={upptagen}
                  isDisabled={!far}
                  onClick={() => void starta(valjer)}
                />
              </div>
            </div>
          </Panelkort>
        ) : null}
      </div>
    </LastITestlage>
  );
}

function felText(orsak: unknown): Localized {
  if (orsak && typeof orsak === "object" && "text" in orsak) {
    const t = (orsak as { text?: Localized }).text;
    if (t && typeof t.sv === "string" && typeof t.en === "string") return t;
  }
  return { sv: "Det gick inte. Försök igen.", en: "It did not work. Try again." };
}
