// next/server: bara det app/api/snajp-support/_lib.ts behöver för att laddas.
export class NextResponse extends Response {
  static json(kropp, init) {
    return new Response(JSON.stringify(kropp), { ...init, headers: { "content-type": "application/json" } });
  }
}
export class NextRequest extends Request {}
