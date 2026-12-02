"use client";

import { useCallback, useEffect, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Panelkort, useSkrivratt } from "@/components/crm/app/kit";
import { Sektion } from "@/components/crm/app/installningar/Installningsskal";
import { OsparatSkydd, useOsparat } from "@/components/crm/app/installningar/Osparat";
import { Utfallsrad } from "@/components/crm/app/installningar/iris/delar";
import { useSkaletsAtgarder } from "@/components/crm/app/Skalet";
import { TVASTEG_FEL, far, grupperaHemlighet, kodRedo, lageUrStatus, rensaKod, type Tvastegskalla, type Tvasteglage } from "@/lib/crm/plattformen";
import { TVASTEGSKALLA } from "@/lib/crm/plattformkalla";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Tvåstegsverifiering (steg 5.6, IN-130 till IN-134, AD-116, SK-048): ett andra
 * steg vid plattformsadminens inloggning. Facit för beteendet:
 * components/settings/Tvafaktor.tsx med SAMMA server actions (lib/actions/tvafaktor.ts,
 * via lib/crm/plattformkalla.ts), som var och en frågar
 * `getPlatformAdminUtanTvafaktorkrav()` och svarar med koder som texten här skriver.
 *
 * Lägena (lib/crm/plattformen.ts: `Tvasteglage`) i samma ordning som i dag: av, där
 * lösenordet anges igen; inrullningen med QR-koden och nyckeln och koden ur appen;
 * återställningskoderna; och på, där avstängningen kräver en giltig kod.
 *
 * Hemligheten, QR-koden och återställningskoderna finns BARA i komponentens minne,
 * i det läge där de visas. De skrivs aldrig till lagring, adress eller konsol, och
 * försvinner när läget byts eller sidan lämnas. Lämnar man sidan medan koderna står
 * frågar sidan först, eftersom de inte går att få fram igen.
 *
 * Efter aktiveringen har kontot tvåfaktor men sessionen har inte gått igenom den,
 * och `getPlatformAdmin()` (lib/auth/admin.ts) svarar då null: adminytan och
 * CRM:et öppnas först efter en ny inloggning med kod. Det sägs i steget med koderna
 * och i läget På direkt efteråt, med skalets egen Logga ut (Skalet.tsx, samma som
 * arbetsytemenyn).
 */
export function TvastegSektion({ kalla = TVASTEGSKALLA }: Readonly<{ kalla?: Tvastegskalla }>) {
  return (
    <OsparatSkydd>
      <Sektion>
        <Innehall kalla={kalla} />
      </Sektion>
    </OsparatSkydd>
  );
}

type Utfall = { text: Localized; fel: boolean } | null;

