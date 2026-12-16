import fs from "node:fs/promises";
import path from "node:path";

import { NextResponse, type NextRequest } from "next/server";

import { clientIp } from "@/lib/auth/signup-limit";
import { landingSamples } from "@/lib/site/landing-samples";
import { createPlayLimiter, fromOurPlayer, issueTicket, playKey, SAMPLE_AUDIO_DIR, ticketGood } from "@/lib/site/sample-audio";
import { scramble } from "@/lib/site/scramble";

export const dynamic = "force-dynamic";

/** The home page's sample calls (lib/site/sample-audio.ts says how and why): POST gives a one-minute ticket for one sound, GET gives its scrambled bytes. Public: no sign-in, nothing of the visitor is kept. */
const HEADERS = { "Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow, noarchive", "Cross-Origin-Resource-Policy": "same-origin", "X-Content-Type-Options": "nosniff" } as const;
const no = (status: number, extra: Record<string, string> = {}) => new NextResponse(null, { status, headers: { ...HEADERS, ...extra } });
// generous: many phones share one address on a mobile network; ten calls in four languages is forty plays
const WINDOW_MS = 10 * 60_000;
const mayAsk = createPlayLimiter(150, WINDOW_MS);

/** The checks both requests share. Only an approved sound the page itself would draw can be asked for (SAMPLE_CALLS=1, lib/site/landing-samples.ts). */
async function refusal(request: NextRequest, id: string, kind: "ticket" | "sound"): Promise<NextResponse | null> {
  if (!fromOurPlayer(request.headers)) return no(403);
  if (!mayAsk(`${kind}:${clientIp(request.headers)}`)) return no(429, { "Retry-After": String(WINDOW_MS / 1000) });
  return landingSamples().some((s) => s.id === id) ? null : no(404);
}

export async function POST(request: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const refused = await refusal(request, id, "ticket");
  if (refused) return refused;
  const ticket = issueTicket(id);
  return NextResponse.json({ t: ticket, k: playKey(ticket).toString("base64") }, { headers: HEADERS });
}

export async function GET(request: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const refused = await refusal(request, id, "sound");
  if (refused) return refused;
  const ticket = request.nextUrl.searchParams.get("t");
  if (!ticketGood(id, ticket)) return no(403);
  let bytes: Uint8Array;
  try {
    bytes = await fs.readFile(path.join(SAMPLE_AUDIO_DIR(), `${id}.mp3`)); // `id` is one of the approved list's, never the caller's own text
  } catch {
    return no(404);
  }
  return new NextResponse(scramble(bytes, playKey(ticket as string)), { headers: { ...HEADERS, "Content-Type": "application/octet-stream", "Content-Length": String(bytes.length) } });
}
