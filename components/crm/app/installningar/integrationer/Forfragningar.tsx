"use client";

import { useState } from "react";
import { ArrowLeft, Braces, KeyRound, Pencil, Plus, Trash2, X } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Selector } from "@astryxdesign/core/Selector";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import {
  METODER,
  TYPER,
  arKlartextnyckel,
  arSkrivande,
  forfragningarUrKonfig,
  klartextnycklar,
  konfigUrForfragningar,
  platshallareI,
  slag,
  tomForfragan,
  verktygsnamn,
  type Faltfel,
  type Forfraganutkast,
  type Metod,
  type Platshallarslag,
  type Typ
} from "@/lib/crm/integrationer";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * Förfrågningarna i ett HTTP-system (steg 5.4, SU-107, IN-161): listan över
 * förfrågningar, och en förfrågan i taget i ett formulär i samma steg (Tillbaka
 * till listan). Varje förfrågan blir ett verktyg för supportagenten
 * (`request_<namn>`), eller anropas av Snajp vid en händelse.
 *
 * Fälten följer Ebbots `http_request` (namn, beskrivning, metod, adress med
 * `{{platshållare}}`, rubriker, kropp, parametrar, svarssökväg) plus `skrivande`
 * och händelsen. Platshållarna i adress, rubriker och kropp visas med vem som
 * fyller i dem. Klistra in JSON tar en hel konfiguration (en kund som flyttar
 * från Ebbot klistrar in sin oförändrad). Felen står vid fältet
 * (`provaForfragningar` i lib/crm/integrationer.ts).
 *
 * En rubrik som bär en nyckel i klartext (Authorization, X-Api-Key och andra
 * namn med key, token, secret, auth, utan `{{hemlighet.…}}`) varnas vid fältet,
 * med Flytta till nycklarna (`flytta`). En inklistrad konfiguration med en sådan
 * rubrik används inte förrän man valt: flytta nycklarna, eller använda den som
 * den står (då frågar guiden igen när man sparar).
 */

const SLAG: Record<Platshallarslag, { etikett: Localized; variant: "neutral" | "blue" | "purple" | "green" }> = {
  hemlighet: { etikett: { sv: "nyckel", en: "key" }, variant: "neutral" },
  kontext: { etikett: { sv: "fylls i av Snajp", en: "filled in by Snajp" }, variant: "blue" },
  handelse: { etikett: { sv: "från händelsen", en: "from the event" }, variant: "purple" },
  argument: { etikett: { sv: "agenten fyller i", en: "the agent fills in" }, variant: "green" }
};

export const HANDELSENAMN: Record<string, Localized> = {
  arende_eskalerat: { sv: "När agenten lämnar över ett ärende", en: "When the agent hands over a case" }
};

const TYPNAMN: Record<Typ, Localized> = {
  string: { sv: "Text", en: "Text" },
  number: { sv: "Tal", en: "Number" },
  integer: { sv: "Heltal", en: "Whole number" },
  boolean: { sv: "Ja eller nej", en: "Yes or no" },
  object: { sv: "Objekt (JSON)", en: "Object (JSON)" },
  array: { sv: "Lista (JSON)", en: "List (JSON)" }
};

