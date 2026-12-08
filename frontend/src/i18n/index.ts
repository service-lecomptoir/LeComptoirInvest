import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import LanguageDetector from 'i18next-browser-languagedetector'
import fr from './locales/fr.json'
import en from './locales/en.json'
import es from './locales/es.json'
import ptBR from './locales/pt-BR.json'

/**
 * ⚠️ THE ENGLISH CATALOGUE IS WRITTEN BY HAND, and it is never generated from the French
 * one. The sister product's `i18n:sync` copies the French text into `en.json` when no
 * translation key is available, and the completeness check then passes on a file that is
 * entirely French. A green check over an untranslated catalogue is worse than a red one —
 * it is the only state in which nobody ever looks again. `npm run i18n:check` refuses an
 * English string identical to its French counterpart for exactly that reason.
 *
 * The storage key is shared with the rest of the house so somebody who picked English in
 * one product does not have to pick it again in the next.
 */
export const LANG_STORAGE_KEY = 'lecomptoir-lang'

export const SUPPORTED_LANGS = [
  { code: 'fr', label: 'Français' },
  { code: 'en', label: 'English' },
  // Latin-American Spanish and Brazilian Portuguese (the owner, 28 Nov 2026: « oui », the
  // four languages of the other products). « pt-BR » is a code of its own, the one the
  // server and the sister products use: a two-letter cut makes it « pt » and loses the
  // catalogue. A language is declared HERE and by its catalogue `locales/<code>.json`; a
  // guard holds the two equal, and the server's list too.
  { code: 'es', label: 'Español' },
  { code: 'pt-BR', label: 'Português (Brasil)' },
] as const

export type LangCode = (typeof SUPPORTED_LANGS)[number]['code']

/** The supported language a code stands for: the code itself when it is one of ours,
 *  else the language whose base it shares (« es-CO » reads Spanish, « pt » reads
 *  Brazilian Portuguese), else French, the fallback. THE one place that turns what a
 *  browser or an account says into a catalogue (never `.slice(0, 2)`). */
export function resolveLang(code?: string | null): LangCode {
  const raw = (code || '').trim()
  if (!raw) return 'fr'
  const exact = SUPPORTED_LANGS.find((l) => l.code.toLowerCase() === raw.toLowerCase())
  if (exact) return exact.code
  const base = raw.slice(0, 2).toLowerCase()
  const byBase = SUPPORTED_LANGS.find((l) => l.code.slice(0, 2) === base)
  return byBase ? byBase.code : 'fr'
}

/** The tag `Intl` writes a figure, a day and an amount with, for each language: the
 *  Spanish of Latin America (Colombia, where the owner works), Brazilian Portuguese. */
export const INTL_TAGS: Record<LangCode, string> = {
  fr: 'fr-FR',
  en: 'en-GB',
  es: 'es-CO',
  'pt-BR': 'pt-BR',
}

i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    // ⚠️ THE FOUR CATALOGUES SHIP WITH THE APPLICATION (about 75 KB each): a catalogue
    // loaded on demand needs the first render to wait for it, and every test that switches
    // language to wait too. Le Comptoir Immo, whose catalogues weigh 340 KB, loads them on
    // demand; here the weight does not yet justify it.
    resources: {
      fr: { translation: fr },
      en: { translation: en },
      es: { translation: es },
      'pt-BR': { translation: ptBR },
    },
    fallbackLng: 'fr',
    supportedLngs: SUPPORTED_LANGS.map((l) => l.code),
    // ⚠️ NOT `nonExplicitSupportedLngs`: it would cut « pt-BR » down to « pt », which is not
    // a supported code, and the screen would fall back to French (Le Comptoir Immo, 12 Sept
    // 2026). A browser set to « es-CO » still reads Spanish: the best-match lookup tries the
    // base language of a detected code.
    interpolation: { escapeValue: false },
    detection: {
      order: ['localStorage', 'navigator'],
      lookupLocalStorage: LANG_STORAGE_KEY,
      caches: ['localStorage'],
    },
  })

// The page says which language it is in (screen readers, the browser's own word breaking):
// « pt-BR » for a Brazilian reader, never the « fr » written in index.html.
const markPageLanguage = (lng: string) => {
  if (typeof document !== 'undefined') document.documentElement.lang = resolveLang(lng)
}
i18n.on('languageChanged', markPageLanguage)
markPageLanguage(i18n.resolvedLanguage || i18n.language)

/** Switch the UI language: the name the shared language picker calls in every product
 *  (`components/common/LanguageSwitcher.tsx`, the same file everywhere). The four catalogues
 *  ship with the application: nothing to load first. */
export async function setLanguage(code: string): Promise<void> {
  await i18n.changeLanguage(resolveLang(code))
}

export default i18n
