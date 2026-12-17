/**
 * Läsaren av ett svarspaket (planen för den autonoma supportagenten, uppgift 3.4).
 *
 * Med `?svarspaket=` i adressen laddar förhandsvisningen ett paket med svaren granskaren spelade
 * in på kundens sida (`snajp-support/app/granskare/svarspaket.py`: samma form, samma lägen,
 * påhittade värden) och besvarar appens läsningar ur det. Sidan visar då samma lägen som
 * inspelningen: samma tomma listor, samma fel och samma koder, i stället för förhandsvisningens
 * egna påhittade svar.
 *
 * - `?svarspaket=exempel`, `exempel-tom`, `exempel-fel`: de inbyggda exemplen på sidan Bolag
 *   (svar/svarspaket-exempel.ts).
 * - `?svarspaket=/sokvag/paket.json`: en fil på samma ursprung (den kodande agenten lägger
 *   ärendets paket under `public/`).
 *
 * En läsning som paketet inte har, och varje skrivning, går vidare till förhandsvisningens egna
 * svar som förut. Gick paketet inte att ladda svarar varje anrop till appens API 503 med koden
 * `svarspaket_saknas`, så att ingen tar förhandsvisningens egna svar för inspelningens. Vad som
 * besvarades ur paketet och vad som gick vidare står i `window.__snajpSvarspaket`, för den som
 * tar bilderna. Aldrig i den publika demon, och aldrig utanför förhandsvisningen (logiken och
 * proven: lib/crm/svarspaket.ts).
 */
import {
  besvara,
  lasSvarspaket,
  svarspaketSaknasSvar,
  svarspaketetsKalla,
  type Svarspaket,
  type Svarsvy
} from "@/lib/crm/svarspaket";
import { SVARSPAKETSEXEMPEL } from "./svarspaket-exempel";

/** Läsarens läge, för den som tar bilderna: laddat eller inte, och vilka anrop som besvarades. */
export type Svarspaketslage = {
  lage: "laddar" | "laddat" | "fel";
  adress: string | null;
  besvarade: string[];
  vidare: string[];
};

const TAK_LOGG = 200;
/** Samma lilla väntan som förhandsvisningens egna svar, så att laddningslägena syns likadant. */
const VANTAN_MS = 120;
/** Under den här bredden är sidan telefonvyn (fångstens telefon är 390 bred). */
const TELEFONBREDD = 768;

function logga(lista: string[], rad: string) {
  if (lista.length < TAK_LOGG) lista.push(rad);
}

function ladda(kalla: NonNullable<ReturnType<typeof svarspaketetsKalla>>, inre: typeof fetch): Promise<Svarspaket | null> {
  if (kalla.slag === "exempel") return Promise.resolve(lasSvarspaket(SVARSPAKETSEXEMPEL[kalla.namn]));
  if (kalla.slag === "fil") {
    return inre(kalla.vag, { cache: "no-store" })
      .then((svar) => (svar.ok ? svar.json() : null))
      .then((data) => lasSvarspaket(data))
      .catch(() => null);
  }
  return Promise.resolve(null);
}

/**
 * Lägger läsaren framför förhandsvisningens svar. Utan `?svarspaket=` (och utanför
 * förhandsvisningen) lämnas `inre` orörd.
 */
export function medSvarspaket(inre: typeof fetch): typeof fetch {
  if (typeof window === "undefined") return inre;
  const kalla = svarspaketetsKalla(window.location.pathname, window.location.search);
  if (!kalla) return inre;

  const lage: Svarspaketslage = { lage: "laddar", adress: null, besvarade: [], vidare: [] };
  (window as unknown as { __snajpSvarspaket?: Svarspaketslage }).__snajpSvarspaket = lage;
  const laddning = ladda(kalla, inre).then((paket) => {
    lage.lage = paket ? "laddat" : "fel";
    lage.adress = paket?.adress ?? null;
    if (!paket) console.error("Svarspaketet gick inte att ladda. / The response package could not be loaded.");
    return paket;
  });
  const anvanda = new Set<number>();

  return async (in_: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(typeof in_ === "string" ? in_ : in_ instanceof URL ? in_.href : in_.url, window.location.origin);
    if (url.origin !== window.location.origin || !url.pathname.startsWith("/api/")) return inre(in_, init);
    const metod = (init?.method ?? (in_ instanceof Request ? in_.method : "GET")).toUpperCase();
    const paket = await laddning;
    if (!paket) return svarspaketSaknasSvar(url);

    const vy: Svarsvy = window.innerWidth < TELEFONBREDD ? "telefon" : "bred";
    const svar = besvara(paket, { metod, url }, vy, anvanda, window.location.origin);
    if (!svar) {
      logga(lage.vidare, `${metod} ${url.pathname}${url.search}`);
      return inre(in_, init);
    }
    anvanda.add(svar.index);
    logga(lage.besvarade, `${metod} ${url.pathname}${url.search}`);
    await new Promise((r) => setTimeout(r, VANTAN_MS));
    if (svar.svar === "natfel") throw new TypeError("Failed to fetch");
    return svar.svar;
  };
}
