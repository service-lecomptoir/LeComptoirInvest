import { useEffect, useState } from 'react'
import { useFieldCheck } from '@/lib/formCheck'
import { useTranslation } from 'react-i18next'
import { Eye, Plus, ShieldAlert, ShieldCheck, ShieldQuestion, ShieldX, Users } from 'lucide-react'
import { investorsApi } from '@/api'
import { withOverageConsent } from '@/lib/overage'
import { Button, Field, Input, Select } from '@/components/ui'
import { SUPPORTED_LANGS } from '@/i18n'
import {
  Card, EmptyState, Loading, Notice, PageHeader, Pill, TableWrap, Td, Th,
} from '@/components/common/Primitives'
import { day } from '@/lib/format'
import { toast } from '@/store/toast'
import type { InvestorCategory, InvestorQuota } from '@/types'

/** The four verdicts, exactly as `app/core/kyc.py` names them. The tone follows what each
 *  one DOES to money, not how pleasant it sounds: « pending » blocks just as hard as
 *  « refused », and showing it in grey would read as a formality. */
const KYC: Record<string, { tone: 'good' | 'warn' | 'bad' | 'neutral'; icon: typeof ShieldCheck }> = {
  accepted: { tone: 'good', icon: ShieldCheck },
  pending: { tone: 'warn', icon: ShieldQuestion },
  review: { tone: 'warn', icon: ShieldAlert },
  refused: { tone: 'bad', icon: ShieldX },
}

interface Row {
  id: string
  kind: string
  display_name: string
  email: string | null
  country_code: string | null
  kyc_status: string
  kyc_review_due_on: string | null
  has_bank_details: boolean
  //   Which protections apply. null means nobody assessed them, which the API reads as
  //   PROTECTED — so the column shows « not assessed » rather than an empty cell.
  category: InvestorCategory | null
  loss_bearing_capacity: string | null
  //   The letter language the fund recorded; null means « not specified », and the letters
  //   then follow the management company, then French (`recipient_language` on the server).
  locale: string | null
}

/** The letter languages: the product's own, named in their own language as the language
 *  button names them, plus « not specified ». Never a language the letters are not written in. */
function letterLanguageOptions(t: (key: string) => string) {
  return [
    { value: '', label: t('investors.letterLanguageUnset') },
    ...SUPPORTED_LANGS.map((l) => ({ value: l.code, label: l.label })),
  ]
}

function letterLanguageName(code: string | null): string | null {
  return SUPPORTED_LANGS.find((l) => l.code === code)?.label ?? null
}

