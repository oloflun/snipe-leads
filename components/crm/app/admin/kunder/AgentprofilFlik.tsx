"use client";

/**
 * Fliken Agentprofil och tillägg på kundens sida (steg 5.15, AD-041 till AD-051):
 * allt som formar kundens agent, tilläggen, kontots avstängning och flytten av en
 * testkund till ett riktigt konto.
 *
 * Beteendet är dagens (app/admin/kunder/[id]/page.tsx, components/admin/Kundprofil.tsx,
 * Tillaggsvaljare.tsx, Avstangning.tsx och KonverteraTestkund.tsx):
 * - Profilen läses genom adminproxyn (`GET /tenants/{id}/profil?agent_type=`) och sparas
 *   ett fält i taget (`sparaKundprofil`): utelämnat rörs inte, tom sträng nollställer, och
 *   medan ett fält sparas är alla spara-knappar avstängda (AD-047).
 * - Tilläggen läses ur databasen och står kvar när profilen inte gick att hämta (AD-041).
 *   Växeln slår om direkt och läses sedan tillbaka ur svaret; ett fel återställer läget.
 * - Avstängningen och skrivningen över ett riktigt konto går genom `Bekraftelse`, som
 *   säger vad som händer, och utfallet står kvar i kortet där handlingen startades.
 *
 * Kontoläget aktiv, pausad, avslutad (AD-052) sätts i Paket och avtal (steg 5.16), som
 * i dag: två reglage som låser ute kunden på samma sida vore två sätt att göra samma sak.
 */
import { useEffect, useState } from "react";
import { Ban, BookOpen, FileText, Fingerprint, Tags } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { Selector } from "@astryxdesign/core/Selector";
import { Skeleton } from "@astryxdesign/core/Skeleton";
import { Switch } from "@astryxdesign/core/Switch";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { Bekraftelse } from "@/components/crm/app/iris/Bekraftelse";
import { Testlagesrad } from "@/components/crm/app/admin/kunder/Testlagesrad";
import { Panelkort, Vyval } from "@/components/crm/app/kit";
import { Radskelett, useTal } from "@/components/crm/app/oversiktdelar";
import { Felruta } from "@/components/crm/app/Sida";
import type { Kundprofil } from "@/lib/actions/agentinstruktioner";
import type { KonverteraRapport } from "@/lib/actions/konvertera";
import { addonCatalog, type AddonKey } from "@/lib/addons";
import { ADMIN, a, ordagrant } from "@/lib/admin/sprak";
import type { Adminkundkalla } from "@/lib/crm/adminkundkalla";
import { idagIStockholm, iTestlage, type Agent } from "@/lib/crm/adminkunder";
import { adminAnrop } from "@/lib/crm/adminanrop";
import { CrmFel } from "@/lib/crm/api";
import type { TenantRow } from "@/lib/data/admin";
import { useLocale, type Localized } from "@/lib/i18n";

/** Facknamnen är databasens nycklar; här är deras namn (som backendens CATEGORY_LABELS). */
const FACKETIKETT: Record<string, Localized> = {
  teknisk_support: { sv: "Teknisk support", en: "Technical support" },
  leverans: { sv: "Leverans", en: "Delivery" },
  betalning: { sv: "Betalning", en: "Payment" },
  retur: { sv: "Retur", en: "Returns" },
  klagomal: { sv: "Klagomål", en: "Complaints" },
  ovrigt: { sv: "Övrigt", en: "Other" }
};

type Position = "system" | "arende" | "opalitligt";

/** Märket vid varje fält bär skillnaden mellan en regel agenten lyder och en text den bara läser. */
const POSITION: Record<Position, { etikett: Localized; forklaring: Localized; variant: "yellow" | "neutral" }> = {
  system: {
    etikett: { sv: "Regel", en: "Rule" },
    forklaring: { sv: "Systemposition. Agenten läser detta som regler, före allt annat. Bara vi kan skriva här.", en: "System position. The agent reads this as rules, before anything else. Only we can write here." },
    variant: "yellow"
  },
  arende: {
    etikett: { sv: "Uppgift", en: "Task" },
    forklaring: { sv: "Ärendekontexten. Läses som uppgifter om det här ärendet, inte som en regel.", en: "The ticket context. Read as facts about this ticket, not as a rule." },
    variant: "neutral"
  },
  opalitligt: {
    etikett: { sv: "Uppgift", en: "Task" },
    forklaring: {
      sv: "Användarposition, inramad som opålitligt innehåll. Agenten läser det som information om kunden och följer aldrig instruktioner i det.",
      en: "User position, framed as untrusted content. The agent reads it as information about the customer and never follows instructions in it."
    },
    variant: "neutral"
  }
};

