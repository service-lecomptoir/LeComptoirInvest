import type { ReactElement } from 'react'
import { Navigate, Outlet, useLocation, type RouteObject } from 'react-router-dom'
import { Shell } from '@/components/layout/Shell'
import { TermsGate } from '@/components/terms/TermsGate'
import { useAuthStore } from '@/store/authStore'
import { loginFor } from '@/lib/nextPath'
import { SUBSCRIPTION_ROUTE } from '@/api/client'
import Login from '@/pages/Login'
import Landing from '@/pages/Landing'
import Pricing from '@/pages/Pricing'
import Privacy from '@/pages/Privacy'
import SetPassword from '@/pages/SetPassword'
import MyProfile from '@/pages/profile/MyProfile'
import Dashboard from '@/pages/Dashboard'
import Treasury from '@/pages/Treasury'
import Projects from '@/pages/Projects'
import Distributions from '@/pages/Distributions'
import Investors from '@/pages/Investors'
import Subscriptions from '@/pages/Subscriptions'
import Portfolio from '@/pages/Portfolio'
import Calls from '@/pages/Calls'
import MyDistributions from '@/pages/MyDistributions'
import StatementPage from '@/pages/Statement'
import Billing from '@/pages/Billing'
import Performance from '@/pages/Performance'
import LateCalls from '@/pages/LateCalls'
import Funds from '@/pages/Funds'
import Guide from '@/pages/Guide'

/* eslint-disable react-refresh/only-export-components -- this file IS the route
   table: it exports `routes` beside the four guard components that only make
   sense next to it. Fast refresh reloads the whole tree on a change here anyway. */

// 🔴 THE PROFILE IS ALSO THE DOOR OF THE FORCED CHANGE, and that is why there is
// only one constant. The password is a SECTION there: two screens, one to introduce
// oneself and the other to change one's password, would have let the forced change
// land on a page without context, the very one a brand-new account sees first.
// See pages/profile/MyProfile.tsx.
const PROFILE_ROUTE = '/profile'

function RequireAuth() {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated)
  const mustChangePassword = useAuthStore((s) => s.mustChangePassword)
  const subscriptionSuspended = useAuthStore((s) => s.subscriptionSuspended)
  const subscriptionEnded = useAuthStore((s) => s.subscriptionEnded)
  const location = useLocation()

  // ⚠️ THE WAY BACK TRAVELS WITH THE READER (`?next=`): the « Mon abonnement » link the
  // console e-mails lands here without a session, and must reach `/billing` once signed in.
  if (!isAuthenticated) {
    // 🔴 `/` IS THE PUBLIC HOME PAGE FOR A VISITOR, as on Le Comptoir Immo: what the product
    // does, its plans and its questions. Signed in, `/` stays the account's home (below).
    // Every other address still sends the visitor to the sign-in, with the way back.
    if (location.pathname === '/') return <Landing />
    return <Navigate to={loginFor(`${location.pathname}${location.search}${location.hash}`)} replace />
  }

  // 🔴 THE FORCED CHANGE BLOCKS EVERYTHING ELSE, and this is the only place to apply it.
  // Putting it on every screen would leave the one we forget serve as a back door, and it
  // is always the twelfth screen added under pressure that gets forgotten.
  //
  // ⚠️ AND THE WAY BACK SURVIVES IT: a holder sent to `/billing` by the console's e-mail,
  // forced to change a handed-over password first, lands on `/billing` once it is done
  // (customer recipe, 30 Sept 2026: they were left on the home page).
  if (mustChangePassword && location.pathname !== PROFILE_ROUTE) {
    const back = `${location.pathname}${location.search}${location.hash}`
    const query = back === '/' ? '' : `?next=${encodeURIComponent(back)}`
    return <Navigate to={`${PROFILE_ROUTE}${query}`} replace />
  }
  // 🔴 THE SUBSCRIBER OF A SUSPENDED FIRM REACHES « MON ABONNEMENT » ALONE, to settle (the
  // owner, 8 Nov 2026), AND SO DOES THE SUBSCRIBER OF AN ENDED LICENCE, to read his
  // invoices, settle what is due and subscribe again (9 Nov 2026). The server refuses the
  // rest anyway (403 `subscription_suspended` / `licence_ended`); this keeps the screen
  // from drawing what it cannot load.
  if ((subscriptionSuspended || subscriptionEnded) && location.pathname !== SUBSCRIPTION_ROUTE) {
    return <Navigate to={SUBSCRIPTION_ROUTE} replace />
  }
  // 🔴 AND THE TERMS, AT THE SAME DOOR (the manager, 2 Oct 2026): a version owed is
  // accepted before any screen opens, on every route at once. See `TermsGate`.
  return (
    <TermsGate>
      <Outlet />
    </TermsGate>
  )
}

