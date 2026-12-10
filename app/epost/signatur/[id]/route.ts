import { NextResponse } from "next/server";
import { backendBas } from "@/app/api/snajp-support/_lib";

export const runtime = "nodejs";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/**
 * Bara i utvecklingsläget: förhandsvisningens uppladdningar (app/forhandsvisning/crm/svar/
 * installningar.ts) hålls i processens minne, så att Signatur-fliken går att prova på
 * localhost utan backend. I drift finns varken minnet eller POST.
 */
const UTVECKLING = process.env.NODE_ENV === "development";
type Minnesfil = { mime: string; filnamn: string; data: Buffer };
const minne = ((globalThis as { __signaturfiler?: Map<string, Minnesfil> }).__signaturfiler ??= new Map<string, Minnesfil>());

export async function POST(request: Request, { params }: Readonly<{ params: Promise<{ id: string }> }>) {
  const { id } = await params;
  if (!UTVECKLING || !UUID.test(id)) return new NextResponse("Hittades inte.", { status: 404 });
  const kropp = (await request.json().catch(() => null)) as { mime?: unknown; filnamn?: unknown; data?: unknown } | null;
  if (typeof kropp?.data !== "string" || typeof kropp.mime !== "string") return new NextResponse("Ogiltig fil.", { status: 400 });
  const data = Buffer.from(kropp.data, "base64");
  if (data.length > 5 * 1024 * 1024) return new NextResponse("För stor.", { status: 413 });
  if (minne.size >= 100) minne.delete(minne.keys().next().value as string);
  minne.set(id, { mime: kropp.mime, filnamn: typeof kropp.filnamn === "string" ? kropp.filnamn : "fil", data });
  return NextResponse.json({ ok: true });
}

/**
 * En bild eller fil i en mejlsignatur (Inställningar › Mejl › Signatur, Sebbe 2026-12-10).
 *
 * Publik med flit: mottagarens mejlklient hämtar bilden utan inloggning, som
 * webbens egen logga under /epost. Filen hämtas från backendens publika väg
 * (snajp-support/app/api/leads_signatur.py: `publik_fil`) utan nyckel. Id:t är
 * ett slumpat uuid och det enda som pekar ut filen; ingen lista finns.
 * En fil byts aldrig (en ny uppladdning får ett nytt id), så den cachas länge.
 */
export async function GET(_request: Request, { params }: Readonly<{ params: Promise<{ id: string }> }>) {
  const { id } = await params;
  if (!UUID.test(id)) return new NextResponse("Hittades inte.", { status: 404 });
  const iMinnet = UTVECKLING ? minne.get(id) : undefined;
  if (iMinnet) {
    const bild = iMinnet.mime.startsWith("image/");
    return new NextResponse(new Uint8Array(iMinnet.data), {
      status: 200,
      headers: {
        "Content-Type": iMinnet.mime,
        "Content-Disposition": `${bild ? "inline" : "attachment"}; filename="${encodeURIComponent(iMinnet.filnamn)}"`,
        "X-Content-Type-Options": "nosniff"
      }
    });
  }
  let svar: Response;
  try {
    svar = await fetch(`${backendBas()}/api/publik/signaturfil/${id}`, { cache: "no-store" });
  } catch {
    return new NextResponse("Tillfälligt fel.", { status: 503 });
  }
  if (!svar.ok) return new NextResponse("Hittades inte.", { status: svar.status === 404 ? 404 : 502 });
  const rubriker = new Headers();
  for (const namn of ["Content-Type", "Content-Disposition", "Cache-Control"]) {
    const v = svar.headers.get(namn);
    if (v) rubriker.set(namn, v);
  }
  rubriker.set("X-Content-Type-Options", "nosniff");
  rubriker.set("Content-Security-Policy", "default-src 'none'; img-src 'self'; sandbox");
  return new NextResponse(await svar.arrayBuffer(), { status: 200, headers: rubriker });
}
