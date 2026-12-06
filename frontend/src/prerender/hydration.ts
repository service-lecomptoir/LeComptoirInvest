/**
 * Whether the browser HYDRATES the page the server sent, or draws over it.
 *
 * The pre-rendered markup is the first render of one visitor only: a French reader (the
 * build renders in French), without a stored session (with one, the first render is the
 * session check, then the account's own home), on the very address it was rendered for.
 * Anyone else gets the application drawn as before, on an emptied root: the markup was
 * hidden until now (`index.html`), so nobody sees it change.
 */
export function shouldHydrate(
  prerenderedPath: string | null,
  pathname: string,
  language: string | undefined,
  hasStoredSession: boolean,
): boolean {
  if (prerenderedPath === null || hasStoredSession) return false
  if (language !== 'fr') return false
  const bare = (p: string) => (p.length > 1 ? p.replace(/\/+$/, '') : p)
  return bare(prerenderedPath) === bare(pathname)
}