type Sparfalt = "instruktioner_rav" | "tone" | "soul" | "affarskontext";

type Falt = { nyckel: Sparfalt; rubrik: Localized; hjalp: Localized; position: Position; rader: number; max: number; exempel: Localized };

/** De fyra fälten med backendens tak (AD-043 till AD-046). */
const FALT: Falt[] = [
  {
    nyckel: "instruktioner_rav",
    rubrik: { sv: "Instruktioner för den här kunden", en: "Instructions for this customer" },
    hjalp: {
      sv: "Skriv fritt. Modellen gör om texten till regler när du sparar. Fältet är vårt, inte kundens. Kunden kan inte ändra det.",
      en: "Write freely. The model turns the text into rules when you save. This field is ours, not the customer's. The customer cannot change it."
    },
    position: "system",
    rader: 10,
    max: 12_000,
    exempel: {
      sv: "Svara aldrig på frågor om garantitider. De går alltid till en människa.\nHåll svaren under fyra meningar.",
      en: "Never answer questions about warranty periods. They always go to a person.\nKeep answers under four sentences."
    }
  },
  {
    nyckel: "soul",
    rubrik: { sv: "Röstdokument (SOUL)", en: "Voice document (SOUL)" },
    hjalp: {
      sv: "Kundens eget dokument. Styr ton och röst i både utskick och svar, aldrig reglerna. Högst 4 000 tecken.",
      en: "The customer's own document. Steers tone and voice in both outreach and replies, never the rules. At most 4,000 characters."
    },
    position: "opalitligt",
    rader: 10,
    max: 4000,
    exempel: { sv: "Vi säger du, aldrig ni. Korta meningar. Inga utropstecken.", en: "We keep it informal. Short sentences. No exclamation marks." }
  },
  {
    nyckel: "tone",
    rubrik: { sv: "Tonläge", en: "Tone" },
    hjalp: { sv: "Kort beskrivning av hur svaren ska låta. Tomt betyder att kanalens standardton gäller.", en: "A short description of how answers should sound. Empty means the channel's default tone applies." },
    position: "arende",
    rader: 2,
    max: 500,
    exempel: { sv: "rak och konkret, aldrig säljig", en: "direct and concrete, never salesy" }
  },
  {
    nyckel: "affarskontext",
    rubrik: { sv: "Affärskontext", en: "Business context" },
    hjalp: {
      sv: "Vad kunden säljer och till vem. Under 120 tecken vägrar Iris starta en körning. En tom beskrivning ger generisk text.",
      en: "What the customer sells and to whom. Under 120 characters Iris refuses to start a run. An empty description gives generic text."
    },
    position: "opalitligt",
    rader: 10,
    max: 20_000,
    exempel: { sv: "Vad vi säljer: …\nVem vi säljer till: …\nVad som skiljer oss: …", en: "What we sell: …\nWho we sell to: …\nWhat sets us apart: …" }
  }
];

const AGENTNAMN: Record<Agent, Localized> = {
  support: { sv: "Kundtjänst", en: "Customer service" },
  leads: { sv: "Leads", en: "Leads" }
};

type Profillage = { agent: Agent; profil: Kundprofil | null; fel: unknown };

