import { authApi } from '@/api'
import { useAuthStore } from '@/store/authStore'

/**
 * What the language picker does besides switching the screen, in this product: signed in, the
 * language is kept in the account at once (`POST /auth/me/locale`, best effort: a failure
 * never stops the switch), so the letters sent with no request behind them, by the scheduler,
 * follow the reader's language.
 *
 * The picker is a shared core (`components/common/LanguageSwitcher.tsx`, the same file in
 * every product): what belongs to the product lives here, under a name every product exports.
 */
export function useKeepLanguageInAccount(): (code: string) => void {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated)
  return (code: string) => {
    if (isAuthenticated) authApi.setLocale(code).catch(() => {})
  }
}
