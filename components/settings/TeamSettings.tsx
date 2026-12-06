"use client";

import { useEffect, useState, useTransition } from "react";
import { Rad, Radlista } from "@/components/ui";
import { inviteMember, listTeam, revokeInvite, type TeamMember } from "@/lib/actions/team";
import { useLocale, type Localized } from "@/lib/i18n";

const ord = (s: string): Localized => ({ sv: s, en: s });

/**
 * Teamvyn. Ersätter fyra hårdkodade strängar med den faktiska arbetsytan.
 *
 * Ledger, inte kort: en rad per person, hairline mellan. Operate mode — det
 * här är en arbetsyta, och täthet slår uttryck (DESIGN.md).
 *
 * Inbjudna och medlemmar står i SAMMA lista med olika status i stället för i
 * två sektioner. Frågan användaren har är "vem har åtkomst", inte "vilka
 * tabeller finns" — och en skickad inbjudan som ligger i en egen sektion
 * längre ned är precis en inbjudan som skickas två gånger.
 */
export function TeamSettings() {
  const { text } = useLocale();
  const [members, setMembers] = useState<TeamMember[] | null>(null);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("saljare");
  const [error, setError] = useState<Localized | null>(null);
  const [message, setMessage] = useState<Localized | null>(null);
  const [isPending, startTransition] = useTransition();

  async function reload() {
    // listTeam kan kasta (nätverk, session). Utan fångsten förblev members
    // null och sidan stod i skelettet för alltid, utan ett ord om varför.
    try {
      setMembers(await listTeam());
    } catch (orsak) {
      setMembers([]);
      setError(
        orsak instanceof Error
          ? ord(orsak.message)
          : { sv: "Kunde inte hämta teamet.", en: "Could not load the team." }
      );
    }
  }

  useEffect(() => {
    void reload();
  }, []);

  function handleInvite(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    startTransition(async () => {
      const result = await inviteMember(email, role);
      if (!result.success) {
        setError(
          result.error
            ? ord(result.error)
            : { sv: "Inbjudan gick inte att skapa.", en: "The invite could not be created." }
        );
        return;
      }
      setMessage(result.message ? ord(result.message) : { sv: "Inbjudan skapad.", en: "Invite created." });
      setEmail("");
      await reload();
    });
  }

  function handleRevoke(inviteId: string) {
    setError(null);
    setMessage(null);
    startTransition(async () => {
      const result = await revokeInvite(inviteId);
      if (!result.success) {
        setError(
          result.error
            ? ord(result.error)
            : { sv: "Inbjudan gick inte att ta bort.", en: "The invite could not be removed." }
        );
        return;
      }
      await reload();
    });
  }

  return (
    <div className="grid gap-8">
      <div>
        <h3 className="kicker text-mineral">{text({ sv: "Teamet", en: "Team" })}</h3>

        {members === null ? (
          // Skelettrader, inte en spinnare mitt i innehållet: raderna hoppar
          // inte när datan landar.
          <div className="mt-5 grid gap-px">
            {[0, 1, 2].map((row) => (
              <div key={row} className="h-12 animate-pulse border-t border-ink/15 bg-ink/[0.03]" />
            ))}
          </div>
        ) : members.length === 0 ? (
          <p className="mt-5 border-t border-ink/15 pt-5 text-[15px] text-mineral">
            {text({ sv: "Du är ensam i arbetsytan.", en: "You are the only one in the workspace." })}
          </p>
        ) : (
          <Radlista ariaLabel={text({ sv: "Personer med åtkomst", en: "People with access" })} className="mt-5">
            {/* Fast schema: namn/e-post | roll | åtgärd. Åtgärdsspalten har fast
                bredd så att "Ta bort" står på samma plats på varje rad — och
                lämnar ett tomt fält på rader utan åtgärd i stället för att
                rollen glider ut i kanten. */}
            {members.map((member) => (
              <Rad
                key={member.id}
                className="grid grid-cols-[minmax(0,1fr)_auto_4.5rem] items-baseline gap-x-6"
              >
                <span className="min-w-0 break-words text-[15px]">{member.label}</span>
                <span className="kicker justify-self-end text-mineral">
                  {member.role === "owner"
                    ? text({ sv: "Ägare", en: "Owner" })
                    : member.role === "viewer"
                      ? text({ sv: "Läsare", en: "Read only" })
                      : member.role === "saljare"
                        ? text({ sv: "Säljare", en: "Sales" })
                        : text({ sv: "Admin", en: "Admin" })}
                  {member.status === "invited" ? text({ sv: " · inbjuden", en: " · invited" }) : null}
                </span>
                {member.status === "invited" ? (
                  <button
                    type="button"
                    disabled={isPending}
                    onClick={() => handleRevoke(member.id)}
                    className="justify-self-end text-[13px] text-mineral underline underline-offset-4 transition hover:text-danger disabled:opacity-60"
                  >
                    {text({ sv: "Ta bort", en: "Remove" })}
                  </button>
                ) : (
                  <span aria-hidden />
                )}
              </Rad>
            ))}
          </Radlista>
        )}
      </div>

      <form onSubmit={handleInvite} className="border-t border-ink/15 pt-6">
        <h3 className="kicker text-mineral">{text({ sv: "Bjud in", en: "Invite" })}</h3>

        <div className="mt-5 flex min-w-0 flex-wrap items-end gap-4">
          {/* basis-full under sm: `flex-1 min-w-0` kan krympa till noll i stället
              för att tvinga fram en radbrytning, och vid 320px lämnade Roll +
              knappen ~30px åt adressfältet. Etiketten bröts till "E-/POST" och
              fältet gick inte att skriva i. Uppmätt i pixlar, inte antaget. */}
          <label className="grid min-w-0 basis-full gap-2 text-[15px] sm:flex-1 sm:basis-0">
            <span className="kicker text-mineral">{text({ sv: "E-post", en: "Email" })}</span>
            <input
              type="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder={text({ sv: "kollega@bolag.se", en: "colleague@company.com" })}
              className="h-12 w-full min-w-0 border border-ink/15 bg-paper2/70 px-4 outline-none focus:border-ochre"
            />
          </label>

          <label className="grid gap-2 text-[15px]">
            <span className="kicker text-mineral">{text({ sv: "Roll", en: "Role" })}</span>
            <select
              value={role}
              onChange={(event) => setRole(event.target.value)}
              className="h-12 border border-ink/15 bg-paper2/70 px-4 outline-none focus:border-ochre"
            >
              {/* Rolltabellen (planen P11): ingen bjuds in som ägare. Insynen
                  väljs i inställningarnas Team; här får säljaren och läsaren
                  standardinsynen. Spärren är serverside. */}
              <option value="saljare">{text({ sv: "Säljare", en: "Sales" })}</option>
              <option value="admin">{text({ sv: "Admin", en: "Admin" })}</option>
              <option value="viewer">{text({ sv: "Läsare", en: "Read only" })}</option>
            </select>
          </label>

          <button
            type="submit"
            disabled={isPending}
            className="h-12 bg-ink px-5 font-mono text-[13px] uppercase tracking-[0.18em] text-paper transition-colors duration-500 hover:bg-ochre hover:text-ink disabled:opacity-60"
          >
            {isPending ? text({ sv: "Sparar...", en: "Saving..." }) : text({ sv: "Bjud in", en: "Invite" })}
          </button>
        </div>

        {error ? (
          <p role="alert" className="mt-5 break-words text-[14px] text-danger">
            {text(error)}
          </p>
        ) : null}
        {message ? (
          <p role="status" className="mt-5 break-words text-[14px] text-moss">
            {text(message)}
          </p>
        ) : null}
      </form>
    </div>
  );
}
