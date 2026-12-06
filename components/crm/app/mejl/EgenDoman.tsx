"use client";

import { useCallback, useEffect, useState } from "react";
import { Check, Copy, RefreshCw } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Prick, type Skrivratt } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { Utfallsrad, useKortsparning } from "@/components/crm/app/installningar/iris/delar";
import { dnsrader, domanfel, domanlage, kontrollutfall, rensadDoman, type Domanfalt, type Domankonfig, type Ton } from "@/lib/crm/mejl";
import { useLocale, type Localized } from "@/lib/i18n";
import { mejlanrop } from "./kalla";

/**
 * Egen domän, steg för steg (P2): lägg till domänen, lägg in raderna hos den som
 * sköter domänen, och tryck Kontrollera. Mejlleverantören ger raderna
 * (`POST /sending-domain`) och prövar dem (`POST /sending-domain/verify`);
 * läget står kvar efter en omladdning (`GET /sending-domain`).
 *
 * Tills domänen är kontrollerad går mejlen från kundens Snajp-adress, och det
 * säger valet ovanför. Domänen byts inte här: en ny domän hos leverantören
 * hade lämnat den gamla kvar utan att kunden ser den.
 */

const PRICK: Record<Ton, "mossa" | "ockra" | "fara"> = { klar: "mossa", vantar: "ockra", inte: "fara" };

