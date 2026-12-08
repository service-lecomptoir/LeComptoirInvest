/**
 * 🔴 THE LANGUAGE PICKER IS A SHARED CORE (8 Dec 2026, one need, one code). Seven products
 * carried `LanguageSwitcher.tsx` in four versions: two flags more in one, the language of
 * each entry in four, another way of switching in one, another flag of Brazil in one, no
 * account in one. A fix made in one stayed in one. It is now the same file, byte for byte,
 * in every product that offers a language, Immo's being the reference: this test pins its
 * SHA-256 (line ends read as LF), and Portail360's batch « Noyaux communs à jour » compares
 * every copy with the reference.
 *
 * What belongs to the product stays out of the core, behind names every product exports:
 * `@/i18n` (its languages, `resolveLang`, `setLanguage`), `@/lib/keepLanguageInAccount`
 * (what the switch does besides the screen) and the Tailwind colour `brand-ink`.
 */
import { describe, expect, it } from 'vitest'
import RAW from './LanguageSwitcher.tsx?raw'

//: The file as the repository holds it: line ends read as LF, whatever the checkout wrote.
const CORE = RAW.replace(/\r\n/g, '\n')

//: 🔴 THE SAME FILE IN EVERY PRODUCT THAT OFFERS A LANGUAGE, Immo's being the reference.
const SHARED_CORE_SHA256 = '3de241743824e1c820e3d0b8ccd8f4ed29f92ab1a0a9b60a0a6f6acd5e69f16e'

async function sha256(text: string): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text))
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('')
}

describe('the language picker', () => {
  it('is the shared core, byte for byte', async () => {
    expect(await sha256(CORE)).toBe(SHARED_CORE_SHA256)
  })

  it('names no product: a product inside the core would make the copies differ again', () => {
    for (const name of ['Immo', 'BTP', 'Compta', 'Invest', 'PDF', 'SI', 'Syndic', 'Market', 'RH', 'Alice']) {
      expect(CORE, name).not.toMatch(new RegExp(`\\b${name}\\b`))
    }
  })

  it('takes from the product only the names every product exports', () => {
    const imports = Array.from(CORE.matchAll(/^import .* from '([^']+)'$/gm), (m) => m[1])
    expect(imports).toEqual(['react', 'lucide-react', 'react-i18next', '@/i18n', '@/lib/keepLanguageInAccount'])
  })
})
