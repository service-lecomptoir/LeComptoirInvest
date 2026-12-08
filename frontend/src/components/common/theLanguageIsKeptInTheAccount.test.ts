/**
 * 🔴 THE LANGUAGE CHOSEN IS KEPT IN THE ACCOUNT, AT ONCE (the owner, 28 Nov 2026; Le Comptoir
 * Immo's language button). The button only switched the screen: the account kept the
 * language of the last sign-in, and the letters sent with no request behind it (a password
 * link, a notice to an investor) went out in that one. Signed in, the button now tells the
 * server too (`POST /auth/me/locale`), best effort: a failure never stops the switch.
 */
import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

const SRC = join(__dirname, '..', '..')
const read = (rel: string) => readFileSync(join(SRC, rel), 'utf8')

describe('the language button', () => {
  it('keeps the language in the account of whoever is signed in', () => {
    // The picker is a shared core: what it does besides the screen is the product's, here.
    expect(read('components/common/LanguageSwitcher.tsx')).toContain('keepInAccount(code)')
    const picker = read('lib/keepLanguageInAccount.ts')
    expect(picker).toMatch(/useAuthStore\(\(?s\)? => s\.isAuthenticated\)/)
    expect(picker).toMatch(/if \(isAuthenticated\) authApi\.setLocale\(code\)\.catch\(\(\) => \{\}\)/)
  })

  it('asks the route that keeps it, silently', () => {
    expect(read('api/index.ts')).toMatch(/setLocale: \(locale: string\) =>\s+apiClient\.post<\{ locale: string \}>\('\/auth\/me\/locale', \{ locale \}, \{ skipErrorToast: true \}\)/)
  })
})
