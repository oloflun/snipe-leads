"use server";

import { revalidatePath } from "next/cache";
import { far, rollUr } from "@/lib/auth/roller";
import type { Roll, Teaminsyn } from "@/lib/crm/konto";
import { sqlAsUser, withUser } from "@/lib/db";
import { nyInbjudningstoken, skickaInbjudan, type Inbjudningsroll } from "@/lib/inbjudan";
import { glomInsyn } from "@/lib/snajp/tenant";
import { aktivVy } from "@/lib/vy";
import { getWorkspaceContext } from "@/lib/workspace";

export type TeamActionResult = {
  success: boolean;
  error?: string;
  message?: string;
  /** Felets kod bredvid meningen, för den som vill skilja fallen åt. */
  kod?: string;
};

export type TeamMember = {
  id: string;
  /**
   * För en medlem är det `profiles.full_name`, för en inbjudan adressen.
   * `profiles` har ingen e-postkolumn — adressen bor i `auth.users` och läses
   * inte hit, eftersom teamlistan inte är ett skäl att kopiera identiteter ut
   * ur auth-schemat. Medlemmens insyn läses därför på id
   * (`medlemmarnas_insyn()`, migration 196), inte på adress.
   */
  label: string;
  role: string;
  status: "member" | "invited";
  /** Säljarens och läsarens insyn; null när ingen rad finns (standardinsynen). */
  insyn?: Teaminsyn | null;
  /** Raden är den som tittar. */
  sjalv?: boolean;
  /**
   * En inbjudan som inte går att lösa in: `utgangen` efter 14 dagar
   * (migration 196, punkt 8), `utan_token` från före länkens token
   * (granskningen S3). Båda skickas igen med `skickaInbjudanIgen`.
   */
  inbjudan?: "utgangen" | "utan_token" | null;
};

/**
 * Rollerna som går att bjuda in och byta till (planen P11). Lagrade värden:
 * `admin`, `saljare` och `viewer` (läsaren). Ingen bjuds in som ägare, och
 * databasen säger samma sak (policyn `workspace_team_write_invites`).
 */
const ROLES = ["admin", "saljare", "viewer"] as const;
type Role = (typeof ROLES)[number];

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const harInsyn = (roll: string) => roll === "saljare" || roll === "viewer";

/** Insynen ur klienten, strikt: något annat än formen ger null, och null sparas aldrig som allt. */
function insynUr(varde: unknown): Teaminsyn | null {
  if (!varde || typeof varde !== "object") return null;
  const v = varde as Record<string, unknown>;
  let produkter: string[] | null;
  if (v.produkter === null) produkter = null;
  else if (Array.isArray(v.produkter) && v.produkter.length <= 200 && v.produkter.every((p) => typeof p === "string" && UUID.test(p))) {
    produkter = [...new Set(v.produkter as string[])];
  } else return null;
  if (typeof v.tilldelade !== "boolean" || typeof v.korIris !== "boolean") return null;
  return { produkter, tilldelade: v.tilldelade, korIris: v.korIris };
}

const NEKAD_INBJUDAN = "Bara arbetsytans ägare och admin kan bjuda in nya medlemmar.";
const NEKAD_BORTTAG = "Bara arbetsytans ägare och admin kan ta bort inbjudningar.";
const NEKAD_ANDRING = "Bara arbetsytans ägare och admin kan ändra roller och insyn.";
const TOM_INSYN = "Välj minst en produkt, eller alla produkter.";

/** Inbjudningsmejl per arbetsyta och dygn (granskningen S3). Prövas i databasen. */
const INBJUDNINGSTAK = 20;
const OVER_TAKET = `Arbetsytan har skickat ${INBJUDNINGSTAK} inbjudningar det senaste dygnet. Försök igen i morgon.`;

/** Teamet hanteras av ägare och admin (rolltabellens `team`). Databasen prövar samma sak. */
function hanterarTeam(context: { profile: { role?: string | null } }): boolean {
  // En saknad roll är en läsare (granskningen S9); det äldre `member` är admin i tabellen.
  return far(rollUr(context.profile.role), "team");
}

