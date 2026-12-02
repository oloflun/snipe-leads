"use client";

import { useState } from "react";
import { KeyRound, Plus, X } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { TextInput } from "@astryxdesign/core/TextInput";
import { provaHemlighetsnamn } from "@/lib/crm/integrationer";
import { useLocale, type Localized } from "@/lib/i18n";

/**
 * NYTT MÖNSTER (steg 5.4): nycklar som aldrig visas igen. Kanalernas token och
 * hemligheter och integrationernas API-nycklar skickas en gång; backenden lämnar
 * sedan bara namnet med värdet `[hemlighet]`. Facit för beteendet: portalens
 * support-webb/components/integrationer/Hemligheter.tsx.
 *
 * - En sparad nyckel står som Sparad med Byt (och Ta bort där det är tillåtet).
 *   Värdet går inte att läsa tillbaka, så Byt betyder alltid att klistra in ett
 *   nytt; Ångra lämnar den sparade orörd.
 * - En ny nyckel är ett lösenordsfält (`type="password"`, ingen autofyllning,
 *   ingen stavningskontroll). Värdet finns bara i formulärets minne och skickas
 *   när man sparar; det skrivs aldrig ut, loggas aldrig och står aldrig i adressen.
 * - `andringar` bär bara ÄNDRINGAR: ett värde sätter, null tar bort, en nyckel
 *   ingen rört saknas. Backenden slår ihop dem med de sparade, så att ändra en
 *   adress kräver inte att alla nycklar klistras in igen.
 * - `friaNamn`: egna namn får läggas till (HTTP-integrationer, `{{hemlighet.namn}}`),
 *   prövade mot backendens mönster.
 *
 * Fel per nyckel kommer som `fel[namn]` och står vid fältet, eller på raden när
 * raden inte har något fält (en nyckel som tas bort när man sparar).
 */
export type Nyckelrad = { namn: string; etikett: Localized; hjalp?: Localized | null };

