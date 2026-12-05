import { useTranslation } from 'react-i18next'
import { apiClient } from '@/api/client'
import { INTL_TAGS, resolveLang } from '@/i18n'

/**
 * The words and the server `PlanChangeOffer` uses in THIS product (`planOfferKit.tsx`
 * holds its window, fields, bubble and buttons): kept apart so the kit exports components only.
 */

/** The words under `planChange`, in the reader's language, and the `Intl` tag its amounts
 *  and days are written with (« es-CO », « pt-BR »: the same as every other screen). */
export function usePlanWords(): { t: (key: string, vars?: Record<string, unknown>) => string; language: string } {
  const { t, i18n } = useTranslation()
  return { t: (key, vars) => String(t(`planChange.${key}`, vars ?? {})), language: INTL_TAGS[resolveLang(i18n.language)] }
}

/** The words under `billingTerm` (the payment term's card), in the reader's language. */
export function useTermWords(): { t: (key: string, vars?: Record<string, unknown>) => string; language: string } {
  const { t, i18n } = useTranslation()
  return { t: (key, vars) => String(t(`billingTerm.${key}`, vars ?? {})), language: i18n.language }
}

export const planHttp = {
  get: async <T,>(url: string): Promise<T> => (await apiClient.get<T>(url, { skipErrorToast: true })).data,
  post: async <T,>(url: string, body: unknown): Promise<T> =>
    (await apiClient.post<T>(url, body, { skipErrorToast: true })).data,
}

/** The current plan's mark, in the product's colour. */
export const PLAN_ACCENT = {
  card: 'border-brand-teal bg-brand-teal/5',
  badge: 'bg-brand-teal/10 text-brand-teal',
}
