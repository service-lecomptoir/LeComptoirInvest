/**
 * 🔴 EVERY BAR HOLDS IN ITS BOX, ON A REAL SCREEN (the owner, 28 Nov 2026; Le Comptoir
 * Immo's `theBarHolds`, carried over). Before the language button, the application's bar
 * carried two language buttons side by side and ran the page 19 px past a 320 px screen
 * (French and English); after it, « Le Comptoir Invest » was written on three lines in
 * the same bar. No test saw either: the other tests read the source or render to a
 * string, and neither has a layout. This one builds the application, serves it, and
 * opens each page that carries a bar in a real browser, at 320, 375 and 1 440 px, in the
 * product's longest language (the catalogue with the most text, read here: a language
 * added that runs longer is measured without touching this file).
 *
 * Held on every bar (`header`, or a box marked `data-bar` where the page has no header):
 * - the page does not scroll sideways;
 * - the bar stands on the screen, and every item of it inside its box, none over the
 *   next, none taller than the bar;
 * - no text of the bar is written on two lines or more (a name gives way by its short
 *   form or its ellipsis, never by breaking);
 * - the language list, opened, stays on the screen; a phone menu, opened, holds too.
 *
 * The API is answered here (no server): `/auth/me` says who is signed in on the
 * application's page, everything else answers 404, as an empty account would.
 * The browser is the machine's Chrome (CI's runners carry one), or the one named by
 * `CHROME_PATH`, or Playwright's own when it is installed.
 */
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { build, preview, type PreviewServer } from 'vite'
import { chromium, type Browser, type Page } from 'playwright-core'
import { mkdtempSync, readFileSync, readdirSync, rmSync } from 'node:fs'
import type { Server } from 'node:http'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

// ── What this product has ────────────────────────────────────────────────────────────
const TOKEN_KEY = 'lecomptoirinvest-token'
const LANG_KEY = 'lecomptoir-lang'
const ME = {
  id: 'u1',
  role: 'admin',
  email: 'demo@example.com',
  account_name: 'Fonds Demo',
  sees_whole_fund: true,
  must_change_password: false,
  account_kind: null,
  account_kind_label: null,
  features: null,
}
/** Every page whose bar carries the language button, and the application's own bar. */
const PAGES: { name: string; path: string; signedIn?: boolean }[] = [
  { name: 'landing', path: '/' },
  { name: 'login', path: '/login' },
  { name: 'set-password', path: '/set-password/stub' },
  { name: 'pricing', path: '/pricing' },
  { name: 'privacy', path: '/privacy' },
  { name: 'app', path: '/guide', signedIn: true },
]
const WIDTHS = [320, 375, 1440]

// ── The longest language ─────────────────────────────────────────────────────────────
const frontend = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const textLength = (node: unknown): number =>
  typeof node === 'string'
    ? node.length
    : node && typeof node === 'object'
      ? Object.values(node).reduce<number>((sum, child) => sum + textLength(child), 0)
      : 0
const locales = path.join(frontend, 'src', 'i18n', 'locales')
const LONGEST = readdirSync(locales)
  .filter((f) => f.endsWith('.json'))
  .map((f) => ({ lang: f.slice(0, -'.json'.length), size: textLength(JSON.parse(readFileSync(path.join(locales, f), 'utf8'))) }))
  .sort((a, b) => b.size - a.size)[0].lang

