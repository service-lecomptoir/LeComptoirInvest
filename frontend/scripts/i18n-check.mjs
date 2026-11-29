/**
 * Every catalogue holds the SAME keys as the French one, and none is the French one.
 *
 * Four catalogues since 29 Nov 2026 (Spanish and Brazilian Portuguese, the owner's « oui »
 * of 28 Nov): every file of `src/i18n/locales/` is read, a language added needs no line here.
 *
 * ⚠️ THE SECOND CHECK IS THE ONE THAT EARNS ITS KEEP. Comparing key sets passes happily
 * over an `en.json` whose values were copied from `fr.json` — which is exactly what a
 * generated catalogue looks like, and exactly what the sister product shipped: without an
 * LLM key its `i18n:sync` writes the French text into the English file and the completeness
 * check goes green. So this one also refuses an English string that is byte-for-byte its
 * French counterpart.
 */
import { readFileSync, readdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const load = (lang) =>
  JSON.parse(readFileSync(join(here, '..', 'src/i18n/locales', `${lang}.json`), 'utf8'))

const flatten = (obj, prefix = '') =>
  Object.entries(obj).flatMap(([k, v]) =>
    v && typeof v === 'object' ? flatten(v, `${prefix}${k}.`) : [[`${prefix}${k}`, v]],
  )

const fr = Object.fromEntries(flatten(load('fr')))
const LANGS = readdirSync(join(here, '..', 'src/i18n/locales'))
  .filter((f) => f.endsWith('.json'))
  .map((f) => f.slice(0, -'.json'.length))
  .filter((lang) => lang !== 'fr')
  .sort()

// ⚠️ THE CRITERION IS THE WORD COUNT, NOT THE LENGTH. « Distributions » is thirteen
// characters and is the same word in both languages; a length threshold flagged it and
// would have taught whoever hit it to widen the exception list until the check meant
// nothing. Two languages agreeing on a WHOLE SENTENCE is what evidences a copy, and three
// words is where a sentence starts.
// 🔴 LA REGLE VIT DANS `src/i18n/copyRule.ts`, LUE PAR LES DEUX GARDES.
//
// Elle etait ecrite deux fois : ici et dans `src/i18n/catalogue.test.ts`. Elles n'avaient
// jamais diverge, et c'est pourquoi il fallait les reunir avant : corriger l'une laisse
// l'autre rouge, et la premiere chose qu'on fait devant une garde rouge qu'on croit avoir
// corrigee, c'est douter de la garde. Ajouter `brand.full` a fait tomber les deux.
//
// ⚠️ CE FICHIER EST DU `.mjs` ET NE PEUT PAS IMPORTER DU TypeScript sans outillage. Il
// lit donc les deux constantes DANS LA SOURCE, ce qui est moins elegant qu'un import et
// bien plus sur qu'une troisieme copie : si la source change, ce fichier suit ou echoue.
const rule = readFileSync(join(here, '..', 'src/i18n/copyRule.ts'), 'utf8')
const readConst = (name) => {
  const found = rule.match(new RegExp(`const ${name} = (.+)`))
  if (!found) {
    console.error(`copyRule.ts n'expose plus ${name} : la garde ne peut plus la lire.`)
    process.exit(1)
  }
  return found[1].replace(/\s*(\/\/.*)?$/, '').replace(/['"]/g, '')
}
const MIN_WORDS = Number(readConst('MIN_WORDS'))
const NEVER_TRANSLATED = readConst('NEVER_TRANSLATED')

const words = (value) => String(value).trim().split(/\s+/).length
// A value the screen fills in (`{{amount}}`) or a tag it renders (`<0>`, `<b>`): the
// translation carries the same ones, or the screen shows a hole or a raw marker.
const MARKERS = /\{\{\s*[\w.]+\s*\}\}|<\/?[\w]+\s*\/?>/g
const markers = (value) => (String(value).match(MARKERS) ?? []).map((m) => m.replace(/\s+/g, '')).sort().join(' ')

let failed = false
const report = (title, keys, render = (k) => `  ${k}`) => {
  if (!keys.length) return
  console.error(`${title} (${keys.length}) :`)
  keys.forEach((k) => console.error(render(k)))
  failed = true
}

for (const lang of LANGS) {
  const other = Object.fromEntries(flatten(load(lang)))
  const missing = Object.keys(fr).filter((k) => !(k in other))
  const extra = Object.keys(other).filter((k) => !(k in fr))
  const copied = Object.keys(fr).filter(
    (k) =>
      k in other &&
      fr[k] === other[k] &&
      words(fr[k]) >= MIN_WORDS &&
      !k.startsWith(NEVER_TRANSLATED),
  )
  const unlike = Object.keys(fr).filter((k) => k in other && markers(fr[k]) !== markers(other[k]))
  report(`Manquent dans ${lang}.json`, missing)
  report(`En trop dans ${lang}.json`, extra)
  report(`Recopies du francais dans ${lang}.json`, copied, (k) => `  ${k} = ${JSON.stringify(fr[k])}`)
  report(`Variables ou balises differentes du francais dans ${lang}.json`, unlike, (k) => `  ${k} : ${markers(fr[k])} / ${markers(other[k])}`)
}

if (failed) process.exit(1)
console.log(`i18n : ${Object.keys(fr).length} cles, ${LANGS.length + 1} catalogues alignes et distincts (fr, ${LANGS.join(', ')}).`)
