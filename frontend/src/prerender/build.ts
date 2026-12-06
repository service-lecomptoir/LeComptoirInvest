import { PUBLIC_PAGES } from '@/lib/seo'
import { renderPage } from './render'
import { prerenderedFile, prerenderedPage } from './page'

/** Every file the build adds to `dist`, by path, from the shell Vite wrote (`index.html`). */
export async function prerenderedFiles(shell: string): Promise<Record<string, string>> {
  const files: Record<string, string> = {}
  for (const page of PUBLIC_PAGES) {
    const { head, body } = await renderPage(page.path)
    files[prerenderedFile(page.path)] = prerenderedPage(shell, page.path, head, body)
  }
  return files
}