export default function Investors() {
  const { t } = useTranslation()
  const [rows, setRows] = useState<Row[] | null>(null)
  const [creating, setCreating] = useState(false)
  const [deciding, setDeciding] = useState<Row | null>(null)
  const [assessing, setAssessing] = useState<Row | null>(null)
  const [speaking, setSpeaking] = useState<Row | null>(null)
  const [bank, setBank] = useState<Record<string, { iban: string | null }>>({})
  const [quota, setQuota] = useState<InvestorQuota | null>(null)

  const load = () => {
    // ⚠️ RELOADED WITH THE REGISTER, NEVER ONCE AT MOUNT. Adding an investor is exactly
    // what moves this number, and a banner still reading « 48 of 50 » after the 50th was
    // registered would be the one screen in the product that lies about the plan.
    investorsApi.quota().then((r) => setQuota(r.data)).catch(() => setQuota(null))
    return investorsApi.list().then((r) => setRows(r.data as unknown as Row[])).catch(() => setRows([]))
  }
  useEffect(() => {
    load()
  }, [])

  const reveal = async (id: string) => {
    const { data } = await investorsApi.bankDetails(id)
    setBank((b) => ({ ...b, [id]: data }))
  }

  const blocked = (rows ?? []).filter((r) => r.kyc_status !== 'accepted').length

  return (
    <>
      <PageHeader
        title={t('investors.title')}
        subtitle={t('investors.subtitle')}
        actions={
          !creating ? (
            <Button size="sm" onClick={() => setCreating(true)}>
              <Plus size={15} /> {t('common.add')}
            </Button>
          ) : undefined
        }
      />

      {creating && (
        <div className="mb-6">
          <NewInvestor onCancel={() => setCreating(false)} onDone={() => { setCreating(false); load() }} />
        </div>
      )}

      <Allowance quota={quota} />

      {blocked > 0 && (
        <div className="mb-6">
          <Notice tone="warn" title={t('investors.blockedTitle', { count: blocked })}>
            {t('investors.blockedBody')}
          </Notice>
        </div>
      )}

      {rows === null ? (
        <Loading label={t('common.loading')} />
      ) : rows.length === 0 ? (
        <Card>
          <EmptyState title={t('investors.none')} icon={<Users size={32} />}>
            {t('investors.noneBody')}
          </EmptyState>
        </Card>
      ) : (
        <TableWrap>
          <thead>
            <tr>
              <Th>{t('common.investor')}</Th>
              <Th>{t('investors.kind')}</Th>
              <Th>{t('investors.verification')}</Th>
              <Th>{t('investors.reviewBy')}</Th>
              <Th>{t('investors.category')}</Th>
              <Th>{t('investors.letterLanguage')}</Th>
              <Th>{t('kyc.verdict')}</Th>
              <Th>{t('investors.bankDetails')}</Th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const k = KYC[r.kyc_status] ?? { tone: 'neutral' as const, icon: ShieldQuestion }
              const Icon = k.icon
              return (
                <tr key={r.id}>
                  <Td>
                    <span className="text-gray-900">{r.display_name}</span>
                    {r.email && <p className="mt-0.5 text-xs text-gray-500">{r.email}</p>}
                  </Td>
                  <Td className="text-gray-600">
                    {t(r.kind === 'societe' ? 'investors.company' : 'investors.person')}
                    {r.country_code && <span className="ml-1.5 text-gray-400">{r.country_code}</span>}
                  </Td>
                  <Td>
                    <Pill tone={k.tone}>
                      <Icon size={11} /> {t(`investors.kyc.${r.kyc_status}`, { defaultValue: r.kyc_status })}
                    </Pill>
                  </Td>
                  <Td className="text-gray-500 whitespace-nowrap">{day(r.kyc_review_due_on)}</Td>
                  {/* 🔴 « NON ÉVALUÉ » IS NOT A BLANK: it is the state that REFUSES every
                      commitment, because an absent category is read as protected.
                      Showing it as an empty cell would let one believe in a detail. */}
                  <Td>
                    <button
                      type="button"
                      onClick={() => setAssessing(assessing?.id === r.id ? null : r)}
                      className="text-left"
                    >
                      {r.category ? (
                        <Pill tone={r.category === 'retail' ? 'info' : 'neutral'}>
                          {t(`investors.categories.${r.category}`)}
                        </Pill>
                      ) : (
                        <Pill tone="warn">{t('investors.notAssessed')}</Pill>
                      )}
                    </button>
                  </Td>
                  <Td>
                    <button
                      type="button"
                      onClick={() => setSpeaking(speaking?.id === r.id ? null : r)}
                      className="text-left whitespace-nowrap text-sm text-brand-navy hover:underline"
                    >
                      {letterLanguageName(r.locale) ?? (
                        <span className="text-gray-400">{t('investors.letterLanguageUnset')}</span>
                      )}
                    </button>
                  </Td>
                  <Td>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => setDeciding(deciding?.id === r.id ? null : r)}
                    >
                      {t('kyc.decide')}
                    </Button>
                  </Td>
                  <Td>
                    {/* 🔴 THE IBAN IS NOT IN THE LISTING. A register is read constantly, and
                        shipping everybody's account details on every page view is how a
                        leak becomes exhaustive. One investor at a time, on demand. */}
                    {!r.has_bank_details ? (
                      <span className="text-gray-400 text-xs">{t('common.none')}</span>
                    ) : bank[r.id] ? (
                      <span className="font-mono text-xs">{bank[r.id].iban ?? '-'}</span>
                    ) : (
                      <button
                        onClick={() => reveal(r.id)}
                        className="inline-flex items-center gap-1 text-xs text-brand-navy hover:underline"
                      >
                        <Eye size={12} /> {t('common.show')}
                      </button>
                    )}
                  </Td>
                </tr>
              )
            })}
          </tbody>
        </TableWrap>
      )}

      {assessing && (
        <div className="mt-3">
          <Eligibility
            investor={assessing}
            onCancel={() => setAssessing(null)}
            onDone={() => {
              setAssessing(null)
              load()
            }}
          />
        </div>
      )}

      {speaking && (
        <div className="mt-3">
          <LetterLanguage
            investor={speaking}
            onCancel={() => setSpeaking(null)}
            onDone={() => {
              setSpeaking(null)
              load()
            }}
          />
        </div>
      )}

      {deciding && (
        <div className="mt-3">
          <KycVerdict
            investor={deciding}
            onCancel={() => setDeciding(null)}
            onDone={() => {
              setDeciding(null)
              load()
            }}
          />
        </div>
      )}
    </>
  )
}


