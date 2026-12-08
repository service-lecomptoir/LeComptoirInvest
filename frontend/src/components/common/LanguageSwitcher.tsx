import { useEffect, useId, useRef, useState } from 'react'
import { ChevronDown } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { SUPPORTED_LANGS, resolveLang, setLanguage } from '@/i18n'
import { useKeepLanguageInAccount } from '@/lib/keepLanguageInAccount'

/**
 * 🔴 A SHARED CORE (8 Dec 2026): the same file, byte for byte, in every product that offers a
 * language. It was seven copies in four versions (two flags more here, the language of each
 * entry there, another way of switching, another flag of Brazil); a fix made in one stayed
 * in one. A test beside this file pins its SHA-256, and the batch « Noyaux communs à jour »
 * compares every copy with the reference. Change it in the reference, then copy it whole.
 *
 * What belongs to the product stays out of the core, behind names every product exports:
 *  - `@/i18n`: `SUPPORTED_LANGS` (the product's languages), `resolveLang`, `setLanguage`
 *    (the catalogue loaded first, then the switch);
 *  - `@/lib/keepLanguageInAccount`: what the switch does besides the screen (signed in, the
 *    language is kept in the account; a product without accounts does nothing);
 *  - the Tailwind colour `brand-ink`: the navy as text (lightened in a dark theme).
 */

/**
 * Flags drawn in SVG, never as emoji: on Windows, flag emoji do not render (they come out as
 * the two letters « FR », « GB »). An SVG is a real flag on every platform, and the language
 * picker is the one control a user reaches for when they cannot read the page. One entry per
 * language code; the fallback is the code spelled out when a flag is missing.
 */
function Flag({ code, className = '' }: { code: string; className?: string }) {
  const uid = useId()
  if (code === 'fr') {
    return (
      <svg viewBox="0 0 3 2" className={className} aria-hidden="true">
        <rect width="3" height="2" fill="#fff" />
        <rect width="1" height="2" fill="#0055A4" />
        <rect x="2" width="1" height="2" fill="#EF4135" />
      </svg>
    )
  }
  if (code === 'en') {
    // The Union Jack. The clip-paths carry a unique id (useId) so several flags can share a
    // page.
    const s = `s-${uid}`
    const t = `t-${uid}`
    return (
      <svg viewBox="0 0 60 30" className={className} aria-hidden="true">
        <clipPath id={s}><path d="M0,0 v30 h60 v-30 z" /></clipPath>
        <clipPath id={t}><path d="M30,15 h30 v15 z v15 h-30 z h-30 v-15 z v-15 h30 z" /></clipPath>
        <g clipPath={`url(#${s})`}>
          <path d="M0,0 v30 h60 v-30 z" fill="#012169" />
          <path d="M0,0 L60,30 M60,0 L0,30" stroke="#fff" strokeWidth={6} />
          <path d="M0,0 L60,30 M60,0 L0,30" clipPath={`url(#${t})`} stroke="#C8102E" strokeWidth={4} />
          <path d="M30,0 v30 M0,15 h60" stroke="#fff" strokeWidth={10} />
          <path d="M30,0 v30 M0,15 h60" stroke="#C8102E" strokeWidth={6} />
        </g>
      </svg>
    )
  }
  if (code === 'es') {
    // Spain's bands, 1:2:1 (the language's flag, not a country of the Americas).
    return (
      <svg viewBox="0 0 3 2" className={className} aria-hidden="true">
        <rect width="3" height="2" fill="#AA151B" />
        <rect y="0.5" width="3" height="1" fill="#F1BF00" />
      </svg>
    )
  }
  if (code === 'pt-BR') {
    // Brazil: the green field, the yellow rhombus, the blue globe.
    return (
      <svg viewBox="0 0 20 14" className={className} aria-hidden="true">
        <rect width="20" height="14" fill="#009C3B" />
        <path d="M10,1.7 L18.3,7 L10,12.3 L1.7,7 z" fill="#FFDF00" />
        <circle cx="10" cy="7" r="3.5" fill="#002776" />
      </svg>
    )
  }
  if (code === 'de') {
    // Germany: black, red, gold, three horizontal bands.
    return (
      <svg viewBox="0 0 5 3" className={className} aria-hidden="true">
        <rect width="5" height="3" fill="#000000" />
        <rect y="1" width="5" height="2" fill="#DD0000" />
        <rect y="2" width="5" height="1" fill="#FFCE00" />
      </svg>
    )
  }
  if (code === 'it') {
    // Italy: green, white, red, three vertical bands.
    return (
      <svg viewBox="0 0 3 2" className={className} aria-hidden="true">
        <rect width="3" height="2" fill="#CE2B37" />
        <rect width="2" height="2" fill="#FFFFFF" />
        <rect width="1" height="2" fill="#009246" />
      </svg>
    )
  }
  return <span className="text-[10px] font-semibold">{code.toUpperCase()}</span>
}

