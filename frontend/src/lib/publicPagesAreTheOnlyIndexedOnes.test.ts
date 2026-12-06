import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import type { TFunction } from 'i18next'
import { describe, expect, it } from 'vitest'

import { CANONICAL_ORIGIN, PUBLIC_PAGES, headTags, pageHead, publicPage } from './seo'

/**
 * 🔴 ONLY THE PUBLIC PAGES ARE OFFERED TO A SEARCH ENGINE, AND EVERY PUBLIC PAGE IS (SEO
 * decisions 1 and 2, the owner, 27 Nov 2026; the guard of Le Comptoir Immo and Compta, same name).
 * On 27 Nov `robots.txt` and `sitemap.xml` answered 200 with the application's HTML, and
 * the landing had a title and nothing else. Market's first guard, which read its router
 * only, let its sitemap announce a page that demands a session: it did not read the
 * SIGN-IN GUARD.
 *
 * This one reads both: the router, and the frame that sends an anonymous visitor to the
 * sign-in page (`RequireAuth`, which shows the landing at `/` instead). The public pages
 * of `lib/seo.ts` must be exactly the landing and the pages outside that frame without a
 * token, be in `sitemap.xml`, be allowed by `robots.txt` and write their fiche; every
 * other page must be disallowed there and say `noindex` itself.
 */

/** A source read raw, with the line ends Git stores (a Windows checkout writes CRLF). */
const lf = (text: string) => text.replace(/\r\n/g, '\n')
const raw = (files: Record<string, unknown>) => lf((Object.values(files)[0] ?? '') as string)
const ROUTER = raw(import.meta.glob('../router.tsx', { query: '?raw', import: 'default', eager: true }))
const ROBOTS = raw(import.meta.glob('../../public/robots.txt', { query: '?raw', import: 'default', eager: true }))
const SITEMAP = raw(import.meta.glob('../../public/sitemap.xml', { query: '?raw', import: 'default', eager: true }))
const SHELL_HTML = raw(import.meta.glob('../../index.html', { query: '?raw', import: 'default', eager: true }))
const FRAME = raw(import.meta.glob('../components/layout/Shell.tsx', { query: '?raw', import: 'default', eager: true }))
const SOURCES = import.meta.glob('../pages/**/*.tsx', { query: '?raw', import: 'default', eager: true }) as Record<
  string,
  string
>

const GUARD = 'element: <RequireAuth />'

/** The children of the frame that requires a session, and the routes outside it. */
function splitRoutes(): { signedIn: string[]; outside: { path: string; element: string }[] } {
  const frame = ROUTER.indexOf(GUARD)
  const open = ROUTER.indexOf('children: [', frame) + 'children: '.length
  let depth = 0
  let close = open
  for (let i = open; i < ROUTER.length; i++) {
    if (ROUTER[i] === '[') depth++
    if (ROUTER[i] === ']' && --depth === 0) {
      close = i
      break
    }
  }
  const signedIn = [...ROUTER.slice(open, close).matchAll(/path: ('([^']+)'|PROFILE_ROUTE)/g)].map(m =>
    m[2] ?? (/const PROFILE_ROUTE = '([^']+)'/.exec(ROUTER)?.[1] as string),
  )
  const outside: { path: string; element: string }[] = []
  const part = ROUTER.slice(ROUTER.indexOf('export const routes: RouteObject[] = ['), frame)
  for (const m of part.matchAll(/\{ path: '([^']+)', element: (<[^}]*?\/>) \}/g)) {
    outside.push({ path: m[1], element: m[2] })
  }
  return { signedIn, outside }
}

/** The source of the page module a route element renders (`import X from '@/pages/X'`). */
function componentSource(element: string): string {
  const name = /<([A-Z]\w*)/.exec(element)?.[1]
  const module = name && new RegExp(`import ${name} from '@/([^']+)'`).exec(ROUTER)?.[1]
  return module ? lf(SOURCES[`../${module}.tsx`] ?? '') : ''
}

const DISALLOWED = [...ROBOTS.matchAll(/^Disallow:\s*(\S+)\s*$/gm)].map(m => m[1])
const disallowed = (path: string) => DISALLOWED.some(rule => path.startsWith(rule))
const concrete = (path: string) => path.replace(/:[A-Za-z]\w*/g, 'x1Y2z3')

/** The sign-in form is never offered, though it carries no token. */
const NEVER_PUBLIC = ['/login']

