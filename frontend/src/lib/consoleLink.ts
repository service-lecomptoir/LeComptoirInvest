/**
 * What the console's sign-in link carries (`POST /internal/managers/{id}/login-link`).
 *
 * Two shapes, decided by the server, both in the FRAGMENT, which never reaches a server, an
 * access log nor a `Referer`:
 * - `/login#console_link=<code>` when the holder has no second factor: a five-minute code,
 *   exchanged ONCE for the session (`/auth/console-link`, 7 Dec 2026). The link used to carry
 *   the session itself in the query (`?token=`), twelve hours, replayable at will;
 * - `/login#two_factor=<five-minute token>` when they have one: the code step opens, as after
 *   the password (5 Nov 2026).
 */
export interface ConsoleLink {
  code: string | null
  twoFactor: string | null
}

export function readConsoleLink(hash: string): ConsoleLink {
  const fragment = new URLSearchParams(hash.replace(/^#/, ''))
  return {
    code: fragment.get('console_link') || null,
    twoFactor: fragment.get('two_factor') || null,
  }
}

/** The query once a token is taken out of it: nothing of a link stays in the address bar,
 *  where a reload would replay it and a screenshot would show it. */
export function withoutLink(search: string): string {
  const params = new URLSearchParams(search)
  params.delete('token')
  const left = params.toString()
  return left ? `?${left}` : ''
}

const exchanges = new Map<string, Promise<unknown>>()

/** The code is exchanged ONCE per page, whatever asks for it twice: the server spends it at
 *  the first exchange and refuses the second, and React runs an effect twice in
 *  development. Both callers share the one answer. */
export function exchangeOnce<T>(code: string, exchange: (code: string) => Promise<T>): Promise<T> {
  let pending = exchanges.get(code) as Promise<T> | undefined
  if (!pending) {
    pending = exchange(code)
    exchanges.set(code, pending)
  }
  return pending
}
