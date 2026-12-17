import { Link, useNavigate } from 'react-router-dom'
import { BrainCircuit, History, Sparkles } from 'lucide-react'
import { date, inr } from '../lib/format'

export const LEVEL = {
  high: { label: 'High watch', ring: '#ef4444', fill: '#fee2e2', text: 'text-red-700', chip: 'bg-red-50 text-red-700 ring-red-200' },
  medium: { label: 'Medium watch', ring: '#f59e0b', fill: '#fef3c7', text: 'text-amber-700', chip: 'bg-amber-50 text-amber-800 ring-amber-200' },
  low: { label: 'Low watch', ring: '#10b981', fill: '#d1fae5', text: 'text-emerald-700', chip: 'bg-emerald-50 text-emerald-700 ring-emerald-200' },
  new: { label: 'New vendor', ring: '#3b82f6', fill: '#dbeafe', text: 'text-blue-700', chip: 'bg-blue-50 text-blue-700 ring-blue-200' },
}

export const TYPE_COLOR = {
  unexpected_freight: '#f97316', freight_over_allowance: '#fb923c', price_mismatch: '#8b5cf6', quantity_mismatch: '#0ea5e9',
  duplicate_invoice: '#ef4444', possible_duplicate: '#f43f5e', tax_rate_mismatch: '#14b8a6', missing_po: '#64748b',
  missing_grn: '#94a3b8', vendor_mismatch: '#e11d48', unexpected_line_item: '#a855f7', arithmetic_error: '#eab308',
}

