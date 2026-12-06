import { useEffect } from 'react'
import type { TFunction } from 'i18next'
import { useTranslation } from 'react-i18next'

/**
 * 🔴 WHAT A SEARCH ENGINE AND A LINK PREVIEW READ OF INVEST (the owner's SEO decisions of
 * 27 Nov 2026: 1, 2, 3 and A; chantier A5 of 5 Dec 2026). The same module as Le Comptoir
 * Immo's and Compta's `lib/seo.ts`, « un besoin, un code »: which pages are public, their
 * title, description, Open Graph card, canonical address and structured data, written into
 * the document by ONE function (`applyHead`). It replaces the landing's own `useLandingSeo`.
 * The audience of these pages is measured apart (`usePublicPageAudience`).
 *
 * 🔴 AND THE SAME FICHE IS IN THE SERVED HTML (SEO decision 3, chantier A5 of 5 Dec 2026).
 * The public pages are pre-rendered at build time (`src/prerender`) with `headMarkup` of
 * the fiche this module writes, and `index.html`, the shell of every OTHER address (the
 * sign-in, the token links, the signed-in space), says `noindex`. Every page that is not
 * public still says it itself too (`usePrivatePage`). `robots.txt` disallows the same, and
 * `publicPagesAreTheOnlyIndexedOnes.test.ts` holds the router, its sign-in guard, this
 * list, `robots.txt` and the sitemap together.
 */

/** Decision A: the official name. Every canonical, og:url and sitemap address uses it,
 *  whatever name served the page. */
export const CANONICAL_ORIGIN = 'https://invest.lecomptoir-services.com'
export const SITE_NAME = 'Le Comptoir Invest'
/** 1200 x 630, drawn from the logo and the product's name (`public/og-image.png`). */
export const OG_IMAGE = '/og-image.png'

export const INDEXED = 'index, follow'
export const NOT_INDEXED = 'noindex, nofollow'

/** A plan of the pricing section, as its structured data says it. */
export interface Offer {
  name: string
  price: number
  currency: string
}

/** What a page hands its fiche besides the texts: the pricing it shows. */
export interface PageContext {
  offers?: readonly Offer[]
  /** The keys of the questions the page shows (`landing.faq.items.<key>`). */
  faqKeys?: readonly string[]
}

export interface Head {
  title: string
  description: string
  /** The page's own address, without the origin (« / », « /privacy »). */
  path: string
  /** Open Graph locale, « fr_FR ». */
  locale: string
  jsonLd: object[]
}

export interface PublicPage {
  path: string
  title: (t: TFunction) => string
  description: (t: TFunction) => string
  jsonLd?: (t: TFunction, context: PageContext) => object[]
}

const software = (t: TFunction, offers: readonly Offer[]) => ({
  '@context': 'https://schema.org',
  '@type': 'SoftwareApplication',
  '@id': `${CANONICAL_ORIGIN}/#software`,
  name: SITE_NAME,
  url: `${CANONICAL_ORIGIN}/`,
  image: `${CANONICAL_ORIGIN}${OG_IMAGE}`,
  applicationCategory: 'BusinessApplication',
  operatingSystem: 'Web',
  description: t('landing.seo.desc'),
  // The prices are Alice's, the ones the pricing section shows (`/public/plans`); a plan on
  // quotation has none, and is not an offer.
  ...(offers.length > 0 && {
    offers: offers.map(o => ({
      '@type': 'Offer',
      name: o.name,
      price: o.price,
      priceCurrency: o.currency,
      priceSpecification: {
        '@type': 'UnitPriceSpecification',
        price: o.price,
        priceCurrency: o.currency,
        unitCode: 'MON',
      },
    })),
  }),
})

const faq = (t: TFunction, keys: readonly string[]) => ({
  '@context': 'https://schema.org',
  '@type': 'FAQPage',
  mainEntity: keys.map(k => ({
    '@type': 'Question',
    name: t(`landing.faq.items.${k}.q`),
    acceptedAnswer: { '@type': 'Answer', text: t(`landing.faq.items.${k}.a`) },
  })),
})

/** The public pages, the only ones a search engine is invited to index, listed in
 *  `public/sitemap.xml`. The titles read « brand | page », like every tab of the range. */
export const PUBLIC_PAGES: readonly PublicPage[] = [
  {
    path: '/',
    title: t => t('landing.seo.title'),
    description: t => t('landing.seo.desc'),
    jsonLd: (t, { offers = [], faqKeys = [] }) => [software(t, offers), ...(faqKeys.length ? [faq(t, faqKeys)] : [])],
  },
  {
    path: '/pricing',
    title: t => `${SITE_NAME} | ${t('pricing.title')}`,
    description: t => t('seo.pricing'),
  },
  {
    path: '/privacy',
    title: t => `${SITE_NAME} | ${t('privacy.title')}`,
    description: t => t('seo.privacy'),
  },
]

const OG_LOCALE: Record<string, string> = { fr: 'fr_FR', en: 'en_GB', es: 'es_LA', 'pt-BR': 'pt_BR' }

export function publicPage(path: string): PublicPage | undefined {
  const bare = path.length > 1 ? path.replace(/\/+$/, '') : path
  return PUBLIC_PAGES.find(p => p.path === bare)
}

/** The fiche of a public page, in the language of `t`. */
export function pageHead(page: PublicPage, t: TFunction, lang: string, context: PageContext = {}): Head {
  return {
    title: page.title(t),
    description: page.description(t),
    path: page.path,
    locale: OG_LOCALE[lang] ?? OG_LOCALE[lang.split('-')[0]] ?? OG_LOCALE.fr,
    jsonLd: page.jsonLd?.(t, context) ?? [],
  }
}

