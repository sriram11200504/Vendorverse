import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, BrainCircuit, ChevronDown, ChevronRight, DatabaseZap, Search, Sparkles } from 'lucide-react'
import { api } from '../lib/api'
import { dateTime, humanize } from '../lib/format'
import { Badge, Card, Empty, ErrorBox, Loading, MemorySourceBadge, PageHeader, useAsync } from '../components/ui'
import MemoryCard from '../components/MemoryCard'

const OP_TONE = { retain: 'green', recall: 'blue', reflect: 'violet' }
const OP_ICON = { retain: DatabaseZap, recall: Search, reflect: Sparkles }

export default function MemoryInspector() {
  const [op, setOp] = useState('')
  const status = useAsync(() => api.health(), [])
  const invs = useAsync(() => api.memoryInvestigations(), [])
  const events = useAsync(() => api.memoryEvents(op ? `?operation=${op}&limit=200` : '?limit=200'), [op])
  const [open, setOpen] = useState(null)
  const mem = status.data?.memory

  return (
    <>
      <PageHeader eyebrow="Hindsight" title="Memory inspector"
        subtitle="What was remembered, when, which incident was recalled, and how it influenced each recommendation." />

      {mem && (
        <div className="card mb-6 grid gap-4 p-5 md:grid-cols-4">
          <div><p className="text-xs text-slate-500">Backend</p><div className="mt-1"><MemorySourceBadge backend={mem.backend} /></div></div>
          <div><p className="text-xs text-slate-500">Memory bank</p><p className="mt-1 font-mono text-sm">{mem.bank_id}</p></div>
          <div><p className="text-xs text-slate-500">Isolation</p><p className="mt-1 text-sm">Tag <code className="font-mono">vendor:&lt;id&gt;</code> · <code className="font-mono">all_strict</code> + client-side guard</p></div>
          <div><p className="text-xs text-slate-500">Health</p><p className={`mt-1 text-sm ${mem.last_error ? 'text-red-700' : 'text-emerald-700'}`}>{mem.last_error ? `Last error: ${mem.last_error}` : mem.last_ok_at ? `OK · last call ${dateTime(mem.last_ok_at)}` : 'No calls yet this session'}</p></div>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-3" title="Investigations: memory → recommendation" subtitle="How recalled memories changed each decision" bodyClass="divide-y divide-slate-100">
          {invs.loading ? <Loading /> : invs.error ? <div className="p-5"><ErrorBox error={invs.error} /></div> : invs.data.length === 0 ? (
            <Empty title="No investigations yet" icon={BrainCircuit}>Open an invoice with exceptions and run the AI investigation.</Empty>
          ) : invs.data.map((iv) => {
            const isOpen = open === iv.id
            const similar = iv.memory.memories.filter((m) => m.is_similar_incident)
            return (
              <div key={iv.id}>
                <button onClick={() => setOpen(isOpen ? null : iv.id)} className="flex w-full items-start gap-3 px-5 py-4 text-left hover:bg-slate-50">
                  {isOpen ? <ChevronDown size={16} className="mt-1 text-slate-400" /> : <ChevronRight size={16} className="mt-1 text-slate-400" />}
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium">{iv.invoice_number}</span><span className="text-xs text-slate-500">{iv.vendor_name}</span>
                      {iv.memory_changed_action && <Badge tone="violet" icon={Sparkles}>Memory changed the action</Badge>}
                      {!iv.memory.ok && <Badge tone="red">Recall failed</Badge>}
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs">
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-slate-600">Without memory: {iv.without_action}</span>
                      <ArrowRight size={12} className="text-slate-400" />
                      <span className="rounded bg-violet-100 px-2 py-0.5 font-medium text-violet-800">With memory: {iv.with_action}</span>
                    </div>
                    <p className="mt-1 text-[11px] text-slate-500">{dateTime(iv.created_at)} · {iv.memory.memories.length} recalled · {similar.length} similar · {iv.memory.excluded_by_isolation_guard} excluded by isolation guard</p>
                  </div>
                </button>
                {isOpen && (
                  <div className="space-y-3 bg-slate-50/60 px-5 pb-5 pt-1">
                    {iv.memory.request && <pre className="overflow-x-auto rounded-lg bg-navy-950 p-3 text-[11px] text-slate-200">{JSON.stringify(iv.memory.request, null, 2)}</pre>}
                    {iv.memory.memories.length === 0 ? <p className="text-sm text-slate-500">No memories were recalled: treated as a first occurrence.</p>
                      : iv.memory.memories.map((m) => <MemoryCard key={m.id} m={m} />)}
                    <Link to={`/invoices/${iv.invoice_id}`} className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline">Open invoice <ArrowRight size={12} /></Link>
                  </div>
                )}
              </div>
            )
          })}
        </Card>

        <Card className="lg:col-span-2" title="Memory operations log" subtitle="Every retain / recall / reflect call"
          action={<select className="input !w-auto !py-1 text-xs" value={op} onChange={(e) => setOp(e.target.value)}>
            <option value="">All</option><option value="retain">Retain</option><option value="recall">Recall</option><option value="reflect">Reflect</option>
          </select>} bodyClass="max-h-[760px] overflow-y-auto divide-y divide-slate-100">
          {events.loading ? <Loading /> : events.error ? <div className="p-5"><ErrorBox error={events.error} /></div> : events.data.length === 0 ? <Empty title="No memory operations yet" /> : events.data.map((e) => <EventRow key={e.id} e={e} />)}
        </Card>
      </div>
    </>
  )
}

function EventRow({ e }) {
  const [open, setOpen] = useState(false)
  const Icon = OP_ICON[e.operation] || BrainCircuit
  const req = e.request || {}
  const summary = e.operation === 'retain' ? (req.metadata?.invoice_number ? `Invoice ${req.metadata.invoice_number} · ${humanize(req.metadata.record_type)}` : humanize(req.metadata?.record_type))
    : e.operation === 'recall' ? `“${(req.query || '').slice(0, 70)}…” → ${e.response?.count ?? 0} results` : (req.query || '').slice(0, 80)
  return (
    <div className="px-5 py-3">
      <button onClick={() => setOpen(!open)} className="flex w-full items-start gap-3 text-left">
        <span className={`mt-0.5 rounded-md p-1 ${e.success ? 'bg-slate-100 text-slate-600' : 'bg-red-100 text-red-700'}`}><Icon size={14} /></span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge tone={e.success ? OP_TONE[e.operation] : 'red'}>{e.operation}{!e.success && ' failed'}</Badge>
            <span className="text-xs font-medium">{e.vendor_id}</span>
            <span className="ml-auto text-[11px] text-slate-400">{dateTime(e.created_at)} · {e.latency_ms}ms</span>
          </div>
          <p className="mt-1 truncate text-xs text-slate-600">{summary}</p>
          {req.timestamp && e.operation === 'retain' && <p className="text-[11px] text-slate-400">Event time: {dateTime(req.timestamp)}</p>}
          {!e.success && <p className="mt-1 text-xs text-red-700">{e.error}</p>}
        </div>
      </button>
      {open && <pre className="mt-2 max-h-80 overflow-auto rounded-lg bg-navy-950 p-3 text-[11px] text-slate-200">{JSON.stringify({ request: e.request, response: e.response }, null, 2)}</pre>}
    </div>
  )
}
