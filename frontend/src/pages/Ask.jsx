import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { AlertTriangle, ArrowUp, BrainCircuit, Building2, CheckCircle2, Quote, Sparkles } from 'lucide-react'
import { api } from '../lib/api'
import { date } from '../lib/format'
import { useAsync } from '../components/ui'

const STARTERS = [
  { q: 'How do we usually handle freight charges from Godavari?', v: 'V-1002' },
  { q: 'Has Sri Lakshmi ever over-charged us? How was it settled?', v: 'V-1001' },
  { q: 'What should I check first on the next Nizam Fasteners invoice?', v: 'V-1003' },
  { q: 'What do we know about Kakatiya Hydraulics so far?', v: 'V-1004' },
]

const STEPS = ['Scoping to one vendor', 'Recalling memories from Hindsight', 'Reflecting over verified outcomes', 'Writing the answer']

function Thinking() {
  const [i, setI] = useState(0)
  useEffect(() => { const t = setInterval(() => setI((x) => Math.min(STEPS.length - 1, x + 1)), 3000); return () => clearInterval(t) }, [])
  return (
    <div className="card flex items-start gap-3 p-5">
      <span className="relative mt-0.5 grid h-9 w-9 shrink-0 place-items-center">
        <span className="absolute inset-0 animate-pulse-ring rounded-full bg-violet-400/40" />
        <span className="relative grid h-9 w-9 place-items-center rounded-full memory-gradient text-white"><BrainCircuit size={17} /></span>
      </span>
      <div className="flex-1 space-y-1.5">
        {STEPS.map((s, k) => (
          <p key={s} className={`flex items-center gap-2 text-sm transition ${k < i ? 'text-slate-400' : k === i ? 'font-medium text-violet-800' : 'text-slate-300'}`}>
            {k < i ? <CheckCircle2 size={14} className="text-emerald-500" /> : <span className={`h-1.5 w-1.5 rounded-full ${k === i ? 'animate-pulse bg-violet-600' : 'bg-slate-300'}`} />}{s}
          </p>
        ))}
        <div className="shimmer mt-2 h-2 w-2/3 rounded-full bg-violet-100" />
      </div>
    </div>
  )
}

function Answer({ a }) {
  if (a.error) return <div className="card flex gap-2 p-4 text-sm text-red-700"><AlertTriangle size={16} />{a.error}</div>
  const r = a.result
  if (r.needs_vendor) return null
  const sources = r.based_on?.length ? r.based_on : r.memories
  return (
    <div className="card animate-rise overflow-hidden">
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 bg-gradient-to-r from-violet-50 to-cyan-50 px-5 py-3 text-xs">
        <Building2 size={14} className="text-violet-700" />
        <Link to={`/vendors/${r.vendor.id}`} className="font-semibold text-ink-900 hover:underline">{r.vendor.name}</Link>
        <span className="text-slate-500">{r.detected_vendor ? '· vendor detected from your question' : '· vendor selected'}</span>
        <span className="ml-auto rounded-full bg-white px-2 py-0.5 font-medium text-violet-700 ring-1 ring-violet-200">
          {r.backend === 'hindsight' ? 'Hindsight recall + reflect' : 'Local fallback · recall only'}
        </span>
      </div>
      <div className="p-5">
        {r.answer ? (
          <div className="flex gap-3">
            <Quote size={18} className="mt-1 shrink-0 text-violet-300" />
            <p className="whitespace-pre-line text-[15px] leading-relaxed text-slate-800">{r.answer}</p>
          </div>
        ) : (
          <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
            No synthesised answer: {r.reflect_error || 'reflect returned nothing'}. The matching memories are listed below so you can read them directly.
          </p>
        )}
        {sources?.length > 0 && (
          <div className="mt-5">
            <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">Based on {sources.length} remembered item{sources.length > 1 ? 's' : ''}</p>
            <div className="grid gap-2 md:grid-cols-2">
              {sources.map((m) => (
                <div key={m.id} className="rounded-xl border border-slate-200 bg-slate-50/60 p-3 text-xs leading-relaxed text-slate-700">
                  <div className="mb-1 flex items-center gap-1.5 text-[11px] text-slate-500">
                    <BrainCircuit size={12} className="text-violet-600" />
                    {m.metadata?.invoice_number || (m.metadata?.record_type === 'vendor_master_fact' ? 'Vendor fact' : 'Memory')}
                    {m.metadata?.record_type === 'human_verified_resolution' && <span className="rounded-full bg-emerald-50 px-1.5 text-emerald-700">human-verified</span>}
                    {(m.occurred_start || m.mentioned_at) && <span className="ml-auto">{date(m.occurred_start || m.mentioned_at)}</span>}
                  </div>
                  {m.text.length > 260 ? `${m.text.slice(0, 260)}…` : m.text}
                </div>
              ))}
            </div>
          </div>
        )}
        <p className="mt-4 text-[11px] text-slate-400">Answers come only from this vendor's memories. They are guidance, not a decision.</p>
      </div>
    </div>
  )
}