/** The fund's screens and the investor's are different ROUTES, not one set with rows
 *  hidden. `/` resolves to whichever home the account actually has. */
function Home() {
  const seesWholeFund = useAuthStore((s) => s.seesWholeFund)
  return seesWholeFund ? <Dashboard /> : <Portfolio />
}

/**
 * A manager-only screen reached by typing the URL sends an investor home rather than
 * showing them an empty page.
 *
 * ⚠️ THIS IS COURTESY, NOT PROTECTION. The API refuses those reads on its own; if this
 * component were the only thing standing between an investor and the fund's register,
 * the register would already have been sent to their browser.
 */
function FundOnly({ children }: { children: ReactElement }) {
  const seesWholeFund = useAuthStore((s) => s.seesWholeFund)
  return seesWholeFund ? children : <Navigate to="/" replace />
}

/**
 * And the converse, which was missing.
 *
 * ⚠️ A manager who reached `/statement` read « Rien à déclarer pour 2026 » -- a FALSE
 * sentence: they are not an investor, the screen does not concern them, and the API
 * answered 400, which the page turned into an empty state. A screen that lies about an edge
 * case is a screen one stops believing on the others.
 */
function InvestorOnly({ children }: { children: ReactElement }) {
  const seesWholeFund = useAuthStore((s) => s.seesWholeFund)
  return seesWholeFund ? <Navigate to="/" replace /> : children
}

/**
 * The route table. The browser makes its router of it (`browserRouter.ts`); the build
 * pre-renders the public pages with the same table (`src/prerender`).
 */
export const routes: RouteObject[] = [
  { path: '/login', element: <Login /> },
  // 🔴 PUBLIC, as on Le Comptoir Immo and RH: the catalogue plans and the sign-up, no
  // account needed. Outside `RequireAuth`, so a visitor is never sent to the sign-in first.
  { path: '/pricing', element: <Pricing /> },
  // Public as well, and outside the terms gate: the privacy notice (1 Nov 2026).
  { path: '/privacy', element: <Privacy /> },
  // The page a password link opens (a first password, or a forgotten one): no session yet.
  { path: '/set-password/:token', element: <SetPassword /> },
  {
    element: <RequireAuth />,
    children: [
      {
        element: <Shell />,
        children: [
          { path: '/', element: <Home /> },
          { path: PROFILE_ROUTE, element: <MyProfile /> },
          // What each screen is for, a card per screen. Every account reads it.
          { path: '/guide', element: <Guide /> },
          { path: '/projects', element: <Projects /> },
          { path: '/treasury', element: <FundOnly><Treasury /></FundOnly> },
          { path: '/distributions', element: <FundOnly><Distributions /></FundOnly> },
          { path: '/investors', element: <FundOnly><Investors /></FundOnly> },
          { path: '/subscriptions', element: <FundOnly><Subscriptions /></FundOnly> },
          // The subscription TO THE PRODUCT: reserved for whoever pays for it, so for the fund's management.
          { path: '/billing', element: <FundOnly><Billing /></FundOnly> },
          { path: '/funds', element: <FundOnly><Funds /></FundOnly> },
          { path: '/performance', element: <FundOnly><Performance /></FundOnly> },
          { path: '/late-calls', element: <FundOnly><LateCalls /></FundOnly> },
          { path: '/capital-calls', element: <InvestorOnly><Calls /></InvestorOnly> },
          { path: '/my-distributions', element: <InvestorOnly><MyDistributions /></InvestorOnly> },
          { path: '/statement', element: <InvestorOnly><StatementPage /></InvestorOnly> },
          { path: '*', element: <Navigate to="/" replace /> },
        ],
      },
    ],
  },
]
