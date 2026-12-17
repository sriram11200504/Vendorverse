import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, Inbox, Loader2 } from 'lucide-react'
import { humanize } from '../lib/format'

export function useAsync(fn, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true })
  const run = useCallback(async () => {
    setState((s) => ({ ...s, loading: true, error: null }))
    try {
      setState({ data: await fn(), error: null, loading: false })
    } catch (e) {
      setState({ data: null, error: e, loading: false })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  useEffect(() => { run() }, [run])
  return { ...state, reload: run, setData: (data) => setState((s) => ({ ...s, data })) }
}

const TONES = {
  slate: 'bg-slate-100 text-slate-700 ring-slate-200',
  green: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  red: 'bg-red-50 text-red-700 ring-red-200',
  amber: 'bg-amber-50 text-amber-800 ring-amber-200',
  blue: 'bg-blue-50 text-blue-700 ring-blue-200',
  violet: 'bg-violet-50 text-violet-700 ring-violet-200',
  navy: 'bg-navy-900 text-white ring-navy-900',
}

export function Badge({ tone = 'slate', children, icon: Icon, className = '' }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset whitespace-nowrap ${TONES[tone]} ${className}`}>
      {Icon && <Icon size={12} />}
      {children}
    </span>
  )
}

const STATUS_TONE = {
  matched: 'green', approved: 'green', rejected: 'red', exception: 'amber', pending_review: 'blue',
  under_investigation: 'violet', awaiting_evidence: 'amber',
}
const STATUS_LABEL = { pending_review: 'Pending review', awaiting_evidence: 'Awaiting evidence', under_investigation: 'Under investigation' }
export const StatusBadge = ({ status }) => <Badge tone={STATUS_TONE[status] || 'slate'}>{STATUS_LABEL[status] || humanize(status)}</Badge>

const SEV_TONE = { high: 'red', medium: 'amber', low: 'slate' }
export const SeverityBadge = ({ severity }) => <Badge tone={SEV_TONE[severity]}>{humanize(severity)}</Badge>

export function Card({ title, subtitle, action, children, className = '', bodyClass = 'p-5' }) {
  return (
    <section className={`card ${className}`}>
      {(title || action) && (
        <header className="flex items-start justify-between gap-4 border-b border-slate-100 px-5 py-3.5">
          <div>
            <h3 className="font-display text-[15px] font-semibold text-ink-900">{title}</h3>
            {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  )
}

export function Stat({ label, value, hint, icon: Icon, tone = 'blue' }) {
  const t = { blue: 'bg-blue-50 text-blue-700', green: 'bg-emerald-50 text-emerald-700', amber: 'bg-amber-50 text-amber-700',
    red: 'bg-red-50 text-red-700', violet: 'bg-violet-50 text-violet-700', slate: 'bg-slate-100 text-slate-700' }[tone]
  return (
    <div className="card p-4 transition hover:-translate-y-0.5">
      <div className="flex items-center justify-between">
        <p className="text-xs font-medium text-slate-500">{label}</p>
        {Icon && <span className={`rounded-lg p-1.5 ${t}`}><Icon size={16} /></span>}
      </div>
      <p className="mt-2 font-display text-3xl font-semibold tracking-tight text-ink-900">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  )
}

export const Loading = ({ label = 'Loading…' }) => (
  <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500"><Loader2 className="animate-spin" size={18} />{label}</div>
)

export function ErrorBox({ error, onRetry }) {
  if (!error) return null
  return (
    <div className="flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
      <AlertTriangle size={18} className="mt-0.5 shrink-0" />
      <div className="flex-1">{error.message || String(error)}</div>
      {onRetry && <button className="btn-secondary !py-1" onClick={onRetry}>Retry</button>}
    </div>
  )
}

export const Empty = ({ title, children, icon: Icon = Inbox }) => (
  <div className="flex flex-col items-center justify-center py-10 text-center">
    <Icon className="text-slate-300" size={32} />
    <p className="mt-2 text-sm font-medium text-slate-700">{title}</p>
    {children && <p className="mt-1 max-w-md text-xs text-slate-500">{children}</p>}
  </div>
)

export function PageHeader({ title, subtitle, actions, eyebrow }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        {eyebrow && <p className="mb-1.5 text-xs font-semibold uppercase tracking-[.18em] text-violet-700">{eyebrow}</p>}
        <h1 className="text-3xl font-semibold tracking-tight text-ink-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex gap-2">{actions}</div>}
    </div>
  )
}

export function MemorySourceBadge({ backend }) {
  return backend === 'hindsight'
    ? <Badge tone="violet">Hindsight</Badge>
    : backend === 'local' ? <Badge tone="amber">Local fallback (not Hindsight)</Badge> : <Badge tone="red">Memory unavailable</Badge>
}

export function KV({ label, value, mono }) {
  return (
    <div>
      <dt className="text-[11px] font-medium uppercase tracking-wide text-slate-500">{label}</dt>
      <dd className={`mt-0.5 text-sm text-navy-900 ${mono ? 'font-mono' : ''}`}>{value ?? '—'}</dd>
    </div>
  )
}
