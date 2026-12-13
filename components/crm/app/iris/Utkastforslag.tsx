"use client";

import { useState } from "react";
import { CalendarPlus } from "lucide-react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { DateTimeInput, type ISODateTimeString } from "@astryxdesign/core/DateTimeInput";
import { Icon } from "@astryxdesign/core/Icon";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import type { Utkastverktyg } from "@/components/crm/app/iris/Utkastredigerare";
import { konversationsanrop } from "@/lib/crm/iris/konversation";
import { granskaText, tidPassar, vinkelnamn } from "@/lib/crm/iris/svarsutkast";
import type { Trad } from "@/lib/leads/konversationer";
import { useLocale } from "@/lib/i18n";

/**
 * Raden ovanför svarsutkastet (2026-12-13): Iris två till tre förslag att välja
 * mellan, vad som behöver kontrolleras, och genvägen som lägger in en tid.
 *
 * Ett val byter texten i rutan och sparas direkt; inget skickas. Stod det egen
 * text i rutan går bytet att ångra där (Utkastredigerare). En tid läggs alltid
 * in av människan eller en kopplad kalender, aldrig av Iris på en höft.
 */
export function Utkastforslag({
  tradId,
  utkast,
  verktyg,
  efter
}: Readonly<{ tradId: string; utkast: NonNullable<Trad["utkast"]>; verktyg: Utkastverktyg; efter: () => Promise<void> }>) {
  const { text } = useLocale();
  const [tidOppen, setTidOppen] = useState(false);
  const [tid, setTid] = useState<ISODateTimeString | undefined>();
  const [ogiltig, setOgiltig] = useState(false);
  const forslag = utkast.forslag ?? [];
  const valt = verktyg.andrad ? null : (forslag.find((f) => f.valt)?.vinkel ?? null);
  const anmarkt = (utkast.anmarkningar?.length ?? 0) > 0;

  return (
    <div className="flex flex-col gap-3">
      {utkast.behover_manniska || anmarkt ? (
        <Banner
          status="warning"
          container="card"
          title={text({ sv: "Läs noga innan du skickar", en: "Read carefully before you send" })}
          description={
            utkast.behover_manniska
              ? text(granskaText(utkast.mejltyp))
              : text({ sv: "Iris är inte helt nöjd med hur texten låter. Justera den om du vill.", en: "Iris is not fully happy with how the text reads. Adjust it if you like." })
          }
        />
      ) : null}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        {forslag.length > 1 ? (
          <div className="max-w-full overflow-x-auto">
            <SegmentedControl
              value={valt ?? ""}
              onChange={(vinkel) => {
                if (vinkel === valt) return;
                verktyg.byt(
                  async () => {
                    await konversationsanrop.valj(tradId, vinkel);
                    await efter();
                  },
                  // Texten i rutan är din egen: den går att få tillbaka.
                  { angra: valt === null }
                );
              }}
              label={text({ sv: "Iris förslag", en: "Iris's suggestions" })}
              size="sm"
              isDisabled={verktyg.stangt}
            >
              {forslag.map((f, i) => (
                <SegmentedControlItem key={f.vinkel} value={f.vinkel} label={text(vinkelnamn(f.vinkel, i + 1))} />
              ))}
            </SegmentedControl>
          </div>
        ) : null}
        {tidPassar(utkast.mejltyp) && !tidOppen ? (
          <Button size="sm" variant="ghost" icon={<Icon icon={CalendarPlus} size="sm" />} label={text({ sv: "Lägg till en tid", en: "Add a time" })} isDisabled={verktyg.stangt} onClick={() => setTidOppen(true)} />
        ) : null}
      </div>
      {tidOppen ? (
        <div className="crm-skrivyta flex flex-wrap items-end gap-3 rounded-[16px] p-4">
          <div className="w-[320px] max-w-full">
            <DateTimeInput
              label={text({ sv: "Tid att föreslå", en: "Time to suggest" })}
              description={text({ sv: "Blir mejlets fråga, i stället för den som står där.", en: "Becomes the question in the email, replacing the one there now." })}
              value={tid}
              // Fältet fyller i klockan just nu när bara dagen valts; en mötestid är ett bättre förslag.
              onChange={(ny) => setTid(ny && !tid ? (`${ny.slice(0, 10)}T10:00` as ISODateTimeString) : ny)}
              onEntryErrorChange={(f) => setOgiltig(f != null)}
              hourFormat="24h"
              timeIncrement={15}
              weekStartsOn="mon"
              isDisabled={verktyg.stangt}
              width="100%"
            />
          </div>
          <Button
            size="sm"
            variant="primary"
            label={text({ sv: "Lägg till", en: "Add" })}
            isDisabled={!tid || ogiltig || verktyg.stangt}
            onClick={() => {
              if (!tid) return;
              // Det som står i rutan sparas först, så att tiden hamnar i din text.
              verktyg.byt(
                async () => {
                  await konversationsanrop.tid(tradId, tid);
                  await efter();
                  setTidOppen(false);
                  setTid(undefined);
                },
                { angra: true, sparaForst: true }
              );
            }}
          />
          <Button size="sm" variant="ghost" label={text({ sv: "Avbryt", en: "Cancel" })} isDisabled={verktyg.stangt} onClick={() => setTidOppen(false)} />
        </div>
      ) : null}
    </div>
  );
}
