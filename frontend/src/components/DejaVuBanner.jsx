import { Link } from 'react-router-dom'
import { ArrowRight, History } from 'lucide-react'
import { api } from '../lib/api'
import { date, inr } from '../lib/format'
import { useAsync } from './ui'

/** Instant "seen this before" alert: shown the moment an invoice opens, before any AI call. */
export default function DejaVuBanner({ invoiceId, onInvestigate }) {
  const { data } = useAsync(() => api.dejaVu(invoiceId), [invoiceId])
  const prec = data?.precedents || []
  if (!prec.length) return null
  const p = prec[0]
  return (
    <div className="relative mb-5 animate-rise overflow-hidden rounded-2xl border border-violet-200 bg-gradient-to-r from-violet-600 via-indigo-600 to-cyan-600 p-[1px] shadow-[0_16px_40px_-20px_rgba(109,40,217,.8)]">
      <div className="relative flex flex-wrap items-center gap-4 rounded-[15px] bg-white/95 px-5 py-4">
        <span className="relative grid h-11 w-11 shrink-0 place-items-center">
          <span className="absolute inset-0 animate-pulse-ring rounded-full bg-violet-400/40" />
          <span className="relative grid h-11 w-11 place-items-center rounded-full memory-gradient text-white"><History size={20} /></span>
        </span>
        <div className="min-w-[260px] flex-1">
          <p className="font-display text-base font-semibold text-ink-900">Déjà vu: this vendor did this before.</p>
          <p className="mt-0.5 text-sm text-slate-600">
            <b>{p.shared_titles.join(', ')}</b> on{' '}
            <Link to={`/invoices/${p.invoice_id}`} className="font-medium text-violet-700 hover:underline">{p.invoice_number}</Link>
            {' '}({date(p.invoice_date)}, {inr(p.disputed)} disputed).{' '}
            {p.decision === 'approve' && p.credit_note_number ? <>Settled with credit note <b>{p.credit_note_number}</b> ({inr(p.credit_note_amount)}).</>
              : p.decision === 'reject' ? <>The invoice was <b>rejected</b>.</> : <>Approved after review.</>}
            {' '}Decided by {p.reviewer}.
            {prec.length > 1 && <span className="text-slate-500"> +{prec.length - 1} earlier case{prec.length > 2 ? 's' : ''}.</span>}
          </p>
          <p className="mt-1 text-[11px] text-slate-400">From your decision records. Run the AI investigation to bring in Hindsight's full memory.</p>
        </div>
        {onInvestigate && <button className="btn-memory" onClick={onInvestigate}>Investigate with memory <ArrowRight size={15} /></button>}
      </div>
    </div>
  )
}