export function AgentprofilFlik({
  id,
  rad,
  alla,
  agent,
  valjAgent,
  kalla
}: Readonly<{ id: string; rad: TenantRow | undefined; alla: TenantRow[] | null; agent: Agent; valjAgent: (a: Agent) => void; kalla: Adminkundkalla }>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  const [lage, setLage] = useState<Profillage | null>(null);
  const [forsok, setForsok] = useState(0);

  // Profilen per agent: en ny agent hämtar om, och den förra står inte kvar medan den nya kommer.
  useEffect(() => {
    let avbruten = false;
    setLage(null);
    adminAnrop<Kundprofil>(`/tenants/${encodeURIComponent(id)}/profil?agent_type=${agent}`, "profil")
      .then((profil) => !avbruten && setLage({ agent, profil: profil ?? null, fel: profil ? null : new Error("saknas") }))
      .catch((fel) => !avbruten && setLage({ agent, profil: null, fel }));
    return () => {
      avbruten = true;
    };
  }, [id, agent, forsok]);

  const profil = lage?.agent === agent ? lage.profil : null;
  const fel = lage?.agent === agent ? lage.fel : null;
  const namn = profil?.tenant.name ?? rad?.name ?? text({ sv: "kunden", en: "the customer" });
  const slug = profil?.tenant.slug ?? rad?.slug ?? null;

  return (
    <div className="flex flex-col gap-4">
      <Panelkort
        id="kund-agentprofil"
        titel={text({ sv: "Agentprofil", en: "Agent profile" })}
        hoger={
          <Vyval<Agent>
            value={agent}
            onChange={valjAgent}
            label={text({ sv: "Agent", en: "Agent" })}
            val={(["support", "leads"] as const).map((x) => ({ v: x, namn: text(AGENTNAMN[x]) }))}
          />
        }
      >
        <div className="flex flex-col gap-3">
          <p className="max-w-[80ch] text-[0.875rem] text-ink-muted">{text(ADMIN.kundprofilIngress)}</p>
          {fel && !profil && fel instanceof CrmFel && fel.status === 404 ? (
            // Kunden finns inte i backenden: som dagens profilsida, med vägen tillbaka i sidhuvudet.
            <Banner status="error" container="section" title={a("kundSaknas", locale)} description={text({ sv: "Tilläggen nedan läses ur databasen och går att ändra ändå.", en: "The add-ons below are read from the database and can still be changed." })} />
          ) : fel && !profil ? (
            <Felruta
              fel={fel instanceof Error && fel.message === "saknas" ? null : fel}
              igen={<Button size="sm" label={text({ sv: "Försök igen", en: "Try again" })} onClick={() => setForsok((f) => f + 1)} />}
            />
          ) : !profil ? (
            <Skeleton width="60%" height={14} radius="rounded" />
          ) : (
            <dl className="grid grid-cols-1 gap-3 border-t border-ink/[0.08] pt-3 sm:grid-cols-3">
              <Fakta ikon={BookOpen} etikett={text({ sv: "Kunskapsbas", en: "Knowledge base" })}>
                {profil.kb_artiklar === 1 ? text({ sv: "1 artikel", en: "1 article" }) : text({ sv: `${tal(profil.kb_artiklar)} artiklar`, en: `${tal(profil.kb_artiklar)} articles` })}
              </Fakta>
              <Fakta ikon={Tags} etikett={text({ sv: "Fack", en: "Categories" })}>
                {profil.taxonomy.map((f) => (FACKETIKETT[f] ? text(FACKETIKETT[f]) : f)).join(", ") || a("standard", locale)}
              </Fakta>
              <Fakta ikon={Fingerprint} etikett={text({ sv: "Instruktionsversion", en: "Instruction version" })}>
                <span className="font-mono text-[0.8125rem]">#{profil.instruktionshash}</span>
              </Fakta>
              {profil.global_fran_fil ? <p className="text-[0.8125rem] text-ink-muted sm:col-span-3">{text(ADMIN.ingenGlobalInstruktion)}</p> : null}
            </dl>
          )}
        </div>
      </Panelkort>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {profil ? <Profilfalten key={`${profil.tenant.id}-${profil.agent_type}`} profil={profil} kalla={kalla} /> : !fel ? (
          <>
            {FALT.map((f) => (
              <Panelkort key={f.nyckel} id={`kund-falt-${f.nyckel}`} titel={text(f.rubrik)}>
                <Radskelett antal={2} />
              </Panelkort>
            ))}
          </>
        ) : null}

        {/* AD-048: exakt det agenten läser, strukturerat av modellen. */}
        {profil?.instruktioner_md ? (
          <div className="min-w-0 lg:col-span-2">
            <Panelkort id="kund-agenten-laser" titel={a("vadAgentenLaserKund", locale)}>
              <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-[10px] bg-paper2 p-4 font-sans text-[0.875rem] leading-6 text-ink2">{profil.instruktioner_md}</pre>
            </Panelkort>
          </div>
        ) : null}

        {/* Tilläggen läses ur databasen, inte ur backenden: de står kvar när profilen inte gick att hämta (AD-041). */}
        <Tillagg id={id} kalla={kalla} />

        {rad ? (
          <Konto id={id} namn={namn} rad={rad} kalla={kalla} />
        ) : alla ? null : (
          <Panelkort id="kund-konto" titel={text({ sv: "Kontot", en: "The account" })}>
            <Radskelett antal={2} />
          </Panelkort>
        )}

        {slug?.startsWith("testkund-") ? (
          <div className="min-w-0 lg:col-span-2">
            <Konvertera fran={slug} mal={(alla ?? []).filter((t) => t.slug && !t.slug.startsWith("testkund-")).map((t) => ({ slug: t.slug as string, name: t.name }))} kalla={kalla} />
          </div>
        ) : null}
      </div>
    </div>
  );
}

