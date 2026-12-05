/**
 * The payment term of a plan: by the month, the quarter, the half-year or the year, with a
 * small rate taken off, the rates set in Alice's console and never in the code (the owner,
 * 1 Dec 2026). What the card reads and how it says it.
 *
 * 🔴 THE SAME FILE IN EVERY PRODUCT but Le Comptoir Immo, like `planOffer.ts`; the card is
 * `BillingTermCard.tsx`, the same everywhere too. This product holds NO RATE and computes no
 * price: the terms, their prices and the saving are Alice's answer (her offer's `current.terms`,
 * priced from her console « Durées d'abonnement »).
 */

/** One term a plan may be paid for, priced by Alice from her console's rates. */
export interface TermPrice {
  months: number
  discount_percent: number
  period_ht: number
  per_month_ht: number
  period_ttc?: number | null
  per_month_ttc?: number | null
  currency?: string
}

/** What the card reads in Alice's offer (`/internal/billing/plan-offer`, relayed as is). */
export interface TermOffer {
  current?: { id?: string; name?: string; terms?: TermPrice[]; currency?: string } | null
  plans?: { id: string; name: string }[]
  /** The term in force (1, 3, 6 or 12 months); absent from an older Alice: monthly. */
  billing_months?: number
  /** The term chosen for the next renewal. */
  next_billing_months?: number | null
  /** The day the period being paid ends (+1: the next payment). */
  renews_on?: string | null
  /** A cheaper plan waiting for that renewal. */
  next_plan_id?: string | null
  is_demo?: boolean
  /** Whether THIS account may act (the subscriber), decided by this product's server. */
  can_change?: boolean
}

/** Alice's answer to a term chosen. */
export interface TermChosen {
  billing_months: number
  starts_on: string | null
  waiting: boolean
}

/** Where the card reads the offer and sends the term, on this product's server. */
export interface TermRoutes {
  offer: string
  term: string
}

export const TERM_ROUTES: TermRoutes = {
  offer: '/billing/offer',
  term: '/billing/term',
}

/** The word of each term, under `billingTerm.*`. */
export const TERM_KEYS: Record<number, string> = {
  1: 'months1',
  3: 'months3',
  6: 'months6',
  12: 'months12',
}

/** How a period's price is said (« 57 € par trimestre »). */
export const PERIOD_KEYS: Record<number, string> = {
  3: 'perPeriod3',
  6: 'perPeriod6',
  12: 'perPeriod12',
}

/** The terms the card offers: none before Alice answered, none for a plan without terms (free,
 *  on quotation, a product offering only the month), none for a demonstration account. */
export function termsOf(offer: TermOffer | null): TermPrice[] {
  if (!offer || offer.is_demo || !offer.current) return []
  const terms = offer.current.terms ?? []
  return terms.length < 2 ? [] : terms
}

/** The name of a cheaper plan waiting for the renewal, when Alice's offer lists it. */
export function waitingPlanName(offer: TermOffer): string | null {
  if (!offer.next_plan_id || offer.next_plan_id === offer.current?.id) return null
  return offer.plans?.find(plan => plan.id === offer.next_plan_id)?.name ?? null
}

/** An amount in its money, a round one without « ,00 » (the owner's rule). */
export function termAmount(value: number, currency: string, language: string): string {
  const round = Number.isInteger(value)
  return new Intl.NumberFormat(language, {
    style: 'currency',
    currency,
    minimumFractionDigits: round ? 0 : 2,
    maximumFractionDigits: round ? 0 : 2,
  }).format(value)
}

/** A rate typed in Alice's console (two decimals at most), with the language's own sign. */
export function termRate(rate: number, language: string): string {
  return new Intl.NumberFormat(language, { style: 'percent', maximumFractionDigits: 2 }).format(rate / 100)
}

/** A day of Alice's (`YYYY-MM-DD`), in the reader's language. */
export function termDay(iso: string, language: string): string {
  return new Intl.DateTimeFormat(language, { dateStyle: 'long' }).format(new Date(`${iso.slice(0, 10)}T12:00:00`))
}
