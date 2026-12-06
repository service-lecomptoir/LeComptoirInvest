import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.tsx'
import './index.css'
import { rememberArrival } from './lib/audience'
import i18n from './i18n' // French by default, the other catalogues beside it
import { shouldHydrate } from './prerender/hydration'
import { hasStoredSession } from './store/authStore'

// Where this visit came from (a site, a campaign, a partner's link), read from the address
// the application opened on and kept in memory only: the public pages carry it
// (lib/audience.ts). Read before any route tidies the address.
rememberArrival()

// After a deployment, a tab left open may ask for a chunk whose hash has changed.
// Reload once (guarded against a loop) rather than show an application error.
window.addEventListener('vite:preloadError', () => {
  const KEY = 'chunk-reload-ts'
  const last = Number(sessionStorage.getItem(KEY) || '0')
  if (Date.now() - last > 10000) {
    sessionStorage.setItem(KEY, String(Date.now()))
    window.location.reload()
  }
})

// 🔴 A PUBLIC PAGE ARRIVES PRE-RENDERED (SEO, chantier A5 of 5 Dec 2026): its markup is in
// `#root`, hidden until here (index.html). The French visitor without a session gets that
// markup hydrated, the very tree the build rendered; anyone else, the application drawn on
// an emptied root, as before. Either way the root is shown only once React holds it.
const root = document.getElementById('root')!
const tree = (
  <React.StrictMode>
    <App />
  </React.StrictMode>
)
const prerendered = root.getAttribute('data-prerendered')
if (shouldHydrate(prerendered, window.location.pathname, i18n.resolvedLanguage, hasStoredSession())) {
  ReactDOM.hydrateRoot(root, tree)
} else {
  root.replaceChildren()
  ReactDOM.createRoot(root).render(tree)
}
root.removeAttribute('data-prerendered')