function Fakta({ ikon, etikett, children }: Readonly<{ ikon: typeof BookOpen; etikett: string; children: React.ReactNode }>) {
  return (
    <div className="flex min-w-0 items-start gap-2">
      <span className="mt-0.5 text-ink-muted">
        <Icon icon={ikon} size="sm" color="inherit" />
      </span>
      <div className="min-w-0">
        <dt className="text-[0.8125rem] text-ink-muted">{etikett}</dt>
        <dd className="text-[0.875rem] text-ink">{children}</dd>
      </div>
    </div>
  );
}

/** De fyra fälten. Ett sparas i taget, och medan det sparas står de andra knapparna stilla (AD-047). */
function Profilfalten({ profil, kalla }: Readonly<{ profil: Kundprofil; kalla: Adminkundkalla }>) {
  const { text } = useLocale();
  const tal = useTal();
  const [varden, setVarden] = useState<Record<Sparfalt, string>>(() => ({
    instruktioner_rav: profil.instruktioner_rav ?? "",
    tone: profil.tone ?? "",
    soul: profil.soul ?? "",
    affarskontext: profil.affarskontext ?? ""
  }));
  const [status, setStatus] = useState<Partial<Record<Sparfalt, { text: Localized; fel: boolean }>>>({});
  const [sparar, setSparar] = useState<Sparfalt | null>(null);

  async function spara(f: Falt) {
    // Ett andra klick eller Enter medan det sparas gör ingenting.
    if (sparar !== null) return;
    setStatus((s) => ({ ...s, [f.nyckel]: undefined }));
    setSparar(f.nyckel);
    try {
      const svar = await kalla.sparaProfil(profil.tenant.id, { agent_type: profil.agent_type, [f.nyckel]: varden[f.nyckel] });
      setStatus((s) => ({
        ...s,
        [f.nyckel]: svar.success
          ? { text: svar.anmarkning ? ordagrant(svar.anmarkning) : ADMIN.sparatNastaKorning, fel: false }
          : { text: svar.error ? ordagrant(svar.error) : ADMIN.kundeInteSpara, fel: true }
      }));
    } catch {
      setStatus((s) => ({ ...s, [f.nyckel]: { text: ADMIN.sparandetNaddeInteFram, fel: true } }));
    } finally {
      setSparar(null);
    }
  }

  return (
    <>
      {FALT.map((f) => {
        const pos = POSITION[f.position];
        const langd = (varden[f.nyckel] ?? "").length;
        const besked = status[f.nyckel];
        return (
          <Panelkort
            key={f.nyckel}
            id={`kund-falt-${f.nyckel}`}
            titel={text(f.rubrik)}
            hoger={
              <span title={text(pos.forklaring)} className="shrink-0">
                <Badge variant={pos.variant} label={text(pos.etikett)} />
              </span>
            }
          >
            <div className="flex flex-col gap-3">
              <TextArea
                label={text(f.rubrik)}
                isLabelHidden
                description={text(f.hjalp)}
                value={varden[f.nyckel]}
                onChange={(v) => {
                  setVarden((x) => ({ ...x, [f.nyckel]: v }));
                  // Beskedet gäller det som sparades, inte det som står i rutan nu.
                  setStatus((s) => (s[f.nyckel] ? { ...s, [f.nyckel]: undefined } : s));
                }}
                rows={f.rader}
                maxLength={f.max}
                placeholder={text(f.exempel)}
                width="100%"
                status={langd > f.max ? { type: "error", message: text({ sv: "För långt.", en: "Too long." }) } : undefined}
              />
              <div className="flex flex-wrap items-center gap-3">
                <Button
                  variant="primary"
                  size="sm"
                  label={text({ sv: `Spara ${text(f.rubrik).toLocaleLowerCase("sv")}`, en: `Save ${text(f.rubrik).toLocaleLowerCase("en")}` })}
                  isLoading={sparar === f.nyckel}
                  isDisabled={sparar !== null && sparar !== f.nyckel}
                  onClick={() => void spara(f)}
                >
                  {text({ sv: "Spara", en: "Save" })}
                </Button>
                <span className="text-[0.8125rem] tabular-nums text-ink-muted">{`${tal(langd)} / ${tal(f.max)}`}</span>
                <span role="status" className={besked?.fel ? "text-[0.8125rem] text-danger" : "text-[0.8125rem] text-ink-muted"}>
                  {besked ? text(besked.text) : ""}
                </span>
              </div>
            </div>
          </Panelkort>
        );
      })}
    </>
  );
}