export function EgenDoman({
  skriv,
  forifyll,
  foretagsnamn,
  andrad
}: Readonly<{
  skriv: Skrivratt;
  /** Kontots e-post, som förslag på adressen dit svaren går. */
  forifyll: string | null;
  foretagsnamn: string | null;
  /** Domänen lades till eller kontrollerades: översikten läses om. */
  andrad: () => void;
}>) {
  const { text } = useLocale();
  const [doman, setDoman] = useState<Domankonfig | null | undefined>(undefined);
  const [laddfel, setLaddfel] = useState<unknown>(null);
  const [v, setV] = useState({ doman: "", lokaldel: "hej", namn: foretagsnamn ?? "", svar: forifyll ?? "" });
  const [faltfel, setFaltfel] = useState<Partial<Record<Domanfalt, Localized>>>({});
  const { sparar, utfall, setUtfall, kor } = useKortsparning();
  const [kopierad, setKopierad] = useState<string | null>(null);
  const las = !skriv.far;

  const hamta = useCallback(async () => {
    setLaddfel(null);
    try {
      setDoman(await mejlanrop.doman());
    } catch (orsak) {
      setLaddfel(orsak);
    }
  }, []);

  useEffect(() => {
    void hamta();
  }, [hamta]);

  const satt = (k: keyof typeof v, x: string) => {
    setV((f) => ({ ...f, [k]: x }));
    if (k !== "namn" && faltfel[k as Domanfalt]) setFaltfel((f) => ({ ...f, [k]: undefined }));
  };

  async function laggTill(e: React.FormEvent) {
    e.preventDefault();
    if (sparar || las) return;
    const fel = domanfel(v);
    setFaltfel(fel);
    if (Object.keys(fel).length) {
      setUtfall({ text: { sv: "Ett fält behöver rättas innan domänen kan läggas till.", en: "A field needs fixing before the domain can be added." }, fel: true });
      return;
    }
    await kor(
      async () => {
        const ny = await mejlanrop.laggTillDoman({
          domain: rensadDoman(v.doman),
          from_local_part: v.lokaldel.trim().toLowerCase(),
          from_name: v.namn.trim(),
          reply_to: v.svar.trim()
        });
        setDoman(ny);
        andrad();
      },
      { sv: "Domänen är tillagd. Lägg in raderna nedan hos den som sköter er domän.", en: "The domain is added. Add the records below with whoever runs your domain." }
    );
  }

  async function kontrollera() {
    if (sparar || las) return;
    let efter: Domankonfig | null = null;
    const klar = await kor(async () => {
      await mejlanrop.kontrolleraDoman();
      // Leverantören svarar ofta inom några sekunder: läget och raderna läses om direkt.
      efter = await mejlanrop.doman();
      setDoman(efter);
      andrad();
    });
    // Raden säger vad kontrollen gav, inte bara att den startade.
    if (klar) setUtfall(kontrollutfall((efter as Domankonfig | null)?.status));
  }

  async function kopiera(varde: string) {
    try {
      await navigator.clipboard.writeText(varde);
      setKopierad(varde);
      window.setTimeout(() => setKopierad((k) => (k === varde ? null : k)), 2000);
    } catch {
      // Utan urklipp markerar kunden värdet själv: det står utskrivet.
    }
  }

  if (laddfel) {
    return <Felruta fel={laddfel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />;
  }
  if (doman === undefined) {
    return (
      <Text type="supporting" color="secondary">
        {text({ sv: "Hämtar domänen …", en: "Loading the domain …" })}
      </Text>
    );
  }

  if (!doman) {
    const adress = `${v.lokaldel.trim() || "hej"}@${rensadDoman(v.doman) || text({ sv: "bolaget.se", en: "company.com" })}`;
    return (
      <form onSubmit={laggTill} noValidate className="flex flex-col gap-5" data-mejl="doman-ny">
        <Text type="supporting" color="secondary">
          {text({
            sv: "Tre steg: lägg till domänen här, lägg in raderna ni får hos den som sköter er domän, och tryck Kontrollera.",
            en: "Three steps: add the domain here, add the records you get with whoever runs your domain, and press Check."
          })}
        </Text>
        <TextInput
          label={text({ sv: "Domän", en: "Domain" })}
          description={text({ sv: "Det som står efter @ i era mejladresser.", en: "What comes after the @ in your email addresses." })}
          value={v.doman}
          onChange={(x) => satt("doman", x)}
          width="100%"
          placeholder={text({ sv: "bolaget.se", en: "company.com" })}
          status={faltfel.doman ? { type: "error", message: text(faltfel.doman) } : undefined}
          isRequired
          isDisabled={las}
          disabledMessage={skriv.skal ?? undefined}
        />
        <TextInput
          label={text({ sv: "Avsändaradress, före @", en: "Sender address, before the @" })}
          description={text({ sv: `Mejlen går från ${adress}.`, en: `The emails go from ${adress}.` })}
          value={v.lokaldel}
          onChange={(x) => satt("lokaldel", x)}
          width="100%"
          status={faltfel.lokaldel ? { type: "error", message: text(faltfel.lokaldel) } : undefined}
          isRequired
          isDisabled={las}
          disabledMessage={skriv.skal ?? undefined}
        />
        <TextInput
          label={text({ sv: "Namn som mottagaren ser", en: "Name the recipient sees" })}
          description={text({ sv: "Lämnas det tomt står företagsnamnet.", en: "Left empty, the company name is shown." })}
          value={v.namn}
          onChange={(x) => satt("namn", x)}
          width="100%"
          isOptional
          isDisabled={las}
          disabledMessage={skriv.skal ?? undefined}
        />
        <TextInput
          type="email"
          label={text({ sv: "Svar går till", en: "Replies go to" })}
          description={text({ sv: "Adressen mottagaren svarar till. En kopplad inkorg går före.", en: "The address the recipient replies to. A connected mailbox takes priority." })}
          value={v.svar}
          onChange={(x) => satt("svar", x)}
          width="100%"
          autoComplete="email"
          status={faltfel.svar ? { type: "error", message: text(faltfel.svar) } : undefined}
          isRequired
          isDisabled={las}
          disabledMessage={skriv.skal ?? undefined}
        />
        <Utfallsrad utfall={utfall}>
          <Button type="submit" variant="secondary" label={text({ sv: "Lägg till domänen", en: "Add the domain" })} isLoading={sparar} isDisabled={las} tooltip={skriv.skal ?? undefined} />
        </Utfallsrad>
      </form>
    );
  }

  const lage = domanlage(doman.status);
  const rader = dnsrader(doman.dns_records);
  const klar = lage.ton === "klar";
  return (
    <div className="flex flex-col gap-4" data-mejl="doman">
      <div className="flex flex-col gap-1">
        <span className="text-[0.9375rem] font-semibold text-ink">
          {doman.from_local_part}@{doman.sending_domain}
        </span>
        <span data-domanlage={lage.ton} className="inline-flex items-baseline gap-2 text-[0.875rem] leading-relaxed text-ink2">
          <span className="relative top-[-1px]">
            <Prick ton={PRICK[lage.ton]} />
          </span>
          <span>{text(lage.text)}</span>
        </span>
      </div>

      {klar ? null : (
        <>
          <Text type="supporting" color="secondary">
            {text({
              sv: "Lägg in raderna hos den som sköter er domän, till exempel Loopia, One.com eller GoDaddy. Tryck sedan Kontrollera.",
              en: "Add the records with whoever runs your domain, for example Loopia, One.com or GoDaddy. Then press Check."
            })}
          </Text>
          {rader.length ? (
            <ul className="flex flex-col gap-2" aria-label={text({ sv: "Rader att lägga in", en: "Records to add" })}>
              {rader.map((r) => (
                <li key={`${r.typ}:${r.namn}:${r.varde}`} className="crm-kallkort flex flex-col gap-2 rounded-[12px] px-3.5 py-3">
                  <span className="flex flex-wrap items-baseline gap-x-3 gap-y-1 text-[0.8125rem] text-ink2">
                    <span className="font-semibold text-ink">{r.typ}</span>
                    <span className="break-all">
                      {text({ sv: "Namn", en: "Name" })}: <code className="font-mono text-ink">{r.namn}</code>
                    </span>
                    {r.prioritet ? (
                      <span>
                        {text({ sv: "Prioritet", en: "Priority" })}: <code className="font-mono text-ink">{r.prioritet}</code>
                      </span>
                    ) : null}
                    <span className="ml-auto inline-flex items-baseline gap-2">
                      <span className="relative top-[-1px]">
                        <Prick ton={r.klar ? "mossa" : "ockra"} />
                      </span>
                      {r.klar ? text({ sv: "Hittad", en: "Found" }) : text({ sv: "Inte hittad än", en: "Not found yet" })}
                    </span>
                  </span>
                  <span className="flex items-start gap-2">
                    <code className="min-w-0 flex-1 break-all font-mono text-[0.8125rem] leading-5 text-ink">{r.varde}</code>
                    <Button
                      size="sm"
                      variant="ghost"
                      isIconOnly
                      label={text({ sv: `Kopiera värdet för ${r.typ} ${r.namn}`, en: `Copy the value for ${r.typ} ${r.namn}` })}
                      tooltip={kopierad === r.varde ? text({ sv: "Kopierat", en: "Copied" }) : text({ sv: "Kopiera värdet", en: "Copy the value" })}
                      icon={<Icon icon={kopierad === r.varde ? Check : Copy} size="sm" />}
                      onClick={() => void kopiera(r.varde)}
                    />
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <Text type="supporting" color="secondary">
              {text({
                sv: "Raderna gick inte att läsa. Tryck Kontrollera, eller hör av er till Snajp om de inte kommer.",
                en: "The records could not be read. Press Check, or get in touch with Snajp if they do not appear."
              })}
            </Text>
          )}
          <Utfallsrad utfall={utfall}>
            <Button
              variant="secondary"
              label={text({ sv: "Kontrollera", en: "Check" })}
              icon={<Icon icon={RefreshCw} size="sm" />}
              isLoading={sparar}
              isDisabled={las}
              tooltip={skriv.skal ?? undefined}
              onClick={() => void kontrollera()}
            />
          </Utfallsrad>
        </>
      )}
    </div>
  );
}
