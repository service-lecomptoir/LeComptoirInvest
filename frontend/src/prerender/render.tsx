import { StrictMode } from 'react'
import type { ReactNode } from 'react'
import { renderToReadableStream } from 'react-dom/server.browser'
import { createStaticHandler, createStaticRouter, StaticRouterProvider } from 'react-router-dom'
import i18n from '@/i18n'
import { AppFrame } from '@/AppFrame'
import { routes } from '@/router'
import { headMarkup, pageHead, publicPage } from '@/lib/seo'

/**
 * 🔴 THE PUBLIC PAGES, RENDERED AT BUILD TIME (SEO decision 3 of 27 Nov 2026, chantier A5 of
 * 5 Dec 2026; the mechanism of the property product). A robot that runs no JavaScript, a
 * link preview, read the SPA as an empty `#root`. The build renders each public page with
 * the very routes and frame the browser uses, in French, and the browser HYDRATES that
 * markup instead of drawing the page again (`main.tsx`).
 *
 * Run by the Vite plugin of `vite.config.ts` once the bundle is written, in Node, through
 * Vite's own module loader: the same aliases, the same JSON catalogues, no second build.
 */

/** The markup a tree gives once it has fully rendered. */
export async function renderToHtml(tree: ReactNode): Promise<string> {
  const stream = await renderToReadableStream(tree, {
    onError(error) {
      throw error
    },
  })
  await stream.allReady
  return new Response(stream).text()
}

/** The tree of `main.tsx` (`<StrictMode><App /></StrictMode>`), with a static router at `path`. */
export async function pageTree(path: string): Promise<ReactNode> {
  const handler = createStaticHandler(routes)
  const context = await handler.query(new Request(`http://prerender${path}`))
  if (context instanceof Response) throw new Error(`${path} redirects: not a page to pre-render`)
  const router = createStaticRouter(handler.dataRoutes, context)
  return (
    <StrictMode>
      <AppFrame>
        <StaticRouterProvider router={router} context={context} hydrate={false} />
      </AppFrame>
    </StrictMode>
  )
}

export interface Prerendered {
  /** The markup of `#root`. */
  body: string
  /** The fiche, for the `<head>`. */
  head: string
}

/** A public page, in French: the markup of its root and the tags of its head. */
export async function renderPage(path: string): Promise<Prerendered> {
  const page = publicPage(path)
  if (!page) throw new Error(`${path} is not a public page (lib/seo.ts)`)
  await i18n.changeLanguage('fr')
  const body = await renderToHtml(await pageTree(path))
  return { body, head: headMarkup(pageHead(page, i18n.t, 'fr')) }
}
