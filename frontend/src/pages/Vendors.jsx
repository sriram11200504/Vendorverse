import { Link } from 'react-router-dom'
import { ArrowRight, BrainCircuit, Repeat, Wallet } from 'lucide-react'
import { api } from '../lib/api'
import { inr } from '../lib/format'
import { ErrorBox, Loading, PageHeader, useAsync } from '../components/ui'
import { DnaLegend, DnaStrip, LEVEL, WatchChip } from '../components/insights'

function Gauge({ score, level }) {
  const l = LEVEL[level] || LEVEL.low
  const r = 26, c = 2 * Math.PI * r
  return (
    <svg viewBox="0 0 64 64" className="h-16 w-16 shrink-0">
      <g transform="rotate(-90 32 32)">
        <circle cx="32" cy="32" r={r} fill="none" stroke="#f1f5f9" strokeWidth="7" />
        <circle cx="32" cy="32" r={r} fill="none" stroke={l.ring} strokeWidth="7" strokeLinecap="round" strokeDasharray={`${(c * (level === 'new' ? 0 : score)) / 100} ${c}`} />
      </g>
      <text x="32" y="37" textAnchor="middle" className="font-display" fontSize="15" fontWeight="700" fill="#0d1428">{level === 'new' ? 'new' : score}</text>
    </svg>
  )
}

export default function Vendors() {
  const { data, error, loading, reload } = useAsync(() => api.insights(), [])
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (loading) return <Loading />
  return (
    <>
      <PageHeader eyebrow="Vendor DNA" title="Know every vendor's habits" subtitle="Each tile is one invoice. Colours show what went wrong. Repeating colours are habits worth acting on." />
      <div className="grid gap-4 lg:grid-cols-2">
        {data.vendors.map((v) => <VendorCard key={v.id} id={v.id} v={v} />)}
      </div>
      <p className="mt-6 text-xs text-slate-500">Watch score = {data.vendors[0]?.score_basis}. Computed from your records, not by AI.</p>
    </>
  )
}

function VendorCard({ id, v }) {
  const { data } = useAsync(() => api.vendorInsights(id), [id])
  const types = (data?.timeline || []).flatMap((t) => t.types)
  return (
    <Link to={`/vendors/${v.id}`} className="card group block p-5 transition hover:-translate-y-0.5 hover:border-violet-300">
      <div className="flex items-start gap-4">
        <Gauge score={v.watch_score} level={v.watch_level} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <p className="truncate font-display text-lg font-semibold">{v.name}</p>
            <WatchChip level={v.watch_level} />
          </div>
          <p className="text-xs text-slate-500">{v.id} · {v.category}</p>
          <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
            <span>{v.invoices} invoices</span>
            <span className={v.with_exceptions ? 'text-amber-700' : ''}>{v.with_exceptions} with exceptions</span>
            <span className="inline-flex items-center gap-1 text-violet-700"><BrainCircuit size={12} />{v.memories} memories</span>
            {v.recovered > 0 && <span className="inline-flex items-center gap-1 text-emerald-700"><Wallet size={12} />{inr(v.recovered)} recovered</span>}
          </div>
        </div>
        <ArrowRight size={18} className="text-slate-300 transition group-hover:translate-x-0.5 group-hover:text-violet-600" />
      </div>
      <div className="mt-4">
        {data?.timeline?.length ? <DnaStrip timeline={data.timeline} /> : <div className="grid h-8 place-items-center rounded-md border border-dashed border-slate-200 text-[11px] text-slate-400">No invoices yet</div>}
        <div className="mt-2"><DnaLegend types={types} /></div>
      </div>
      {v.repeat_patterns.length > 0 && (
        <div className="mt-3 flex items-center gap-2 rounded-xl bg-violet-50 px-3 py-2 text-xs text-violet-900">
          <Repeat size={13} /> Habit: {v.repeat_patterns.map((p) => `${p.title.toLowerCase()} ×${p.count}`).join(', ')}
        </div>
      )}
    </Link>
  )
}
