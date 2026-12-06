// The public pages, pre-rendered once the bundle is written (SEO decision 3 of 27 Nov 2026,
// chantier A5 of 5 Dec 2026; the same plugin as the property product's).
//
// Vite's own module loader runs `src/prerender/build.ts` in this Node: the same aliases,
// JSON catalogues and routes as the bundle, React's server renderer, no browser and no
// service. The files land next to the shell (`dist/prerendered/...`),
// where the front's nginx serves them first (nginx-spa.conf). `vite preview` serves them the
// same way, so the visual check and a local preview read the pages a robot reads.
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'

/** @returns {import('vite').Plugin} */
export function prerenderPublicPages() {
  let root = ''
  let outDir = ''
  let ssrBuild = false
  return {
    name: 'prerender-public-pages',
    // The build writes the pages, the preview serves them; the dev server knows neither.
    apply: (_config, env) => env.command === 'build' || !!env.isPreview,
    configResolved(config) {
      root = config.root
      outDir = resolve(config.root, config.build.outDir)
      ssrBuild = !!config.build.ssr
    },
    async closeBundle() {
      if (ssrBuild) return
      const { createServer } = await import('vite')
      const server = await createServer({
        root,
        configFile: false,
        logLevel: 'error',
        appType: 'custom',
        resolve: { alias: { '@': join(root, 'src') } },
        server: { middlewareMode: true, hmr: false, watch: null },
        optimizeDeps: { noDiscovery: true, include: [] },
        // The router's package ships CommonJS for Node; its ES module build is the one
        // whose named exports Vite's loader can read.
        ssr: { noExternal: ['react-router-dom', 'react-router'], resolve: { conditions: ['module-sync'] } },
      })
      try {
        const shell = readFileSync(join(outDir, 'index.html'), 'utf8')
        const { prerenderedFiles } = await server.ssrLoadModule('/src/prerender/build.ts')
        const files = await prerenderedFiles(shell)
        for (const [path, html] of Object.entries(files)) {
          const target = join(outDir, path)
          mkdirSync(dirname(target), { recursive: true })
          writeFileSync(target, html, 'utf8')
        }
        console.log(`pre-rendered: ${Object.keys(files).join(', ')}`)
      } finally {
        await server.close()
      }
    },
    // `vite preview` answers like the front's nginx: a pre-rendered page first, then the
    // files, then the shell.
    configurePreviewServer(server) {
      server.middlewares.use((req, _res, next) => {
        if (req.method !== 'GET' && req.method !== 'HEAD') return next()
        const url = new URL(req.url ?? '/', 'http://preview')
        const page = join(server.config.build.outDir, 'prerendered', url.pathname, 'index.html')
        const absolute = resolve(server.config.root, page)
        if (existsSync(absolute) && statSync(absolute).isFile()) {
          req.url = `/${join('prerendered', url.pathname, 'index.html').replace(/\\/g, '/')}${url.search}`
        }
        next()
      })
    },
  }
}
