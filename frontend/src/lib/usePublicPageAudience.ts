import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { useAuthStore } from '@/store/authStore'
import { measurePublicPage } from './audience'

/**
 * The audience of a public page (lib/audience.ts): « this page was seen », once per page
 * shown, not again when the reader only changes language, never for a signed-in person
 * (the application is never measured). Called by the public pages only: the landing, the
 * prices and the privacy notice.
 */
export function usePublicPageAudience(page: string): void {
  const { i18n } = useTranslation()
  const signedIn = useAuthStore((s) => s.isAuthenticated)
  const langRef = useRef(i18n.resolvedLanguage || i18n.language || 'fr')
  langRef.current = i18n.resolvedLanguage || i18n.language || 'fr'
  useEffect(() => {
    if (!signedIn) measurePublicPage(page, langRef.current)
  }, [page, signedIn])
}
