/**
 * The HTML files the build writes besides the shell (`index.html`), made FROM the shell
 * Vite has just written: the same hashed scripts and styles. Pure string work, read by
 * `prerender.test.tsx`.
 */

const SHELL_TITLE = /<title>[^<]*<\/title>\s*/
const SHELL_DESCRIPTION = /<meta name="description" content="[^"]*" \/>\s*/
const SHELL_ROBOTS = /<meta name="robots" content="[^"]*" \/>\s*/
const EMPTY_ROOT = '<div id="root"></div>'

function replaceOnce(html: string, what: RegExp | string, by: string, label: string): string {
  const found = typeof what === 'string' ? html.includes(what) : what.test(html)
  if (!found) throw new Error(`The shell has no ${label}: index.html changed, src/prerender/page.ts must follow`)
  return html.replace(what, () => by)
}

/**
 * A public page: its fiche in place of the shell's title, description and `noindex`, its
 * markup in `#root`, marked with its address (`main.tsx` hydrates it only there).
 */
export function prerenderedPage(shell: string, path: string, head: string, body: string): string {
  let html = replaceOnce(shell, SHELL_DESCRIPTION, '', 'description')
  html = replaceOnce(html, SHELL_ROBOTS, '', 'robots tag')
  html = replaceOnce(html, SHELL_TITLE, `${head}\n    `, 'title')
  return replaceOnce(html, EMPTY_ROOT, `<div id="root" data-prerendered="${path}">${body}</div>`, 'empty #root')
}

/** Where a page's file lands in `dist`: « / » -> prerendered/index.html. */
export function prerenderedFile(path: string): string {
  return path === '/' ? 'prerendered/index.html' : `prerendered${path}/index.html`
}
