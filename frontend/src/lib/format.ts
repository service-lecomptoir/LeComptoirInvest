import i18n, { INTL_TAGS, resolveLang } from '@/i18n'
import { dayOf } from './day'

/**
 * Showing money, when the fund holds several currencies.
 *
 * 🔴 THE CURRENCY IS NEVER ASSUMED. Every amount this product handles carries its own,
 * because the treasury invariant holds per currency and a total mixing euros and CFA
 * francs is a balance nowhere. A formatter defaulting to EUR would print « 3 000 000 € »
 * over an XOF figure, and the number would be right while the label lied.
 *
 * ⚠️ AND THE MINOR UNIT IS NOT ALWAYS TWO. XOF has none: « 1 000,00 FCFA » is not a
 * currency amount, it is a euro habit applied to somebody else's money.
 */

/**
 * 🔴 THE ACTIVE LANGUAGE, NOT `fr-FR` HARD-CODED. The first version documented at length
 * that one must NEVER assume the currency... while hard-coding the locale three lines below.
 * Seen on screen on 18 August: the interface went entirely English and the date stayed
 * « 18 août 2029 ». The currency stays carried by the amount; the LANGUAGE comes from the
 * reader.
 *
 * ⚠️ Read on every call and never memoised: a module that captures the language at import
 * freezes it for the session, and the language selector no longer changes anything -- the
 * sibling product paid exactly that price.
 */
/**
 * ⚠️ THE EM DASH IS FORBIDDEN IN ANY VISIBLE TEXT, the empty-value mark included. It
 * carried one, repeated in six places: « c'est la marque de l'IA ». A plain hyphen says the
 * same thing, and the sibling product already writes it that way.
 */
export const EMPTY = '-'

/** The `Intl` tag of the reader's language: « es-CO » writes « 1.234,50 », « pt-BR » the
 *  same, the values never change, only their writing. */
export function activeLocale(): string {
  return INTL_TAGS[resolveLang(i18n.resolvedLanguage || i18n.language)]
}

const MINOR_UNITS: Record<string, number> = {
  XOF: 0, XAF: 0, JPY: 0, KRW: 0, RWF: 0, UGX: 0, VND: 0, CLP: 0, ISK: 0,
}

export function minorUnits(currency: string): number {
  return MINOR_UNITS[(currency || '').toUpperCase()] ?? 2
}

/** An amount with its currency. `locale` follows the browser unless told otherwise. */
export function money(amount: number | string | null | undefined, currency: string): string {
  const value = typeof amount === 'string' ? Number(amount) : (amount ?? 0)
  if (!Number.isFinite(value)) return '-'
  const digits = minorUnits(currency)
  try {
    return new Intl.NumberFormat(activeLocale(), {
      style: 'currency',
      currency: (currency || 'EUR').toUpperCase(),
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    }).format(value)
  } catch {
    // An unknown ISO code must still print a readable amount rather than throw.
    return `${new Intl.NumberFormat(activeLocale(), { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value)} ${currency}`
  }
}

/** A plain number, no currency. For counts and multiples. */
export function number(value: number | string | null | undefined, digits = 2): string {
  const v = typeof value === 'string' ? Number(value) : (value ?? 0)
  if (!Number.isFinite(v)) return '-'
  return new Intl.NumberFormat(activeLocale(), { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(v)
}

/** A pattern a day may be written with instead of the reader's words: `dd/MM/yyyy`, the
 *  banners' (the owner, 13 Nov 2026), the same in every language. */
export type DayPattern = 'dd/MM/yyyy'

/** A date as the user reads it. Empty rather than « Invalid Date ». `pattern`: written
 *  with that pattern rather than in the reader's words (« 15/12/2026 », not « 15 déc. »). */
export function day(value: string | null | undefined, pattern?: DayPattern): string {
  if (!value) return '-'
  // 🔴 `new Date(value)` PARSED A STORED DAY AS UTC MIDNIGHT, and no `timeZone` option
  // below makes that zone-less -- omitting it uses the DEVICE's zone. Every date in the
  // product therefore slid back a day for a reader west of Greenwich. `dayOf` reads a
  // bare day as LOCAL midnight, after which no rendering can move it.
  const d = dayOf(value)
  if (Number.isNaN(d.getTime())) return '-'
  if (pattern) {
    const two = (n: number) => String(n).padStart(2, '0')
    return pattern
      .replace('dd', two(d.getDate()))
      .replace('MM', two(d.getMonth() + 1))
      .replace('yyyy', String(d.getFullYear()))
  }
  return new Intl.DateTimeFormat(activeLocale(), { day: '2-digit', month: 'short', year: 'numeric' }).format(d)
}

/** A day in figures, « 01/10/2026 »: the way a text's effective date is quoted. */
export function numericDay(value: string | null | undefined): string {
  if (!value) return '-'
  const d = dayOf(value)
  if (Number.isNaN(d.getTime())) return '-'
  return new Intl.DateTimeFormat(activeLocale(), { day: '2-digit', month: '2-digit', year: 'numeric' }).format(d)
}

/**
 * An INSTANT, with its time, in the reader's clock: « 02/10/2026 09:30 ».
 *
 * ⚠️ NOT `day()`. An instant has a zone, and the moment somebody accepted a text is read in
 * the device's own clock (this product records no time zone per account): the date alone
 * would hide the hour a dispute turns on.
 */
export function instant(value: string | null | undefined): string {
  if (!value) return '-'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return '-'
  return new Intl.DateTimeFormat(activeLocale(), {
    day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit',
  }).format(d)
}

/** A percentage from a fraction: « 8,00 % » in French (no-break space), « 8.00% » in English,
 *  « 8,00% » in Spanish and Brazilian Portuguese, as the server writes it in the letters
 *  (`app/core/display.py`). */
export function percent(fraction: number | null | undefined, digits = 2): string {
  if (fraction === null || fraction === undefined || !Number.isFinite(fraction)) return '-'
  const figure = number(fraction * 100, digits)
  return activeLocale() === 'fr-FR' ? `${figure}\u00a0%` : `${figure}%`
}