/**
 * `workspace_invites` har haft tabell och läspolicy sedan 006. Triggern
 * `on_auth_user_created` läser tabellen och lägger användaren i rätt workspace
 * oavsett inloggningssätt, så en rad här är allt som krävs för att en
 * inbjudan ska fungera.
 *
 * Ägare och admin bjuder in (planen P11, migration 196 ersätter 032:s
 * ägarpolicy). Kontrollen nedan står kvar bredvid policyn: den ger ett
 * begripligt besked i stället för ett nakent policyavslag. En säljares och
 * läsares insyn sparas i samma sats som inbjudan, så att en inbjudan aldrig
 * finns utan den insyn den gavs. Mejlet skickas efter att inbjudan sparats,
 * och kvittot säger om det gick.
 */
export async function inviteMember(email: string, role: string, insyn?: Teaminsyn): Promise<TeamActionResult> {
  const normalized = email.trim().toLowerCase();
  if (!normalized.includes("@")) {
    return { success: false, error: "Skriv en giltig e-postadress.", kod: "ogiltig_adress" };
  }
  if (!ROLES.includes(role as Role)) {
    return { success: false, error: "Okänd roll.", kod: "okand_roll" };
  }
  const giltigInsyn = harInsyn(role) ? (insyn === undefined ? null : insynUr(insyn)) : null;
  if (harInsyn(role) && insyn !== undefined && !giltigInsyn) {
    return { success: false, error: "Kunde inte spara.", kod: "ogiltig_insyn" };
  }
  if (giltigInsyn?.produkter && giltigInsyn.produkter.length === 0) {
    return { success: false, error: TOM_INSYN, kod: "tom_insyn" };
  }

  const context = await getWorkspaceContext();
  if (!context) {
    return { success: false, error: "Du måste vara inloggad.", kod: "ej_inloggad" };
  }

  // Demo OCH kundbesök: arbetsytan bakom vyn är fortfarande adminens EGEN
  // (samma fälla som affärskontexten/betalsätt/plan hade). Utan den här
  // spärren bjuder "bjud in" under ett kundbesök in någon till SNAJPS eget
  // team, inte kundens.
  if ((await aktivVy()).vy !== "admin") {
    return { success: false, error: "Går inte att bjuda in i demo- eller kundvy.", kod: "kundbesok" };
  }

  // Ägare och admin. Utan den här raden hade varje säljare kunnat ge sig själv
  // en andra ingång som överlever att det egna kontot stängs av.
  if (!hanterarTeam(context)) {
    return { success: false, error: NEKAD_INBJUDAN, kod: "roll_saknar_ratt" };
  }

  // Taket före inbjudan: en inbjudan vars mejl inte går kan inte lösas in
  // (länken bär token). Databasen räknar per arbetsyta och dygn.
  const tak = await sqlAsUser<{ ok: boolean }>(
    context.user.id,
    "select public.rakna_inbjudningsmejl($1::int) as ok",
    [INBJUDNINGSTAK]
  );
  if (tak[0]?.ok === false) {
    return { success: false, error: OVER_TAKET, kod: "tak" };
  }

  // Token står bara i mejlets länk; databasen får hashen (granskningen S3).
  const { token, hash } = nyInbjudningstoken();
  const sparadInsyn = harInsyn(role) ? (giltigInsyn ?? { produkter: null, tilldelade: false, korIris: false }) : null;
  try {
    if (sparadInsyn) {
      // En sats: inbjudan och insynen, eller ingenting.
      await sqlAsUser(
        context.user.id,
        `with inbjudan as (
           insert into public.workspace_invites (email, workspace_id, role, invited_by, token_hash)
           values ($1, $2, $3, $4, $8)
           returning email, workspace_id
         )
         insert into public.medlemsinsyn (workspace_id, email, produkter, bara_tilldelade, far_kora_iris, updated_by, updated_at)
         select workspace_id, email, $5::uuid[], $6, $7, $4, now() from inbjudan
         on conflict (workspace_id, email) where email is not null do update
            set produkter = excluded.produkter, bara_tilldelade = excluded.bara_tilldelade,
                far_kora_iris = excluded.far_kora_iris, updated_by = excluded.updated_by, updated_at = now()`,
        [
          normalized,
          context.workspace.id,
          role,
          context.user.id,
          sparadInsyn.produkter,
          sparadInsyn.tilldelade,
          role === "saljare" && sparadInsyn.korIris,
          hash
        ]
      );
    } else {
      await sqlAsUser(
        context.user.id,
        `insert into public.workspace_invites (email, workspace_id, role, invited_by, token_hash)
         values ($1, $2, $3, $4, $5)`,
        [normalized, context.workspace.id, role, context.user.id, hash]
      );
    }
  } catch (error) {
    // Det delvis unika indexet workspace_invites_open_key tillåter en obrukad
    // inbjudan per adress och workspace. En kollision är alltså inte ett fel
    // utan ett tillstånd användaren ska få veta om.
    if ((error as { code?: string }).code === "23505") {
      return { success: false, error: `${normalized} har redan en inbjudan som väntar.`, kod: "finns_redan" };
    }
    return { success: false, error: (error as Error).message, kod: "databasfel" };
  }

  return mejlaInbjudan(context, normalized, role as Inbjudningsroll, token);
}

