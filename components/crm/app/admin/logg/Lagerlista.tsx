"use client";

/**
 * Prompten lager för lager i ett steg (steg 5.16, AD-084, spår av version 2): stapeln är
 * proportionell mot tecken, så att det man ser först är var prompten väger, och listan
 * under bär källan, vem som ändrar, tecken och hash, med texten bakom Visa texten.
 * Systemlagrens text slås upp per hash (`lagertexter` ur körningens svar); användarlagren
 * skärs ur användarmeddelandet. Skill-lagret visar filerna det läste, och Läs hela filen
 * hämtar en fil genom dagens server action (`hamtaSkillfil`, via källan).
 *
 * Facit för beteendet: components/admin/insyn/Lagerstapel.tsx. Formen är CRM:ets.
 */

import { useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Collapsible } from "@astryxdesign/core/Collapsible";
import { a } from "@/lib/admin/sprak";
import { anvandartexter } from "@/lib/crm/adminlogg";
import type { Loggkalla, Skillfil } from "@/lib/crm/adminloggkalla";
import type { LagerPost, SkillDel } from "@/lib/data/admin";
import { useLocale } from "@/lib/i18n";

/** Färg per systemlager, bara ur paletten. Användarlagren växlar mellan två dämpade toner. */
const FARG: Record<string, string> = {
  gemensamt: "bg-ink",
  agent: "bg-seal",
  skill: "bg-mineral",
  overlay: "bg-ochre",
  kund: "bg-moss",
  kontrakt: "bg-danger"
};

const farg = (l: LagerPost, i: number) => (l.position === "system" ? (FARG[l.etikett] ?? "bg-ink/40") : i % 2 ? "bg-ink/20" : "bg-ink/10");

function Stapel({ lager, etikett }: Readonly<{ lager: LagerPost[]; etikett: string }>) {
  const summa = lager.reduce((s, l) => s + l.tecken, 0) || 1;
  return (
    <div role="img" aria-label={etikett} className="flex h-3 w-full overflow-hidden rounded-full bg-ink/[0.06]">
      {lager.map((l, i) => (
        <span key={`${l.hash}-${i}`} className={`h-full min-w-[2px] border-r-2 border-paper last:border-r-0 ${farg(l, i)}`} style={{ width: `${(l.tecken / summa) * 100}%` }} />
      ))}
    </div>
  );
}

const Kodtext = ({ children }: Readonly<{ children: string }>) => (
  <pre className="mt-2 max-h-[28rem] overflow-auto whitespace-pre-wrap break-words rounded-[10px] bg-ink/[0.04] p-3 font-mono text-[0.8125rem] leading-6 text-ink-muted">{children}</pre>
);

function Skillfiler({ delar, kalla }: Readonly<{ delar: SkillDel[]; kalla: Loggkalla }>) {
  const { text, locale } = useLocale();
  const [oppen, setOppen] = useState<Skillfil | null>(null);
  const [fel, setFel] = useState<string | null>(null);
  const [laddar, setLaddar] = useState<string | null>(null);

  async function las(skill: string, fil: string) {
    setLaddar(`${skill}/${fil}`);
    setFel(null);
    try {
      const svar = await kalla.skillfil(skill, fil);
      if (svar.fil) setOppen(svar.fil);
      else setFel(svar.error ?? a("insynFel", locale));
    } catch {
      setFel(a("insynFel", locale));
    } finally {
      setLaddar(null);
    }
  }

  return (
    <div className="mt-2 rounded-[10px] bg-ink/[0.03] px-3 py-2">
      <p className="text-[0.8125rem] font-semibold text-ink-muted">{a("insynFiler", locale)}</p>
      <ul className="flex flex-col divide-y divide-ink/[0.08]">
        {delar.map((d, i) => (
          <li key={`${d.skill}-${d.del ?? d.fil}-${i}`} className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 py-1.5 text-[0.8125rem]">
            <code className="crm-kod">{d.skill}</code>
            <span className="min-w-0 break-words text-ink-muted">{d.del ?? d.fil}</span>
            {d.fel ? (
              <Badge variant="red" label={d.fel} />
            ) : (
              <>
                <span className="tabular-nums text-ink-muted">{text({ sv: `${(d.tecken ?? 0).toLocaleString("sv-SE")} tecken`, en: `${(d.tecken ?? 0).toLocaleString("en-GB")} characters` })}</span>
                <Badge variant={d.orord ? "green" : "red"} label={a(d.orord ? "insynOrord" : "insynAndrad", locale)} />
                {d.fil ? (
                  <Button size="sm" variant="ghost" label={laddar === `${d.skill}/${d.fil}` ? a("insynLaddar", locale) : a("insynLasHela", locale)} isLoading={laddar === `${d.skill}/${d.fil}`} onClick={() => void las(d.skill, d.fil as string)} />
                ) : null}
              </>
            )}
          </li>
        ))}
      </ul>
      <div role="status" aria-live="polite">
        {fel ? <p className="mt-1 text-[0.8125rem] text-danger">{fel}</p> : null}
      </div>
      {oppen ? (
        <div className="mt-2 border-t border-ink/[0.08] pt-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <code className="crm-kod">{`${oppen.skill} / ${oppen.fil}`}</code>
            <span className="flex items-center gap-2">
              <Badge variant={oppen.orord ? "green" : "red"} label={a(oppen.orord ? "insynOrord" : "insynAndrad", locale)} />
              <Button size="sm" variant="ghost" label={a("insynStang", locale)} onClick={() => setOppen(null)} />
            </span>
          </div>
          <Kodtext>{oppen.text}</Kodtext>
        </div>
      ) : null}
    </div>
  );
}

