# What a search engine reads of Invest

The owner's SEO decisions of 27 Nov 2026 (« 1, 2, 3 ok, A oui, C plus tard »), the same
as Le Comptoir Immo's and Compta's (`docs/WHAT_A_SEARCH_ENGINE_READS.md` there), brought
to Invest by chantier A5 of 5 Dec 2026. Before them `robots.txt` and `sitemap.xml`
answered with the application's HTML, and a robot without JavaScript read an empty
`#root` under the shell's title and description on every address.

| Address | Indexed | Fiche (title, description, Open Graph, canonical) | Structured data |
|---|---|---|---|
| `/` (a visitor without a session) | yes | `src/lib/seo.ts` | `SoftwareApplication` with the plans' `Offer`s, `FAQPage` |
| `/pricing` | yes | `src/lib/seo.ts` | none |
| `/privacy` | yes | `src/lib/seo.ts` | none |
| everything else | no | `noindex, nofollow`, no card, no canonical | none |

- **Official name (decision A):** every canonical, `og:url` and sitemap address is
  `https://invest.lecomptoir-services.com`, whatever name served the page.
- **One function writes the head:** `applyHead` (`src/lib/seo.ts`). A public page calls
  `usePublicPageHead(path)`; the sign-in page, the password link and the signed-in frame
  (`Shell`) call `usePrivatePage()`, which says `noindex` and drops what a public page left.
  The landing's former `useLandingSeo` is gone: one writer of the head.
- **The offers** are the plans the pricing section shows (`/public/plans`, Alice's prices,
  in euros), once read; a plan on quotation is not an offer, and no plan read means no offer.
- **Pre-rendered at build time (decision 3):** `scripts/prerenderPlugin.mjs` renders the
  public pages in French with the very routes and frame the browser uses
  (`src/prerender`), the fiche in the `<head>` (`headMarkup`), into
  `dist/prerendered/<page>/index.html`. The front's nginx (`nginx-spa.conf`) serves that
  file first, then the build's files, then the shell `index.html`, which says
  `noindex, nofollow` (meta and `X-Robots-Tag`). `main.tsx` hydrates the served markup for a
  French visitor without a session on that address, and draws the application over it for
  anyone else; the markup stays hidden until then, so no screen moves. No inline script:
  the edge's Content-Security-Policy is unchanged.
- **`robots.txt`** (`frontend/public`) disallows the API, the sign-in, the password link and
  the signed-in space; **`sitemap.xml`** lists the public pages.
- **The guards:** `frontend/src/lib/publicPagesAreTheOnlyIndexedOnes.test.ts` reads the
  router AND its sign-in guard (`RequireAuth` shows the landing at `/` to a visitor and sends
  any other address to `/login`): the public pages are exactly the landing and the pages
  outside that frame without a token, they write their fiche, are in the sitemap and
  allowed by `robots.txt`; every other route is disallowed and says `noindex`.
  `frontend/src/prerender/prerender.test.tsx` holds the build's render equal to the
  browser's first render of each public page, character for character.
- **Language:** the fiche follows the reader's language in the browser; the pre-rendered
  page is French (decision C, later: no address per language, no `hreflang`).
- **Image:** `frontend/public/og-image.png`, 1200 x 630, the logo and the product's name.
- **Audience:** measured apart, by `usePublicPageAudience` (`src/lib/audience.ts`), never by
  the pre-rendering.