type Teamkontext = NonNullable<Awaited<ReturnType<typeof getWorkspaceContext>>>;

/** Mejlet med länken, efter att inbjudan sparats; kvittot säger om det gick. */
async function mejlaInbjudan(context: Teamkontext, adress: string, roll: Inbjudningsroll, token: string): Promise<TeamActionResult> {
  const { appBasUrl, harMailvag, skickaTransaktionsmail } = await import("@/lib/mail");
  const utfall = await skickaInbjudan(
    adress,
    {
      arbetsyta: context.workspace.name ?? "",
      inbjudare: (context.profile as { full_name?: string | null }).full_name ?? null,
      roll,
      bas: appBasUrl(),
      token
    },
    harMailvag() ? skickaTransaktionsmail : null
  );

  glomInsyn();
  revalidatePath("/settings/team");
  return utfall === "skickad"
    ? { success: true, message: `${adress} är inbjuden och har fått ett mejl med länken.`, kod: "mejlad" }
    : {
        success: true,
        // Länken bär token och finns bara i mejlet: utan mejlet går inbjudan inte att lösa in.
        message: `${adress} är inbjuden, men mejlet gick inte iväg. Ta bort inbjudan och bjud in igen.`,
        kod: utfall
      };
}

/** Inbjudans roll som den kan sparas igen: det äldre `member` är admin i rolltabellen. */
function inbjudningsroll(roll: string | null): Inbjudningsroll {
  if (roll === "admin" || roll === "saljare" || roll === "viewer") return roll;
  return roll === "member" ? "admin" : "viewer";
}

/**
 * Skickar en inbjudan igen med en ny länk: när den gamla gått ut (14 dagar,
 * migration 196 punkt 8) eller skickades före länkens token och inte går att
 * lösa in (granskningen S3). Den gamla raden tas bort och en ny skapas med ny
 * token, samma adress och roll; insynen står på adressen och följer med.
 * Samma grindar och samma tak som `inviteMember`.
 */
export async function skickaInbjudanIgen(inviteId: string): Promise<TeamActionResult> {
  if (!UUID.test(inviteId)) {
    return { success: false, error: "Inbjudan finns inte.", kod: "finns_inte" };
  }
  const context = await getWorkspaceContext();
  if (!context) {
    return { success: false, error: "Du måste vara inloggad.", kod: "ej_inloggad" };
  }
  if ((await aktivVy()).vy !== "admin") {
    return { success: false, error: "Går inte att bjuda in i demo- eller kundvy.", kod: "kundbesok" };
  }
  if (!hanterarTeam(context)) {
    return { success: false, error: NEKAD_INBJUDAN, kod: "roll_saknar_ratt" };
  }
  const tak = await sqlAsUser<{ ok: boolean }>(
    context.user.id,
    "select public.rakna_inbjudningsmejl($1::int) as ok",
    [INBJUDNINGSTAK]
  );
  if (tak[0]?.ok === false) {
    return { success: false, error: OVER_TAKET, kod: "tak" };
  }

  const { token, hash } = nyInbjudningstoken();
  let rad: { email: string; role: string | null } | undefined;
  try {
    rad = (
      await sqlAsUser<{ email: string; role: string | null }>(
        context.user.id,
        `delete from public.workspace_invites
          where id = $1 and workspace_id = $2 and accepted_at is null
          returning email, role`,
        [inviteId, context.workspace.id]
      )
    )[0];
    if (!rad) return { success: false, error: "Inbjudan finns inte.", kod: "finns_inte" };
    await sqlAsUser(
      context.user.id,
      `insert into public.workspace_invites (email, workspace_id, role, invited_by, token_hash)
       values ($1, $2, $3, $4, $5)`,
      [rad.email.toLowerCase(), context.workspace.id, inbjudningsroll(rad.role), context.user.id, hash]
    );
  } catch (error) {
    return { success: false, error: (error as Error).message, kod: "databasfel" };
  }
  return mejlaInbjudan(context, rad.email.toLowerCase(), inbjudningsroll(rad.role), token);
}

