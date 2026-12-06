import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import clsx from 'clsx'
import {
  Banknote, Building2, FileText, LayoutDashboard, Menu,
  AlarmClock, Layers, PieChart, Receipt, TrendingUp, Users, Wallet, X,
} from 'lucide-react'
import { useAuthStore } from '@/store/authStore'
import { LanguageMenu } from '@/components/common/LanguageSwitcher'
import { LogoMark } from '@/components/common/Logo'
import { ProfileMenu } from '@/components/layout/ProfileMenu'
import { UpdateBanner } from '@/components/layout/UpdateBanner'
import { SubscriptionBanner } from '@/components/layout/SubscriptionBanner'
import { UpcomingTermsBanner } from '@/components/terms/UpcomingTermsBanner'
import { TwoFactorBanner } from '@/components/security/TwoFactorBanner'
import { usePrivatePage } from '@/lib/seo'

interface Item {
  to: string
  /** A catalogue key, never a label. A menu written in one language is a menu that has
   *  to be found and rewritten the day the product crosses a border. */
  key: string
  icon: typeof LayoutDashboard
}

/**
 * The two navigations, and they are NOT one list with rows hidden.
 *
 * A fund manager and an investor use this product for different jobs: one runs the
 * vehicle, the other watches their money. Building a single menu and greying out what an
 * investor may not touch would show them the shape of everything they cannot have, on
 * every page, for ever.
 */
const FUND_NAV: { section: string; items: Item[] }[] = [
  {
    // ⚠️ THE ORDER TELLS THE CYCLE OF THE FUND, it is neither alphabetical nor historical:
    // the overview, what one invests in, what comes back, then the money to manage day to
    // day. A menu filed in order of addition makes one look twice.
    section: 'nav.fund',
    items: [
      { to: '/', key: 'nav.dashboard', icon: LayoutDashboard },
      { to: '/projects', key: 'nav.projects', icon: Building2 },
      { to: '/funds', key: 'nav.funds', icon: Layers },
      { to: '/distributions', key: 'nav.distributions', icon: Banknote },
      { to: '/performance', key: 'nav.performance', icon: TrendingUp },
      { to: '/treasury', key: 'nav.treasury', icon: Wallet },
      { to: '/late-calls', key: 'nav.lateCalls', icon: AlarmClock },
    ],
  },
  {
    section: 'nav.investorsSection',
    items: [
      { to: '/investors', key: 'nav.register', icon: Users },
      { to: '/subscriptions', key: 'nav.subscriptions', icon: Receipt },
    ],
  },
]

const INVESTOR_NAV: { section: string; items: Item[] }[] = [
  {
    section: 'nav.mySpace',
    items: [
      { to: '/', key: 'nav.myPortfolio', icon: PieChart },
      { to: '/capital-calls', key: 'nav.myCalls', icon: Wallet },
      { to: '/my-distributions', key: 'nav.myDistributions', icon: Banknote },
      { to: '/statement', key: 'nav.statement', icon: FileText },
      { to: '/projects', key: 'nav.theProjects', icon: Building2 },
    ],
  },
]

/**
 * At the top of the side bar: the brand, then the management company.
 *
 * 🔴 TWO LINES, AND THE ORDER COUNTS. The product first, because it is what answers
 * « où suis-je » when one opens three consoles of the house side by side; the name of the
 * company next, because it answers « pour qui ». The other way round would make one look
 * for the brand in second place, and the brand is what one looks for first in a task bar.
 *
 * ⚠️ THE SECOND LINE DISAPPEARS IF IT IS EMPTY, rather than leaving a blank. An account
 * without a company name exists; an empty line reads as a display defect.
 */
function Brand() {
  const { t } = useTranslation()
  const accountName = useAuthStore((state) => state.accountName)
  return (
    <div className="flex items-center gap-2.5 px-4 h-16 shrink-0">
      <LogoMark size={28} className="shrink-0 text-brand-teal" />
      <div className="min-w-0">
        <div className="text-[15px] font-semibold text-white tracking-tight leading-tight truncate">
          {t('brand.full')}
        </div>
        {accountName && (
          // ⚠️ `truncate`: a company name is typed in by somebody, and
          // « Meridian Capital Partners Gestion SAS » would overflow a 240 px side bar.
          <div className="text-[11.5px] text-white/55 leading-tight truncate" title={accountName}>
            {accountName}
          </div>
        )}
      </div>
    </div>
  )
}

