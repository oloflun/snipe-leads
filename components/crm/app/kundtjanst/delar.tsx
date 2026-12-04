"use client";

import { CheckCircle2 } from "lucide-react";
import { Badge } from "@astryxdesign/core/Badge";
import { Icon } from "@astryxdesign/core/Icon";
import { Prick } from "@/components/crm/app/kit";
import { CrmFel } from "@/lib/crm/api";
import { statusFor, type StatusTon } from "@/lib/crm/arenden";
import { irisAnrop } from "@/lib/crm/iris/anrop";
import { useLocale, type Localized } from "@/lib/i18n";

/** Proxyn svarar `offline` när backenden inte nås (SU-041): en mening kunden förstår. */
const OFFLINE: Localized = { sv: "Tjänsten är inte tillgänglig just nu. Försök igen om en stund.", en: "The service is not available right now. Try again in a moment." };

/**
 * Kundtjänstens anrop mot inkorgen och utkasten (steg 5.7), genom proxyn
 * (`/api/snajp-support/...`), som `irisAnrop`. Ett 503 utan egen text är
 * proxyns `offline`: det sägs som i dagens inkorg (SU-041).
 */
export async function arendeAnrop<T>(vag: string, init?: RequestInit): Promise<T> {
  try {
    return await irisAnrop<T>(vag, init);
  } catch (e) {
    if (e instanceof CrmFel && e.status === 503 && !e.kod && /HTTP 503/.test(e.text.en)) throw new CrmFel(OFFLINE, 503, "offline");
    throw e;
  }
}

const BADGE: Record<StatusTon, "neutral" | "yellow" | "green" | "red"> = { neutral: "neutral", ockra: "yellow", mossa: "green", fara: "red" };
const PRICK: Record<StatusTon, "ockra" | "mossa" | "fara" | null> = { neutral: null, ockra: "ockra", mossa: "mossa", fara: "fara" };

/**
 * Ärendets status som etikett med prick, i statusens ton (SU-011). Medan agenten
 * läser mejlet står "Agenten läser" med en pulserande prick, och ett avbockat
 * ärende står som Hanterat med grön bock (SU-026).
 */
export function Statusetikett({ status, lases = false, hanterad = false }: Readonly<{ status: string; lases?: boolean; hanterad?: boolean }>) {
  const { text } = useLocale();
  if (hanterad) return <Badge variant="green" label={text({ sv: "Hanterat", en: "Handled" })} icon={<Icon icon={CheckCircle2} size="xsm" color="inherit" />} />;
  if (lases) return <Badge variant="neutral" label={text({ sv: "Agenten läser", en: "The agent is reading" })} icon={<Prick ton="ockra" pulserar />} />;
  const s = statusFor(status);
  return <Badge variant={BADGE[s.ton]} label={text(s.namn)} icon={<Prick ton={PRICK[s.ton]} />} />;
}