type Rad = {
  id: string;
  label: string;
  role: string;
  status: "member" | "invited";
  inbjudan?: "utgangen" | "utan_token" | null;
  produkter?: string[] | null;
  bara_tilldelade?: boolean | null;
  far_kora_iris?: boolean | null;
};

const saknas = (error: unknown, ...koder: string[]) => koder.includes((error as { code?: string }).code ?? "");

function radensInsyn(rad: { produkter?: string[] | null; bara_tilldelade?: boolean | null; far_kora_iris?: boolean | null } | undefined): Teaminsyn | null {
  if (!rad || rad.bara_tilldelade == null) return null;
  return {
    produkter: Array.isArray(rad.produkter) ? rad.produkter.map(String) : null,
    tilldelade: rad.bara_tilldelade === true,
    korIris: rad.far_kora_iris === true
  };
}

/**
 * Medlemmar plus obrukade inbjudningar, i en lista, med säljarens och
 * läsarens insyn.
 *
 * Två källor eftersom det är två tillstånd: en rad i `profiles` är någon som
 * varit här, en rad i `workspace_invites` är någon som förväntas. Att visa
 * bara det första hade gjort en skickad inbjudan osynlig, vilket är precis när
 * någon skickar den en gång till.
 */
export async function listTeam(): Promise<TeamMember[]> {
  const context = await getWorkspaceContext();
  if (!context) {
    return [];
  }

  // Samma fälla: en lista härifrån under ett kundbesök vore SNAJPS eget team
  // visat som om det tillhörde kunden.
  if ((await aktivVy()).vy !== "admin") {
    return [];
  }

  // Teamet är ägarens och adminens (rolltabellens `team`, granskningen S7):
  // en säljare eller läsare ser inte kollegornas roller eller väntande
  // inbjudningars adresser. Ansvarig väljs ur medlemsvägen, som bara bär namn.
  if (!hanterarTeam(context)) {
    return [];
  }

  // Två frågor blev en union: samma två tillstånd, ett tur och retur, och
  // ordningen (medlemmar först) blir databasens jobb i stället för en
  // konkatenering som råkar hamna rätt. Inbjudans insyn står på adressen.
  let rows: Rad[];
  try {
    rows = await sqlAsUser<Rad>(
      context.user.id,
      `select id, coalesce(nullif(full_name, ''), 'Namnlös medlem') as label,
              coalesce(role, 'viewer') as role, 'member' as status, 0 as sort,
              null::text[] as produkter, null::boolean as bara_tilldelade, null::boolean as far_kora_iris,
              null::text as inbjudan
         from public.profiles where workspace_id = $1
       union all
       select w.id, w.email as label, coalesce(w.role, 'viewer') as role, 'invited' as status, 1 as sort,
              i.produkter::text[], i.bara_tilldelade, i.far_kora_iris,
              case when w.token_hash is null then 'utan_token'
                   when w.created_at <= now() - interval '14 days' then 'utgangen' end as inbjudan
         from public.workspace_invites w
         left join public.medlemsinsyn i on i.workspace_id = w.workspace_id and i.email = lower(w.email)
        where w.workspace_id = $1 and w.accepted_at is null
       order by sort, label`,
      [context.workspace.id]
    );
  } catch (error) {
    // Migration 196 inte körd: listan som förut, utan insyn.
    if (!saknas(error, "42P01")) throw error;
    rows = await sqlAsUser<Rad>(
      context.user.id,
      `select id, coalesce(nullif(full_name, ''), 'Namnlös medlem') as label,
              coalesce(role, 'viewer') as role, 'member' as status, 0 as sort
         from public.profiles where workspace_id = $1
       union all
       select id, email as label, coalesce(role, 'viewer') as role, 'invited' as status, 1 as sort
         from public.workspace_invites
        where workspace_id = $1 and accepted_at is null
       order by sort, label`,
      [context.workspace.id]
    );
  }

  // Medlemmarnas insyn, på id. Bara ägare och admin får den; för andra är den tom.
  const medlemsinsyn = new Map<string, Teaminsyn>();
  if (hanterarTeam(context)) {
    try {
      const insyn = await sqlAsUser<{ medlem: string; produkter: string[] | null; bara_tilldelade: boolean; far_kora_iris: boolean }>(
        context.user.id,
        `select medlem::text as medlem, produkter::text[] as produkter, bara_tilldelade, far_kora_iris
           from public.medlemmarnas_insyn()`
      );
      for (const r of insyn) {
        const i = radensInsyn(r);
        if (i) medlemsinsyn.set(r.medlem, i);
      }
    } catch (error) {
      if (!saknas(error, "42883", "42P01")) throw error;
    }
  }

  return rows.map(({ id, label, role, status, inbjudan, ...rest }) => ({
    id,
    label,
    role,
    status,
    inbjudan: status === "invited" ? (inbjudan ?? null) : null,
    insyn: harInsyn(role) ? (status === "member" ? (medlemsinsyn.get(id) ?? null) : radensInsyn(rest)) : null,
    sjalv: status === "member" && id === context.user.id
  }));
}