export default function Ask() {
  const [params] = useSearchParams()
  const { data: vendors } = useAsync(() => api.vendors(), [])
  const [q, setQ] = useState(params.get('q') || '')
  const [vendorId, setVendorId] = useState('')
  const [thread, setThread] = useState([])
  const [busy, setBusy] = useState(false)
  const [needVendor, setNeedVendor] = useState(null)
  const bottom = useRef(null)
  const asked = useRef(false)

  async function send(question = q, vid = vendorId) {
    const text = question.trim()
    if (text.length < 3 || busy) return
    setBusy(true); setNeedVendor(null)
    try {
      const result = await api.ask(text, vid)
      if (result.needs_vendor) setNeedVendor(text)
      else setThread((t) => [...t, { q: text, result }])
      setQ('')
    } catch (e) {
      setThread((t) => [...t, { q: text, error: e.message }])
    } finally { setBusy(false) }
  }

  useEffect(() => { if (params.get('q') && !asked.current) { asked.current = true; send(params.get('q')) } }, []) // eslint-disable-line
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [thread, busy])

  return (
    <div className="mx-auto max-w-3xl">
      <div className="mb-6 text-center">
        <span className="mx-auto mb-3 grid h-14 w-14 animate-float place-items-center rounded-2xl memory-gradient text-white shadow-[0_16px_32px_-12px_rgba(109,40,217,.8)]"><Sparkles size={24} /></span>
        <h1 className="text-3xl font-semibold">Ask the memory</h1>
        <p className="mx-auto mt-2 max-w-lg text-sm text-slate-500">
          Senior staff leave. Their know-how shouldn't. Ask anything about a vendor's history and get an answer built from your team's verified decisions.
        </p>
      </div>

      {thread.length === 0 && !busy && (
        <div className="mb-6 grid gap-2 sm:grid-cols-2">
          {STARTERS.map((s) => (
            <button key={s.q} onClick={() => { setVendorId(s.v); send(s.q, s.v) }}
              className="card group p-4 text-left text-sm text-slate-700 transition hover:-translate-y-0.5 hover:border-violet-300">
              <span className="text-violet-600">“</span>{s.q}<span className="text-violet-600">”</span>
              <span className="mt-2 block text-[11px] text-slate-400 group-hover:text-violet-600">Ask this →</span>
            </button>
          ))}
        </div>
      )}

      <div className="space-y-5">
        {thread.map((t, i) => (
          <div key={i} className="space-y-3">
            <div className="flex justify-end"><p className="max-w-[80%] rounded-2xl rounded-br-md bg-ink-900 px-4 py-2.5 text-sm text-white">{t.q}</p></div>
            <Answer a={t} />
          </div>
        ))}
        {busy && <Thinking />}
        {needVendor && (
          <div className="card animate-rise p-4 text-sm">
            <p className="font-medium">Which vendor is this about?</p>
            <p className="text-xs text-slate-500">Each vendor's memory is kept separate, so I search one at a time.</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {(vendors || []).map((v) => <button key={v.id} className="btn-secondary !py-1 text-xs" onClick={() => { setVendorId(v.id); send(needVendor, v.id) }}>{v.name}</button>)}
            </div>
          </div>
        )}
        <div ref={bottom} />
      </div>

      <form onSubmit={(e) => { e.preventDefault(); send() }} className="no-print sticky bottom-4 mt-6">
        <div className="flex items-center gap-2 rounded-2xl border border-slate-200 bg-white p-2 shadow-[0_20px_40px_-20px_rgba(13,20,40,.35)] focus-within:border-violet-400 focus-within:ring-4 focus-within:ring-violet-100">
          <select value={vendorId} onChange={(e) => setVendorId(e.target.value)} className="max-w-[150px] rounded-xl border-0 bg-slate-100 px-2 py-2 text-xs font-medium text-slate-700 outline-none">
            <option value="">Auto-detect vendor</option>
            {(vendors || []).map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
          </select>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. Why do we keep getting freight on Godavari invoices?" className="flex-1 bg-transparent px-2 text-sm outline-none" maxLength={500} />
          <button className="btn-memory !rounded-xl !px-3" disabled={busy || q.trim().length < 3} aria-label="Ask"><ArrowUp size={17} /></button>
        </div>
      </form>
    </div>
  )
}