export function Forfragningar({
  lista,
  satt,
  fel,
  allmant,
  handelser,
  kontextvarden,
  hemlighetsnamn,
  oppen,
  setOppen,
  flytta,
  avstangd
}: Readonly<{
  lista: Forfraganutkast[];
  satt: (ny: Forfraganutkast[]) => void;
  fel: Faltfel[];
  allmant: Localized | null;
  handelser: Record<string, string[]>;
  kontextvarden: string[];
  /** Sparade och nya nycklar: ett bart `{{namn}}` med samma namn är nyckeln. */
  hemlighetsnamn: string[];
  /** Förfrågan som står öppen i formuläret, eller null för listan. Styrs av guiden, så att ett fel kan öppna rätt förfrågan. */
  oppen: number | null;
  setOppen: (i: number | null) => void;
  /** Flyttar klartextnycklarna till nycklarna, i `lista` (en inklistrad konfiguration) eller i förfrågningarna som de står. */
  flytta: (lista?: Forfraganutkast[]) => void;
  avstangd: string | null;
}>) {
  const { text } = useLocale();
  const [jsonLage, setJsonLage] = useState(false);
  const [json, setJson] = useState("");
  const [jsonFel, setJsonFel] = useState<Localized | null>(null);
  /** En inklistrad konfiguration med nycklar i klartext, som väntar på ett val. */
  const [jsonKlartext, setJsonKlartext] = useState<Forfraganutkast[] | null>(null);
  const lamnaJson = () => {
    setJsonKlartext(null);
    setOppen(null);
    setJsonLage(false);
  };

  const andra = (i: number, del: Partial<Forfraganutkast>) => satt(lista.map((f, j) => (j === i ? { ...f, ...del } : f)));

  if (jsonLage) {
    const jsonRubriker = jsonKlartext ? [...new Set(klartextnycklar(jsonKlartext).map((k) => k.namn))].join(", ") : "";
    return (
      <div className="flex flex-col gap-3">
        <TextArea
          label={text({ sv: "Konfigurationen som JSON", en: "The configuration as JSON" })}
          description={text({
            sv: "Ebbots http_request-format: requests, och handelser för förfrågningar Snajp anropar vid en händelse. Det ni klistrar in ersätter förfrågningarna ovan.",
            en: "Ebbot's http_request format: requests, and handelser for requests Snajp calls at an event. What you paste replaces the requests above."
          })}
          value={json}
          onChange={(v) => {
            setJson(v);
            if (jsonFel) setJsonFel(null);
            if (jsonKlartext) setJsonKlartext(null);
          }}
          rows={14}
          hasSpellCheck={false}
          width="100%"
          controlClassName="font-mono text-[0.8125rem]"
          status={
            jsonFel
              ? { type: "error", message: text(jsonFel) }
              : jsonKlartext
                ? { type: "warning", message: text({ sv: "Konfigurationen har en nyckel i klartext.", en: "The configuration has a key in plain text." }) }
                : undefined
          }
        />
        {jsonKlartext ? (
          <Banner
            status="warning"
            container="card"
            title={text({ sv: "En nyckel står i klartext", en: "A key is in plain text" })}
            description={text({
              sv: `Rubriken ${jsonRubriker} bär ett värde utan {{hemlighet.namn}}. Som det står sparas det i konfigurationen och syns för alla som kan öppna inställningarna. Flytta det till nycklarna, så sparas det krypterat och visas aldrig.`,
              en: `The header ${jsonRubriker} has a value without {{hemlighet.name}}. As it stands it is saved in the configuration and visible to anyone who can open the settings. Move it to the keys, and it is stored encrypted and never shown.`
            })}
          />
        ) : null}
        <div className="flex flex-wrap justify-end gap-2">
          <Button
            variant="ghost"
            label={text({ sv: "Avbryt", en: "Cancel" })}
            onClick={() => {
              setJsonKlartext(null);
              setJsonLage(false);
            }}
          />
          {jsonKlartext ? (
            <>
              <Button
                variant="secondary"
                label={text({ sv: "Använd som det står", en: "Use as it is" })}
                onClick={() => {
                  satt(jsonKlartext);
                  lamnaJson();
                }}
              />
              <Button
                variant="primary"
                label={text({ sv: "Flytta till nycklarna", en: "Move to the keys" })}
                icon={<Icon icon={KeyRound} size="sm" />}
                onClick={() => {
                  flytta(jsonKlartext);
                  lamnaJson();
                }}
              />
            </>
          ) : (
            <Button
              variant="secondary"
              label={text({ sv: "Använd", en: "Use" })}
              onClick={() => {
                try {
                  const v: unknown = JSON.parse(json);
                  if (!v || typeof v !== "object" || Array.isArray(v) || !Array.isArray((v as { requests?: unknown }).requests)) {
                    setJsonFel({ sv: "JSON:en behöver en lista requests.", en: "The JSON needs a list called requests." });
                    return;
                  }
                  const fs = forfragningarUrKonfig(v as Record<string, unknown>);
                  // En nyckel i klartext: inget används förrän man valt vad som ska hända med den.
                  if (klartextnycklar(fs).length > 0) {
                    setJsonKlartext(fs);
                    return;
                  }
                  satt(fs);
                  lamnaJson();
                } catch {
                  setJsonFel({ sv: "Det går inte att läsa som JSON.", en: "It cannot be read as JSON." });
                }
              }}
            />
          )}
        </div>
      </div>
    );
  }

  if (oppen != null && lista[oppen]) {
    const i = oppen;
    const f = lista[i];
    const e = fel[i] ?? {};
    const status = (nyckel: string) => (e[nyckel] ? { type: "error" as const, message: text(e[nyckel]) } : undefined);
    const anvanda = platshallareI([f.url, Object.fromEntries(f.headers.map((h) => [h.namn, h.varde])), f.body]);
    const deklarerade = new Set(f.placeholders.map((p) => p.key.trim()));
    const odeklarerade = anvanda.filter((n) => slag(n, hemlighetsnamn, kontextvarden) === "argument" && !n.includes(".") && !deklarerade.has(n));
    return (
      <div className="flex flex-col gap-4">
        <span>
          <Button variant="ghost" size="sm" label={text({ sv: "Tillbaka till listan", en: "Back to the list" })} icon={<Icon icon={ArrowLeft} size="sm" />} onClick={() => setOppen(null)} />
        </span>
        <TextInput
          label={text({ sv: "Förfrågans namn", en: "Request name" })}
          description={f.name.trim() ? text({ sv: `Agenten får verktyget ${verktygsnamn(f.name)}.`, en: `The agent gets the tool ${verktygsnamn(f.name)}.` }) : undefined}
          value={f.name}
          onChange={(v) => andra(i, { name: v })}
          isRequired
          placeholder={text({ sv: "Orderstatus", en: "Order status" })}
          width="100%"
          isDisabled={avstangd != null}
          status={status("name")}
        />
        <TextArea
          label={text({ sv: "Beskrivning", en: "Description" })}
          description={text({ sv: "Agenten läser den för att veta när förfrågan ska användas.", en: "The agent reads it to know when to use the request." })}
          value={f.description}
          onChange={(v) => andra(i, { description: v })}
          rows={2}
          width="100%"
          isDisabled={avstangd != null}
          status={status("description")}
        />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Selector
            label={text({ sv: "Metod", en: "Method" })}
            value={f.method}
            onChange={(v) => v && andra(i, { method: v as Metod })}
            options={METODER.map((m) => ({ value: m, label: m }))}
            width="100%"
            isDisabled={avstangd != null}
            status={status("method")}
          />
          <Selector
            label={text({ sv: "Ändrar data", en: "Changes data" })}
            value={f.skrivande}
            onChange={(v) => v && andra(i, { skrivande: v as Forfraganutkast["skrivande"] })}
            options={[
              {
                value: "auto",
                label: arSkrivande(f.method) ? text({ sv: "Enligt metoden: ja", en: "By the method: yes" }) : text({ sv: "Enligt metoden: nej", en: "By the method: no" })
              },
              { value: "ja", label: text({ sv: "Ja", en: "Yes" }) },
              { value: "nej", label: text({ sv: "Nej, den bara läser", en: "No, it only reads" }) }
            ]}
            width="100%"
            isDisabled={avstangd != null}
          />
        </div>
        <Text type="supporting" color="secondary">
          {text({
            sv: "En förfrågan som ändrar data får agenten göra högst en gång per ärende, och i testchatten simuleras den. Markera ett sökanrop med POST som att det bara läser.",
            en: "The agent may make a request that changes data at most once per case, and in the test chat it is simulated. Mark a search call using POST as only reading."
          })}
        </Text>
        <div className="flex flex-col gap-1.5">
          <TextInput
            label={text({ sv: "Adress", en: "Address" })}
            description={text({
              sv: "Bara https. {{namn}} fylls i av agenten, {{hemlighet.namn}} ur nycklarna, och kontextvärdena av Snajp ur ärendet.",
              en: "Only https. {{name}} is filled in by the agent, {{hemlighet.name}} from the keys, and the context values by Snajp from the case."
            })}
            value={f.url}
            onChange={(v) => andra(i, { url: v })}
            isRequired
            hasSpellCheck={false}
            autoCapitalize="off"
            placeholder="https://api.exempel.test/v1/orders/{{ordernummer}}"
            width="100%"
            isDisabled={avstangd != null}
            status={status("url")}
          />
          {anvanda.length > 0 ? (
            <span className="flex flex-wrap items-center gap-1.5" aria-label={text({ sv: "Platshållarna i förfrågan", en: "The placeholders in the request" })}>
              {anvanda.map((n) => {
                const s = SLAG[slag(n, hemlighetsnamn, kontextvarden)];
                return <Badge key={n} variant={s.variant} label={`{{${n}}} ${text(s.etikett)}`} />;
              })}
            </span>
          ) : null}
          <span className="text-[0.8125rem] leading-5 text-ink-muted">
            {text({ sv: "Kontextvärden: ", en: "Context values: " })}
            {kontextvarden.map((k) => `{{${k}}}`).join(", ")}
          </span>
        </div>

        <fieldset className="flex flex-col gap-2">
          <legend className="pb-1 text-[0.875rem] font-semibold text-ink">{text({ sv: "Rubriker", en: "Headers" })}</legend>
          {f.headers.map((h, j) => (
            <div key={j} className="grid grid-cols-[1fr_auto] items-start gap-2 sm:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)_auto]">
              <TextInput
                label={text({ sv: `Rubrik ${j + 1}, namn`, en: `Header ${j + 1}, name` })}
                isLabelHidden
                value={h.namn}
                onChange={(v) => andra(i, { headers: f.headers.map((x, k) => (k === j ? { ...x, namn: v } : x)) })}
                placeholder="Authorization"
                hasSpellCheck={false}
                width="100%"
                isDisabled={avstangd != null}
                status={status(`headers.${j}.namn`)}
              />
              <span className="order-3 col-span-2 sm:order-none sm:col-span-1">
                <TextInput
                  label={text({ sv: `Rubrik ${j + 1}, värde`, en: `Header ${j + 1}, value` })}
                  isLabelHidden
                  value={h.varde}
                  onChange={(v) => andra(i, { headers: f.headers.map((x, k) => (k === j ? { ...x, varde: v } : x)) })}
                  placeholder="Bearer {{hemlighet.token}}"
                  hasSpellCheck={false}
                  width="100%"
                  isDisabled={avstangd != null}
                  status={
                    status(`headers.${j}.varde`) ??
                    (arKlartextnyckel(h)
                      ? {
                          type: "warning" as const,
                          message: text({
                            sv: "Värdet ser ut som en nyckel i klartext. Det sparas i konfigurationen och syns för alla som kan öppna inställningarna.",
                            en: "The value looks like a key in plain text. It is saved in the configuration and visible to anyone who can open the settings."
                          })
                        }
                      : undefined)
                  }
                />
              </span>
              <Button
                variant="ghost"
                size="md"
                isIconOnly
                icon={<Icon icon={X} size="sm" />}
                label={text({ sv: `Ta bort rubrik ${j + 1}`, en: `Remove header ${j + 1}` })}
                isDisabled={avstangd != null}
                onClick={() => andra(i, { headers: f.headers.filter((_, k) => k !== j) })}
              />
            </div>
          ))}
          <span className="flex flex-wrap gap-2">
            {f.headers.some(arKlartextnyckel) ? (
              <Button
                variant="secondary"
                size="sm"
                label={text({ sv: "Flytta till nycklarna", en: "Move to the keys" })}
                icon={<Icon icon={KeyRound} size="sm" />}
                isDisabled={avstangd != null}
                onClick={() => flytta()}
              />
            ) : null}
            <Button
              variant="ghost"
              size="sm"
              label={text({ sv: "Lägg till rubrik", en: "Add header" })}
              icon={<Icon icon={Plus} size="sm" />}
              isDisabled={avstangd != null}
              onClick={() => andra(i, { headers: [...f.headers, { namn: "", varde: "" }] })}
            />
          </span>
          <Text type="supporting" color="secondary">
            {text({ sv: "Skriv aldrig en nyckel här: skriv {{hemlighet.namn}} och lägg nyckeln under Nycklar.", en: "Never write a key here: write {{hemlighet.name}} and add the key under Keys." })}
          </Text>
        </fieldset>

        <TextArea
          label={text({ sv: "Kropp", en: "Body" })}
          description={
            f.method === "GET"
              ? text({ sv: "En GET-förfrågan har ingen kropp.", en: "A GET request has no body." })
              : text({ sv: "JSON, eller text. Platshållarna fungerar här också.", en: "JSON, or text. The placeholders work here too." })
          }
          value={f.body}
          onChange={(v) => andra(i, { body: v })}
          rows={4}
          hasSpellCheck={false}
          width="100%"
          controlClassName="font-mono text-[0.8125rem]"
          isDisabled={avstangd != null || (f.method === "GET" && f.body.trim() === "")}
          status={status("body")}
        />

        <fieldset className="flex flex-col gap-3">
          <legend className="pb-1 text-[0.875rem] font-semibold text-ink">{text({ sv: "Parametrar agenten fyller i", en: "Parameters the agent fills in" })}</legend>
          {f.placeholders.map((p, j) => (
            <div key={j} className="crm-kallkort flex flex-col gap-2 rounded-[12px] px-3 py-2.5">
              <div className="grid grid-cols-[1fr_auto] items-start gap-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,0.8fr)_auto]">
                <TextInput
                  label={text({ sv: "Namn", en: "Name" })}
                  value={p.key}
                  onChange={(v) => andra(i, { placeholders: f.placeholders.map((x, k) => (k === j ? { ...x, key: v } : x)) })}
                  hasSpellCheck={false}
                  size="sm"
                  width="100%"
                  isDisabled={avstangd != null}
                  status={status(`placeholders.${j}.key`)}
                />
                <span className="order-3 col-span-2 sm:order-none sm:col-span-1">
                  <Selector
                    label={text({ sv: "Typ", en: "Type" })}
                    value={p.type}
                    onChange={(v) => v && andra(i, { placeholders: f.placeholders.map((x, k) => (k === j ? { ...x, type: v as Typ } : x)) })}
                    options={TYPER.map((t) => ({ value: t, label: text(TYPNAMN[t]) }))}
                    size="sm"
                    width="100%"
                    isDisabled={avstangd != null}
                  />
                </span>
                <span className="pt-6">
                  <Button
                    variant="ghost"
                    size="sm"
                    isIconOnly
                    icon={<Icon icon={X} size="sm" />}
                    label={text({ sv: `Ta bort parametern ${p.key}`, en: `Remove the parameter ${p.key}` })}
                    isDisabled={avstangd != null}
                    onClick={() => andra(i, { placeholders: f.placeholders.filter((_, k) => k !== j) })}
                  />
                </span>
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-[minmax(0,1.4fr)_minmax(0,0.8fr)]">
                <TextInput
                  label={text({ sv: "Vad agenten ska fylla i", en: "What the agent should fill in" })}
                  value={p.description}
                  onChange={(v) => andra(i, { placeholders: f.placeholders.map((x, k) => (k === j ? { ...x, description: v } : x)) })}
                  size="sm"
                  width="100%"
                  isDisabled={avstangd != null}
                  status={status(`placeholders.${j}.description`)}
                />
                <TextInput
                  label={text({ sv: "Standardvärde", en: "Default value" })}
                  value={p.standard}
                  onChange={(v) => andra(i, { placeholders: f.placeholders.map((x, k) => (k === j ? { ...x, standard: v, tomStandard: false } : x)) })}
                  placeholder={text({ sv: "Tomt: krävs", en: "Empty: required" })}
                  size="sm"
                  width="100%"
                  isDisabled={avstangd != null}
                  status={status(`placeholders.${j}.standard`)}
                />
              </div>
            </div>
          ))}
          <span className="flex flex-wrap gap-2">
            {odeklarerade.map((n) => (
              <Button
                key={n}
                variant="secondary"
                size="sm"
                label={text({ sv: `Beskriv {{${n}}}`, en: `Describe {{${n}}}` })}
                icon={<Icon icon={Plus} size="sm" />}
                isDisabled={avstangd != null}
                onClick={() => andra(i, { placeholders: [...f.placeholders, { key: n, type: "string", description: "", standard: "" }] })}
              />
            ))}
            <Button
              variant="ghost"
              size="sm"
              label={text({ sv: "Lägg till parameter", en: "Add parameter" })}
              icon={<Icon icon={Plus} size="sm" />}
              isDisabled={avstangd != null}
              onClick={() => andra(i, { placeholders: [...f.placeholders, { key: "", type: "string", description: "", standard: "" }] })}
            />
          </span>
          <Text type="supporting" color="secondary">
            {text({
              sv: "En platshållare som inte beskrivs här blir en text agenten fyller i. En beskrivning hjälper agenten att fylla i rätt.",
              en: "A placeholder not described here becomes text the agent fills in. A description helps the agent fill it in correctly."
            })}
          </Text>
        </fieldset>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <TextInput
            label={text({ sv: "Svarssökväg", en: "Response path" })}
            description={text({ sv: "JMESPath, till exempel order.status. Tomt: hela svaret.", en: "JMESPath, for example order.status. Empty: the whole response." })}
            value={f.responsePath}
            onChange={(v) => andra(i, { responsePath: v })}
            hasSpellCheck={false}
            width="100%"
            isDisabled={avstangd != null}
            status={status("responsePath")}
          />
          <Selector
            label={text({ sv: "Händelse", en: "Event" })}
            description={text({ sv: "En bunden förfrågan anropas av Snajp och syns inte för agenten.", en: "A bound request is called by Snajp and is not visible to the agent." })}
            value={f.handelse || "ingen"}
            onChange={(v) => andra(i, { handelse: !v || v === "ingen" ? "" : v })}
            options={[
              { value: "ingen", label: text({ sv: "Ingen, agenten väljer själv", en: "None, the agent chooses" }) },
              ...Object.keys(handelser).map((h) => ({ value: h, label: HANDELSENAMN[h] ? text(HANDELSENAMN[h]) : h }))
            ]}
            width="100%"
            isDisabled={avstangd != null}
            status={status("handelse")}
          />
        </div>
        {f.handelse && handelser[f.handelse] ? (
          <Text type="supporting" color="secondary">
            {text({ sv: "Händelsens värden: ", en: "The event's values: " })}
            {handelser[f.handelse].map((v) => `{{${v}}}`).join(", ")}
          </Text>
        ) : null}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      {allmant ? <Banner status="error" container="card" title={text({ sv: "Förfrågningarna behöver rättas", en: "The requests need fixing" })} description={text(allmant)} /> : null}
      {lista.length > 0 ? (
        <ul className="crm-kallkort flex flex-col rounded-[16px] px-3 py-1">
          {lista.map((f, i) => {
            const harFel = Object.keys(fel[i] ?? {}).length > 0;
            return (
              <li key={i} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-ink/[0.07] py-2.5 last:border-b-0">
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="flex min-w-0 flex-wrap items-center gap-2">
                    <Badge variant="neutral" label={f.method} />
                    <span className="min-w-0 truncate text-[0.875rem] font-semibold text-ink">{f.name.trim() || text({ sv: "Utan namn", en: "No name" })}</span>
                    {arSkrivande(f.method, f.skrivande === "auto" ? null : f.skrivande === "ja") ? <Badge variant="yellow" label={text({ sv: "Ändrar data", en: "Changes data" })} /> : null}
                    {f.handelse ? <Badge variant="blue" label={HANDELSENAMN[f.handelse] ? text(HANDELSENAMN[f.handelse]) : f.handelse} /> : null}
                    {harFel ? <Badge variant="red" label={text({ sv: "Behöver rättas", en: "Needs fixing" })} /> : null}
                    {f.headers.some(arKlartextnyckel) ? <Badge variant="yellow" label={text({ sv: "Nyckel i klartext", en: "Key in plain text" })} /> : null}
                  </span>
                  <code className="crm-kod min-w-0 truncate">{f.url}</code>
                </span>
                <span className="flex shrink-0 items-center gap-1">
                  <Button variant="ghost" size="sm" label={text({ sv: "Ändra", en: "Edit" })} icon={<Icon icon={Pencil} size="sm" />} onClick={() => setOppen(i)} />
                  <Button
                    variant="ghost"
                    size="sm"
                    isIconOnly
                    icon={<Icon icon={Trash2} size="sm" />}
                    label={text({ sv: `Ta bort ${f.name || "förfrågan"}`, en: `Remove ${f.name || "the request"}` })}
                    isDisabled={avstangd != null}
                    onClick={() => satt(lista.filter((_, j) => j !== i))}
                  />
                </span>
              </li>
            );
          })}
        </ul>
      ) : (
        <Text type="supporting" color="secondary">
          {text({ sv: "Inga förfrågningar ännu. Lägg till den första, eller klistra in en konfiguration.", en: "No requests yet. Add the first one, or paste a configuration." })}
        </Text>
      )}
      <span className="flex flex-wrap gap-2">
        <Button
          variant="secondary"
          size="sm"
          label={text({ sv: "Lägg till förfrågan", en: "Add request" })}
          icon={<Icon icon={Plus} size="sm" />}
          isDisabled={avstangd != null}
          onClick={() => {
            satt([...lista, tomForfragan()]);
            setOppen(lista.length);
          }}
        />
        <Button
          variant="ghost"
          size="sm"
          label={text({ sv: "Klistra in JSON", en: "Paste JSON" })}
          icon={<Icon icon={Braces} size="sm" />}
          isDisabled={avstangd != null}
          onClick={() => {
            setJson(lista.length > 0 ? JSON.stringify(konfigUrForfragningar(lista).konfig, null, 2) : "");
            setJsonFel(null);
            setJsonLage(true);
          }}
        />
      </span>
    </div>
  );
}
