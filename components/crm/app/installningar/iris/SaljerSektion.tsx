"use client";

import { useCallback, useEffect, useState } from "react";
import NextLink from "next/link";
import { Box } from "lucide-react";
import { Button } from "@astryxdesign/core/Button";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Text } from "@astryxdesign/core/Text";
import { Krocklank, Objektikon, Panelkort } from "@/components/crm/app/kit";
import { Felruta } from "@/components/crm/app/Sida";
import { adress } from "@/lib/crm/adress";
import { hamtaProdukter } from "@/lib/crm/iris/produktanrop";
import { produktvag, type Produkt } from "@/lib/crm/iris/produkter";
import { useLocale } from "@/lib/i18n";

/**
 * Vad ni säljer (IN-103 till IN-107, LK-068) sedan planen P6 steg 8: varje produkt är ett eget
 * projekt under Leads › Produkter, med namn, nytta, målgrupp (segmenten och offentlig sektor),
 * erbjudanden, mejl och körningar. Här står produkterna och deras målgrupp att läsa, med länk
 * dit. Redigeringen flyttade: den gamla formen skrev kundens segment, som nu är produkternas
 * tillsammans (app/leads/produkter.py: `spegla`), och ett segment sparat här hade hamnat på den
 * första produkten utan att det syntes.
 */
export function SaljerSektion({ bas = "/dashboard" }: Readonly<{ bas?: string }>) {
  const { text } = useLocale();
  const [produkter, setProdukter] = useState<Produkt[] | null>(null);
  const [fel, setFel] = useState<unknown>(null);
  const hamta = useCallback(async () => {
    try {
      setProdukter((await hamtaProdukter()).produkter.filter((p) => !p.arkiverad));
      setFel(null);
    } catch (e) {
      setFel(e);
    }
  }, []);
  useEffect(() => {
    void hamta();
  }, [hamta]);

  const lista = `${adress(bas, "leads/produkter")}?lista=1`;
  const malgrupp = (p: Produkt) =>
    p.malgrupp.segment.length
      ? p.malgrupp.segment.map((s) => s.bransch).join(", ") + (p.malgrupp.offentlig_sektor ? text({ sv: ", också offentlig sektor", en: ", also the public sector" }) : "")
      : text({ sv: "Ingen egen målgrupp, Iris söker i er gemensamma profil", en: "No target group of its own, Iris searches your shared profile" });

  return (
    <div className="flex flex-col gap-4 pt-2">
      <Panelkort id="iris-saljer" titel={text({ sv: "Produkter och målgrupp", en: "Products and target group" })}>
        <div className="flex flex-col gap-4">
          <Text type="supporting" color="secondary">
            {text({
              sv: "Varje produkt har sin egen målgrupp, sina erbjudanden och sina mejl under Leads › Produkter. Iris väljer den produkt som passar varje bolag bäst och skriver bara om den.",
              en: "Each product has its own target group, offers and emails under Leads › Products. Iris picks the product that fits each company best and writes only about that one."
            })}
          </Text>
          {fel && !produkter ? (
            <Felruta fel={fel} igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => void hamta()} />} />
          ) : !produkter ? (
            <div className="flex flex-col gap-2" aria-busy="true" aria-label={text({ sv: "Hämtar produkterna", en: "Loading the products" })}>
              <Skeleton width="100%" height={44} />
              <Skeleton width="100%" height={44} />
            </div>
          ) : produkter.length === 0 ? (
            <Text type="supporting" color="secondary">
              {text({ sv: "Inga produkter än. Utan dem skriver Iris om det affärskontexten säger att ni säljer.", en: "No products yet. Without them Iris writes about what the business context says you sell." })}
            </Text>
          ) : (
            <ul className="flex flex-col divide-y divide-ink/[0.08] rounded-[12px] border border-ink/[0.08]">
              {produkter.map((p) => (
                <li key={p.id ?? p.namn}>
                  {p.id ? (
                    <NextLink href={produktvag(bas, p.id, "malgrupp")} className="crm-chip flex items-center gap-3 px-3 py-2.5">
                      <Objektikon ikon={Box} ton="ockra" storlek={28} />
                      <span className="flex min-w-0 flex-col">
                        <span className="truncate text-[0.875rem] font-semibold text-ink">{p.namn}</span>
                        <span className="truncate text-[0.8125rem] text-ink-muted">{malgrupp(p)}</span>
                      </span>
                    </NextLink>
                  ) : (
                    <span className="flex items-center gap-3 px-3 py-2.5">
                      <Objektikon ikon={Box} ton="ockra" storlek={28} />
                      <span className="truncate text-[0.875rem] font-semibold text-ink">{p.namn}</span>
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )}
          <span>
            <Krocklank etikett={text({ sv: "Till produkterna", en: "To the products" })} href={lista} />
          </span>
        </div>
      </Panelkort>

      <p className="flex flex-wrap items-baseline gap-x-1.5 px-1 text-[0.875rem] text-ink-muted">
        <span>{text({ sv: "Erbjudandena i mejlen ställer du in per produkt under", en: "The offers in the emails are set up per product under" })}</span>
        <Krocklank etikett={text({ sv: "Leads › Produkter › Erbjudanden", en: "Leads › Products › Offers" })} href={`${adress(bas, "leads/produkter")}?flik=erbjudanden`} />
      </p>
    </div>
  );
}
