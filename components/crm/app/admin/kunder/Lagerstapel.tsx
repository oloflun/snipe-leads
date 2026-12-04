"use client";

/**
 * NYTT MÖNSTER (steg 5.15, AD-074 och AD-076): lagerstapeln. Prompten exakt som den
 * byggs, lager för lager: en proportionell stapel efter tecken överst (SVG i tokens),
 * och under den en rad per lager med namn, källa, vem som får ändra, tecken, hash, en
 * länk till där lagret redigeras och texten bakom en utfällning. Skill-lagret listar
 * filerna och sektionerna det läste, med orörd eller avvikande mot manifestet, och en
 * hel fil går att läsa.
 *
 * Systemlagren färgas efter sitt slag (gemensamt bläck, agent sigill, skill mineral,
 * overlay ockra, kund mossa, kontrakt fara); användarmeddelandets lager växlar mellan
 * två dämpade toner. Ett lager markerat från källmatrisen får ockrans ring och rullas fram.
 *
 * Återanvänd den för allt som är "en text byggd av delar med olika ursprung".
 */
import { useEffect, useRef, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { ordEller } from "@/components/crm/app/admin/kunder/insynsord";
import type { Skillfil } from "@/lib/actions/insyn";
import { stapeldelar } from "@/lib/crm/adminkunder";
import { adminAnrop } from "@/lib/crm/adminanrop";
import type { LagerPost, SkillDel } from "@/lib/data/admin";
import { CrmFel } from "@/lib/crm/api";
import { useLocale } from "@/lib/i18n";

/** Systemlagrens färg som token. */
export const LAGERFARG: Record<string, string> = {
  gemensamt: "oklch(var(--ink))",
  agent: "oklch(var(--seal))",
  skill: "oklch(var(--mineral))",
  overlay: "oklch(var(--chart-ochre))",
  kund: "oklch(var(--moss))",
  kontrakt: "oklch(var(--danger))"
};

const farg = (l: LagerPost, i: number) => (l.position === "system" ? (LAGERFARG[l.etikett] ?? "oklch(var(--ink) / 0.4)") : i % 2 ? "oklch(var(--ink) / 0.22)" : "oklch(var(--ink) / 0.12)");

function Stapel({ lager, etikett }: Readonly<{ lager: LagerPost[]; etikett: string }>) {
  const delar = stapeldelar(lager, 1000, 3);
  const bredd = Math.max(1000, delar.reduce((s, d) => s + d.w, 0));
  return (
    <svg role="img" aria-label={etikett} viewBox={`0 0 ${bredd} 12`} preserveAspectRatio="none" className="block h-3 w-full overflow-hidden rounded-full">
      <rect x="0" y="0" width={bredd} height="12" fill="oklch(var(--ink) / 0.05)" />
      {lager.map((l, i) => (
        <rect key={`${l.hash}-${i}`} x={delar[i].x} y="0" width={Math.max(0, delar[i].w - 2)} height="12" fill={farg(l, i)} />
      ))}
    </svg>
  );
}

function Tal({ etikett, children }: Readonly<{ etikett: string; children: React.ReactNode }>) {
  return (
    <span className="inline-flex items-baseline gap-1.5">
      <span className="text-ink-muted">{etikett}</span>
      <span className="text-ink">{children}</span>
    </span>
  );
}

function SkillFiler({ delar }: Readonly<{ delar: SkillDel[] }>) {
  const { text, locale } = useLocale();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const [oppen, setOppen] = useState<Skillfil | null>(null);
  const [fel, setFel] = useState<string | null>(null);
  const [laddar, setLaddar] = useState<string | null>(null);

  async function las(skill: string, fil: string) {
    setLaddar(`${skill}/${fil}`);
    setFel(null);
    try {
      const svar = await adminAnrop<Skillfil>(`/skills/fil?skill=${encodeURIComponent(skill)}&fil=${encodeURIComponent(fil)}`, "fil");
      setOppen(svar);
    } catch (e) {
      setFel(e instanceof CrmFel ? text(e.text) : text({ sv: "Filen gick inte att hämta.", en: "The file could not be loaded." }));
    } finally {
      setLaddar(null);
    }
  }

  const orord = (ok: boolean | undefined) => <Badge variant={ok ? "green" : "red"} label={ok ? text({ sv: "orörd", en: "untouched" }) : text({ sv: "avviker från manifestet", en: "differs from the manifest" })} />;

  return (
    <div className="mt-3 border-t border-ink/[0.08] pt-3">
      <p className="text-[0.8125rem] font-semibold text-ink-muted">{text({ sv: "Filer och sektioner", en: "Files and sections" })}</p>
      <ul className="mt-1 flex flex-col divide-y divide-ink/[0.07]">
        {delar.map((d, i) => (
          <li key={`${d.skill}-${d.del ?? d.fil}-${i}`} className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 py-1.5 text-[0.8125rem]">
            <span className="min-w-0 break-all font-mono text-ink">{d.skill}</span>
            <span className="min-w-0 break-words text-ink-muted">{d.del ?? d.fil}</span>
            {d.fel ? (
              <Badge variant="red" label={d.fel} />
            ) : (
              <>
                <span className="tabular-nums text-ink-muted">{tal(d.tecken ?? 0)}</span>
                <span className="font-mono text-ink-muted">{(d.sha256 ?? "").slice(0, 12)}</span>
                {orord(d.orord)}
                {d.fil ? (
                  <Button size="sm" variant="ghost" label={text({ sv: `Läs hela filen ${d.fil}`, en: `Read the whole file ${d.fil}` })} isLoading={laddar === `${d.skill}/${d.fil}`} onClick={() => void las(d.skill, d.fil as string)}>
                    {text({ sv: "Läs hela filen", en: "Read the whole file" })}
                  </Button>
                ) : null}
              </>
            )}
          </li>
        ))}
      </ul>
      {fel ? (
        <p role="alert" className="mt-2 text-[0.8125rem] text-danger">
          {fel}
        </p>
      ) : null}
      {oppen ? (
        <div className="mt-3 rounded-[12px] bg-paper2 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="min-w-0 break-all font-mono text-[0.8125rem] text-ink">
              {oppen.skill} / {oppen.fil}
            </p>
            <span className="flex items-center gap-2">
              {orord(oppen.orord)}
              <Button size="sm" variant="ghost" label={text({ sv: "Stäng", en: "Close" })} onClick={() => setOppen(null)} />
            </span>
          </div>
          <pre className="mt-2 max-h-[28rem] overflow-auto whitespace-pre-wrap break-words font-mono text-[0.8125rem] leading-6 text-ink-muted">{oppen.text}</pre>
        </div>
      ) : null}
    </div>
  );
}

function Lagerrad({ post, nr, text: lagertext, delar, markerad }: Readonly<{ post: LagerPost; nr: number; text: string | undefined; delar?: SkillDel[]; markerad: boolean }>) {
  const { text, locale } = useLocale();
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (markerad) ref.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [markerad]);
  const namn = post.position === "system" ? ordEller(`lager_${post.etikett}`, text, post.etikett) : post.etikett;
  return (
    <li ref={ref} className={markerad ? "min-w-0 rounded-[12px] bg-ink/[0.04] px-2 py-3 ring-2 ring-ochre" : "min-w-0 py-3"}>
      <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
        <svg aria-hidden width="10" height="10" viewBox="0 0 10 10" className="shrink-0">
          <rect width="10" height="10" rx="2.5" fill={farg(post, nr)} />
        </svg>
        <span className="min-w-0 break-words text-[0.875rem] font-semibold text-ink">{namn}</span>
        <span className="min-w-0 break-all font-mono text-[0.8125rem] text-ink-muted">{post.kalla}</span>
      </div>
      <div className="mt-1 flex flex-wrap gap-x-5 gap-y-1 pl-[22px] text-[0.8125rem]">
        {post.vem ? <Tal etikett={text({ sv: "Ändras av", en: "Edited by" })}>{post.vem}</Tal> : null}
        <Tal etikett={text({ sv: "Tecken", en: "Characters" })}>
          <span className="tabular-nums">{post.tecken.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB")}</span>
        </Tal>
        <Tal etikett={text({ sv: "Hash", en: "Hash" })}>
          <span className="font-mono">{post.hash.slice(0, 12)}</span>
        </Tal>
        {post.redigera ? (
          <a href={post.redigera} className="text-ink underline decoration-ink/30 underline-offset-4 hover:decoration-ink">
            {text({ sv: "Redigera", en: "Edit" })}
          </a>
        ) : null}
      </div>
      {lagertext !== undefined ? (
        <details className="mt-2 pl-[22px]" open={markerad || undefined}>
          <summary className="cursor-pointer text-[0.8125rem] font-semibold text-ink-muted hover:text-ink">{text({ sv: "Visa texten", en: "Show the text" })}</summary>
          <pre className="mt-2 max-h-[28rem] overflow-auto whitespace-pre-wrap break-words rounded-[10px] bg-paper2 p-3 font-mono text-[0.8125rem] leading-6 text-ink-muted">{lagertext}</pre>
        </details>
      ) : null}
      {delar?.length ? (
        <div className="pl-[22px]">
          <SkillFiler delar={delar} />
        </div>
      ) : null}
    </li>
  );
}

export function Lagerstapel({
  lager,
  texter,
  anvandartext,
  skilldelar,
  markerad
}: Readonly<{ lager: LagerPost[]; texter: Record<string, string>; anvandartext?: string | null; skilldelar?: SkillDel[]; markerad?: string | null }>) {
  const { text, locale } = useLocale();
  const tal = (n: number) => n.toLocaleString(locale === "sv" ? "sv-SE" : "en-GB");
  const system = lager.filter((l) => l.position === "system");
  const anvandare = lager.filter((l) => l.position === "user");
  // Användarlagrens text: sparad på lagret, annars skuren ur användarmeddelandet i ordning.
  const anvandartexter: (string | undefined)[] = [];
  let start = 0;
  for (const l of anvandare) {
    anvandartexter.push(l.text ?? (anvandartext ? anvandartext.slice(start, start + l.tecken) : undefined));
    start += l.tecken;
  }

  const del = (rubrik: string, poster: LagerPost[], texterFor: (p: LagerPost, i: number) => string | undefined, medDelar: boolean) => (
    <section aria-label={rubrik} className="min-w-0">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-[0.875rem] font-semibold text-ink">{rubrik}</h3>
        <span className="text-[0.8125rem] tabular-nums text-ink-muted">{text({ sv: `${tal(poster.reduce((s, l) => s + l.tecken, 0))} tecken`, en: `${tal(poster.reduce((s, l) => s + l.tecken, 0))} characters` })}</span>
      </div>
      <div className="mt-2">
        <Stapel lager={poster} etikett={rubrik} />
      </div>
      <ul className="mt-1 flex flex-col divide-y divide-ink/[0.07]">
        {poster.map((p, i) => (
          <Lagerrad key={`${p.hash}-${i}`} post={p} nr={i} text={texterFor(p, i)} delar={medDelar && p.etikett === "skill" ? skilldelar : undefined} markerad={markerad === p.hash} />
        ))}
      </ul>
    </section>
  );

  return (
    <div className="flex min-w-0 flex-col gap-6">
      {del(text({ sv: "Systemposition", en: "System position" }), system, (p) => texter[p.hash], true)}
      {anvandare.length ? del(text({ sv: "Användarmeddelande", en: "User message" }), anvandare, (_p, i) => anvandartexter[i], false) : null}
    </div>
  );
}