const ROLLBYTETS_BESKED: Record<string, { error: string; kod: string }> = {
  nekad: { error: NEKAD_ANDRING, kod: "roll_saknar_ratt" },
  finns_inte: { error: "Medlemmen finns inte i arbetsytan.", kod: "finns_inte" },
  agare: { error: "Ägarens roll går inte att byta.", kod: "agare" },
  sig_sjalv: { error: "Du kan inte byta din egen roll.", kod: "sig_sjalv" },
  okand_roll: { error: "Okänd roll.", kod: "okand_roll" },
  ser_allt: { error: "Ägare och admin ser alltid allt.", kod: "ser_allt" }
};

class Avbrott extends Error {
  readonly besked: { error: string; kod: string };
  constructor(besked: { error: string; kod: string }) {
    super(besked.error);
    this.besked = besked;
  }
}

/**
 * Byter roll och insyn på en medlem, eller insynen på en säljares eller
 * läsares inbjudan (planen P11). Rollbytet och insynen går i en transaktion
 * genom databasens funktioner (`satt_medlemsroll`, `satt_medlemsinsyn`), som
 * prövar att anroparen hanterar teamet, att medlemmen är i samma arbetsyta,
 * att ägaren inte byts och att ingen byter sin egen roll. En inbjudans roll
 * byts inte: ta bort den och bjud in igen.
 */
