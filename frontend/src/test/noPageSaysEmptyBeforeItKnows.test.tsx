import { createElement, type ComponentType, type ReactElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest'

import i18n from '@/i18n'
import { useAuthStore } from '@/store/authStore'
import ROUTER from '../router.tsx?raw'

/**
 * 🔴 NO PAGE SAYS IT IS EMPTY BEFORE IT KNOWS (the owner, 29 Nov 2026: « un écran ne dit
 * jamais vide avant d'avoir la réponse » ; the guard of Le Comptoir Immo,
 * `noPageSaysEmptyBeforeItKnows.test.tsx`, brought here by the A22 tooling pass of 9 Dec 2026,
 * since this product pre-renders pages too).
 *
 * Every page of the router is drawn as it is on its FIRST render, when no request has been
 * answered yet (on the server, effects do not run: nothing has even been asked; it is also
 * the markup the build writes for a pre-rendered page). At that moment a page knows nothing,
 * so it may say it is loading and nothing else: no « Aucun… », no « Rien à… », no « (0) »
 * nor « 0 devis ».
 *
 * A sentence that is not a reading (a fixed text of the page, the « Aucune » of a choice) is
 * named below with its reason.
 */
const PAGES = import.meta.glob<{ default?: ComponentType }>(
  ['../pages/**/*.tsx', '!../pages/**/*.test.tsx'],
  { eager: true },
)
const ROUTES = new Set([...ROUTER.matchAll(/'@\/pages\/([^']+)'/g)].map(m => `../pages/${m[1]}.tsx`))

/** What a page says when it believes it holds nothing (French, the source language). */
const EMPTY = /[^.!?<>]*(?:\bAucun\b|\bAucune\b|\bRien\b|Tout est lu|\(0\)|\b0 [a-zàâéèêîôûç]+)[^.!?<>]*/g

/** `page: [sentence fragment, why it is not a reading]`. */
const NOT_A_READING: Record<string, Array<[string, string]>> = {}

/** The props a route hands its page. */
const ROUTE_PROPS: Record<string, Record<string, unknown>> = {}

/** What a page's layout gives it before it draws (a page that only exists inside it). */
const AROUND: Array<[RegExp, (page: ReactElement) => ReactElement]> = []

/** The signed-in reader: only the fields this product's session holds are set. */
const READER: Record<string, unknown> = {
  isAuthenticated: true,
  isInitializing: false,
  email: 'reader@example.test',
  accountName: 'Compte',
}

const signIn = () => {
  const state = useAuthStore.getState() as unknown as Record<string, unknown>
  useAuthStore.setState(Object.fromEntries(Object.entries(READER).filter(([k]) => k in state)) as never)
}

const memory = () => {
  const m = new Map<string, string>()
  return {
    getItem: (k: string) => m.get(k) ?? null,
    setItem: (k: string, v: string) => { m.set(k, v) },
    removeItem: (k: string) => { m.delete(k) },
    clear: () => m.clear(),
    key: () => null,
    length: 0,
  }
}
const noop = () => {}

/** What a page reads of the browser while it draws: the bare minimum, so that a page that
 *  reads `window` draws on the server. */
const BROWSER = {
  location: new URL('http://localhost/'),
  innerWidth: 1440,
  innerHeight: 900,
  matchMedia: () => ({ matches: false, addEventListener: noop, removeEventListener: noop, addListener: noop, removeListener: noop }),
  addEventListener: noop,
  removeEventListener: noop,
  scrollTo: noop,
  setTimeout,
  clearTimeout,
  setInterval,
  clearInterval,
  localStorage: memory(),
  sessionStorage: memory(),
  history: { replaceState: noop, pushState: noop },
  navigator: { userAgent: 'node', language: 'fr' },
}

const draw = (path: string, Page: ComponentType<any>): string => {
  signIn()
  const props = ROUTE_PROPS[path.replace('../', '')] ?? {}
  const key = path.replace('../', '')
  const page = AROUND.reduce((el, [match, wrap]) => (match.test(key) ? wrap(el) : el), createElement(Page, props))
  const html = renderToStaticMarkup(createElement(MemoryRouter, null, page))
  return html.replace(/<[^>]+>/g, ' ').replace(/&#x27;/g, '\'').replace(/&quot;/g, '"').replace(/&amp;/g, '&').replace(/\s+/g, ' ')
}

describe('no page says it is empty before it knows', () => {
  beforeAll(async () => {
    vi.stubGlobal('window', BROWSER)
    await i18n.changeLanguage('fr')
  })
  afterAll(() => {
    vi.unstubAllGlobals()
  })

  it('knows what an empty page says', () => {
    const said = (text: string) => (text.match(EMPTY) ?? []).map(h => h.trim())
    expect(said('Notifications Tout est lu')).toHaveLength(1)
    expect(said('Chantiers 0 chantier Chargement…')).toHaveLength(1)
    expect(said('À valider (0) Réglages')).toHaveLength(1)
    expect(said('Aucune facture sur cette période')).toHaveLength(1)
    expect(said('Montant 1 200 € · 10 % · 2026')).toHaveLength(0)
  })

  it('draws every page of the router', () => {
    const drawn = Object.keys(PAGES).filter(p => ROUTES.has(p))
    expect(drawn.length).toBe(ROUTES.size)
  })

  const pages = Object.entries(PAGES).filter(([path]) => ROUTES.has(path))
  for (const [path, mod] of pages) {
    const key = path.replace('../', '')
    it(`${key}: says nothing is there only once it knows`, () => {
      const Page = mod.default as ComponentType
      const text = draw(path, Page)
      const named = NOT_A_READING[key] ?? []
      const said = [...new Set((text.match(EMPTY) ?? []).map(h => h.trim()).filter(Boolean))]
        .filter(sentence => !named.some(([fragment]) => sentence.includes(fragment)))
      expect(said).toEqual([])
    })
  }

  it('names no sentence a page no longer says', () => {
    const stale: string[] = []
    for (const [key, named] of Object.entries(NOT_A_READING)) {
      const mod = PAGES[`../${key}`]
      const text = mod?.default ? draw(`../${key}`, mod.default) : ''
      for (const [fragment] of named) if (!text.includes(fragment)) stale.push(`${key}: ${fragment}`)
    }
    expect(stale).toEqual([])
  })
})