export function WatchChip({ level, score, title }) {
  const l = LEVEL[level] || LEVEL.low
  return <span title={title} className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset ${l.chip}`}>{l.label}{score != null && level !== 'new' ? ` · ${score}` : ''}</span>
}

/** Déjà vu chip: this vendor already had this kind of problem and a human resolved it. */
export function DejaVuChip({ p }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-gradient-to-r from-violet-600 to-indigo-600 px-2 py-0.5 text-[11px] font-semibold text-white shadow-sm">
      <History size={11} /> Seen before · {p.invoice_number}{p.credit_note_number ? ` → ${p.credit_note_number}` : p.decision === 'reject' ? ' → rejected' : ''}
    </span>
  )
}

/** Constellation: the memory bank at the centre, each vendor a node sized by remembered lessons, coloured by watch level. */
export function MemoryConstellation({ vendors }) {
  const nav = useNavigate()
  const W = 560, H = 330, cx = W / 2, cy = H / 2 + 6
  const n = vendors.length || 1
  const maxMem = Math.max(1, ...vendors.map((v) => v.memories))
  const nodes = vendors.map((v, i) => {
    const a = -Math.PI / 2 + (i * 2 * Math.PI) / n + Math.PI / n
    const rx = 205, ry = 118
    return { ...v, x: cx + rx * Math.cos(a), y: cy + ry * Math.sin(a), r: 15 + 13 * (v.memories / maxMem) }
  })
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Vendor memory constellation">
      <defs>
        <radialGradient id="core" cx="50%" cy="40%" r="60%"><stop offset="0%" stopColor="#a78bfa" /><stop offset="60%" stopColor="#4f46e5" /><stop offset="100%" stopColor="#0e7490" /></radialGradient>
        <filter id="glow"><feGaussianBlur stdDeviation="6" result="b" /><feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
      </defs>
      <ellipse cx={cx} cy={cy} rx="205" ry="118" fill="none" stroke="#e2e8f0" strokeDasharray="2 6" />
      {nodes.map((v) => (
        <line key={`l-${v.id}`} x1={cx} y1={cy} x2={v.x} y2={v.y} stroke={v.repeat_patterns.length ? '#8b5cf6' : '#cbd5e1'}
          strokeWidth={v.repeat_patterns.length ? 2 : 1.2} className="flow-line" opacity=".8" />
      ))}
      <g filter="url(#glow)">
        <circle cx={cx} cy={cy} r="40" fill="url(#core)" />
      </g>
      <circle cx={cx} cy={cy} r="40" fill="none" stroke="#c4b5fd" strokeOpacity=".6">
        <animate attributeName="r" values="40;56;40" dur="3.2s" repeatCount="indefinite" />
        <animate attributeName="stroke-opacity" values=".6;0;.6" dur="3.2s" repeatCount="indefinite" />
      </circle>
      <text x={cx} y={cy - 3} textAnchor="middle" className="fill-white font-display" fontSize="13" fontWeight="600">Hindsight</text>
      <text x={cx} y={cy + 13} textAnchor="middle" className="fill-violet-100" fontSize="10">memory bank</text>
      {nodes.map((v) => {
        const l = LEVEL[v.watch_level] || LEVEL.low
        const below = v.y > cy
        return (
          <g key={v.id} className="cursor-pointer" onClick={() => nav(`/vendors/${v.id}`)}>
            {v.repeat_patterns.length > 0 && (
              <circle cx={v.x} cy={v.y} r={v.r + 4} fill="none" stroke={l.ring} strokeOpacity=".5">
                <animate attributeName="r" values={`${v.r + 2};${v.r + 12};${v.r + 2}`} dur="2.4s" repeatCount="indefinite" />
                <animate attributeName="stroke-opacity" values=".6;0;.6" dur="2.4s" repeatCount="indefinite" />
              </circle>
            )}
            <circle cx={v.x} cy={v.y} r={v.r} fill={l.fill} stroke={l.ring} strokeWidth="2" />
            <text x={v.x} y={v.y + 4} textAnchor="middle" fontSize="12" fontWeight="700" className="font-display" fill="#0d1428">{v.memories}</text>
            <text x={v.x} y={below ? v.y + v.r + 15 : v.y - v.r - 18} textAnchor="middle" fontSize="11.5" fontWeight="600" fill="#0d1428">{v.name.split(' ').slice(0, 2).join(' ')}</text>
            <text x={v.x} y={below ? v.y + v.r + 28 : v.y - v.r - 6} textAnchor="middle" fontSize="10" fill={l.ring}>
              {v.repeat_patterns.length ? `↻ ${v.repeat_patterns[0].title.toLowerCase()} ×${v.repeat_patterns[0].count}` : l.label}
            </text>
          </g>
        )
      })}
    </svg>
  )
}

/** Cumulative human-verified lessons over time. */
export function GrowthChart({ growth }) {
  if (!growth?.length) return <p className="py-8 text-center text-xs text-slate-500">No lessons yet. Resolve an exception to teach the agent.</p>
  const W = 320, H = 110, pad = 18
  const max = Math.max(...growth.map((g) => g.total))
  const pts = growth.map((g, i) => [pad + (i * (W - 2 * pad)) / Math.max(1, growth.length - 1), H - pad - ((H - 2 * pad) * g.total) / max])
  const line = pts.map((p) => p.join(',')).join(' ')
  const area = `${pad},${H - pad} ${line} ${pts[pts.length - 1][0]},${H - pad}`
  const mon = (m) => new Date(`${m}-01T00:00:00`).toLocaleDateString('en-IN', { month: 'short' })
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full">
      <defs><linearGradient id="gArea" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#8b5cf6" stopOpacity=".35" /><stop offset="100%" stopColor="#8b5cf6" stopOpacity="0" /></linearGradient></defs>
      <polygon points={area} fill="url(#gArea)" />
      <polyline points={line} fill="none" stroke="#7c3aed" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
      {pts.map(([x, y], i) => (
        <g key={i}>
          <circle cx={x} cy={y} r="3.5" fill="#fff" stroke="#7c3aed" strokeWidth="2" />
          <text x={x} y={y - 8} textAnchor="middle" fontSize="9.5" fontWeight="600" fill="#4c1d95">{growth[i].total}</text>
          <text x={x} y={H - 4} textAnchor="middle" fontSize="9" fill="#64748b">{mon(growth[i].month)}</text>
        </g>
      ))}
    </svg>
  )
}

export function LearningFeed({ items }) {
  if (!items?.length) return <p className="py-6 text-center text-xs text-slate-500">Nothing learned yet.</p>
  return (
    <ol className="relative space-y-3 border-l border-violet-200 pl-4">
      {items.map((it) => (
        <li key={it.invoice_id} className="relative">
          <span className={`absolute -left-[21px] top-1 grid h-2.5 w-2.5 place-items-center rounded-full ring-4 ring-white ${it.had_exception ? 'bg-violet-600' : 'bg-slate-300'}`} />
          <Link to={`/invoices/${it.invoice_id}`} className="block text-[13px] leading-snug text-slate-700 hover:text-violet-700">{it.lesson}</Link>
          <p className="mt-0.5 text-[11px] text-slate-400">{date(it.at)} · confirmed by {it.reviewer}</p>
        </li>
      ))}
    </ol>
  )
}

/** Horizontal strip: one tile per invoice, coloured by exception type. The vendor's "behaviour DNA". */
export function DnaStrip({ timeline, size = 'md' }) {
  const h = size === 'sm' ? 'h-5' : 'h-8'
  return (
    <div className="flex gap-1">
      {timeline.map((t) => {
        const types = t.types.length ? t.types : [null]
        return (
          <Link key={t.invoice_id} to={`/invoices/${t.invoice_id}`} title={`${t.invoice_number} · ${date(t.date)}${t.types.length ? ` · ${t.types.join(', ').replace(/_/g, ' ')} · ${inr(t.disputed)}` : ' · clean'}`}
            className={`flex ${h} min-w-[14px] flex-1 flex-col overflow-hidden rounded-md ring-1 ring-inset ring-black/5 transition hover:scale-y-110`}>
            {types.map((ty, i) => <span key={i} className="flex-1" style={{ background: ty ? TYPE_COLOR[ty] || '#64748b' : '#e2e8f0' }} />)}
          </Link>
        )
      })}
    </div>
  )
}

export function DnaLegend({ types }) {
  const list = [...new Set(types)]
  if (!list.length) return null
  return (
    <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-slate-500">
      {list.map((t) => <span key={t} className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-sm" style={{ background: TYPE_COLOR[t] || '#64748b' }} />{t.replace(/_/g, ' ')}</span>)}
      <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-sm bg-slate-200" />clean</span>
    </div>
  )
}

export const MemoryBadge = () => <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-violet-700"><BrainCircuit size={12} />Memory</span>
export const AiBadge = () => <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-indigo-700"><Sparkles size={12} />AI</span>