function Innehall({ kalla }: Readonly<{ kalla: Tvastegskalla }>) {
  const { text } = useLocale();
  const skriv = useSkrivratt("stangt");
  const [lage, setLage] = useState<Tvasteglage>({ typ: "laddar" });
  const [kod, setKod] = useState("");
  const [losenord, setLosenord] = useState("");
  const [utfall, setUtfall] = useState<Utfall>(null);
  const [arbetar, setArbetar] = useState(false);
  // Sant från att koderna sparats tills sidan lämnas: sessionen har inte gått igenom koden än.
  const [nyssPa, setNyssPa] = useState(false);
  const { loggaUt } = useSkaletsAtgarder();
  const [loggarUt, setLoggarUt] = useState(false);

  // Koderna visas en gång: att lämna sidan medan de står är att förlora dem.
  useOsparat("tvasteg-koder", { sv: "återställningskoderna, som bara visas nu", en: "the recovery codes, which are only shown now" }, lage.typ === "koder");

  const lasOm = useCallback(async () => {
    try {
      setLage(lageUrStatus(await kalla.status()));
    } catch {
      setLage({ typ: "fel", fel: "fel" });
    }
  }, [kalla]);

  useEffect(() => {
    void lasOm();
  }, [lasOm]);

  /** Ett anrop i taget, med felet i utfallsraden. */
  async function gor(steg: () => Promise<void>) {
    if (arbetar) return;
    setArbetar(true);
    setUtfall(null);
    try {
      await steg();
    } catch {
      setUtfall({ text: TVASTEG_FEL.fel, fel: true });
    } finally {
      setArbetar(false);
    }
  }

  const borja = () =>
    gor(async () => {
      if (lage.typ !== "av" || !losenord) return;
      const kravs = lage.kravs;
      const svar = await kalla.paborja(losenord);
      // Lösenordsfältet töms efter anropet, vad det än gav (IN-131).
      setLosenord("");
      if (!svar.ok) return setUtfall({ text: TVASTEG_FEL[svar.fel], fel: true });
      setKod("");
      setLage({ typ: "inrullning", hemlighet: svar.hemlighet, qr: svar.qr, kravs });
    });

  const bekrafta = () =>
    gor(async () => {
      if (!kodRedo(kod)) return;
      const svar = await kalla.bekrafta(kod);
      if (!svar.ok) return setUtfall({ text: TVASTEG_FEL[svar.fel], fel: true });
      setKod("");
      setLage({ typ: "koder", koder: svar.koder });
    });

  const avbryt = () =>
    gor(async () => {
      await kalla.avbryt();
      setKod("");
      await lasOm();
    });

  const stangAv = () =>
    gor(async () => {
      if (!kodRedo(kod)) return;
      const svar = await kalla.avaktivera(kod);
      if (!svar.ok) return setUtfall({ text: TVASTEG_FEL[svar.fel], fel: true });
      setKod("");
      setNyssPa(false);
      await lasOm();
      setUtfall({ text: { sv: "Tvåstegsverifieringen är avstängd.", en: "Two-step verification is turned off." }, fel: false });
    });

  const titel = text({ sv: "Tvåstegsverifiering", en: "Two-step verification" });

  if (lage.typ === "laddar") {
    return (
      <div className="grid grid-cols-1 gap-4 pt-2 lg:grid-cols-2" role="status" aria-busy="true" aria-label={text({ sv: "Hämtar läget", en: "Loading the status" })}>
        {[0, 1].map((i) => (
          <Panelkort key={i} titel={i === 0 ? titel : text({ sv: "Så fungerar det", en: "How it works" })}>
            <div className="flex flex-col gap-3">
              <Skeleton width="60%" height={12} radius="rounded" index={i} />
              <Skeleton width="100%" height={44} radius={2} index={i} />
            </div>
          </Panelkort>
        ))}
      </div>
    );
  }

  if (lage.typ === "fel") {
    return (
      <div className="pt-2">
        <Banner
          status="error"
          container="section"
          title={text({ sv: "Det gick inte att hämta läget", en: "Could not load the status" })}
          description={text(TVASTEG_FEL[lage.fel])}
          endContent={lage.fel === "ej_admin" ? undefined : <Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void lasOm()} />}
        />
      </div>
    );
  }

  const kravs = "kravs" in lage && lage.kravs && lage.typ !== "pa";
  const skal = skriv.skal ?? undefined;

  return (
    <div className="flex flex-col gap-4 pt-2">
      {kravs ? (
        <Banner
          status="warning"
          container="card"
          title={text({ sv: "Tvåstegsverifiering krävs", en: "Two-step verification is required" })}
          description={text({
            sv: "Tvåstegsverifiering krävs för plattformsadmin. Adminytan öppnas när den är påslagen.",
            en: "Two-step verification is required for platform admins. The admin area opens once it is turned on."
          })}
        />
      ) : null}

      {lage.typ === "av" ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Panelkort id="tvasteg-lage" titel={titel} hoger={<Badge variant="neutral" label={text({ sv: "Av", en: "Off" })} />}>
            <form
              className="flex flex-col gap-4"
              noValidate
              onSubmit={(e) => {
                e.preventDefault();
                void borja();
              }}
            >
              {lage.paborjad ? (
                <Text type="supporting" color="secondary">
                  {text({ sv: "En inrullning påbörjades men bekräftades inte. Börja om för att få en ny QR-kod.", en: "A setup was started but not confirmed. Start over to get a new QR code." })}
                </Text>
              ) : null}
              <TextInput
                type="password"
                label={text({ sv: "Ditt lösenord", en: "Your password" })}
                description={text({ sv: "Ange lösenordet igen innan tvåstegsverifieringen slås på.", en: "Enter your password again before turning on two-step verification." })}
                value={losenord}
                onChange={(v) => setLosenord(v)}
                autoComplete="current-password"
                width="100%"
                isDisabled={!skriv.far || arbetar}
                disabledMessage={skal}
              />
              <Utfallsrad utfall={utfall}>
                <Button
                  type="submit"
                  variant="primary"
                  label={lage.paborjad ? text({ sv: "Börja om", en: "Start over" }) : text({ sv: "Slå på tvåstegsverifiering", en: "Turn on two-step verification" })}
                  isLoading={arbetar}
                  isDisabled={!far(lage, "borja") || !losenord || !skriv.far}
                  tooltip={skal ?? (!losenord ? text({ sv: "Ange lösenordet först.", en: "Enter your password first." }) : undefined)}
                />
              </Utfallsrad>
            </form>
          </Panelkort>
          <Panelkort id="tvasteg-om" titel={text({ sv: "Så fungerar det", en: "How it works" })}>
            <div className="flex flex-col gap-3">
              <Text color="secondary">
                {text({
                  sv: "Ett andra steg vid inloggningen: efter lösenordet anger du en sexsiffrig kod ur en autentiseringsapp (till exempel Microsoft Authenticator, Google Authenticator, 1Password eller Bitwarden).",
                  en: "A second step at sign-in: after your password you enter a six-digit code from an authenticator app (for example Microsoft Authenticator, Google Authenticator, 1Password or Bitwarden)."
                })}
              </Text>
              <Text type="supporting" color="secondary">
                {text({
                  sv: "Gäller bara ditt konto. När den är på får du tio återställningskoder, som visas en enda gång.",
                  en: "Applies only to your account. Once it is on you get ten recovery codes, shown only once."
                })}
              </Text>
            </div>
          </Panelkort>
        </div>
      ) : null}

      {lage.typ === "inrullning" ? (
        <form
          className="grid grid-cols-1 gap-4 lg:grid-cols-2"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            void bekrafta();
          }}
        >
          <Panelkort id="tvasteg-steg1" titel={text({ sv: "1. Skanna QR-koden med appen", en: "1. Scan the QR code with the app" })}>
            <div className="flex flex-col gap-4">
              <QrKod matris={lage.qr} etikett={text({ sv: "QR-kod för autentiseringsappen", en: "QR code for the authenticator app" })} />
              <div className="flex flex-col gap-1.5">
                <Text type="supporting" color="secondary">
                  {text({ sv: "Går det inte att skanna? Ange nyckeln för hand:", en: "Can't scan it? Enter the key by hand:" })}
                </Text>
                <code className="crm-kallkort w-fit max-w-full select-all break-all rounded-[12px] px-3 py-2 font-mono text-[0.9375rem] text-ink">
                  {grupperaHemlighet(lage.hemlighet)}
                </code>
              </div>
            </div>
          </Panelkort>
          <Panelkort id="tvasteg-steg2" titel={text({ sv: "2. Ange koden som appen visar", en: "2. Enter the code the app shows" })}>
            <div className="flex flex-col gap-4">
              <TextInput
                label={text({ sv: "Kod", en: "Code" })}
                description={text({ sv: "Sex siffror.", en: "Six digits." })}
                value={kod}
                onChange={(v) => setKod(rensaKod(v, true))}
                inputMode="numeric"
                autoComplete="one-time-code"
                hasSpellCheck={false}
                width="100%"
                isDisabled={arbetar}
              />
              <Utfallsrad utfall={utfall}>
                <Button type="button" variant="secondary" label={text({ sv: "Avbryt", en: "Cancel" })} isDisabled={arbetar || !far(lage, "avbryt")} onClick={() => void avbryt()} />
                <Button
                  type="submit"
                  variant="primary"
                  label={arbetar ? text({ sv: "Ett ögonblick", en: "One moment" }) : text({ sv: "Bekräfta och slå på", en: "Confirm and turn on" })}
                  isLoading={arbetar}
                  isDisabled={!kodRedo(kod)}
                  tooltip={!kodRedo(kod) ? text({ sv: "Skriv de sex siffrorna först.", en: "Type the six digits first." }) : undefined}
                />
              </Utfallsrad>
            </div>
          </Panelkort>
        </form>
      ) : null}

      {lage.typ === "koder" ? (
        <Aterstallningskoder
          koder={lage.koder}
          klar={() =>
            void gor(async () => {
              setNyssPa(true);
              await lasOm();
            })
          }
          upptagen={arbetar}
        />
      ) : null}

      {lage.typ === "pa" && nyssPa ? (
        <Banner
          status="warning"
          container="card"
          title={text({ sv: "Logga in igen med koden", en: "Sign in again with the code" })}
          description={text({
            sv: "Tvåstegsverifieringen är på, men den här inloggningen gick inte igenom den. Adminytan och Snajp CRM öppnas först efter en ny inloggning med kod. Byter du sida innan dess stängs de.",
            en: "Two-step verification is on, but this sign-in did not go through it. The admin area and Snajp CRM open only after a new sign-in with a code. If you change page before then they close."
          })}
          endContent={
            <Button
              size="sm"
              variant="primary"
              label={text({ sv: "Logga ut", en: "Sign out" })}
              isLoading={loggarUt}
              onClick={() => {
                setLoggarUt(true);
                void loggaUt().finally(() => setLoggarUt(false));
              }}
            />
          }
        />
      ) : null}

      {lage.typ === "pa" ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Panelkort id="tvasteg-lage" titel={titel} hoger={<Badge variant="green" label={text({ sv: "På", en: "On" })} />}>
            <div className="flex flex-col gap-3">
              <Text color="secondary">
                {text({ sv: "Inloggningen kräver en kod ur appen, eller en återställningskod, efter lösenordet.", en: "Sign-in requires a code from the app, or a recovery code, after the password." })}
              </Text>
              <Text type="supporting" color="secondary">
                {text({ sv: "Oanvända återställningskoder", en: "Unused recovery codes" })}: <span className="font-semibold tabular-nums text-ink">{lage.koderKvar}</span>
              </Text>
            </div>
          </Panelkort>
          <Panelkort id="tvasteg-stang" titel={text({ sv: "Stäng av", en: "Turn off" })}>
            <form
              className="flex flex-col gap-4"
              noValidate
              onSubmit={(e) => {
                e.preventDefault();
                void stangAv();
              }}
            >
              <Text type="supporting" color="secondary">
                {text({ sv: "Ange en kod ur appen eller en återställningskod för att stänga av tvåstegsverifieringen.", en: "Enter a code from the app or a recovery code to turn off two-step verification." })}
              </Text>
              <TextInput
                label={text({ sv: "Kod eller återställningskod", en: "Code or recovery code" })}
                value={kod}
                onChange={(v) => setKod(rensaKod(v, false))}
                // En återställningskod har bokstäver: fältet tar text, men fylls i som en engångskod.
                inputMode="text"
                autoComplete="one-time-code"
                autoCapitalize="characters"
                hasSpellCheck={false}
                width="100%"
                isDisabled={!skriv.far || arbetar}
                disabledMessage={skal}
              />
              <Utfallsrad utfall={utfall}>
                <Button
                  type="submit"
                  variant="secondary"
                  className="crm-farlig"
                  label={arbetar ? text({ sv: "Ett ögonblick", en: "One moment" }) : text({ sv: "Stäng av tvåstegsverifiering", en: "Turn off two-step verification" })}
                  isLoading={arbetar}
                  isDisabled={!far(lage, "stangAv") || !kodRedo(kod) || !skriv.far}
                  tooltip={skal ?? (!kodRedo(kod) ? text({ sv: "Skriv koden först.", en: "Type the code first." }) : undefined)}
                />
              </Utfallsrad>
            </form>
          </Panelkort>
        </div>
      ) : null}
    </div>
  );
}

