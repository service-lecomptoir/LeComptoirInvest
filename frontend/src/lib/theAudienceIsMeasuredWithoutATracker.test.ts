import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { arrivalForSignUp, forgetArrivalForTests, measurePublicPage, measurementRefused, rememberArrival } from './audience'
import hook from './usePublicPageAudience.ts?raw'
import landing from '../pages/Landing.tsx?raw'
import pricing from '../pages/Pricing.tsx?raw'
import privacy from '../pages/Privacy.tsx?raw'

/**
 * 🔴 THE AUDIENCE OF THE PUBLIC PAGES, WITHOUT A TRACKER (the owner, 30 Nov 2026; chantier A4
 * of 5 Dec 2026).
 *
 * What the page owes, held here:
 *  - nothing is written on the visitor's device: no cookie, no local or session storage;
 *  - a visitor who asks not to be followed (Do Not Track, Global Privacy Control) sends
 *    nothing;
 *  - the referrer is a HOST, never the page's address (which may carry personal data),
 *    and this very site is no referrer;
 *  - a visit is counted once: its first page says `entry`, the next ones do not;
 *  - only a public page is measured, never for a signed-in person: `usePublicPageAudience`
 *    is the only caller, called by the landing, the prices and the privacy notice.
 */

interface Sent {
  url: string
  body: Record<string, unknown>
}

let sent: Sent[]
let writes: string[]

function open(address: string, referrer = '', nav: Record<string, unknown> = {}) {
  const url = new URL(address)
  vi.stubGlobal('window', { location: { search: url.search, hostname: url.hostname } })
  vi.stubGlobal('document', { referrer })
  vi.stubGlobal('navigator', {
    sendBeacon: (target: string, body: string) => {
      sent.push({ url: target, body: JSON.parse(body) })
      return true
    },
    ...nav,
  })
  forgetArrivalForTests()
  rememberArrival()
}

beforeEach(() => {
  sent = []
  writes = []
  vi.stubGlobal('localStorage', {
    getItem: () => null,
    setItem: (k: string) => writes.push(k),
    removeItem: (k: string) => writes.push(k),
  })
  vi.stubGlobal('sessionStorage', {
    getItem: () => null,
    setItem: (k: string) => writes.push(k),
    removeItem: (k: string) => writes.push(k),
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
  forgetArrivalForTests()
})

describe('a public page seen', () => {
  it('goes to our own server with its source, its first page as the entry', () => {
    open('https://product.example.org/?utm_source=newsletter&utm_campaign=noel&ref=cabinet-42', 'https://www.google.fr/search?q=jean+dupont')
    measurePublicPage('/', 'fr')
    measurePublicPage('/privacy', 'fr')
    expect(sent).toHaveLength(2)
    expect(sent[0].url).toBe('/api/v1/public/audience')
    expect(sent[0].body).toEqual({
      page: '/',
      language: 'fr',
      entry: true,
      referrer: 'www.google.fr',
      utm_source: 'newsletter',
      utm_medium: null,
      utm_campaign: 'noel',
      ref: 'CABINET-42',
    })
    expect(sent[1].body.entry).toBe(false)
    expect(JSON.stringify(sent)).not.toContain('jean')
  })

  it('writes nothing on the visitor’s device', () => {
    open('https://product.example.org/?ref=x', 'https://www.bing.com/')
    measurePublicPage('/', 'fr')
    expect(writes).toEqual([])
  })

  it('does not take this very site for a referrer', () => {
    open('https://product.example.org/privacy', 'https://product.example.org/')
    measurePublicPage('/privacy', 'fr')
    expect(sent[0].body.referrer).toBeNull()
  })

  it('is not sent when the visitor asks not to be followed (Do Not Track)', () => {
    open('https://product.example.org/?ref=x', '', { doNotTrack: '1' })
    expect(measurementRefused()).toBe(true)
    measurePublicPage('/', 'fr')
    expect(sent).toEqual([])
  })

  it('is not sent under Global Privacy Control', () => {
    open('https://product.example.org/', '', { globalPrivacyControl: true })
    measurePublicPage('/', 'fr')
    expect(sent).toEqual([])
  })

  it('is sent by the public pages only, once per page shown, never for a signed-in person', () => {
    expect(hook).toContain('if (!signedIn) measurePublicPage(page, langRef.current)')
    expect(hook).toContain('}, [page, signedIn])')
    expect(landing).toContain("usePublicPageAudience('/')")
    expect(pricing).toContain("usePublicPageAudience('/pricing')")
    expect(privacy).toContain("usePublicPageAudience('/privacy')")
  })
})

describe('the sign-up form', () => {
  it('carries the arrival the visit opened with', () => {
    open('https://product.example.org/?utm_source=salon&code=cabinet 42', 'https://www.qwant.com/')
    expect(arrivalForSignUp()).toEqual({
      referrer: 'www.qwant.com',
      utm_source: 'salon',
      utm_medium: null,
      utm_campaign: null,
      ref: 'CABINET42',
    })
    expect(writes).toEqual([])
  })

  it('carries nothing when the visitor asks not to be followed', () => {
    open('https://product.example.org/?utm_source=salon', '', { doNotTrack: '1' })
    expect(arrivalForSignUp()).toBeNull()
    open('https://product.example.org/?utm_source=salon', '', { globalPrivacyControl: true })
    expect(arrivalForSignUp()).toBeNull()
  })

  it('is what the sign-up sends to the server', () => {
    const form = SOURCES['../components/signup/SignupForm.tsx']
    expect(form).toContain("import { arrivalForSignUp } from '@/lib/audience'")
    expect(form).toContain('acquisition: arrivalForSignUp(),')
  })
})

const SOURCES = import.meta.glob(['../**/*.{ts,tsx}', '!../**/*.test.{ts,tsx}'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>

describe('one way in', () => {
  it('sends the audience from one module only, and loads no measuring script', () => {
    const beacons = Object.entries(SOURCES)
      .filter(([, text]) => text.includes('sendBeacon('))
      .map(([file]) => file)
    expect(beacons).toEqual(['./audience.ts'])
    const thirdParty = Object.entries(SOURCES)
      .filter(([, text]) => /googletagmanager|google-analytics|gtag\(|plausible\.io|matomo/i.test(text))
      .map(([file]) => file)
    expect(thirdParty).toEqual([])
  })
})
