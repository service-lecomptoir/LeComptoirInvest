import { renderToStaticMarkup } from 'react-dom/server'
import { beforeAll, describe, expect, it, vi } from 'vitest'

vi.mock('@/api/client', () => ({ apiClient: { get: () => new Promise(() => {}), post: () => new Promise(() => {}) } }))

import i18n from '@/i18n'
import { BillingTermCard, BillingTermChoice } from './BillingTermCard'
import { termAmount, termsOf, waitingPlanName, type TermPrice } from './billingTerm'
import PAGE from '../../pages/Billing.tsx?raw'

/**
 * A plan paid by the month, the quarter, the half-year or the year, the card of Le Comptoir
 * Immo (the owner, 1 Dec 2026: the rates are set in a view of Alice, never in the code). The
 * rates and prices drawn here are the test's own: the component draws what Alice sends,
 * never a rate of its own.
 */
const terms: TermPrice[] = [
  { months: 1, discount_percent: 0, period_ht: 20, per_month_ht: 20 },
  { months: 3, discount_percent: 7, period_ht: 55.8, per_month_ht: 18.6 },
  { months: 12, discount_percent: 12.5, period_ht: 210, per_month_ht: 17.5 },
]

beforeAll(async () => {
  await i18n.changeLanguage('fr')
})

describe('the payment term', () => {
  it('draws each term Alice priced, its saving and its month, a round amount without ,00', () => {
    const html = renderToStaticMarkup(
      <BillingTermChoice terms={terms} value={3} onChange={() => {}} label="Durée de paiement" />,
    ).replace(new RegExp(`[${String.fromCharCode(0xa0, 0x202f)}]`, 'g'), ' ')
    expect(html).toContain('Mensuel')
    expect(html).toContain('Trimestriel')
    expect(html).toContain('Annuel')
    expect(html).toContain('Économisez 7 %')
    expect(html).toContain('Économisez 12,5 %')
    expect(html).toContain('20 €/mois')
    expect(html).toContain('18,60 €/mois')
    expect(html).toContain('210 € par an')
    expect(html).not.toContain('20,00')
    expect(html).toMatch(/aria-checked="true"[^>]*>.*Trimestriel/)
  })

  it('says nothing before Alice answered, nor for a plan without terms or a demonstration', () => {
    expect(renderToStaticMarkup(<BillingTermCard canChange />)).toBe('')
    expect(termsOf(null)).toEqual([])
    expect(termsOf({ current: { terms: [terms[0]] } })).toEqual([])
    expect(termsOf({ current: { terms }, is_demo: true })).toEqual([])
    expect(termsOf({ current: { terms } })).toHaveLength(3)
  })

  it('names a cheaper plan waiting for the renewal, from Alice’s offer', () => {
    const offer = { current: { id: 'p2', terms }, plans: [{ id: 'p1', name: 'Solo' }, { id: 'p2', name: 'Équipe' }] }
    expect(waitingPlanName({ ...offer, next_plan_id: 'p1' })).toBe('Solo')
    expect(waitingPlanName({ ...offer, next_plan_id: 'p2' })).toBeNull()
    expect(waitingPlanName(offer)).toBeNull()
  })

  it('says an amount in its money, in the reader’s language', () => {
    expect(termAmount(210, 'EUR', 'en')).toBe('€210')
    expect(termAmount(18.6, 'EUR', 'en')).toBe('€18.60')
  })

  it('stands on « Mon abonnement », under the plan', () => {
    expect(PAGE).toContain('<BillingTermCard')
    expect(PAGE.indexOf('<BillingTermCard')).toBeGreaterThan(PAGE.indexOf('<PlanChangeOffer'))
  })
})
