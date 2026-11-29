import { describe, expect, it } from 'vitest'
import SECTION from './LetterLanguageSection.tsx?raw'
import PROFILE from './MyProfile.tsx?raw'
import API from '../../api/index.ts?raw'

const LOCALES = import.meta.glob<{ default: Record<string, Record<string, unknown>> }>('../../i18n/locales/*.json', {
  eager: true,
})

/**
 * 29 Nov 2026: « the company's language », the step of the letters' chain after the
 * investor's record, was the language of the company ACCOUNT at its last sign-in. Nothing
 * let the company choose it. It is now a setting of the company, on « Mon profil », beside
 * the look of its e-mails.
 */
describe('the company chooses the language of its letters', () => {
  it('reads and writes the company setting, « not chosen » being null, never « fr »', () => {
    expect(API).toContain("apiClient.get<LetterLanguage>('/account/letter-language')")
    expect(API).toContain("apiClient.put<LetterLanguage>('/account/letter-language', { letter_locale: code }")
    expect(SECTION).toContain('accountApi.setLetterLanguage(chosen || null)')
  })

  it('offers the four languages of the letters, and says what « not chosen » does today', () => {
    expect(SECTION).toContain('...SUPPORTED_LANGS.map((l) => ({ value: l.code, label: l.label }))')
    expect(SECTION).toContain("t('companyLanguage.unset', { language: languageName(current?.fallback) })")
  })

  it('carries its help under the field', () => {
    expect(SECTION).toContain("<Field label={t('companyLanguage.field')} hint={t('companyLanguage.hint')}>")
  })

  it('is shown to those who run the fund only', () => {
    expect(PROFILE).toContain('{seesWholeFund && <LetterLanguageSection />}')
  })

  it('in every language of the product', () => {
    for (const [file, mod] of Object.entries(LOCALES)) {
      const block = mod.default.companyLanguage as Record<string, string>
      for (const key of ['title', 'lead', 'field', 'unset', 'hint', 'saved', 'loading']) {
        expect(block?.[key], `${file}: companyLanguage.${key}`).toBeTruthy()
      }
      expect(block.unset, `${file}: companyLanguage.unset`).toContain('{{language}}')
    }
  })

  it('the public FAQ says the investor\'s language is chosen in the register', () => {
    const said: Record<string, string> = {
      'fr.json': 'choisie dans le registre',
      'en.json': 'chosen in the register',
      'es.json': 'elegido en el registro',
      'pt-BR.json': 'escolhido no registro',
    }
    for (const [file, mod] of Object.entries(LOCALES)) {
      const name = file.split('/').pop() as string
      const landing = mod.default.landing as { faq: { items: Record<string, { a: string }> } }
      expect(landing.faq.items.languages.a, file).toContain(said[name])
    }
  })
})