/**
 * QR-koden, ritad i klienten ur modulerna servern skickar (ingen bild lämnar servern).
 * Svart på vitt oavsett tema: en kamera läser inte en inverterad QR-kod, så färgerna
 * är de enda i CRM:et som inte är tokens, med flit.
 */
function QrKod({ matris, etikett }: Readonly<{ matris: boolean[][]; etikett: string }>) {
  const storlek = matris.length;
  let d = "";
  matris.forEach((rad, y) =>
    rad.forEach((svart, x) => {
      if (svart) d += `M${x} ${y}h1v1h-1z`;
    })
  );
  return (
    <svg role="img" aria-label={etikett} viewBox={`0 0 ${storlek} ${storlek}`} width={208} height={208} shapeRendering="crispEdges" className="rounded-[12px] border border-ink/15">
      <rect width={storlek} height={storlek} fill="white" />
      <path d={d} fill="black" />
    </svg>
  );
}

/** Återställningskoderna, en enda gång (IN-133). Bara hashar sparas: de går inte att få fram igen. */
function Aterstallningskoder({ koder, klar, upptagen }: Readonly<{ koder: string[]; klar: () => void; upptagen: boolean }>) {
  const { text } = useLocale();
  const [kopierat, setKopierat] = useState<Utfall>(null);

  async function kopiera() {
    try {
      await navigator.clipboard.writeText(koder.join("\n"));
      setKopierat({ text: { sv: "Kopierade.", en: "Copied." }, fel: false });
    } catch {
      setKopierat({ text: { sv: "Det gick inte att kopiera. Markera koderna och kopiera dem själv.", en: "Could not copy. Select the codes and copy them yourself." }, fel: true });
    }
  }

  return (
    <Panelkort id="tvasteg-koder" titel={text({ sv: "Spara återställningskoderna nu", en: "Save your recovery codes now" })}>
      <div className="flex flex-col gap-4">
        <Text color="secondary">
          {text({
            sv: "Tvåstegsverifieringen är på. Har du inte telefonen kan du logga in med en av koderna nedan i stället för koden ur appen. Varje kod fungerar en gång. Koderna visas bara nu: spara dem i din lösenordshanterare.",
            en: "Two-step verification is on. If you don't have your phone, you can sign in with one of the codes below instead of the app code. Each code works once. The codes are only shown now: save them in your password manager."
          })}
        </Text>
        <Text color="secondary">
          {text({
            sv: "Adminytan och Snajp CRM öppnas sedan först efter en ny inloggning med kod. Byter du sida innan dess stängs de, så spara koderna först och logga sedan ut och in igen.",
            en: "The admin area and Snajp CRM then open only after a new sign-in with a code. If you change page before then they close, so save the codes first, then sign out and back in."
          })}
        </Text>
        <ol aria-label={text({ sv: "Återställningskoder", en: "Recovery codes" })} className="crm-kallkort grid w-fit grid-cols-1 gap-x-8 gap-y-2 rounded-[16px] px-5 py-4 font-mono text-[0.9375rem] text-ink sm:grid-cols-2">
          {koder.map((k) => (
            <li key={k} className="select-all tabular-nums">
              {k}
            </li>
          ))}
        </ol>
        <Utfallsrad utfall={kopierat}>
          <Button variant="secondary" label={text({ sv: "Kopiera koderna", en: "Copy the codes" })} isDisabled={upptagen} onClick={() => void kopiera()} />
          <Button variant="primary" label={text({ sv: "Jag har sparat koderna", en: "I have saved the codes" })} isLoading={upptagen} onClick={klar} />
        </Utfallsrad>
      </div>
    </Panelkort>
  );
}
