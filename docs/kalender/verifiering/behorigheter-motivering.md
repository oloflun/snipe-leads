# Scope justification (Google OAuth verification and Microsoft consent)

Plan 2026-12-04, part F0 step 13. Written against what the code in
`snajp-support/app/kalender/` does on 2026-12-05. If the code changes, this text
changes in the same commit. Paste-ready for Google's "Scope justification" field.

## What the feature does for the user

Snajp is a sales and customer-service assistant for small and mid-sized companies.
One of its agents, Iris, books meetings with business leads by email. When a lead
wants to meet, Iris proposes times; when a time is confirmed and a person at the
customer has approved the confirmation email, the meeting must exist in the host's
calendar with a video link and an invitation to the lead.

A user connects **their own** calendar under Settings › Calendar. Before being sent
to Google or Microsoft, the user sees in plain language what Snajp will read and
create, with a link to the privacy policy. The connection can be removed at any
time (Settings › Calendar › Disconnect), which deletes the stored tokens and, at
Google, revokes them.

## Google

### `https://www.googleapis.com/auth/calendar.freebusy`

- **Why:** Iris must not propose a meeting time when the host is already busy.
- **Exact call:** `POST https://www.googleapis.com/calendar/v3/freeBusy` with
  `items: [{"id": "primary"}]` and the next 21 days as `timeMin`/`timeMax`, when Iris
  drafts time suggestions for a lead's reply.
- **What we keep:** nothing. The busy intervals are used in memory to skip clashing
  candidate times and are discarded. They are never sent to a language model; the
  times are chosen by deterministic code.
- **Why nothing narrower works:** this is the narrowest scope that exposes
  availability. Reading events (`calendar.readonly`, `calendar.events.readonly`)
  would expose subjects, attendees and descriptions of the user's other meetings,
  which we do not want and do not need.

### `https://www.googleapis.com/auth/calendar.events.owned`

- **Why:** when a meeting is confirmed, Snajp creates it in the host's own calendar
  with a Google Meet link and the lead as attendee, so that the invitation comes
  from the host's calendar. Snajp then reads back that one event to see whether the
  lead accepted or declined, or whether the host moved or deleted it, and it can
  move or cancel the event when the lead asks to reschedule or cancel by email.
- **Exact calls** (only on events Snajp created, identified by an event id derived
  from Snajp's meeting id):
  - `POST /calendar/v3/calendars/primary/events?conferenceDataVersion=1&sendUpdates=all`
    (create, with `conferenceData.createRequest` for Meet),
  - `GET /calendar/v3/calendars/primary/events/{id}?fields=id,status,start,end,attendees(email,responseStatus),hangoutLink`
    (every 15 minutes while the meeting is active),
  - `PATCH .../events/{id}?sendUpdates=all` (move), `DELETE .../events/{id}?sendUpdates=all` (cancel),
  - once at connection: `GET /calendar/v3/calendars/primary/events?maxResults=1&fields=summary`,
    which returns only the primary calendar's own name (the account address), no events.
- **Why nothing narrower works:** `calendar.events.owned` limits access to calendars
  the user owns, which is narrower than `calendar.events` (all calendars the user can
  access) and `calendar` (full calendar management). There is no create-only scope,
  and reading back the response status of our own event needs the same scope.

### Limited Use

Data received from Google APIs is used only to provide the calendar feature in
Snajp's user-facing product, is not transferred to others except as necessary to
provide that feature (Google itself), is not used for advertising, is not sold, is
not used to train models, and is not read by humans except with the user's consent,
for security, or to comply with law. Snajp's privacy policy says this in its
calendar section (`/integritetspolicy#kalender`).

## Microsoft

### `Calendars.ReadWrite` (delegated)

- **Why:** same feature as above: read when the user is busy, and create, move,
  cancel and read back the meetings Snajp books.
- **Exact calls:**
  - `GET /me/calendarView?startDateTime=…&endDateTime=…&$select=start,end,showAs,isCancelled`
    (busy times; subject, location, attendees and body are never requested),
  - `POST /me/events` with `isOnlineMeeting: true`, `onlineMeetingProvider:
    "teamsForBusiness"`, the lead as attendee and a `transactionId` derived from
    Snajp's meeting id,
  - `GET /me/events/{id}?$select=start,end,isCancelled,attendees,onlineMeeting`
    (only events Snajp created),
  - `PATCH /me/events/{id}` (move), `POST /me/events/{id}/cancel` (cancel),
  - once at connection: `GET /me/calendar?$select=owner` (the account address).
- **Why nothing narrower works:** `Calendars.ReadBasic` can read availability but
  cannot create events; there is no create-only calendar permission in Microsoft
  Graph. We do not request `Calendars.ReadWrite.Shared`, `Mail.*`, `User.Read.All` or
  any application permission.

### `offline_access`

- **Why:** the calendar is used when a lead replies, which can be days after the user
  last signed in. Without a refresh token the connection would stop working within
  an hour. Microsoft rotates the refresh token on every refresh; Snajp stores the new
  one in the same database update as the access token, under a lock.

## Storage and security (both providers)

- Tokens are encrypted at rest (Fernet, `INTEGRATION_NYCKEL`) and never logged; a test
  fails if a token value appears in a log line or an API response.
- The OAuth flow uses PKCE (S256) and a signed, ten-minute, single-use `state` bound to
  the customer workspace and the user. The client secret exists only in the backend.
- Development mirrors production data and never connects a real calendar.