export async function andraMedlem(
  id: string,
  andring: { roll?: Roll; insyn?: Teaminsyn }
): Promise<TeamActionResult> {
  if (!UUID.test(id)) {
    return { success: false, error: "Medlemmen finns inte i arbetsytan.", kod: "finns_inte" };
  }
  if (andring.roll !== undefined && !ROLES.includes(andring.roll as Role)) {
    return { success: false, error: "Okänd roll.", kod: "okand_roll" };
  }
  const insyn = andring.insyn === undefined ? undefined : insynUr(andring.insyn);
  if (insyn === null) {
    return { success: false, error: "Kunde inte spara.", kod: "ogiltig_insyn" };
  }
  if (insyn?.produkter && insyn.produkter.length === 0) {
    return { success: false, error: TOM_INSYN, kod: "tom_insyn" };
  }

  const context = await getWorkspaceContext();
  if (!context) {
    return { success: false, error: "Du måste vara inloggad.", kod: "ej_inloggad" };
  }
  if ((await aktivVy()).vy !== "admin") {
    return { success: false, error: "Går inte att ändra i demo- eller kundvy.", kod: "kundbesok" };
  }
  if (!hanterarTeam(context)) {
    return { success: false, error: NEKAD_ANDRING, kod: "roll_saknar_ratt" };
  }

  try {
    await withUser(context.user.id, async (client) => {
      const medlem = await client.query<{ role: string | null }>(
        "select role from public.profiles where id = $1 and workspace_id = $2",
        [id, context.workspace.id]
      );
      if (medlem.rows.length === 0) {
        // En inbjudan: bara insynen, och bara för en säljare eller läsare.
        const inbjudan = await client.query<{ email: string; role: string | null }>(
          `select email, role from public.workspace_invites
            where id = $1 and workspace_id = $2 and accepted_at is null`,
          [id, context.workspace.id]
        );
        const rad = inbjudan.rows[0];
        if (!rad) throw new Avbrott(ROLLBYTETS_BESKED.finns_inte);
        if (andring.roll !== undefined && andring.roll !== rad.role) {
          throw new Avbrott({ error: "En inbjudans roll går inte att byta. Ta bort inbjudan och bjud in igen.", kod: "inbjudans_roll" });
        }
        if (!insyn) return;
        if (!harInsyn(rad.role ?? "")) throw new Avbrott(ROLLBYTETS_BESKED.ser_allt);
        await client.query(
          `insert into public.medlemsinsyn (workspace_id, email, produkter, bara_tilldelade, far_kora_iris, updated_by, updated_at)
           values ($1, lower($2), $3::uuid[], $4, $5, $6, now())
           on conflict (workspace_id, email) where email is not null do update
              set produkter = excluded.produkter, bara_tilldelade = excluded.bara_tilldelade,
                  far_kora_iris = excluded.far_kora_iris, updated_by = excluded.updated_by, updated_at = now()`,
          [context.workspace.id, rad.email, insyn.produkter, insyn.tilldelade, rad.role === "saljare" && insyn.korIris, context.user.id]
        );
        return;
      }

      let roll = medlem.rows[0].role ?? "viewer";
      if (andring.roll !== undefined && andring.roll !== roll) {
        const svar = await client.query<{ kod: string }>("select public.satt_medlemsroll($1, $2) as kod", [id, andring.roll]);
        const kod = svar.rows[0]?.kod ?? "nekad";
        if (kod !== "ok") throw new Avbrott(ROLLBYTETS_BESKED[kod] ?? ROLLBYTETS_BESKED.nekad);
        roll = andring.roll;
      }
      // En ny säljare eller läsare får alltid en insyn: den valda, annars standardinsynen.
      const nyInsyn = insyn ?? (andring.roll !== undefined && harInsyn(roll) ? { produkter: null, tilldelade: false, korIris: false } : undefined);
      if (nyInsyn && harInsyn(roll)) {
        const svar = await client.query<{ kod: string }>(
          "select public.satt_medlemsinsyn($1, $2::uuid[], $3, $4) as kod",
          [id, nyInsyn.produkter, nyInsyn.tilldelade, roll === "saljare" && nyInsyn.korIris]
        );
        const kod = svar.rows[0]?.kod ?? "nekad";
        if (kod !== "ok") throw new Avbrott(ROLLBYTETS_BESKED[kod] ?? ROLLBYTETS_BESKED.nekad);
      } else if (insyn && !harInsyn(roll)) {
        throw new Avbrott(ROLLBYTETS_BESKED.ser_allt);
      }
    });
  } catch (error) {
    if (error instanceof Avbrott) return { success: false, ...error.besked };
    if (saknas(error, "42883", "42P01")) {
      return { success: false, error: "Kunde inte spara.", kod: "migration_saknas" };
    }
    return { success: false, error: (error as Error).message, kod: "databasfel" };
  }

  glomInsyn();
  revalidatePath("/settings/team");
  return { success: true, message: "Rollen och insynen är sparade.", kod: "ok" };
}

export async function revokeInvite(inviteId: string): Promise<TeamActionResult> {
  const context = await getWorkspaceContext();
  if (!context) {
    return { success: false, error: "Du måste vara inloggad.", kod: "ej_inloggad" };
  }
  if ((await aktivVy()).vy !== "admin") {
    return { success: false, error: "Går inte att ändra i demo- eller kundvy.", kod: "kundbesok" };
  }
  if (!hanterarTeam(context)) {
    return { success: false, error: NEKAD_BORTTAG, kod: "roll_saknar_ratt" };
  }

  // workspace_id och accepted_at står kvar i where-satsen trots att policyn
  // (196) kräver båda. Dubbelt, med flit: villkoret i policyn är grinden,
  // villkoret här är det som gör avsikten läsbar på anropsstället.
  try {
    await sqlAsUser(
      context.user.id,
      `delete from public.workspace_invites
        where id = $1 and workspace_id = $2 and accepted_at is null`,
      [inviteId, context.workspace.id]
    );
  } catch (error) {
    return { success: false, error: (error as Error).message, kod: "databasfel" };
  }

  revalidatePath("/settings/team");
  return { success: true, message: "Inbjudan borttagen.", kod: "ok" };
}