// ── What a bar must hold, measured in the page ───────────────────────────────────────
/** The faults of every bar shown on the page, and of the page itself. */
const barFaults = (page: Page) =>
  page.evaluate(() => {
    const out: string[] = []
    const screen = document.documentElement.clientWidth
    if (document.documentElement.scrollWidth > screen) {
      out.push(`the page scrolls sideways by ${document.documentElement.scrollWidth - screen} px`)
    }
    const shown = (el: Element) => {
      const r = el.getBoundingClientRect()
      return el.checkVisibility({ visibilityProperty: true }) && r.width > 1 && r.height > 1
    }
    const labelOf = (el: Element) =>
      (el.getAttribute('aria-label') || el.textContent || el.tagName).trim().replace(/\s+/g, ' ').slice(0, 40)
    const bars = Array.from(document.querySelectorAll('header, [data-bar]')).filter(shown)
    if (bars.length === 0) out.push('no bar (header or data-bar)')
    for (const bar of bars) {
      const box = bar.getBoundingClientRect()
      if (box.left < -0.5 || box.right > screen + 0.5) {
        out.push(`the bar runs out of the screen by ${Math.round(Math.max(-box.left, box.right - screen))} px`)
      }
      // A header's single row, or the rows it wraps into: its children, or the one box
      // that holds them (a header's centred inner row).
      let row: Element = bar
      while (row.children.length === 1 && shown(row.children[0])) row = row.children[0]
      const rowBox = row.getBoundingClientRect()
      const items = Array.from(row.children).filter(shown)
      items.forEach((item, i) => {
        const r = item.getBoundingClientRect()
        const by = Math.max(rowBox.left - r.left, r.right - rowBox.right)
        if (by > 0.5) out.push(`« ${labelOf(item)} » runs out of the bar by ${Math.round(by)} px`)
        if (r.height > rowBox.height + 0.5) out.push(`« ${labelOf(item)} » is taller than the bar (${Math.round(r.height)} px)`)
        for (const other of items.slice(i + 1)) {
          const o = other.getBoundingClientRect()
          const x = Math.min(r.right, o.right) - Math.max(r.left, o.left)
          const y = Math.min(r.bottom, o.bottom) - Math.max(r.top, o.top)
          if (x > 0.5 && y > 0.5) out.push(`« ${labelOf(item)} » runs over « ${labelOf(other)} »`)
        }
      })
      // No text of the bar on two lines: each text's line boxes, counted by their top.
      const walker = document.createTreeWalker(bar, NodeFilter.SHOW_TEXT)
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const parent = node.parentElement
        if (!node.textContent?.trim() || !parent || !shown(parent)) continue
        const range = document.createRange()
        range.selectNodeContents(node)
        const lines = new Set(Array.from(range.getClientRects()).filter((r) => r.width > 0).map((r) => Math.round(r.top)))
        if (lines.size > 1) out.push(`« ${labelOf(parent)} » is written on ${lines.size} lines`)
      }
    }
    return Array.from(new Set(out))
  })

/** The language list, opened from every language button shown, stays on the screen. */
async function languageListFaults(page: Page): Promise<string[]> {
  const out: string[] = []
  const buttons = page.locator('button[aria-haspopup="menu"][title]:visible')
  for (let i = 0; i < (await buttons.count()); i++) {
    await buttons.nth(i).click()
    const list = page.locator('[role="menu"]:visible').first()
    await list.waitFor()
    const by = await list.evaluate((el) => {
      const r = el.getBoundingClientRect()
      return Math.round(Math.max(-r.left, r.right - document.documentElement.clientWidth))
    })
    if (by > 0) out.push(`the language list runs out of the screen by ${by} px`)
    await page.keyboard.press('Escape')
    await list.waitFor({ state: 'hidden' })
  }
  return out
}

/** A phone menu (a bar's button that opens and closes, not a list), opened, holds too. */
async function phoneMenuFaults(page: Page): Promise<string[]> {
  const toggle = page.locator('header button[aria-expanded]:not([aria-haspopup]):visible').first()
  if ((await toggle.count()) === 0) return []
  await toggle.click()
  const faults = [...(await barFaults(page)), ...(await languageListFaults(page))].map((f) => `menu opened: ${f}`)
  await toggle.click()
  return faults
}

// ── The application, built and served; a browser ─────────────────────────────────────
let server: PreviewServer
let browser: Browser
let base: string
let outDir: string

