import { NextRequest, NextResponse } from "next/server";
import { komprimera } from "@/lib/http/komprimera";
import { nekasIGenerellaProxyn } from "@/lib/crm/kvittosparr";
import { proxyAsTenant } from "../_auth";

// Catch-all-proxy för inkorg/utkast/regler/kunskapsbas/leads — specifika routes
// (chat, jobs, triage) matchar före denna.
//
// KRÄVER INLOGGNING, och tenanten kommer ur sessionen. Tidigare skickades ingen
// tenant alls härifrån, vilket gav två fel på samma rad: hela ytan var anonymt
// nåbar, och varje inloggad kunds data lästes ur demo-tenanten. Den kunde
// dessutom adressera POST /api/keys — räddat enbart av att den interna nyckeln
// råkade vara demonyckeln och inte master.

export const runtime = "nodejs";
// Render free-tier tar ~1 min att vakna. Utan detta dödar Vercel
// funktionen efter 10 s och en frisk backend ser ut att vara nere.
export const maxDuration = 60;

function backendPath(path: string[], search: string): string {
  return `/api/${path.map(encodeURIComponent).join("/")}${search}`;
}

// Kvittomotorn och bokföringen nås bara genom sina egna proxyer (kvitton/[[...path]],
// bookkeeping/[...path]), som har produktgrinden, vilande-grinden och skrivspärren. En väg
// hit som ändå leder dit (annan skiftläge, procentkodning, `..`) nekas med 404, så att ytan
// inte bekräftas. Logiken och dess test: lib/crm/kvittosparr.ts.
const HITTADES_INTE = () => NextResponse.json({ error: "Hittades inte." }, { status: 404 });

type Params = { params: Promise<{ path: string[] }> };

export async function GET(request: NextRequest, { params }: Params) {
  const { path } = await params;
  if (nekasIGenerellaProxyn(path)) return HITTADES_INTE();
  return komprimera(request, await proxyAsTenant(backendPath(path, request.nextUrl.search), { method: "GET" }));
}

export async function POST(request: NextRequest, { params }: Params) {
  const { path } = await params;
  if (nekasIGenerellaProxyn(path)) return HITTADES_INTE();
  const body = await request.text();
  return komprimera(request, await proxyAsTenant(backendPath(path, request.nextUrl.search), {
    method: "POST",
    body: body || undefined
  }));
}

export async function PUT(request: NextRequest, { params }: Params) {
  const { path } = await params;
  if (nekasIGenerellaProxyn(path)) return HITTADES_INTE();
  const body = await request.text();
  return komprimera(request, await proxyAsTenant(backendPath(path, request.nextUrl.search), {
    method: "PUT",
    body: body || undefined
  }));
}

// PATCH för delvisa uppdateringar (prospektets bedömning).
export async function PATCH(request: NextRequest, { params }: Params) {
  const { path } = await params;
  if (nekasIGenerellaProxyn(path)) return HITTADES_INTE();
  const body = await request.text();
  return komprimera(request, await proxyAsTenant(backendPath(path, request.nextUrl.search), {
    method: "PATCH",
    body: body || undefined
  }));
}

// DELETE fick sin första mottagare 2026-09-21 (koppla ur inkorg,
// DELETE /api/inbox/mailboxes/{id}). Innan dess proxades metoden medvetet
// inte — en metod utan mottagare är bara en yta att hålla stängd.
export async function DELETE(request: NextRequest, { params }: Params) {
  const { path } = await params;
  if (nekasIGenerellaProxyn(path)) return HITTADES_INTE();
  return komprimera(request, await proxyAsTenant(backendPath(path, request.nextUrl.search), { method: "DELETE" }));
}
