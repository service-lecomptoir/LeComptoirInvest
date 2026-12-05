import { useCallback, useEffect, useState } from 'react'
import { sentenceOf } from './planOffer'
import {
  PERIOD_KEYS,
  TERM_KEYS,
  TERM_ROUTES,
  termAmount,
  termDay,
  termRate,
  termsOf,
  waitingPlanName,
  type TermChosen,
  type TermOffer,
  type TermPrice,
  type TermRoutes,
} from './billingTerm'
import { PLAN_ACCENT, planHttp, useTermWords } from './planOfferHost'
import { PlanBubble, PlanButton, TermIcon } from './planOfferKit'

/**
 * The payment term on « Mon abonnement » (the owner, 1 Dec 2026): how the plan is paid, by the
 * month, the quarter, the half-year or the year, and the way to change it. The terms and their
 * prices are Alice's (her offer's current card); the change is hers too (`routes.term`, relayed
 * by this product's server): it starts with the first month not invoiced, or waits for the end
 * of a period paid in advance, which the card then says.
 *
 * 🔴 THE SAME CARD AS LE COMPTOIR IMMO'S, AND THE SAME FILE IN EVERY OTHER PRODUCT
 * (`billingTerm.ts` too); `planOfferKit.tsx` lends the product's bubble, buttons and icon,
 * `planOfferHost.ts` its words and its server.
 *
 * Nothing is said before Alice answered; a plan without terms (free, on quotation, a product
 * offering only the month) shows no card at all. The subscriber alone changes it.
 */
export function BillingTermCard({
  canChange,
  onChanged,
  reloadWith,
  routes = TERM_ROUTES,
}: {
  /** The page's own condition (a licence suspended): no button while false. The subscriber
   *  alone acts besides (`can_change` of the offer, decided by this product's server). */
  canChange: boolean
  onChanged?: () => void
  /** Anything the page reloads after a plan change: the card reads Alice's offer again. */
  reloadWith?: unknown
  routes?: TermRoutes
}) {
  const { t, language } = useTermWords()
  const [offer, setOffer] = useState<TermOffer | null>(null)
  const [editing, setEditing] = useState(false)
  const [chosen, setChosen] = useState(1)
  const [busy, setBusy] = useState(false)
  const [said, setSaid] = useState<{ ok: boolean; text: string } | null>(null)

  const load = useCallback(() => {
    planHttp
      .get<TermOffer>(routes.offer)
      .then(setOffer)
      .catch(() => setOffer({}))
  }, [routes.offer])

  useEffect(load, [load, reloadWith])

  const terms = termsOf(offer)
  if (!offer || terms.length === 0) return null
  const months = offer.billing_months ?? 1
  const waiting = offer.next_billing_months ?? null
  const plan = waitingPlanName(offer)
  const termWord = (m: number) => t(TERM_KEYS[m] ?? TERM_KEYS[1])
  const acts = canChange && offer.can_change !== false

  const open = () => {
    setChosen(waiting ?? months)
    setSaid(null)
    setEditing(true)
  }

  const save = async () => {
    setBusy(true)
    setSaid(null)
    try {
      const data = await planHttp.post<TermChosen>(routes.term, { billing_months: chosen })
      setEditing(false)
      setSaid({
        ok: true,
        text: data?.starts_on
          ? t('saved', { term: termWord(chosen), day: termDay(data.starts_on, language) })
          : t('savedNow', { term: termWord(chosen) }),
      })
      load()
      onChanged?.()
    } catch (error) {
      setSaid({ ok: false, text: sentenceOf(error, t('unavailable')) })
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="space-y-3 rounded-2xl border border-gray-100 bg-white p-4 sm:p-5">
      <div className="flex items-center gap-2">
        <TermIcon />
        <h2 className="text-sm font-semibold text-gray-900">{t('title')}</h2>
        <PlanBubble label={t('infoLabel')} text={t('info')} />
      </div>
      <p className="text-sm text-gray-700">{t('current', { term: termWord(months) })}</p>
      {waiting && waiting !== months && offer.renews_on && (
        <p className="text-sm text-gray-700">{t('waiting', { term: termWord(waiting), day: termDay(offer.renews_on, language) })}</p>
      )}
      {plan && offer.renews_on && (
        <p className="text-sm text-gray-700">{t('planWaiting', { plan, day: termDay(offer.renews_on, language) })}</p>
      )}
      {editing ? (
        <div className="space-y-3">
          <BillingTermChoice
            terms={terms}
            value={chosen}
            onChange={setChosen}
            currency={offer.current?.currency}
            label={t('title')}
            disabled={busy}
          />
          <p className="text-xs text-gray-500">{t('changeHint')}</p>
          <div className="flex flex-wrap justify-end gap-2">
            <PlanButton onClick={() => setEditing(false)} disabled={busy}>
              {t('cancel')}
            </PlanButton>
            <PlanButton tone="primary" onClick={() => void save()} disabled={busy || chosen === (waiting ?? months)}>
              {t('confirm')}
            </PlanButton>
          </div>
        </div>
      ) : (
        acts && (
          <div>
            <PlanButton onClick={open}>{t('choose')}</PlanButton>
          </div>
        )
      )}
      {said && (
        <p role={said.ok ? 'status' : 'alert'} className={`text-sm ${said.ok ? 'text-emerald-700' : 'text-red-700'}`}>
          {said.text}
        </p>
      )}
    </section>
  )
}

/**
 * The terms a plan may be paid for, one card each: the price brought back to a month, the
 * period's price, the saving. Every figure is ALICE'S (`terms`, priced from the rates of her
 * console): this product holds no rate and computes none. A round amount is said without
 * « ,00 ». Two columns on a phone, four on a computer; a radio group for the keyboard and the
 * screen readers.
 */
export function BillingTermChoice({
  terms,
  value,
  onChange,
  currency,
  label,
  disabled,
}: {
  terms: TermPrice[]
  value: number
  onChange: (months: number) => void
  currency?: string
  label: string
  disabled?: boolean
}) {
  const { t, language } = useTermWords()
  return (
    <div role="radiogroup" aria-label={label} className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {terms.map(term => {
        const chosen = term.months === value
        const money = (amount: number) => termAmount(amount, term.currency || currency || 'EUR', language)
        return (
          <button
            key={term.months}
            type="button"
            role="radio"
            aria-checked={chosen}
            disabled={disabled}
            onClick={() => onChange(term.months)}
            className={`min-w-0 rounded-xl border px-3 py-2 text-left transition-colors disabled:opacity-60 ${
              chosen ? `${PLAN_ACCENT.card} ring-2 ring-gray-900/10` : 'border-gray-200 bg-white hover:border-gray-300'
            }`}
          >
            <span className="block text-sm font-semibold text-gray-900">{t(TERM_KEYS[term.months] ?? TERM_KEYS[1])}</span>
            <span className="block text-sm text-gray-700">{t('perMonth', { amount: money(term.per_month_ht) })}</span>
            {term.months > 1 && PERIOD_KEYS[term.months] && (
              <span className="block text-xs text-gray-500">{t(PERIOD_KEYS[term.months], { amount: money(term.period_ht) })}</span>
            )}
            {term.discount_percent > 0 && (
              <span className="mt-1 inline-block rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">
                {t('save', { rate: termRate(term.discount_percent, language) })}
              </span>
            )}
          </button>
        )
      })}
    </div>
  )
}