function NavList({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useTranslation()
  const seesWholeFund = useAuthStore((s) => s.seesWholeFund)
  const groups = seesWholeFund ? FUND_NAV : INVESTOR_NAV
  return (
    <nav className="sidebar-scroll flex-1 overflow-y-auto px-2 py-2 space-y-5">
      {groups.map((group) => (
        <div key={group.section}>
          <p className="px-2 mb-1.5 text-[11px] font-semibold text-white/50">
            {t(group.section)}
          </p>
          <ul className="space-y-0.5">
            {group.items.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.to === '/'}
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    clsx(
                      'flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-[13px] transition-colors',
                      isActive
                        ? 'bg-white/10 text-white font-medium'
                        : 'text-white/70 hover:bg-white/5 hover:text-white',
                    )
                  }
                >
                  <item.icon size={16} className="shrink-0" />
                  {t(item.key)}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  )
}

/**
 * The very foot of the side menu: « Confidentialité et mentions légales », small and discreet.
 *
 * 🔴 THE OWNER, 2 NOV 2026, ON THE ACCOUNT MENU WHERE IT HAD BEEN PUT THE DAY BEFORE: « sa
 * place n'est pas là ». A public notice is no gesture of the account: it sits under the
 * navigation, one link (this product's `/privacy` carries both, Alice's text `prv`), and a
 * click closes the drawer on a phone like any other entry. It stays on the sign-in page,
 * the pricing page and at the foot of the public page.
 */
function RailFoot({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useTranslation()
  return (
    <div className="shrink-0 border-t border-white/10 px-4 py-3 text-[11px] text-white/45">
      <Link to="/privacy" onClick={onNavigate} className="hover:text-white/80 hover:underline">
        {t('privacy.title')}
      </Link>
    </div>
  )
}

/** The pages a reader can be on that have no menu entry of their own.
 *
 *  ⚠️ Written out because they exist, not because a list is nice: `/profile` is reached from
 *  the account menu and is where a forced password change lands, so it is the ONE page a
 *  new account sees first. A tab reading just « Le Comptoir Invest » there says nothing. */
const OFF_MENU_TITLES: Record<string, string> = {
  '/profile': 'profile.title',
  // 🔴 OUT OF THE MENU, THEREFORE OUT OF THE MAP OF TITLES derived from it. The guard
  // reported it the second the line left `FUND_NAV`: that is exactly what it
  // exists to catch, a screen still served whose tab falls back on the brand.
  '/billing': 'nav.billing',
  '/guide': 'guide.title',
}

/** Path -> catalogue key, built from the menu itself.
 *
 *  🔴 NOT A SECOND LIST. The sibling products each keep a hand-written `PAGE_TITLES`, and a
 *  hand-written list is one that drifts the day a screen is added - this repository has
 *  already forgotten « invest » in four of them. The menu already pairs a path with a key;
 *  reading it here means a new screen carries its own tab title in.
 *
 *  ⚠️ `/` IS NOT IN HERE, and it cannot be: it resolves to the dashboard for the fund and to
 *  the portfolio for an investor. It is answered below, where the role is known. */
const MENU_TITLES: Record<string, string> = Object.fromEntries(
  [...FUND_NAV, ...INVESTOR_NAV]
    .flatMap((group) => group.items)
    .filter((item) => item.to !== '/')
    .map((item) => [item.to, item.key]),
)

export function Shell() {
  const { t, i18n } = useTranslation()
  const [open, setOpen] = useState(false)
  const location = useLocation()
  const seesWholeFund = useAuthStore((state) => state.seesWholeFund)

  // 🔴 THE TAB IS A LABEL TOO, so it is translated like every other one. The siblings write
  // theirs in French because they are French-only; this product is not, and a French tab
  // over an English screen is the kind of half-translation a reader notices immediately.
  //
  // ⚠️ `i18n.language` IS IN THE DEPENDENCIES, and that is not decoration: switching
  // language re-renders the screen but would leave the tab on the old wording, which is
  // exactly the corner nobody thinks to look at.
  useEffect(() => {
    const key =
      location.pathname === '/'
        ? seesWholeFund
          ? 'nav.dashboard'
          : 'nav.myPortfolio'
        : (MENU_TITLES[location.pathname] ?? OFF_MENU_TITLES[location.pathname])
    document.title = key ? `Le Comptoir Invest | ${t(key)}` : 'Le Comptoir Invest'
  }, [location.pathname, seesWholeFund, t, i18n.language])
  // The signed-in space is not public: it says noindex to a search engine (`lib/seo.ts`).
  usePrivatePage()

  const aside = (
    <>
      <Brand />
      <NavList onNavigate={() => setOpen(false)} />
      <RailFoot onNavigate={() => setOpen(false)} />
    </>
  )

  return (
    <div className="min-h-screen bg-gray-50">
      {/* A fixed rail on desktop. 240 px is the width these consoles settle on: wide
          enough for a two-word label, narrow enough to leave the table its room. */}
      <aside className="hidden lg:flex fixed inset-y-0 left-0 w-60 flex-col bg-brand-navy">
        {aside}
      </aside>

      {open && (
        <div className="lg:hidden fixed inset-0 z-40 flex">
          <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <aside className="relative flex flex-col w-64 bg-brand-navy">
            <button
              onClick={() => setOpen(false)}
              className="absolute top-4 right-3 text-white/70 hover:text-white"
              aria-label={t('common.closeMenu')}
            >
              <X size={18} />
            </button>
            {aside}
          </aside>
        </div>
      )}

      <div className="lg:pl-60">
        {/* ⚠️ A SINGLE BAR, NOT ONE PER SCREEN SIZE. It carried the burger menu on
            mobile; it now carries the language and the account everywhere. Making two of
            them would have let one of the two fall behind the other, and it is always the
            one nobody looks at that falls behind.

            The navy side bar stays on mobile because there it replaces the side menu, which
            is absent; on a large screen the menu is there, and the bar fades to white. */}
        <header className="sticky top-0 z-30 flex items-center gap-3 h-14 px-4 lg:px-8 bg-brand-navy lg:bg-white lg:border-b lg:border-gray-200">
          <button
            onClick={() => setOpen(true)}
            className="lg:hidden text-white"
            aria-label={t('common.openMenu')}
          >
            <Menu size={20} />
          </button>
          {/* ⚠️ THE SAME BRAND AS ON THE LEFT, not a variant. Two spellings of the same name
              depending on the size of the screen means the one we look at least falls
              behind the day the name changes. */}
          {/* ⚠️ `min-w-0 truncate`, and the short name on a phone, as Le Comptoir BTP and
              PDF do: at 320 px « Le Comptoir Invest » was written on three lines beside the
              language and the account (measured 28 Nov 2026, theBarsHold). The name gives
              way, the controls never do. */}
          <span className="lg:hidden flex min-w-0 items-center gap-2 text-[15px] font-semibold text-white">
            <LogoMark size={22} className="shrink-0 text-brand-teal" />
            <span className="truncate sm:hidden">{t('brand.name')}</span>
            <span className="hidden truncate sm:inline">{t('brand.full')}</span>
          </span>

          {/* Pushes the rest to the right: that is the only thing this bar has to say. */}
          <div className="ml-auto flex shrink-0 items-center gap-2">
            {/* One button, the flag and the code, the list on a click (the owner, 28 Nov
                2026): the two buttons side by side ran the page 19 px past a 320 px screen. */}
            <LanguageMenu withCode align="right" />
            <ProfileMenu />
          </div>
        </header>
        {/* Recommended, never imposed: whoever runs the fund without a second factor is
            invited (the owner, 2 Nov 2026). */}
        {/* The subscriber's own subscription: billing start, a failed debit, a
            suspension (the owner, 8 Nov 2026). */}
        <SubscriptionBanner />
        <TwoFactorBanner />
        {/* A new version of the terms, during its notice (CGU 10.1, the owner, 12 Nov 2026). */}
        <UpcomingTermsBanner />
        <main className="px-4 sm:px-6 lg:px-8 py-6 max-w-[1400px]">
          <Outlet />
        </main>
      </div>
      {/* A newer build is live: one gesture to pick it up, on every signed-in screen. */}
      <UpdateBanner />
    </div>
  )
}
