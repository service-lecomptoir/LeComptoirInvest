import { useEffect, type ReactNode } from 'react'
import { useAuthStore } from './store/authStore'
import { ConfirmHost } from './components/common/ConfirmHost'
import { Toasts } from './components/common/Toasts'
import { Spinner } from './components/ui'

/**
 * The frame of every screen: the session check, then the routes, the confirmations and the
 * toasts. The build pre-renders the public pages inside this very frame (`src/prerender`).
 */
export function AppFrame({ children }: { children: ReactNode }) {
  const { isInitializing, initialize } = useAuthStore()

  useEffect(() => {
    initialize()
  }, [initialize])

  if (isInitializing) {
    return (
      <div className="flex items-center justify-center min-h-screen bg-gray-50 text-brand-navy">
        <Spinner size={24} />
      </div>
    )
  }

  return (
    <>
      {children}
      <ConfirmHost />
      <Toasts />
    </>
  )
}