async function launch(): Promise<Browser> {
  const ways = [
    ...(process.env.CHROME_PATH ? [() => chromium.launch({ executablePath: process.env.CHROME_PATH })] : []),
    () => chromium.launch({ channel: 'chrome' }),
    () => chromium.launch(),
  ]
  const errors: string[] = []
  for (const way of ways) {
    try {
      return await way()
    } catch (e) {
      errors.push(String(e).split('\n')[0])
    }
  }
  throw new Error(`no browser to measure the bars in: ${errors.join(' | ')}`)
}

beforeAll(async () => {
  outDir = mkdtempSync(path.join(tmpdir(), 'bars-'))
  const nodeEnv = process.env.NODE_ENV
  process.env.NODE_ENV = 'production'
  try {
    await build({ root: frontend, logLevel: 'error', build: { outDir, emptyOutDir: true } })
  } finally {
    process.env.NODE_ENV = nodeEnv
  }
  server = await preview({
    root: frontend,
    logLevel: 'error',
    build: { outDir },
    preview: { host: '127.0.0.1', port: 4800 + Math.floor(Math.random() * 900), strictPort: false },
  })
  base = (server.resolvedUrls?.local[0] ?? '').replace(/\/$/, '')
  browser = await launch()
}, 600_000)

afterAll(async () => {
  // Chrome on Windows may never answer its own closing (measured: ten seconds and more,
  // the measures all taken): it is given five, then left to the end of the run.
  const settle = (done: Promise<unknown> | undefined) =>
    Promise.race([done, new Promise((r) => setTimeout(r, 5_000))])
  await settle(browser?.close())
  // The browser's kept-alive sockets would hold the server open past the hook's time.
  const http = server?.httpServer as Server | undefined
  http?.closeAllConnections()
  await settle(server?.close())
  if (outDir) rmSync(outDir, { recursive: true, force: true })
}, 60_000)

/** One page, its language and its account set, the API answered; only this server is
 *  reached (a request elsewhere, a script a proxy injects, is refused). */
async function pageFor(target: (typeof PAGES)[number]): Promise<Page> {
  const ctx = await browser.newContext({ viewport: { width: WIDTHS[0], height: 900 } })
  await ctx.addInitScript(
    ({ lang, langKey, tokenKey, signedIn }) => {
      localStorage.setItem(langKey, lang)
      if (signedIn) localStorage.setItem(tokenKey, 'stub-token')
    },
    { lang: LONGEST, langKey: LANG_KEY, tokenKey: TOKEN_KEY, signedIn: !!target.signedIn },
  )
  await ctx.route(
    (url) => url.origin !== base || url.pathname.startsWith('/api/'),
    (route) => {
      const url = new URL(route.request().url())
      if (url.origin !== base) return route.abort()
      return target.signedIn && /\/auth\/me$/.test(url.pathname)
        ? route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(ME) })
        : route.fulfill({ status: 404, contentType: 'application/json', body: '{"detail":"stub"}' })
    },
  )
  const page = await ctx.newPage()
  page.setDefaultTimeout(60_000)
  page.setDefaultNavigationTimeout(60_000)
  return page
}

describe(`every bar holds in its box, in the longest language (${LONGEST})`, () => {
  for (const target of PAGES) {
    it(`${target.name} at ${WIDTHS.join(', ')} px`, async () => {
      const faults: string[] = []
      const page = await pageFor(target)
      try {
        for (const width of WIDTHS) {
          await page.setViewportSize({ width, height: 900 })
          await page.goto(base + target.path, { waitUntil: 'load' })
          await page.locator('header, [data-bar]').first().waitFor()
          // The catalogue of a language loaded on demand, the account asked: settled, or
          // fifteen seconds on a loaded machine (the whole suite runs beside it).
          await page.waitForLoadState('networkidle', { timeout: 15_000 }).catch(() => {})
          await page.evaluate(() => document.fonts.ready)
          const found = [...(await barFaults(page)), ...(await languageListFaults(page)), ...(await phoneMenuFaults(page))]
          faults.push(...found.map((f) => `${target.name}, ${width} px: ${f}`))
        }
      } finally {
        await page.context().close()
      }
      expect(faults).toEqual([])
    }, 300_000)
  }
})
