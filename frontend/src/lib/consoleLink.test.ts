import { describe, expect, it } from 'vitest'
import { exchangeOnce, readConsoleLink, withoutLink } from './consoleLink'
import login from '../pages/Login.tsx?raw'
import store from '../store/authStore.ts?raw'
import api from '../api/index.ts?raw'
import fr from '../i18n/locales/fr.json'
import en from '../i18n/locales/en.json'

/**
 * The console's sign-in link carries a code exchanged once for the session (7 Dec 2026),
 * or the code step when the holder's second factor is on (5 Nov 2026), both in the fragment.
 */
describe('the console sign-in link', () => {
  it('reads the code from the fragment, never a session from the query', () => {
    expect(readConsoleLink('#console_link=abc')).toEqual({ code: 'abc', twoFactor: null })
    expect(readConsoleLink('')).toEqual({ code: null, twoFactor: null })
    expect(login).not.toContain("get('token')")
  })

  it('reads the code step from the fragment', () => {
    expect(readConsoleLink('#two_factor=xyz')).toEqual({ code: null, twoFactor: 'xyz' })
  })

  it('takes a token out of the address bar and keeps the rest', () => {
    expect(withoutLink('?token=abc')).toBe('')
    expect(withoutLink('?token=abc&next=%2Fprojects')).toBe('?next=%2Fprojects')
  })

  it('exchanges a code once, whoever asks twice', async () => {
    let calls = 0
    const exchange = async (code: string) => {
      calls += 1
      return `session for ${code}`
    }
    const [one, two] = await Promise.all([exchangeOnce('c1', exchange), exchangeOnce('c1', exchange)])
    expect(one).toBe('session for c1')
    expect(two).toBe('session for c1')
    expect(calls).toBe(1)
  })

  it('is read by the sign-in page, which exchanges the code or opens the code step', () => {
    expect(login).toContain('readConsoleLink(location.hash)')
    expect(login).toContain('openConsoleLink(link.code)')
    expect(store).toContain('exchangeOnce(code')
    expect(api).toContain("'/auth/console-link'")
    expect(login).toContain('link.twoFactor')
    expect(login).toContain("t('login.errors.linkInvalid')")
  })

  it('says a refused link in both languages', () => {
    for (const catalogue of [fr, en] as Array<Record<string, any>>) {
      expect(catalogue.login.errors.linkInvalid).toBeTruthy()
    }
  })
})
