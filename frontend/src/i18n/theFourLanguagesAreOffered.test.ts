/**
 * 🔴 INVEST SPEAKS THE FOUR LANGUAGES OF THE OTHER PRODUCTS (the owner, 28 Nov 2026: « oui »,
 * Spanish and Brazilian Portuguese besides French and English). Held here: the list of the
 * screen and the catalogues on disk are the same four, « pt-BR » is never cut to « pt »,
 * every figure, day and amount is written in the reader's language without its value
 * changing, and the colon follows each language's rule (a no-break space before it in
 * French only). The completeness of each catalogue is `i18n:check` and `catalogue.test`.
 */
import { afterEach, describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import i18n, { SUPPORTED_LANGS, resolveLang } from '@/i18n'
import { day, money, number, numericDay, percent } from '@/lib/format'
import { EVERY_CATALOGUE, flatten } from './everyCatalogue'

const SRC = join(__dirname, '..')

afterEach(async () => {
  await i18n.changeLanguage('fr')
})

describe('the four languages', () => {
  it('are offered by the language button, and each has its catalogue', () => {
    expect(SUPPORTED_LANGS.map((l) => l.code)).toEqual(['fr', 'en', 'es', 'pt-BR'])
    expect(Object.keys(EVERY_CATALOGUE).sort()).toEqual(['en', 'es', 'fr', 'pt-BR'])
    expect(SUPPORTED_LANGS.map((l) => l.label)).toEqual(['Français', 'English', 'Español', 'Português (Brasil)'])
  })

  it('resolve a browser or an account code to one of them, « pt-BR » whole', () => {
    expect(resolveLang('pt-BR')).toBe('pt-BR')
    expect(resolveLang('pt-br')).toBe('pt-BR')
    expect(resolveLang('pt')).toBe('pt-BR')
    expect(resolveLang('es-CO')).toBe('es')
    expect(resolveLang('en-US')).toBe('en')
    expect(resolveLang('nl')).toBe('fr')
    expect(resolveLang(null)).toBe('fr')
  })

  it('switch the screen to Spanish and to Brazilian Portuguese, no key left in French', async () => {
    await i18n.changeLanguage('es')
    expect(i18n.resolvedLanguage).toBe('es')
    expect(i18n.t('nav.dashboard')).not.toBe((EVERY_CATALOGUE.fr.nav as Record<string, string>).dashboard)
    await i18n.changeLanguage('pt-BR')
    expect(i18n.resolvedLanguage).toBe('pt-BR')
    expect(i18n.t('nav.dashboard')).not.toBe((EVERY_CATALOGUE.fr.nav as Record<string, string>).dashboard)
  })

  it('never cut the code of the current language in the button', () => {
    const picker = readFileSync(join(SRC, 'components', 'common', 'LanguageSwitcher.tsx'), 'utf8')
    expect(picker).toContain('const current = resolveLang(i18n.resolvedLanguage || i18n.language)')
    expect(picker).toContain("code === 'es'")
    expect(picker).toContain("code === 'pt-BR'")
  })
})

describe('figures, days and amounts', () => {
  const plain = (s: string) => s.replace(/[\u00a0\u202f]/g, ' ')

  it('are written as a Spanish reader writes them, the values unchanged', async () => {
    await i18n.changeLanguage('es')
    expect(plain(money(1234.5, 'EUR'))).toBe('EUR 1.234,50')
    expect(plain(money(3000000, 'XOF'))).toBe('XOF 3.000.000')
    expect(number(1234.5)).toBe('1.234,50')
    expect(percent(0.08)).toBe('8,00%')
    expect(numericDay('2026-10-01')).toBe('01/10/2026')
    expect(day('2026-10-01')).toMatch(/^01 de oct\.? de 2026$/)
  })

  it('are written as a Brazilian reader writes them, the values unchanged', async () => {
    await i18n.changeLanguage('pt-BR')
    expect(plain(money(1234.5, 'EUR'))).toBe('€ 1.234,50')
    expect(plain(money(-12.5, 'USD'))).toBe('-US$ 12,50')
    expect(number(1234.5)).toBe('1.234,50')
    expect(percent(0.08)).toBe('8,00%')
    expect(numericDay('2026-10-01')).toBe('01/10/2026')
    expect(day('2026-10-01')).toBe('01 de out. de 2026')
  })
})

describe('the colon', () => {
  it('has no space before it in Spanish nor in Brazilian Portuguese', () => {
    const wrong = ['es', 'pt-BR'].flatMap((lang) =>
      flatten(EVERY_CATALOGUE[lang])
        .filter(([, text]) => /[ \u00a0\u202f]:(?=\s|$)/.test(text))
        .map(([key, text]) => `${lang}:${key} ${text.slice(0, 60)}`),
    )
    expect(wrong, wrong.join(' | ')).toEqual([])
  })
})
