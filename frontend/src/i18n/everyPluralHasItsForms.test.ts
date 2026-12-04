/**
 * A pluralised entry holds every form its language asks for.
 *
 * 🔴 FRENCH, SPANISH AND PORTUGUESE HAVE A THIRD FORM, « many » (measured 4 Dec 2026, with
 * the i18next of this product). `Intl.PluralRules` files 1 000 000 (and every round million)
 * under `many` in fr, es and pt-BR, and i18next then looks for `key_many`, then `key`, never
 * `key_other`: the fourteen pluralised entries of the catalogues held `_one` and `_other`
 * only, so a plan of a million investors printed `billing.investorLimit`, the raw key, and
 * `investors.blockedTitle` printed its singular for a million files. Every form of
 * `pluralCategories` is now written; `one` may stay the bare key (the house's older style,
 * read by i18next after `key_one`).
 *
 * The categories are read from `Intl`, never listed here: a language added is held to its own
 * rules without a line changed.
 */
import { describe, expect, it } from 'vitest'
import { EVERY_CATALOGUE, flatten } from './everyCatalogue'

const SUFFIX = /_(zero|one|two|few|many|other)$/

/** The entries of `texts` that miss a plural form `lang` asks for, as `key_form`. */
function missingForms(lang: string, texts: Record<string, string>): string[] {
  const categories = new Intl.PluralRules(lang).resolvedOptions().pluralCategories
  const bases = new Set(Object.keys(texts).filter((k) => SUFFIX.test(k)).map((k) => k.replace(SUFFIX, '')))
  const missing: string[] = []
  for (const base of bases) {
    for (const form of categories) {
      const held = `${base}_${form}` in texts || (form === 'one' && base in texts)
      if (!held) missing.push(`${base}_${form}`)
    }
  }
  return missing.sort()
}

describe('every pluralised entry holds the forms of its language', () => {
  it.each(Object.keys(EVERY_CATALOGUE))('%s', (lang) => {
    const texts = Object.fromEntries(flatten(EVERY_CATALOGUE[lang]))
    expect(missingForms(lang, texts)).toEqual([])
  })

  it('the guard can fail', () => {
    const texts = { 'a.count_one': '{{count}} ligne', 'a.count_other': '{{count}} lignes' }
    expect(missingForms('fr', texts)).toEqual(['a.count_many'])
    expect(missingForms('en', texts)).toEqual([])
    expect(missingForms('fr', { 'b.n': '{{count}} dossier', 'b.n_other': '{{count}} dossiers' })).toEqual(['b.n_many'])
  })
})
