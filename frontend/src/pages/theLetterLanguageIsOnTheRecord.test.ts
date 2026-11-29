import { describe, expect, it } from 'vitest'
import PAGE from './Investors.tsx?raw'
import API from '../api/index.ts?raw'
import { SUPPORTED_LANGS } from '@/i18n'

const LOCALES = import.meta.glob<{ default: Record<string, Record<string, unknown>> }>('../i18n/locales/*.json', {
  eager: true,
})

/**
 * 29 Nov 2026: the language a fund writes to an investor in (`investors.locale`) had no
 * screen and no route that wrote it. Pydantic dropped it on registration without a word, so
 * every investor without a portal account was written to in French, whatever they read.
 * The field is now on the register, at registration and afterwards, with its help under it.
 */
describe('the letter language is on the investor record', () => {
  it('is asked at registration and sent with the rest', () => {
    const form = PAGE.slice(PAGE.indexOf('function NewInvestor'))
    expect(form).toContain("<Field label={t('investors.letterLanguage')} hint={t('investors.letterLanguageHint')}>")
    expect(form).toContain('locale: locale || null,')
  })

  it('is changed afterwards through its own route, « not specified » being null, never « fr »', () => {
    expect(API).toContain('apiClient.put<Investor>(`/investors/${id}/language`, { locale })')
    const panel = PAGE.slice(PAGE.indexOf('function LetterLanguage'))
    expect(panel).toContain('investorsApi.setLanguage(investor.id, locale || null)')
    expect(panel).toContain("hint={t('investors.letterLanguageHint')}")
  })

  it('offers the languages the letters are written in, and only those', () => {
    expect(PAGE).toContain("{ value: '', label: t('investors.letterLanguageUnset') }")
    expect(PAGE).toContain('...SUPPORTED_LANGS.map((l) => ({ value: l.code, label: l.label }))')
    expect(SUPPORTED_LANGS.map((l) => l.code)).toEqual(['fr', 'en', 'es', 'pt-BR'])
  })

  it('in every language of the product', () => {
    for (const [file, mod] of Object.entries(LOCALES)) {
      const investors = mod.default.investors as Record<string, string>
      for (const key of ['letterLanguage', 'letterLanguageUnset', 'letterLanguageHint', 'letterLanguageTitle', 'letterLanguageRecorded']) {
        expect(investors[key], `${file}: investors.${key}`).toBeTruthy()
      }
    }
  })
})
