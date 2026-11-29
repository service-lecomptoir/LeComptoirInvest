/**
 * Every catalogue of `locales/`, by language code, read from the folder: the guards that
 * hold a rule « in every language » read this, so a language added is checked without a
 * line changed in any of them (four since 29 Nov 2026: fr, en, es, pt-BR).
 */
type Catalogue = { default: Record<string, unknown> }

const FILES = import.meta.glob<Catalogue>('./locales/*.json', { eager: true })

export const EVERY_CATALOGUE: Record<string, Record<string, unknown>> = Object.fromEntries(
  Object.entries(FILES).map(([path, module]) => [path.slice('./locales/'.length, -'.json'.length), module.default]),
)

/** A catalogue's texts as `[key, text]`, its nested keys joined by dots. */
export function flatten(node: unknown, prefix = ''): [string, string][] {
  if (typeof node === 'string') return [[prefix, node]]
  if (node && typeof node === 'object') {
    return Object.entries(node as Record<string, unknown>).flatMap(([k, v]) => flatten(v, prefix ? `${prefix}.${k}` : k))
  }
  return []
}
