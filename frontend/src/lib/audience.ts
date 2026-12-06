/**
 * 🔴 THE AUDIENCE OF THE PUBLIC PAGES, MEASURED AT HOME, WITHOUT A TRACKER (the owner, 30 Nov
 * 2026: where the visitors come from; one code for every shop window, chantier A4 of
 * 5 Dec 2026).
 *
 * Nothing is written on, nor read from, the visitor's device for this: no cookie, no local
 * or session storage. The ARRIVAL (the referring site's host, the `utm_*` of a campaign, a
 * partner's or a sponsor's `?code=` / `?ref=`) is read once from the address the page opened
 * on and kept in memory; it is sent with each public page seen and with the sign-up form,
 * never anywhere else, and it dies with the tab.
 *
 * A page seen goes to this product's own server (`POST /api/v1/public/audience`, the only
 * address the page may talk to), which relays it to Alice; Alice decides robots, devices,
 * sources and keeps no address (`LeComptoirAlice backend/app/services/audience.py`).
 *
 * Not measured at all: a visitor asking not to be followed (Do Not Track, Global Privacy
 * Control), a signed-in person, a page that is not public (`usePublicPageAudience` is the
 * only caller, and only the public pages call it).
 */

export interface Arrival {
  /** The referring site's host only: a page's address may carry something personal. */
  referrer: string | null
  utm_source: string | null
  utm_medium: string | null
  utm_campaign: string | null
  /** A partner's or a referrer's code, written the way Alice matches it (upper case, no
   *  space). */
  ref: string | null
}

const ENDPOINT = `${import.meta.env.VITE_API_URL || ''}/api/v1/public/audience`

let arrival: Arrival | null = null
let entrySent = false

/** A value read from the address, cut short: a label, never a text. */
function param(query: URLSearchParams, name: string): string | null {
  const value = (query.get(name) || '').trim()
  return value ? value.slice(0, 80) : null
}

/** 🔴 ONE MECHANISM OF CODE (Alice `services/referral_codes.py`): the code of a partner's or
 *  a referrer's link, as Alice compares it. */
function linkCode(query: URLSearchParams): string | null {
  const raw = query.get('code') || query.get('ref') || ''
  const code = raw.replace(/\s+/g, '').toUpperCase().slice(0, 24)
  return code || null
}

/** The host of the page the visitor came from, or null when it is this very site. */
function referrerHost(referrer: string, ownHost: string): string | null {
  try {
    const host = new URL(referrer).hostname.toLowerCase()
    return host && host !== ownHost.toLowerCase() ? host : null
  } catch {
    return null
  }
}

/** The visitor asked not to be followed: Do Not Track or Global Privacy Control. */
export function measurementRefused(): boolean {
  if (typeof navigator === 'undefined') return true
  const nav = navigator as Navigator & { globalPrivacyControl?: boolean; msDoNotTrack?: string }
  const win = typeof window !== 'undefined' ? (window as Window & { doNotTrack?: string }) : undefined
  const dnt = nav.doNotTrack ?? nav.msDoNotTrack ?? win?.doNotTrack
  return nav.globalPrivacyControl === true || dnt === '1' || dnt === 'yes'
}

/** Reads the arrival from the address the application opened on. Called once, before the
 *  first route runs (`main.tsx`): a page that tidies its address later loses nothing. */
export function rememberArrival(): void {
  if (arrival || typeof window === 'undefined') return
  const query = new URLSearchParams(window.location.search)
  arrival = {
    referrer: referrerHost(document.referrer || '', window.location.hostname),
    utm_source: param(query, 'utm_source'),
    utm_medium: param(query, 'utm_medium'),
    utm_campaign: param(query, 'utm_campaign'),
    ref: linkCode(query),
  }
}

/** The arrival the sign-up form carries, or null when nothing may be measured (the
 *  audience's funnel: which source brings subscribers, as on Le Comptoir Immo). */
export function arrivalForSignUp(): Arrival | null {
  if (measurementRefused()) return null
  rememberArrival()
  return arrival
}

/** Sends « this public page was seen », once per page shown. Never waits, never fails.
 *  `page` is the public page's address (`usePublicPageAudience` is its only caller). */
export function measurePublicPage(page: string, language: string): void {
  if (typeof navigator === 'undefined' || typeof navigator.sendBeacon !== 'function') return
  if (measurementRefused()) return
  rememberArrival()
  const entry = !entrySent
  entrySent = true
  const body = JSON.stringify({ page, language: language.slice(0, 8), entry, ...arrival })
  try {
    navigator.sendBeacon(ENDPOINT, body)
  } catch {
    // The measure is never worth an error on the visitor's screen.
  }
}

/** For the tests only: a new tab. */
export function forgetArrivalForTests(): void {
  arrival = null
  entrySent = false
}
