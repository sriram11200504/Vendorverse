import { BrainCircuit, CheckCircle2, Sparkles } from 'lucide-react'
import { date, humanize } from '../lib/format'
import { Badge } from './ui'

/** One recalled memory with provenance: what, when, why relevant, and how it influenced the recommendation. */
export default function MemoryCard({ m, compact = false }) {
  const md = m.metadata || {}
  return (
    <div className={`rounded-lg border p-3.5 ${m.is_similar_incident ? 'border-violet-300 bg-violet-50/50' : 'border-slate-200 bg-white'}`}>
      <div className="flex flex-wrap items-center gap-1.5">
        <BrainCircuit size={14} className="text-violet-600" />
        {md.invoice_number && <span className="text-xs font-semibold text-navy-900">{md.invoice_number}</span>}
        {md.record_type === 'vendor_master_fact' && <span className="text-xs font-semibold text-navy-900">Vendor master fact</span>}
        {m.is_verified && <Badge tone="green" icon={CheckCircle2}>Human-verified</Badge>}
        {m.is_similar_incident && <Badge tone="violet">Similar incident</Badge>}
        {m.type && <Badge tone="slate">{m.type}</Badge>}
        <span className="ml-auto text-[11px] text-slate-500">
          {m.occurred_start || m.mentioned_at ? `Remembered ${date(m.occurred_start || m.mentioned_at)}` : ''}
          {m.days_ago != null ? ` · ${m.days_ago}d ago` : ''}
          {m.score != null ? ` · score ${Number(m.score).toFixed(2)}` : ''}
        </span>
      </div>
      <p className={`mt-2 whitespace-pre-line text-sm text-slate-700 ${compact ? 'line-clamp-3' : ''}`}>{m.text}</p>
      {!compact && (
        <div className="mt-2 flex flex-wrap gap-1.5 text-[11px] text-slate-500">
          {(m.relevance_reasons || []).map((r) => (r === 'Same vendor (None)' ? `Same vendor (${(m.tags || []).find((t) => t.startsWith('vendor:')) || 'scoped recall'})` : r)).map((r) => <span key={r} className="rounded bg-slate-100 px-1.5 py-0.5">{r}</span>)}
          {md.credit_note_number && <span className="rounded bg-emerald-50 px-1.5 py-0.5 text-emerald-700">Credit note {md.credit_note_number}</span>}
          {md.decision && <span className="rounded bg-slate-100 px-1.5 py-0.5">Decision: {humanize(md.decision)}</span>}
          {m.document_id && <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono">doc {m.document_id}</span>}
          <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono">id {String(m.id).slice(0, 18)}</span>
        </div>
      )}
      {m.influence && (
        <div className="mt-2.5 flex gap-2 rounded-md bg-white p-2.5 text-xs text-violet-900 ring-1 ring-violet-200">
          <Sparkles size={14} className="mt-0.5 shrink-0 text-violet-600" />
          <span><b>Influence on recommendation:</b> {m.influence}</span>
        </div>
      )}
    </div>
  )
}