function Lagerrad({ post, text: innehall, delar, kalla, index }: Readonly<{ post: LagerPost; text: string | undefined; delar?: SkillDel[]; kalla: Loggkalla; index: number }>) {
  const { text, locale } = useLocale();
  const namn = post.position === "system" ? a(`lager_${post.etikett}`, locale) : post.etikett;
  return (
    <li className="flex min-w-0 flex-col gap-1 py-2.5">
      <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
        <span aria-hidden className={`inline-block size-2.5 shrink-0 rounded-[3px] ${farg(post, index)}`} />
        <span className="text-[0.875rem] font-semibold text-ink">{namn}</span>
        <code className="crm-kod min-w-0 break-all">{post.kalla}</code>
      </div>
      <p className="flex flex-wrap gap-x-4 gap-y-1 pl-5 text-[0.8125rem] text-ink-muted">
        {post.vem ? <span>{`${a("insynVem", locale)}: ${post.vem}`}</span> : null}
        <span className="tabular-nums">{text({ sv: `${post.tecken.toLocaleString("sv-SE")} tecken`, en: `${post.tecken.toLocaleString("en-GB")} characters` })}</span>
        <span>
          {`${a("insynHash", locale)} `}
          <code className="crm-kod">{post.hash.slice(0, 12)}</code>
        </span>
        {post.redigera ? (
          <a href={post.redigera} className="crm-tidslinje-lank font-semibold text-ink2">
            {a("insynRedigera", locale)}
          </a>
        ) : null}
      </p>
      {innehall !== undefined ? (
        <div className="pl-5">
          <Collapsible defaultIsOpen={false} chevronPosition="start" trigger={<span className="text-[0.8125rem] font-semibold text-ink-muted">{a("insynVisaText", locale)}</span>}>
            <Kodtext>{innehall}</Kodtext>
          </Collapsible>
        </div>
      ) : null}
      {delar?.length ? (
        <div className="pl-5">
          <Skillfiler delar={delar} kalla={kalla} />
        </div>
      ) : null}
    </li>
  );
}

export function Lagerlista({
  lager,
  texter,
  anvandartext,
  skilldelar,
  kalla
}: Readonly<{ lager: LagerPost[]; texter: Record<string, string>; anvandartext?: string | null; skilldelar?: SkillDel[]; kalla: Loggkalla }>) {
  const { text, locale } = useLocale();
  const system = lager.filter((l) => l.position === "system");
  const anvandare = lager.filter((l) => l.position === "user");
  const anvandarText = anvandartexter(anvandare, anvandartext);
  const tecken = (lista: LagerPost[]) => {
    const n = lista.reduce((s, l) => s + l.tecken, 0);
    return text({ sv: `${n.toLocaleString("sv-SE")} tecken`, en: `${n.toLocaleString("en-GB")} characters` });
  };
  const del = (titel: string, lista: LagerPost[], texter_: (string | undefined)[]) => (
    <section aria-label={titel} className="flex flex-col gap-2">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h4 className="text-[0.8125rem] font-semibold text-ink-muted">{titel}</h4>
        <span className="text-[0.8125rem] tabular-nums text-ink-muted">{tecken(lista)}</span>
      </div>
      <Stapel lager={lista} etikett={titel} />
      <ul className="flex flex-col divide-y divide-ink/[0.08]">
        {lista.map((post, i) => (
          <Lagerrad key={`${post.hash}-${i}`} post={post} text={texter_[i]} delar={post.etikett === "skill" ? skilldelar : undefined} kalla={kalla} index={i} />
        ))}
      </ul>
    </section>
  );
  return (
    <div className="flex flex-col gap-5">
      {del(a("insynSystem", locale), system, system.map((l) => texter[l.hash]))}
      {anvandare.length ? del(a("insynAnvandare", locale), anvandare, anvandarText) : null}
    </div>
  );
}