export interface MetaTag {
  kind: 'name' | 'property'
  key: string
  /** `null`: the tag is removed. */
  content: string | null
}

/** The tags of a fiche, as data (what a test reads). `null` is a page that is not public:
 *  `noindex`, the shell's description, no card, no canonical, no structured data; its tab
 *  title stays the one the page writes. */
export function headTags(head: Head | null): {
  title: string | null
  description: string | null
  canonical: string | null
  meta: MetaTag[]
  jsonLd: object[]
} {
  const url = head ? `${CANONICAL_ORIGIN}${head.path}` : null
  const card = (content: string) => (head ? content : null)
  return {
    title: head?.title ?? null,
    description: head?.description ?? null,
    canonical: url,
    meta: [
      { kind: 'name', key: 'robots', content: head ? INDEXED : NOT_INDEXED },
      { kind: 'property', key: 'og:type', content: card('website') },
      { kind: 'property', key: 'og:site_name', content: card(SITE_NAME) },
      { kind: 'property', key: 'og:locale', content: card(head?.locale ?? '') },
      { kind: 'property', key: 'og:title', content: card(head?.title ?? '') },
      { kind: 'property', key: 'og:description', content: card(head?.description ?? '') },
      { kind: 'property', key: 'og:url', content: card(url ?? '') },
      { kind: 'property', key: 'og:image', content: card(`${CANONICAL_ORIGIN}${OG_IMAGE}`) },
      { kind: 'property', key: 'og:image:width', content: card('1200') },
      { kind: 'property', key: 'og:image:height', content: card('630') },
      { kind: 'name', key: 'twitter:card', content: card('summary_large_image') },
    ],
    jsonLd: head?.jsonLd ?? [],
  }
}

/** The description `index.html` carries, put back on a page without its own. */
let shellDescription: string | null | undefined

/** Marks what `applyHead` wrote, so it never removes a tag of `index.html`. */
const MARK = 'data-head'

/**
 * THE function that writes the fiche into the document (the landing's `upsertMeta`, made
 * common). `null` is a page that is not public: it says `noindex` and drops the card, the
 * canonical and the structured data a public page left, so they never stay on the next one.
 */
export function applyHead(head: Head | null): void {
  if (typeof document === 'undefined') return
  const tags = headTags(head)
  if (tags.title !== null) document.title = tags.title

  const description = document.head.querySelector<HTMLMetaElement>('meta[name="description"]')
  if (description) {
    if (shellDescription === undefined) shellDescription = description.getAttribute('content')
    description.setAttribute('content', tags.description ?? shellDescription ?? '')
  }

  for (const { kind, key, content } of tags.meta) {
    let el = document.head.querySelector<HTMLMetaElement>(`meta[${kind}="${key}"]`)
    if (content === null) {
      el?.remove()
      continue
    }
    if (!el) {
      el = document.createElement('meta')
      el.setAttribute(kind, key)
      el.setAttribute(MARK, '')
      document.head.appendChild(el)
    }
    el.setAttribute('content', content)
  }

  let canonical = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]')
  if (tags.canonical === null) {
    canonical?.remove()
  } else {
    if (!canonical) {
      canonical = document.createElement('link')
      canonical.setAttribute('rel', 'canonical')
      document.head.appendChild(canonical)
    }
    canonical.setAttribute('href', tags.canonical)
  }

  document.head.querySelectorAll(`script[type="application/ld+json"][${MARK}]`).forEach(el => el.remove())
  for (const data of tags.jsonLd) {
    const script = document.createElement('script')
    script.setAttribute('type', 'application/ld+json')
    script.setAttribute(MARK, '')
    script.textContent = JSON.stringify(data)
    document.head.appendChild(script)
  }
}

const NO_CONTEXT: PageContext = {}

/** Keeps the fiche of a public page in the reader's language while it is shown. The
 *  context must keep its identity between renders (a memo or a constant). */
export function usePublicPageHead(path: string, context: PageContext = NO_CONTEXT): void {
  const { t, i18n } = useTranslation()
  const lang = i18n.language || 'fr'
  useEffect(() => {
    const page = publicPage(path)
    if (!page) return
    applyHead(pageHead(page, t, lang, context))
    return () => applyHead(null)
  }, [path, t, lang, context])
}

/** A page that is not public says so to a search engine: `noindex`, and nothing of the
 *  fiche a public page may have left. */
export function usePrivatePage(): void {
  useEffect(() => applyHead(null), [])
}

/** Text and attribute values, written for HTML. */
function escapeHtml(value: string): string {
  return value.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
}

/**
 * The fiche `applyHead` writes, as the HTML of a pre-rendered page's head (`src/prerender`):
 * the same title, description, robots rule, card, canonical and structured data, marked like
 * `applyHead` marks what it adds (`data-head`), so the browser takes them over.
 */
export function headMarkup(head: Head): string {
  const tags = headTags(head)
  const lines = [`<title>${escapeHtml(tags.title ?? '')}</title>`, `<meta name="description" content="${escapeHtml(tags.description ?? '')}" />`]
  if (tags.canonical) lines.push(`<link rel="canonical" href="${escapeHtml(tags.canonical)}" />`)
  for (const { kind, key, content } of tags.meta) {
    if (content !== null) lines.push(`<meta ${kind}="${key}" content="${escapeHtml(content)}" ${MARK} />`)
  }
  for (const data of tags.jsonLd) {
    // `<` written as its escape: the block cannot be closed by what it holds.
    const json = JSON.stringify(data).replace(/</g, '\\u003c')
    lines.push(`<script type="application/ld+json" ${MARK}>${json}</script>`)
  }
  return lines.join('\n    ')
}
