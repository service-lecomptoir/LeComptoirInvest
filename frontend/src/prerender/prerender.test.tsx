import { StrictMode } from 'react'
import { describe, expect, it } from 'vitest'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'

import { AppFrame } from '@/AppFrame'
import i18n from '@/i18n'
import { routes } from '@/router'
import { CANONICAL_ORIGIN, PUBLIC_PAGES } from '@/lib/seo'
import nginx from '../../nginx-spa.conf?raw'
import { renderPage, renderToHtml } from './render'
import { prerenderedFile } from './page'
import { shouldHydrate } from './hydration'
import { prerenderedFiles } from './build'

/**
 * 🔴 THE PRE-RENDERED PAGE IS THE BROWSER'S FIRST RENDER, TO THE CHARACTER (SEO decision 3:
 * what the visitor sees does not move by a pixel). `main.tsx` hydrates the markup the build
 * wrote: if the browser's first render of the same address differed, React would throw the
 * markup away and draw again. So the build's render (static router) is compared with the
 * browser's tree (a data router) rendered on the same address, for every public page.
 */

const SHELL = Object.values(
  import.meta.glob('../../index.html', { query: '?raw', import: 'default', eager: true }),
)[0] as string

async function browserFirstRender(path: string): Promise<string> {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  return renderToHtml(
    <StrictMode>
      <AppFrame>
        <RouterProvider router={router} />
      </AppFrame>
    </StrictMode>,
  )
}

describe('a pre-rendered public page', () => {
  for (const page of PUBLIC_PAGES) {
    it(`${page.path} is what the browser renders first, in French`, async () => {
      const built = await renderPage(page.path)
      await i18n.changeLanguage('fr')
      expect(built.body.length).toBeGreaterThan(300)
      expect(built.body).toMatch(/<h1[^>]*>/)
      expect(built.body).toBe(await browserFirstRender(page.path))
    }, 60_000)
  }

  it('carries its fiche in place of the shell\'s title, description and noindex, and is marked for hydration', async () => {
    const files = await prerenderedFiles(SHELL)
    expect(Object.keys(files).sort()).toEqual(PUBLIC_PAGES.map((p) => prerenderedFile(p.path)).sort())
    for (const page of PUBLIC_PAGES) {
      const html = files[prerenderedFile(page.path)]
      expect(html.match(/<title>/g), page.path).toHaveLength(1)
      expect(html.match(/name="description"/g), page.path).toHaveLength(1)
      expect(html, page.path).toContain('<meta name="robots" content="index, follow" data-head />')
      expect(html, page.path).not.toContain('noindex')
      expect(html, page.path).toContain(`<link rel="canonical" href="${CANONICAL_ORIGIN}${page.path}" />`)
      expect(html, page.path).toContain(`<div id="root" data-prerendered="${page.path}">`)
      // No inline script: the edge's Content-Security-Policy allows none on this product.
      expect(html.match(/<script(?![^>]*type="(module|application\/ld\+json)")/g), page.path).toBeNull()
    }
    expect(files[prerenderedFile('/')]).toContain('"@type":"SoftwareApplication"')
  }, 120_000)

  it('the shell says noindex: it now answers only the pages that are not public', () => {
    expect(SHELL).toContain('<meta name="robots" content="noindex, nofollow" />')
    expect(SHELL).toContain('<style>#root[data-prerendered]{display:none}</style>')
  })
})

describe('the browser hydrates the pre-rendered markup', () => {
  it('only for a French visitor without a session, on the address it was rendered for', () => {
    expect(shouldHydrate('/', '/', 'fr', false)).toBe(true)
    expect(shouldHydrate('/privacy', '/privacy/', 'fr', false)).toBe(true)
    expect(shouldHydrate('/', '/', 'en', false)).toBe(false)
    expect(shouldHydrate('/', '/', 'fr', true)).toBe(false)
    expect(shouldHydrate('/', '/login', 'fr', false)).toBe(false)
    expect(shouldHydrate(null, '/', 'fr', false)).toBe(false)
  })
})

/** What the front's nginx answers (`nginx-spa.conf`), read as text: no nginx runs here. */
describe('the front answers', () => {
  it('a public page pre-rendered, then the files, then the shell, which says noindex', () => {
    expect(nginx).toContain('try_files /prerendered$uri/index.html $uri /index.html;')
    const shell = nginx.slice(nginx.indexOf('location = /index.html {'))
    expect(shell.slice(0, shell.indexOf('}'))).toContain('add_header X-Robots-Tag "noindex, nofollow" always;')
  })
})
