import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { accountApi } from '@/api'
import { errorMessage } from '@/api/client'
import { Card } from '@/components/common/Primitives'
import { Button, Field, Select, Spinner } from '@/components/ui'
import { SUPPORTED_LANGS } from '@/i18n'
import { toast } from '@/store/toast'
import type { LetterLanguage } from '@/types'

function languageName(code: string | null | undefined): string {
  return SUPPORTED_LANGS.find((l) => l.code === code)?.label ?? code ?? ''
}

/**
 * The language the management company writes to an investor who said nothing.
 *
 * 🔴 THE COMPANY'S SETTING, NOT THE ACCOUNT'S. Until 29 Nov 2026 « the company's language »
 * was the language of the company account at its last sign-in: whoever signed in last, in
 * whatever language, chose the language of every letter to every investor whose record
 * says none. This choice moves only when somebody sets it here.
 *
 * ⚠️ « NOT CHOSEN » IS A REAL CHOICE (null), and the option says what it does today (the
 * server's `fallback`): the account's language once signed in, else French. Writing that
 * language in for it would freeze a value that changes at each sign-in.
 *
 * ⚠️ Shown only to those who run the fund, like the look of the e-mails: an investor's
 * login sends nothing.
 */
export function LetterLanguageSection() {
  const { t } = useTranslation()
  const [current, setCurrent] = useState<LetterLanguage | null>(null)
  const [chosen, setChosen] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let cancelled = false
    accountApi
      .letterLanguage()
      .then(({ data }) => {
        if (cancelled) return
        setCurrent(data)
        setChosen(data.letter_locale ?? '')
      })
      .catch((err) => { if (!cancelled) setError(errorMessage(err)) })
    return () => { cancelled = true }
  }, [])

  // No form element: one optional choice, nothing for a check to say under the field.
  const save = async () => {
    if (!current || busy) return
    setError(null)
    setBusy(true)
    try {
      const { data } = await accountApi.setLetterLanguage(chosen || null)
      setCurrent(data)
      setChosen(data.letter_locale ?? '')
      toast.success(t('companyLanguage.saved'))
    } catch (err) {
      // In place: the manager is looking at this field, not at a toast that fades.
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const options = [
    {
      value: '',
      label: t('companyLanguage.unset', { language: languageName(current?.fallback) }),
    },
    ...SUPPORTED_LANGS.map((l) => ({ value: l.code, label: l.label })),
  ]

  return (
    <section>
      <h2 className="mb-1 text-sm font-semibold text-gray-900">{t('companyLanguage.title')}</h2>
      <p className="mb-3 text-sm text-gray-600 leading-relaxed">{t('companyLanguage.lead')}</p>

      {error && (
        <p className="mb-3 text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">
          {error}
        </p>
      )}

      {!current && !error && (
        <div className="flex items-center gap-2 text-sm text-gray-500">
          <Spinner /> {t('companyLanguage.loading')}
        </div>
      )}

      {current && (
        <Card className="p-4">
          <div className="grid gap-3 sm:grid-cols-3 items-start">
            <div className="sm:col-span-2 min-w-0">
              <Field label={t('companyLanguage.field')} hint={t('companyLanguage.hint')}>
                <Select
                  value={chosen}
                  onChange={setChosen}
                  options={options}
                  aria-label={t('companyLanguage.field')}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
                />
              </Field>
            </div>
            <div className="sm:mt-6">
              <Button
                type="button"
                onClick={save}
                isLoading={busy}
                disabled={chosen === (current.letter_locale ?? '')}
              >
                {t('common.confirm')}
              </Button>
            </div>
          </div>
        </Card>
      )}
    </section>
  )
}