/**
 * Where the register stands against the plan, above the register itself.
 *
 * 🔴 IT SAYS NOTHING WHEN THERE IS NOTHING TO SAY. A fund with no console, or on an
 * unlimited plan, has no ceiling: a permanent « 12 / unlimited » strip would be furniture
 * the reader learns to skip, and the day it turns into a warning nobody would notice.
 *
 * ⚠️ « unknown » GETS ITS OWN SENTENCE, and it is the reason this component exists rather
 * than a number in the header. The console did not answer: the allowance cannot be read
 * and the next registration WILL be refused. Showing room to spare there, or showing
 * nothing at all, would leave a manager meeting a refusal with no idea why.
 */
function Allowance({ quota }: { quota: InvestorQuota | null }) {
  const { t } = useTranslation()
  if (!quota) return null

  if (quota.verdict === 'unknown') {
    return (
      <div className="mb-6">
        <Notice tone="warn" title={t('investors.quotaUnknownTitle')}>
          {t('investors.quotaUnknownBody')}
        </Notice>
      </div>
    )
  }
  if (quota.limit === null) return null

  const left = quota.limit - quota.current
  //   Quiet until it matters: the last two places, or past the ceiling.
  if (quota.verdict === 'ok' && left > 2) return null

  return (
    <div className="mb-6">
      <Notice
        tone={quota.verdict === 'blocked' ? 'bad' : 'warn'}
        title={t('investors.quotaTitle', { current: quota.current, limit: quota.limit })}
      >
        {quota.verdict === 'blocked'
          ? t('investors.quotaBlockedBody')
          : quota.verdict === 'overage'
            ? t('investors.quotaOverageBody', { price: quota.price })
            : t('investors.quotaNearBody', { count: left })}
      </Notice>
    </div>
  )
}

/**
 * Delivering a verdict -- the screen without which the register served no purpose.
 *
 * 🔴 A VERDICT THAT IS NOT « ACCEPTÉ » BLOCKS THE MONEY, and that is written on the screen.
 * The check had existed on the server side from the first day; without this form, nobody
 * could accept an investor, so no commitment and no collection was possible. A check that
 * cannot be lifted is not prudent, it is dead.
 *
 * ⚠️ A REFUSAL WITHOUT A REASON IS REFUSED HERE TOO, not only by the API. The investor told
 * « non » without a reason can neither correct their file nor ask for it to be looked at
 * again.
 */
function KycVerdict({
  investor, onCancel, onDone,
}: { investor: Row; onCancel: () => void; onDone: () => void }) {
  const { t } = useTranslation()
  const [status, setStatus] = useState(investor.kyc_status)
  const [risk, setRisk] = useState('standard')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)

  const needsReason = status === 'refused' || status === 'review'
  const { errors, check } = useFieldCheck()

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    // The reason is said UNDER its field, not in a toast that fades while one types it.
    if (!check([{ name: 'reason', value: reason, required: needsReason }])) return
    setBusy(true)
    try {
      // 🔴 THE SECOND DOOR THE ALLOWANCE IS COUNTED THROUGH. A refused file is not billed;
      // lifting that refusal makes it billable again, so this verdict can cost money even
      // though nothing on this form mentions a plan. The server asks, and this answers.
      const recorded = await withOverageConsent((acceptOverage) =>
        investorsApi.setKyc(investor.id, {
          status,
          risk_level: risk,
          reason: reason.trim() || undefined,
        }, acceptOverage),
      )
      if (!recorded) return
      toast.success(t('kyc.recorded'))
      onDone()
    } catch {
      /* handled by the interceptor */
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="p-4 border-brand-navy/30">
      <p className="text-sm font-semibold text-gray-900">
        {t('kyc.title', { name: investor.display_name })}
      </p>
      <p className="mt-0.5 mb-3 text-xs text-gray-500 max-w-2xl">{t('kyc.blocksMoney')}</p>
      <form onSubmit={submit} noValidate className="grid gap-3 sm:grid-cols-4 items-end">
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">{t('kyc.verdict')}</label>
          <Select
            value={status}
            onChange={setStatus}
            options={['accepted', 'pending', 'review', 'refused'].map((v) => ({
              value: v,
              label: t(`investors.kyc.${v}`),
            }))}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
          />
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">{t('kyc.risk')}</label>
          <Select
            value={risk}
            onChange={setRisk}
            options={[
              { value: 'standard', label: t('kyc.riskStandard') },
              { value: 'high', label: t('kyc.riskHigh') },
            ]}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
          />
        </div>
        <Input
          label={t('kyc.reason')}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          required={needsReason}
          error={errors.reason}
        />
        <div className="flex gap-2">
          <Button type="submit" isLoading={busy}>{t('common.confirm')}</Button>
          <Button type="button" variant="ghost" onClick={onCancel}>{t('common.cancel')}</Button>
        </div>
      </form>
      <p className="mt-3 text-xs text-gray-500 max-w-3xl leading-relaxed">{needsReason ? t('kyc.reasonRequired') : undefined}</p>
    </Card>
  )
}