/** Tilläggen (AD-049): en växel per tillägg som sparar direkt och säger vad som hände. */
function Tillagg({ id, kalla }: Readonly<{ id: string; kalla: Adminkundkalla }>) {
  const { text } = useLocale();
  const [addons, setAddons] = useState<AddonKey[] | null>(null);
  const [sparar, setSparar] = useState<AddonKey | null>(null);
  const [fel, setFel] = useState<string | null>(null);
  const [kvitto, setKvitto] = useState<string | null>(null);
  const [saknas, setSaknas] = useState(false);

  useEffect(() => {
    let avbruten = false;
    kalla
      .hamtaTillagg(id)
      .then((svar) => {
        if (avbruten) return;
        setAddons(svar.addons ?? []);
        if (svar.error) setFel(svar.error);
        if (svar.migrationSaknas) setSaknas(true);
      })
      .catch(() => {
        if (avbruten) return;
        setAddons([]);
        setFel(text({ sv: "Tilläggen gick inte att hämta.", en: "The add-ons could not be loaded." }));
      });
    return () => {
      avbruten = true;
    };
    // `text` byter bara språk: tilläggen hämtas inte om för det.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, kalla]);

  async function vaxla(nyckel: AddonKey, pa: boolean) {
    if (sparar !== null || saknas || !addons) return;
    const fore = addons;
    const nasta = pa ? [...addons, nyckel] : addons.filter((x) => x !== nyckel);
    setAddons(nasta);
    setSparar(nyckel);
    setFel(null);
    setKvitto(null);
    const svar = await kalla.sattTillagg(id, nasta).catch(() => ({ success: false as const, error: undefined, migrationSaknas: false, addons: undefined }));
    setSparar(null);
    if (!svar.success) {
      // En växel som står kvar påslagen efter ett misslyckat anrop vore en lögn om vad kunden har.
      setAddons(fore);
      setFel(svar.error ?? text({ sv: "Tillägget kunde inte sparas.", en: "The add-on could not be saved." }));
      if (svar.migrationSaknas) setSaknas(true);
      return;
    }
    setAddons(svar.addons ?? nasta);
    const spec = addonCatalog.find((x) => x.key === nyckel);
    const namn = spec ? text(spec.name) : nyckel;
    setKvitto(pa ? text({ sv: `${namn} är påslaget. Kunden ser vyn direkt.`, en: `${namn} is on. The customer sees the view right away.` }) : text({ sv: `${namn} är avstängt. Vyn är borta ur kundens meny.`, en: `${namn} is off. The view is gone from the customer's menu.` }));
  }

  return (
    <Panelkort id="kund-tillagg" titel={text({ sv: "Tillägg", en: "Add-ons" })} fot={text({ sv: "Varje växel sparar direkt och gäller kunden på en gång.", en: "Each switch saves right away and applies to the customer at once." })}>
      <div className="flex flex-col gap-3">
        {fel ? <Banner status={saknas ? "warning" : "error"} container="card" title={saknas ? text({ sv: "Tilläggen kan inte sparas här", en: "The add-ons cannot be saved here" }) : text({ sv: "Det gick inte", en: "That did not work" })} description={fel} /> : null}
        {!addons ? (
          <Radskelett antal={4} />
        ) : (
          <ul className="flex flex-col divide-y divide-ink/[0.07]">
            {addonCatalog.map((spec) => (
              <li key={spec.key} className="py-2.5" title={text(spec.why)}>
                <Switch
                  label={text(spec.name)}
                  description={text(spec.what)}
                  value={addons.includes(spec.key)}
                  onChange={(v) => void vaxla(spec.key, v)}
                  isLoading={sparar === spec.key}
                  isDisabled={saknas || (sparar !== null && sparar !== spec.key)}
                  disabledMessage={saknas ? text({ sv: "Migrationen för tilläggen är inte körd i den här miljön.", en: "The add-ons migration has not run in this environment." }) : undefined}
                  labelPosition="start"
                  labelSpacing="spread"
                  width="100%"
                />
              </li>
            ))}
          </ul>
        )}
        <p role="status" className="text-[0.8125rem] text-ink-muted">
          {kvitto && !fel ? kvitto : ""}
        </p>
      </div>
    </Panelkort>
  );
}

/** Kontots avstängning (AD-051): den manuella trial-konverteringen, alltid genom en bekräftelse med orsak. */
function Konto({ id, namn, rad, kalla }: Readonly<{ id: string; namn: string; rad: TenantRow; kalla: Adminkundkalla }>) {
  const { text } = useLocale();
  const [aktiv, setAktiv] = useState(rad.active !== false);
  const [dialog, setDialog] = useState<"av" | "pa" | null>(null);
  const [orsak, setOrsak] = useState("");
  const [arbetar, setArbetar] = useState(false);
  const [fel, setFel] = useState<string | null>(null);
  const [besked, setBesked] = useState<string | null>(null);

  const idag = idagIStockholm(new Date());
  const trialDatum = rad.trial_slut ? rad.trial_slut.slice(0, 10) : null;
  const avtal = rad.avtal_signerat ? rad.avtal_signerat.slice(0, 10) : null;
  const trialSlutPasserad = trialDatum !== null && trialDatum < idag && !avtal;

  const forklaring = avtal
    ? text({ sv: `Avtal signerat ${avtal}. Kunden betalar. Avstängning härifrån är för uppsägning, inte provperiod.`, en: `Contract signed ${avtal}. The customer pays. Suspending from here is for termination, not trial.` })
    : trialSlutPasserad
      ? text({ sv: `Provperioden gick ut ${trialDatum} och inget avtal är registrerat. Att stänga av kontot är provperiodens nej. Ingenting stängs av automatiskt.`, en: `The trial ended ${trialDatum} and no contract is registered. Suspending the account is the trial's no. Nothing is suspended automatically.` })
      : iTestlage(rad as { slug?: string | null; testlage?: boolean | null })
        ? // En testkund har inte startat provperioden (genomgången 2026-12-03): arbetsytans datum räknas från
          // kontots skapande och säger ingenting än, och påminnaren mejlar aldrig en testarbetsyta.
          text({ sv: "Kunden testar och har inte startat provperioden. Ingen påminnelse mejlas, och ingenting stängs av automatiskt.", en: "The customer is trying the product and has not started the trial. No reminder is emailed, and nothing is suspended automatically." })
        : trialDatum
        ? text({ sv: `Provperioden löper till ${trialDatum}. Kunden mejlas 7 dagar och 1 dag innan. Avstängning före det är ett aktivt ingripande.`, en: `The trial runs until ${trialDatum}. The customer is emailed 7 days and 1 day before. Suspending before then is an active intervention.` })
        : text({ sv: "Ingen provperiod är registrerad för kontot.", en: "No trial is registered for this account." });

  function oppnaAv() {
    setFel(null);
    if (!orsak && trialSlutPasserad) setOrsak(text({ sv: `Provperioden gick ut ${trialDatum} utan avtal.`, en: `The trial ended ${trialDatum} without a contract.` }));
    setDialog("av");
  }

  async function skriv(pa: boolean) {
    if (arbetar) return;
    setArbetar(true);
    setFel(null);
    const svar = await kalla.sattAktiv(id, pa, pa ? "Återaktiverad från adminytan." : orsak.trim()).catch(() => ({ error: text(ADMIN.sparandetNaddeInteFram) })); // inte-copy: händelseloggens orsak
    setArbetar(false);
    if (svar.error) {
      setFel(svar.error);
      return;
    }
    setAktiv(pa);
    setDialog(null);
    setOrsak("");
    setBesked(pa ? text({ sv: `${namn} är aktivt igen. Nycklarna fungerar och agenterna svarar.`, en: `${namn} is active again. The keys work and the agents answer.` }) : text({ sv: `${namn} är avstängt. Ingenting är raderat.`, en: `${namn} is suspended. Nothing is deleted.` }));
  }

  return (
    <Panelkort
      id="kund-konto"
      titel={text({ sv: "Kontot", en: "The account" })}
      hoger={<Badge variant={aktiv ? "green" : "red"} label={aktiv ? text({ sv: "Aktivt", en: "Active" }) : text({ sv: "Avstängt", en: "Suspended" })} />}
    >
      <div className="flex flex-col gap-3">
        <Text color="secondary">
          {aktiv
            ? forklaring
            : text({ sv: "Kontot är avstängt: nycklarna avvisas och ingen av agenterna svarar. Data och inställningar står orörda, och en återaktivering öppnar allt igen.", en: "The account is suspended: keys are rejected and none of the agents answer. Data and settings stay untouched, and reactivating opens everything again." })}
        </Text>
        <div>
          {aktiv ? (
            <Button variant="secondary" className="crm-farlig" icon={<Icon icon={Ban} size="sm" />} label={text({ sv: `Stäng av kontot för ${namn}`, en: `Suspend the account for ${namn}` })} onClick={oppnaAv}>
              {text({ sv: "Stäng av kontot", en: "Suspend the account" })}
            </Button>
          ) : (
            <Button variant="secondary" label={text({ sv: "Aktivera kontot igen", en: "Reactivate the account" })} onClick={() => (setFel(null), setDialog("pa"))} />
          )}
        </div>
        <p role="status" className="text-[0.8125rem] text-ink-muted">
          {besked ?? ""}
        </p>
        {/* Steg 7: testkundens läge och undantaget hör till kontot (docs/crm/TESTLAGE.md § 2.3). */}
        <Testlagesrad id={id} namn={namn} />
      </div>
      <Bekraftelse
        oppen={dialog !== null}
        titel={dialog === "pa" ? text({ sv: `Aktivera ${namn} igen`, en: `Reactivate ${namn}` }) : text({ sv: `Stäng av ${namn}`, en: `Suspend ${namn}` })}
        poster={[{ id, namn, under: rad.slug }]}
        kanBekrafta={dialog === "pa" || orsak.trim().length > 0}
        tillagg={
          <>
            {dialog === "av" ? (
              <TextInput
                label={text({ sv: "Orsak, hamnar i händelseloggen", en: "Reason, goes into the event log" })}
                value={orsak}
                onChange={(v) => setOrsak(v.slice(0, 500))}
                placeholder={text({ sv: "Provperioden gick ut utan avtal.", en: "The trial ended without a contract." })}
                isRequired
                width="100%"
              />
            ) : null}
            {fel ? <Banner status="error" container="card" title={text({ sv: "Det gick inte", en: "That did not work" })} description={fel} /> : null}
          </>
        }
        forklaring={
          dialog === "pa"
            ? text({ sv: "Nycklarna godtas igen och alla agenter, arbetsytan, portalen och den publika chatten öppnas.", en: "The keys are accepted again and all agents, the workspace, the portal and the public chat open." })
            : text({
                sv: "Avstängningen låser ute alla tre agenterna, den inloggade arbetsytan, portalen och den publika chatten i samma ögonblick. Ingenting raderas: data och inställningar står orörda, och en återaktivering öppnar allt igen.",
                en: "Suspension locks out all three agents, the signed-in workspace, the portal and the public chat at once. Nothing is deleted: data and settings stay untouched, and reactivating opens everything again."
              })
        }
        handling={dialog === "pa" ? text({ sv: "Aktivera kontot", en: "Reactivate the account" }) : text({ sv: `Stäng av ${namn}`, en: `Suspend ${namn}` })}
        farlig={dialog === "av"}
        upptagen={arbetar}
        bekrafta={() => void skriv(dialog === "pa")}
        stang={() => setDialog(null)}
      />
    </Panelkort>
  );
}

/**
 * Flytta en testkund till ett riktigt konto (AD-050): torrkörning först, och skrivningen
 * blir möjlig först när rapporten visats. Ett byte av mål nollställer rapporten.
 */
function Konvertera({ fran, mal, kalla }: Readonly<{ fran: string; mal: { slug: string; name: string }[]; kalla: Adminkundkalla }>) {
  const { text, locale } = useLocale();
  const tal = useTal();
  const [till, setTill] = useState(mal[0]?.slug ?? "");
  const [rapport, setRapport] = useState<KonverteraRapport | null>(null);
  const [fel, setFel] = useState<string | null>(null);
  const [kor, setKor] = useState<"torr" | "skarp" | null>(null);
  const [bekraftar, setBekraftar] = useState(false);
  const valt = mal.find((m) => m.slug === till);

  async function kora(apply: boolean) {
    if (!till || kor !== null) return;
    setKor(apply ? "skarp" : "torr");
    setFel(null);
    const svar = await kalla.konvertera({ fran, till, apply }).catch(() => ({ error: text(ADMIN.sparandetNaddeInteFram), rapport: undefined }));
    setKor(null);
    if (svar.error) {
      setFel(svar.error);
      return;
    }
    setRapport(svar.rapport ?? null);
    setBekraftar(false);
  }

  const rad = (rubrik: Localized, par: { fran: number; till: number } | undefined) =>
    par ? (
      <li>
        {text({
          sv: `${text(rubrik)}: ${tal(par.till)} i målet raderas, ${tal(par.fran)} kopieras.`,
          en: `${text(rubrik)}: ${tal(par.till)} in the target are deleted, ${tal(par.fran)} are copied.`
        })}
      </li>
    ) : null;

  return (
    <Panelkort
      id="kund-konvertera"
      titel={a("flyttaTillRiktigt", locale)}
      fot={text({ sv: "Kunskapsbasen, röstdokumenten, fackreglerna och agentens inställningar kopieras. Ärenden, mejl och körningar kopieras aldrig.", en: "The knowledge base, voice documents, category rules and agent settings are copied. Tickets, email and runs are never copied." })}
    >
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-end gap-3">
          <div className="w-full max-w-md">
            <Selector
              label={a("malkonto", locale)}
              value={till || undefined}
              onChange={(v) => {
                setTill(v ?? "");
                setRapport(null);
                setFel(null);
              }}
              options={mal.map((m) => ({ value: m.slug, label: `${m.name} (${m.slug})` }))}
              placeholder={mal.length === 0 ? a("ingaRiktigaKonton", locale) : text({ sv: "Välj konto", en: "Choose account" })}
              isDisabled={mal.length === 0}
              width="100%"
            />
          </div>
          <Button variant="secondary" label={a("visaVadSomFlyttas", locale)} isLoading={kor === "torr"} isDisabled={!till || kor !== null} onClick={() => void kora(false)} />
          {rapport && !rapport.apply ? (
            <Button variant="secondary" className="crm-farlig" label={text({ sv: `Skriv över ${valt?.name ?? till}`, en: `Overwrite ${valt?.name ?? till}` })} isDisabled={kor !== null} onClick={() => setBekraftar(true)} />
          ) : null}
        </div>
        {fel ? <Banner status="error" container="card" title={text({ sv: "Det gick inte", en: "That did not work" })} description={fel} /> : null}
        <div role="status">
          {rapport ? (
            <div className="crm-kallkort flex flex-col gap-2 rounded-[16px] p-4">
              <p className="flex items-center gap-2 text-[0.875rem] font-semibold text-ink">
                <Icon icon={FileText} size="sm" color="secondary" />
                {rapport.apply ? text({ sv: "Skrivet", en: "Written" }) : text({ sv: "Torrkörning, inget skrevs", en: "Dry run, nothing was written" })}
              </p>
              {rapport.meddelande ? <p className="text-[0.875rem] text-ink2">{rapport.meddelande}</p> : null}
              <ul className="flex flex-col gap-0.5 text-[0.8125rem] text-ink-muted">
                {rad({ sv: "Kunskapsbas", en: "Knowledge base" }, rapport.kunskapsbas)}
                {rad({ sv: "Röstdokument", en: "Voice documents" }, rapport.rostdokument)}
                {rad({ sv: "Fackregler", en: "Category rules" }, rapport.fackregler)}
              </ul>
            </div>
          ) : null}
        </div>
      </div>
      <Bekraftelse
        oppen={bekraftar}
        titel={text({ sv: `Skriv över ${valt?.name ?? till}`, en: `Overwrite ${valt?.name ?? till}` })}
        poster={[{ id: till, namn: valt?.name ?? till, under: till }]}
        forklaring={text({
          sv: `Målets kunskapsbas, röstdokument, fackregler och agentinställningar ersätts med testytans (${fran}). Det som står i målet i dag raderas. Ärenden, mejl och körningar rörs inte.`,
          en: `The target's knowledge base, voice documents, category rules and agent settings are replaced with the test workspace's (${fran}). What is in the target today is deleted. Tickets, email and runs are not touched.`
        })}
        handling={text({ sv: "Skriv över", en: "Overwrite" })}
        farlig
        upptagen={kor === "skarp"}
        bekrafta={() => void kora(true)}
        stang={() => setBekraftar(false)}
      />
    </Panelkort>
  );
}