export function Nycklar({
  rader,
  sparade,
  andringar,
  onAndra,
  friaNamn = false,
  taBortTillaten = true,
  fel = {},
  avstangd = null
}: Readonly<{
  /** Nycklarna som hör till (kanalens krav, MCP-serverns auth). Sparade som inte står här visas ändå. */
  rader: Nyckelrad[];
  sparade: string[];
  andringar: Record<string, string | null>;
  onAndra: (nya: Record<string, string | null>) => void;
  friaNamn?: boolean;
  taBortTillaten?: boolean;
  fel?: Record<string, Localized | undefined>;
  /** Skälet när inget får ändras (läsroll, kundbesök). */
  avstangd?: string | null;
}>) {
  const { text } = useLocale();
  const [byter, setByter] = useState<Record<string, boolean>>({});
  const [nyttNamn, setNyttNamn] = useState("");
  const [namnfel, setNamnfel] = useState<Localized | null>(null);

  const kanda = new Set(rader.map((r) => r.namn));
  const extra = Object.keys(andringar).filter((n) => !kanda.has(n) && !sparade.includes(n) && andringar[n] !== null);
  const alla: Nyckelrad[] = [
    ...rader,
    ...sparade.filter((n) => !kanda.has(n)).map((n) => ({ namn: n, etikett: { sv: n, en: n } })),
    ...extra.map((n) => ({ namn: n, etikett: { sv: n, en: n } }))
  ];

  const satt = (namn: string, varde: string | null) => onAndra({ ...andringar, [namn]: varde });
  const aterstall = (namn: string) => {
    const kopia = { ...andringar };
    delete kopia[namn];
    onAndra(kopia);
    setByter((b) => ({ ...b, [namn]: false }));
  };

  function laggTill() {
    const namn = nyttNamn.trim();
    const f = provaHemlighetsnamn(namn, alla.map((r) => r.namn));
    setNamnfel(f);
    if (f) return;
    onAndra({ ...andringar, [namn]: "" });
    setNyttNamn("");
  }

  return (
    <div className="flex flex-col">
      <ul className="flex flex-col border-y border-ink/[0.08]">
        {alla.map((r) => {
          const arSparad = sparade.includes(r.namn);
          const tasBort = andringar[r.namn] === null;
          const visaFalt = !tasBort && (!arSparad || byter[r.namn]);
          const egen = !arSparad && !kanda.has(r.namn);
          const etikett = text(r.etikett);
          const faltfel = fel[r.namn];
          return (
            <li key={r.namn} className="flex flex-col gap-2 border-b border-ink/[0.06] py-3 last:border-b-0">
              <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5">
                <span className="flex min-w-0 items-center gap-2">
                  <Icon icon={KeyRound} size="sm" color="secondary" />
                  <span className="text-[0.875rem] font-semibold text-ink">{etikett}</span>
                  {etikett !== r.namn ? <code className="crm-kod min-w-0 truncate">{r.namn}</code> : null}
                </span>
                <span className="flex shrink-0 flex-wrap items-center gap-1.5">
                  {arSparad && !tasBort && !byter[r.namn] ? <Badge variant="green" label={text({ sv: "Sparad", en: "Saved" })} /> : null}
                  {tasBort ? <Badge variant="red" label={text({ sv: "Tas bort när du sparar", en: "Removed when you save" })} /> : null}
                  {arSparad && !tasBort && !byter[r.namn] ? (
                    <>
                      <Button
                        variant="ghost"
                        size="sm"
                        label={text({ sv: "Byt", en: "Replace" })}
                        isDisabled={avstangd != null}
                        tooltip={avstangd ?? undefined}
                        onClick={() => setByter((b) => ({ ...b, [r.namn]: true }))}
                      />
                      {taBortTillaten ? (
                        <Button
                          variant="ghost"
                          size="sm"
                          label={text({ sv: "Ta bort", en: "Remove" })}
                          isDisabled={avstangd != null}
                          tooltip={avstangd ?? undefined}
                          onClick={() => satt(r.namn, null)}
                        />
                      ) : null}
                    </>
                  ) : null}
                  {tasBort || (arSparad && byter[r.namn]) ? <Button variant="ghost" size="sm" label={text({ sv: "Ångra", en: "Undo" })} onClick={() => aterstall(r.namn)} /> : null}
                  {egen ? (
                    <Button
                      variant="ghost"
                      size="sm"
                      isIconOnly
                      icon={<Icon icon={X} size="sm" />}
                      label={text({ sv: `Ta bort raden ${r.namn}`, en: `Remove the row ${r.namn}` })}
                      onClick={() => aterstall(r.namn)}
                    />
                  ) : null}
                </span>
              </div>
              {visaFalt ? (
                <TextInput
                  type="password"
                  label={etikett}
                  isLabelHidden
                  value={typeof andringar[r.namn] === "string" ? (andringar[r.namn] as string) : ""}
                  onChange={(v) => satt(r.namn, v)}
                  autoComplete="new-password"
                  hasSpellCheck={false}
                  autoCapitalize="off"
                  placeholder={arSparad ? text({ sv: "Klistra in det nya värdet", en: "Paste the new value" }) : text({ sv: "Klistra in värdet", en: "Paste the value" })}
                  width="100%"
                  isDisabled={avstangd != null}
                  disabledMessage={avstangd ?? undefined}
                  status={faltfel ? { type: "error", message: text(faltfel) } : undefined}
                />
              ) : faltfel ? (
                // En rad utan fält (en nyckel som tas bort, en sparad som inte byts) bär felet här i stället för vid fältet.
                <span className="text-[0.8125rem] leading-5 text-danger">{text(faltfel)}</span>
              ) : null}
              {r.hjalp ? <span className="text-[0.8125rem] leading-5 text-ink-muted">{text(r.hjalp)}</span> : null}
            </li>
          );
        })}
        {alla.length === 0 ? (
          <li className="py-3 text-[0.8125rem] text-ink-muted">{text({ sv: "Inga nycklar ännu.", en: "No keys yet." })}</li>
        ) : null}
      </ul>
      {friaNamn ? (
        <div className="flex flex-wrap items-end gap-2 pt-3">
          <div className="min-w-[12rem] flex-1">
            <TextInput
              label={text({ sv: "Ny nyckel", en: "New key" })}
              description={text({ sv: "Används i konfigurationen som {{hemlighet.namn}}.", en: "Used in the configuration as {{hemlighet.name}}." })}
              value={nyttNamn}
              onChange={(v) => {
                setNyttNamn(v);
                if (namnfel) setNamnfel(null);
              }}
              // Enter lägger till nyckeln och går inte vidare i en stegguide (som läser `defaultPrevented`).
              onKeyDown={(e) => {
                if (e.key !== "Enter" || e.nativeEvent.isComposing) return;
                e.preventDefault();
                laggTill();
              }}
              hasSpellCheck={false}
              autoCapitalize="off"
              width="100%"
              isDisabled={avstangd != null}
              disabledMessage={avstangd ?? undefined}
              status={namnfel ? { type: "error", message: text(namnfel) } : undefined}
            />
          </div>
          <Button
            variant="secondary"
            label={text({ sv: "Lägg till nyckel", en: "Add key" })}
            icon={<Icon icon={Plus} size="sm" />}
            isDisabled={avstangd != null || !nyttNamn.trim()}
            onClick={laggTill}
          />
        </div>
      ) : null}
    </div>
  );
}