/** The current language and the gesture that changes it. */
function useLanguage() {
  const { i18n } = useTranslation()
  const keepInAccount = useKeepLanguageInAccount()
  // `resolveLang`, NEVER a two-letter cut: « pt-BR » is a whole code (cut to « pt » it named
  // no language, and the button lost its flag and its tick).
  const current = resolveLang(i18n.resolvedLanguage || i18n.language)

  // Switches the screen (the catalogue first, then the switch: `setLanguage`) AND keeps the
  // language where the product keeps it: the letters sent with no request behind them, by
  // the scheduler, then follow the reader's language.
  const switchTo = (code: string) => {
    void setLanguage(code)
    keepInAccount(code)
  }
  return { current, switchTo }
}

/**
 * The interface language picker, ONE button (the owner, 28 Nov 2026: the flags as a list, in
 * every Le Comptoir tool). It shows the current flag; the menu lists every language by its
 * own name, each entry in its own language (`lang`, read aloud as such), and a language added
 * to `SUPPORTED_LANGS` comes in with no code at all. A navigation menu, not a modal: a click
 * outside or Escape closes it, nothing is lost.
 *
 * The segmented control it replaced (one button per language side by side, 317 px for six)
 * ran out of every bar that held it on a phone, at 375 and 320 px.
 *
 * `withCode` writes the current language's code after its flag (« fr »): every bar but one
 * whose row on a phone already holds the bell and the account. `align` says on which side of
 * the button the list opens.
 */
export function LanguageMenu({ withCode = false, align = 'left' }: {
  withCode?: boolean
  /** `right`: the list opens to the LEFT of the button, anchored on its right edge, for a
   *  button at the right end of a bar (opened to the right there, the 192 px list would run
   *  off a phone's screen). `left`, the default, for a button at the left of its bar. */
  align?: 'left' | 'right'
} = {}) {
  const { t } = useTranslation()
  const { current, switchTo } = useLanguage()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', onClick)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onClick)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen(v => !v)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={t('common.language')}
        title={SUPPORTED_LANGS.find(l => l.code === current)?.label}
        className="flex items-center gap-1 rounded-lg border border-gray-200 bg-gray-50 px-2 py-1.5 text-xs font-medium text-gray-700 hover:bg-white"
      >
        <Flag code={current} className="w-4 h-auto rounded-[2px] ring-1 ring-black/10" />
        {withCode && <span>{current.slice(0, 2)}</span>}
        <ChevronDown size={12} className={`text-gray-400 transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <div role="menu"
          className={`absolute ${align === 'right' ? 'right-0' : 'left-0'} z-50 mt-2 w-48 overflow-hidden rounded-xl border border-gray-200 bg-white py-1 shadow-lg`}>
          {SUPPORTED_LANGS.map(l => {
            const active = current === l.code
            return (
              <button
                key={l.code}
                type="button"
                role="menuitemradio"
                aria-checked={active}
                lang={l.code}
                onClick={() => { setOpen(false); switchTo(l.code) }}
                className={`flex w-full items-center gap-2.5 px-4 py-2.5 text-left text-sm transition-colors ${
                  active ? 'bg-gray-50 font-semibold text-brand-ink' : 'text-gray-700 hover:bg-gray-50'
                }`}
              >
                <Flag code={l.code} className="w-4 h-auto rounded-[2px] ring-1 ring-black/10" />
                {l.label}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