function NewInvestor({ onCancel, onDone }: { onCancel: () => void; onDone: () => void }) {
  const { t } = useTranslation()
  // ⚠️ 'personne' / 'societe' ARE THE STORED VALUES, and they stay French deliberately:
  // Le Comptoir Immo stores exactly these two on its landlords, and an investor is very
  // often a landlord. What is displayed goes through the catalogue.
  const [kind, setKind] = useState('personne')
  const [firstName, setFirstName] = useState('')
  const [lastName, setLastName] = useState('')
  const [company, setCompany] = useState('')
  const [email, setEmail] = useState('')
  const [iban, setIban] = useState('')
  const [locale, setLocale] = useState('')
  const [busy, setBusy] = useState(false)
  const { errors, check } = useFieldCheck()

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    const fine = check([
      { name: 'lastName', value: lastName, required: kind === 'personne' },
      { name: 'company', value: company, required: kind === 'societe' },
      { name: 'email', value: email, email: true },
    ])
    if (!fine) return
    setBusy(true)
    try {
      // ⚠️ `null` MEANS THE USER DECLINED THE SUPPLEMENT, which is neither a success nor a
      // failure. Announcing « added » here would name something that did not happen, and
      // the form must stay open so they can change their mind or their plan.
      const created = await withOverageConsent((acceptOverage) =>
        investorsApi.create({
          kind,
          first_name: kind === 'personne' ? firstName.trim() || null : null,
          last_name: kind === 'personne' ? lastName.trim() || null : null,
          company_name: kind === 'societe' ? company.trim() || null : null,
          email: email.trim() || null,
          iban: iban.trim() || null,
          locale: locale || null,
        }, acceptOverage),
      )
      if (!created) return
      toast.success(t('investors.added'))
      onDone()
    } catch {
      /* handled by the interceptor */
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="p-4">
      <form onSubmit={submit} noValidate className="grid gap-3 sm:grid-cols-3">
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">{t('investors.kind')}</label>
          <Select
            value={kind}
            onChange={setKind}
            options={[
              { value: 'personne', label: t('investors.person') },
              { value: 'societe', label: t('investors.company') },
            ]}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
          />
        </div>
        {kind === 'personne' ? (
          <>
            <Input label={t('investors.firstName')} value={firstName} onChange={(e) => setFirstName(e.target.value)} />
            <Input label={t('investors.lastName')} value={lastName} onChange={(e) => setLastName(e.target.value)} required error={errors.lastName} />
          </>
        ) : (
          <div className="sm:col-span-2">
            <Input label={t('investors.companyName')} value={company} onChange={(e) => setCompany(e.target.value)} required error={errors.company} />
          </div>
        )}
        <Input label={t('login.email')} type="email" value={email} onChange={(e) => setEmail(e.target.value)} error={errors.email} />
        <div className="sm:col-span-2">
          <Input
            label={t('investors.iban')}
            value={iban}
            onChange={(e) => setIban(e.target.value)}
            hint={t('investors.ibanHint')}
          />
        </div>
        <Field label={t('investors.letterLanguage')} hint={t('investors.letterLanguageHint')}>
          <Select
            value={locale}
            onChange={setLocale}
            options={letterLanguageOptions(t)}
            aria-label={t('investors.letterLanguage')}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
          />
        </Field>
        <div className="sm:col-span-3 flex gap-2">
          <Button type="submit" isLoading={busy}>{t('common.add')}</Button>
          <Button type="button" variant="ghost" onClick={onCancel}>{t('common.cancel')}</Button>
        </div>
      </form>
    </Card>
  )
}