describe('the pages offered to a search engine', () => {
  const { signedIn, outside } = splitRoutes()
  const landing = componentSource('<Landing />')

  it('reads the router and its sign-in guard (the guard is not reading an empty file)', () => {
    expect(signedIn.length).toBeGreaterThan(10)
    expect(outside.length).toBeGreaterThanOrEqual(3)
    const guard = ROUTER.slice(ROUTER.indexOf('function RequireAuth('))
    expect(guard).toMatch(
      /if \(!isAuthenticated\) \{[\s\S]*?if \(location\.pathname === '\/'\) return <Landing \/>\s*return <Navigate to=\{loginFor\(/,
    )
    expect(landing).not.toBe('')
  })

  it('are the landing and every page outside the signed-in frame that carries no token', () => {
    const expected = [
      '/',
      ...outside
        .filter(r => !r.path.includes(':') && !NEVER_PUBLIC.includes(r.path) && !r.element.includes('Navigate'))
        .map(r => r.path),
    ]
    expect(PUBLIC_PAGES.map(p => p.path)).toEqual(expected)
  })

  it('write their fiche, and every other page says noindex itself', () => {
    expect(landing).toContain("usePublicPageHead('/'")
    for (const page of PUBLIC_PAGES.filter(p => p.path !== '/')) {
      const route = outside.find(r => r.path === page.path)!
      expect(componentSource(route.element), `${page.path} writes no fiche`).toContain(`usePublicPageHead('${page.path}'`)
    }
    for (const route of outside.filter(r => !publicPage(r.path) || r.path.includes(':'))) {
      expect(componentSource(route.element), `${route.path} does not say noindex`).toContain('usePrivatePage()')
    }
    // The frame of the whole signed-in space.
    expect(FRAME).toContain('usePrivatePage()')
  })

  it('are exactly the pages of the sitemap, under the official name', () => {
    const locs = [...SITEMAP.matchAll(/<loc>([^<]+)<\/loc>/g)].map(m => m[1])
    expect(SITEMAP).toContain('<urlset')
    expect(locs).toEqual(PUBLIC_PAGES.map(p => `${CANONICAL_ORIGIN}${p.path}`))
    expect(ROBOTS).toContain(`Sitemap: ${CANONICAL_ORIGIN}/sitemap.xml`)
  })

  it('robots.txt lets a robot read the public pages and their card', () => {
    for (const path of [...PUBLIC_PAGES.map(p => p.path), '/og-image.png', '/favicon.svg']) {
      expect(disallowed(path), `${path} is disallowed`).toBe(false)
    }
  })

  it('robots.txt disallows every other page: signed-in space, sign-in, tokens, the API', () => {
    const publicPaths = new Set(PUBLIC_PAGES.map(p => p.path))
    const others = [...signedIn, ...outside.map(r => r.path)].filter(p => p !== '*' && !publicPaths.has(p))
    const open = others.filter(p => !disallowed(concrete(p)))
    expect(open, `robots.txt lets a robot read: ${open.join(', ')}`).toEqual([])
    expect(disallowed('/api/v1/public/plans')).toBe(true)
  })

  it('the shell says noindex: the public pages are served pre-rendered, with their own fiche', () => {
    expect(SHELL_HTML).toContain('<meta name="robots" content="noindex, nofollow" />')
  })

  it('the card is a 1200 x 630 image', () => {
    const png = readFileSync(join(__dirname, '..', '..', 'public', 'og-image.png'))
    expect(png.subarray(1, 4).toString('latin1')).toBe('PNG')
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 630])
  })
})

describe('the fiche of a page', () => {
  const t = ((key: string) => `«${key}»`) as unknown as TFunction

  it('names the official address, the card and the robots rule of a public page', () => {
    const tags = headTags(pageHead(publicPage('/privacy')!, t, 'pt-BR'))
    const meta = Object.fromEntries(tags.meta.map(m => [m.key, m.content]))
    expect(tags.canonical).toBe(`${CANONICAL_ORIGIN}/privacy`)
    expect(tags.description).toBe('«seo.privacy»')
    expect(meta).toMatchObject({
      robots: 'index, follow',
      'og:type': 'website',
      'og:url': `${CANONICAL_ORIGIN}/privacy`,
      'og:image': `${CANONICAL_ORIGIN}/og-image.png`,
      'og:locale': 'pt_BR',
      'twitter:card': 'summary_large_image',
    })
    expect(tags.jsonLd).toEqual([])
  })

  it('describes the application on the landing, with the offers its pricing shows', () => {
    const offers = [{ name: 'Solo', price: 19, currency: 'EUR' }]
    const [software, questions] = headTags(pageHead(publicPage('/')!, t, 'fr', { offers, faqKeys: ['who'] })).jsonLd as Record<
      string,
      unknown
    >[]
    expect(software).toMatchObject({ '@type': 'SoftwareApplication', url: `${CANONICAL_ORIGIN}/` })
    expect(software.offers).toEqual([
      expect.objectContaining({ '@type': 'Offer', name: 'Solo', price: 19, priceCurrency: 'EUR' }),
    ])
    expect(questions).toMatchObject({ '@type': 'FAQPage' })
    // No plan read (the console silent): no offer invented.
    const [alone] = headTags(pageHead(publicPage('/')!, t, 'fr')).jsonLd as Record<string, unknown>[]
    expect(alone).not.toHaveProperty('offers')
  })

  it('says noindex on a page that is not public, and leaves nothing of a public one', () => {
    const tags = headTags(null)
    expect(tags.title).toBeNull()
    expect(tags.canonical).toBeNull()
    expect(tags.jsonLd).toEqual([])
    expect(tags.meta.filter(m => m.content !== null)).toEqual([
      { kind: 'name', key: 'robots', content: 'noindex, nofollow' },
    ])
  })
})
