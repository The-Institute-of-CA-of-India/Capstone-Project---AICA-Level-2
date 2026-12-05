import { NextResponse, type NextRequest } from "next/server";

/**
 * Optional site password (HTTP Basic auth) for a deployed copy.
 *
 * When SITE_PASSWORD is set (in Vercel: Project -> Settings -> Environment
 * Variables), every page and API route asks for a user name and password before
 * anything is shown, so a public URL cannot be used to read the data or spend
 * Claude credits through /assistant. The user name is SITE_USERNAME (default
 * "insureguard"). When SITE_PASSWORD is not set (local development), nothing
 * changes.
 */

const REALM = 'Basic realm="InsureGuard", charset="UTF-8"';

/** Compares in time that does not depend on where the strings differ. */
function sameText(a: string, b: string): boolean {
  let diff = a.length ^ b.length;
  for (let i = 0; i < Math.max(a.length, b.length); i++) diff |= (a.charCodeAt(i) || 0) ^ (b.charCodeAt(i) || 0);
  return diff === 0;
}

export function middleware(request: NextRequest) {
  const password = process.env.SITE_PASSWORD;
  if (!password) return NextResponse.next();
  const user = process.env.SITE_USERNAME || "insureguard";

  const header = request.headers.get("authorization") ?? "";
  if (header.startsWith("Basic ")) {
    try {
      const decoded = atob(header.slice(6));
      const colon = decoded.indexOf(":");
      if (colon > 0 && sameText(decoded.slice(0, colon), user) && sameText(decoded.slice(colon + 1), password)) {
        return NextResponse.next();
      }
    } catch {
      // malformed header: fall through to the challenge
    }
  }
  return new NextResponse("Sign in to InsureGuard.", { status: 401, headers: { "WWW-Authenticate": REALM, "Cache-Control": "no-store" } });
}

export const config = {
  // Everything except build assets and the public PWA files (manifest, service
  // worker, icons, offline page): browsers fetch the manifest without the
  // password, and those files hold no data.
  matcher: ["/((?!_next/static|_next/image|favicon.ico|manifest.webmanifest|sw.js|offline.html|icons/).*)"],
};