/**
 * The language the fund writes to this investor in: notices, reminders, annual statement.
 *
 * 🔴 « NOT SPECIFIED » IS A REAL CHOICE, not a blank: the letters then follow the company's
 * language, then French. Writing « fr » for it would outrank the company for nobody's reason.
 * ⚠️ The investor's own choice in their space comes first, and the help under the field says so.
 */
function LetterLanguage({
  investor, onCancel, onDone,
}: { investor: Row; onCancel: () => void; onDone: () => void }) {
  const { t } = useTranslation()
  const [locale, setLocale] = useState(investor.locale ?? '')
  const [busy, setBusy] = useState(false)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    try {
      await investorsApi.setLanguage(investor.id, locale || null)
      toast.success(t('investors.letterLanguageRecorded'))
      onDone()
    } catch {
      /* handled by the interceptor */
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="p-4 border-brand-navy/30">
      <p className="text-sm font-semibold text-gray-900">
        {t('investors.letterLanguageTitle', { name: investor.display_name })}
      </p>
      <form onSubmit={submit} noValidate className="grid gap-3 sm:grid-cols-3 items-start mt-3">
        <Field label={t('investors.letterLanguage')} hint={t('investors.letterLanguageHint')}>
          <Select
            value={locale}
            onChange={setLocale}
            options={letterLanguageOptions(t)}
            aria-label={t('investors.letterLanguage')}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
          />
        </Field>
        <div className="flex items-center gap-2 sm:col-span-2 sm:mt-6">
          <Button type="submit" isLoading={busy}>{t('common.confirm')}</Button>
          <Button type="button" variant="ghost" onClick={onCancel}>{t('common.cancel')}</Button>
        </div>
      </form>
    </Card>
  )
}

/**
 * Which protections apply to this investor, and on what declared basis.
 *
 * 🔴 SEPARATE FROM THE KYC VERDICT, AND THAT IS THE POINT. The KYC says whether the fund
 * may deal with this person; this one says how much they may commit before a warning is
 * due. Bringing them together on one screen would let a click on « accepté » lift a ceiling
 * on the way past.
 *
 * ⚠️ A CAPACITY SET BACK TO EMPTY RESTORES THE REFUSAL, and that is intended: forgetting
 * what somebody declared must bring the fund back to « nous ne savons pas », never to
 * « pas de plafond ».
 */
function Eligibility({
  investor, onCancel, onDone,
}: { investor: Row; onCancel: () => void; onDone: () => void }) {
  const { t } = useTranslation()
  const [category, setCategory] = useState<InvestorCategory>(investor.category ?? 'retail')
  const [capacity, setCapacity] = useState(investor.loss_bearing_capacity ?? '')
  const [busy, setBusy] = useState(false)
  const { errors, check } = useFieldCheck()

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!check([{ name: 'capacity', value: capacity, amount: true }])) return
    setBusy(true)
    try {
      await investorsApi.setEligibility(investor.id, {
        category,
        loss_bearing_capacity: capacity.trim() || null,
      })
      toast.success(t('investors.eligibilityRecorded'))
      onDone()
    } catch {
      /* handled by the interceptor */
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="p-4 border-brand-navy/30">
      <p className="text-sm font-semibold text-gray-900">
        {t('investors.assessTitle', { name: investor.display_name })}
      </p>
      <form onSubmit={submit} noValidate className="grid gap-3 sm:grid-cols-3 items-end mt-3">
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            {t('investors.category')}
          </label>
          <Select
            value={category}
            onChange={(v) => setCategory(v as InvestorCategory)}
            options={(['retail', 'sophisticated', 'professional'] as InvestorCategory[]).map((c) => ({
              value: c,
              label: t(`investors.categories.${c}`),
            }))}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
          />
        </div>
        <Input
          label={t('investors.capacity')}
          type="number"
          min="0"
          step="0.01"
          value={capacity}
          onChange={(e) => setCapacity(e.target.value)}
          error={errors.capacity}
        />
        <div className="flex gap-2">
          <Button type="submit" disabled={busy}>{t('common.confirm')}</Button>
          <Button type="button" variant="secondary" onClick={onCancel}>{t('common.cancel')}</Button>
        </div>
      </form>
      {/* The hint lives UNDER the row, never in a cell aligned at the bottom. */}
      <p className="mt-2 text-xs text-gray-500 max-w-3xl">{t('investors.capacityHint')}</p>
    </Card>
  )
}
