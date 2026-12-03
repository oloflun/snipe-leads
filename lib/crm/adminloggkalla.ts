/**
 * Stegspårets enda skrivfria väg utanför adminproxyn (steg 5.16): skillfilen som ett
 * steg läste, genom SAMMA server action som dagens spårvy (`hamtaSkillfil`,
 * lib/actions/insyn.ts), som frågar `getPlatformAdmin()` och kräver master-nyckeln.
 * Körningarna och händelserna läses genom adminproxyn (lib/crm/adminanrop.ts).
 *
 * Vyn tar källan som ett värde, så att förhandsvisningen kan svara ur minnet.
 */
import { hamtaSkillfil } from "@/lib/actions/insyn";

export type Skillfil = { skill: string; fil: string; text: string; tecken: number; sha256: string; manifest: string; orord: boolean };

export type Loggkalla = {
  skillfil: (skill: string, fil: string) => Promise<{ fil?: Skillfil; error?: string }>;
};

export const LOGGKALLA: Loggkalla = { skillfil: hamtaSkillfil };
