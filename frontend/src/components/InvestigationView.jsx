import { useState } from 'react'
import {
  AlertTriangle, ArrowRight, BrainCircuit, Check, CheckCircle2, ChevronDown, ClipboardList, Copy, Cpu, Database, FileSearch,
  GitCompareArrows, HelpCircle, Link2, Mail, Sparkles, Wallet,
} from 'lucide-react'
import { date, inr } from '../lib/format'
import MemoryCard from './MemoryCard'

const STRENGTH = { high: 3, medium: 2, low: 1 }
const STRENGTH_TONE = { high: 'bg-emerald-500', medium: 'bg-amber-500', low: 'bg-red-500' }

/** Past similar cases, one per invoice, built from recalled memory metadata. */
export function pastCases(memories) {
  const byInv = new Map()
  for (const m of memories.filter((x) => x.is_similar_incident)) {
    const md = m.metadata || {}
    if (!md.invoice_number || byInv.has(md.invoice_number)) continue
    byInv.set(md.invoice_number, {
      invoice: md.invoice_number, when: md.decided_at || m.occurred_start || m.mentioned_at,
      disputed: Number(md.amount_disputed) || null, creditNote: md.credit_note_number || null, decision: md.decision,
      by: md.decided_by,
    })
  }
  return [...byInv.values()].sort((a, b) => String(a.when).localeCompare(String(b.when)))
}

function Meter({ level }) {
  const n = STRENGTH[level] || 0
  return (
    <span className="inline-flex items-end gap-0.5" title={`Evidence strength: ${level}`}>
      {[1, 2, 3].map((i) => <span key={i} className={`w-1.5 rounded-sm ${i <= n ? STRENGTH_TONE[level] : 'bg-slate-200'}`} style={{ height: 6 + i * 4 }} />)}
    </span>
  )
}

/* ---------------------------------------------------------------- 1. verdict */
export function Verdict({ rec, variance, cases, onNext, final }) {
  const recovered = cases.reduce((s, c) => s + (c.disputed || 0), 0)
  const tiles = [
    { icon: AlertTriangle, label: 'Overcharge on this invoice', value: variance ? inr(variance) : 'None', tone: 'text-red-600' },
    { icon: BrainCircuit, label: 'Same problem before', value: cases.length ? `${cases.length}×` : 'First time', tone: 'text-violet-700' },
    { icon: Wallet, label: 'Disputed in past cases', value: recovered ? inr(recovered) : '—', tone: 'text-slate-800' },
  ]
  return (
    <section className="relative overflow-hidden rounded-3xl bg-ink-950 p-6 text-white">
      <div className="pointer-events-none absolute -right-16 -top-20 h-64 w-64 animate-aurora rounded-full bg-violet-600/40 blur-3xl" />
      <div className="relative flex flex-wrap items-start justify-between gap-6">
        <div className="min-w-[280px] flex-1">
          <p className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[.2em] text-violet-300"><Sparkles size={13} />VendorSense suggests</p>
          <h2 className="mt-2 text-[28px] font-semibold leading-tight text-white">{rec.action_label}</h2>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-slate-300">{rec.action_detail}</p>
          <div className="mt-4 flex flex-wrap items-center gap-3 text-xs text-slate-300">
            <span className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1.5"><Meter level={rec.evidence_strength} />{rec.evidence_strength} confidence</span>
            <span className="text-slate-400">A suggestion only. You decide.</span>
          </div>
        </div>
        <button className="btn bg-white text-ink-950 hover:bg-violet-50" onClick={onNext}>{final ? 'View decision' : 'Make the decision'}<ArrowRight size={15} /></button>
      </div>
      <div className="relative mt-5 grid gap-3 sm:grid-cols-3">
        {tiles.map(({ icon: I, label, value, tone }) => (
          <div key={label} className="rounded-2xl bg-white p-4">
            <p className="flex items-center gap-1.5 text-[11px] text-slate-500"><I size={13} />{label}</p>
            <p className={`money mt-1 text-xl font-semibold ${tone}`}>{value}</p>
          </div>
        ))}
      </div>
    </section>
  )
}

/* ---------------------------------------------------------------- 2. what memory changed */
export function MemoryDiff({ without, withMem, changed, recalled, similar }) {
  const stronger = (STRENGTH[withMem.evidence_strength] || 0) - (STRENGTH[without.evidence_strength] || 0)
  const Side = ({ label, rec, dim }) => (
    <div className={`flex-1 rounded-2xl border p-4 ${dim ? 'border-slate-200 bg-slate-50' : 'border-violet-300 bg-violet-50/60'}`}>
      <p className={`text-[11px] font-semibold uppercase tracking-wider ${dim ? 'text-slate-500' : 'text-violet-700'}`}>{label}</p>
      <p className={`mt-1 font-display text-base font-semibold ${dim ? 'text-slate-600' : 'text-ink-900'}`}>{rec.action_label}</p>
      <p className="mt-1 flex items-center gap-2 text-xs text-slate-500"><Meter level={rec.evidence_strength} />{rec.evidence_strength} confidence</p>
    </div>
  )
  const chips = []
  if (changed) chips.push('Changed the action')
  if (stronger > 0) chips.push(`Raised confidence: ${without.evidence_strength} → ${withMem.evidence_strength}`)
  if (similar) chips.push(`Found ${similar} similar past case${similar > 1 ? 's' : ''}`)
  if (!chips.length) chips.push('No change: no relevant history yet')
  return (
    <section className="card p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-display text-[15px] font-semibold">What memory changed</h3>
        <span className="text-xs text-slate-500">{recalled} memories recalled from Hindsight</span>
      </div>
      <div className="flex flex-col items-stretch gap-3 md:flex-row md:items-center">
        <Side label="Without memory" rec={without} dim />
        <ArrowRight className="mx-auto shrink-0 rotate-90 text-violet-400 md:rotate-0" />
        <Side label="With memory" rec={withMem} />
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {chips.map((c) => <span key={c} className="inline-flex items-center gap-1 rounded-full bg-violet-600 px-2.5 py-1 text-[11px] font-semibold text-white"><Sparkles size={11} />{c}</span>)}
      </div>
    </section>
  )
}

/* ---------------------------------------------------------------- 3. story timeline */
export function CaseTimeline({ cases, current }) {
  if (!cases.length) return null
  return (
    <section className="card p-5">
      <h3 className="font-display text-[15px] font-semibold">The story so far</h3>
      <p className="text-xs text-slate-500">How this vendor's same problem ended each time. Remembered by Hindsight.</p>
      <div className="relative mt-5 overflow-x-auto pb-1">
        <div className="flex min-w-max items-start">
          {[...cases, { now: true, ...current }].map((c, i, arr) => (
            <div key={c.invoice} className="flex items-start">
              <div className="w-44 text-center">
                <span className={`mx-auto grid h-10 w-10 place-items-center rounded-full ring-4 ${c.now ? 'bg-amber-500 text-white ring-amber-100' : 'memory-gradient text-white ring-violet-100'}`}>
                  {c.now ? <HelpCircle size={18} /> : <CheckCircle2 size={18} />}
                </span>
                <p className="mt-2 text-[11px] text-slate-500">{c.now ? 'Now' : date(c.when)}</p>
                <p className="text-sm font-semibold text-ink-900">{c.invoice}</p>
                {c.disputed ? <p className="money text-xs text-red-600">{inr(c.disputed)}</p> : null}
                <p className={`mt-1 inline-block rounded-full px-2 py-0.5 text-[11px] font-medium ${c.now ? 'bg-amber-50 text-amber-800' : 'bg-emerald-50 text-emerald-700'}`}>
                  {c.now ? 'Your decision' : c.creditNote ? `Credit note ${c.creditNote}` : c.decision === 'reject' ? 'Rejected' : 'Approved'}
                </p>
              </div>
              {i < arr.length - 1 && <div className="mt-5 h-0.5 w-10 bg-gradient-to-r from-violet-300 to-violet-200" />}
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

/* ---------------------------------------------------------------- 4. why + to-do */
export function WhyAndTodo({ rec }) {
  const [done, setDone] = useState({})
  const todo = [...(rec.missing_information || []).map((t) => ({ t, kind: 'Get' })), ...(rec.assumptions || []).map((t) => ({ t, kind: 'Confirm' }))]
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <section className="card p-5">
        <h3 className="flex items-center gap-2 font-display text-[15px] font-semibold"><CheckCircle2 size={16} className="text-emerald-600" />Why, in short</h3>
        <p className="mb-3 text-xs text-slate-500">Facts backed by documents or memory</p>
        <ul className="space-y-2">
          {(rec.facts || []).slice(0, 5).map((f, i) => (
            <li key={i} className="flex gap-2.5 text-sm text-slate-700"><span className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full bg-emerald-50 text-emerald-600"><Check size={12} /></span>{f}</li>
          ))}
        </ul>
      </section>
      <section className="card p-5">
        <h3 className="flex items-center gap-2 font-display text-[15px] font-semibold"><ClipboardList size={16} className="text-amber-600" />Before you decide</h3>
        <p className="mb-3 text-xs text-slate-500">Tick these off as you go</p>
        {todo.length === 0 ? <p className="text-sm text-slate-500">Nothing missing. You can decide now.</p> : (
          <ul className="space-y-2">
            {todo.map(({ t, kind }, i) => (
              <li key={i}>
                <label className={`flex cursor-pointer gap-2.5 rounded-xl border p-2.5 text-sm transition ${done[i] ? 'border-emerald-200 bg-emerald-50/50 text-slate-400 line-through' : 'border-slate-200 text-slate-700 hover:border-amber-300'}`}>
                  <input type="checkbox" className="mt-0.5 accent-emerald-600" checked={!!done[i]} onChange={() => setDone((d) => ({ ...d, [i]: !d[i] }))} />
                  <span><span className={`mr-1.5 rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase no-underline ${kind === 'Get' ? 'bg-red-50 text-red-700' : 'bg-amber-50 text-amber-800'}`}>{kind}</span>{t}</span>
                </label>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}

/* ---------------------------------------------------------------- 5. collapsibles */
export function Fold({ icon: Icon, title, hint, children, defaultOpen = false, action }) {
  const [open, setOpen] = useState(defaultOpen)
  return (
    <section className="card overflow-hidden">
      <button onClick={() => setOpen((o) => !o)} className="flex w-full items-center gap-3 px-5 py-4 text-left hover:bg-slate-50/70">
        <span className="grid h-8 w-8 place-items-center rounded-lg bg-slate-100 text-slate-600"><Icon size={16} /></span>
        <span className="flex-1"><span className="block font-display text-[15px] font-semibold">{title}</span>{hint && <span className="block text-xs text-slate-500">{hint}</span>}</span>
        {action}
        <ChevronDown size={18} className={`text-slate-400 transition ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && <div className="animate-rise border-t border-slate-100 p-5">{children}</div>}
    </section>
  )
}

export function DraftEmail({ text }) {
  const [copied, setCopied] = useState(false)
  if (!text) return null
  const copy = async (e) => { e.stopPropagation(); await navigator.clipboard.writeText(text); setCopied(true); setTimeout(() => setCopied(false), 1800) }
  return (
    <Fold icon={Mail} title="Draft email to vendor" hint="Ready to edit. Nothing is sent automatically."
      action={<span role="button" tabIndex={0} onClick={copy} className="btn-secondary !py-1 text-xs">{copied ? <><Check size={13} />Copied</> : <><Copy size={13} />Copy</>}</span>}>
      <pre className="whitespace-pre-wrap rounded-xl bg-slate-50 p-4 font-sans text-sm leading-relaxed text-slate-700">{text}</pre>
    </Fold>
  )
}

export function FullExplanation({ rec }) {
  const Row = ({ t, c }) => c ? <div className="mb-4"><p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">{t}</p><p className="text-sm leading-relaxed text-slate-700">{c}</p></div> : null
  return (
    <Fold icon={FileSearch} title="Full AI explanation" hint="Summary, history comparison and evidence references">
      <Row t="Summary" c={rec.summary} />
      <Row t="Compared with history" c={rec.historical_comparison} />
      <Row t="Why it is similar" c={rec.similarity_explanation} />
      <Row t="Why this confidence" c={rec.evidence_strength_reason} />
      {rec.supporting_evidence?.length > 0 && (
        <div><p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">Evidence references</p>
          <ul className="space-y-1">{rec.supporting_evidence.map((x, i) => <li key={i} className="flex gap-2 text-xs text-slate-600"><Link2 size={12} className="mt-0.5 shrink-0 text-slate-400" />{x}</li>)}</ul>
        </div>
      )}
    </Fold>
  )
}

const STEP_ICON = { load_documents: Database, three_way_match: GitCompareArrows, recall_vendor_memory: BrainCircuit, relate_memories: Link2, reason: Cpu }
export function TraceStepper({ trace }) {
  return (
    <Fold icon={Cpu} title="How the agent worked" hint={`${trace.length} steps: documents → maths → memory → reasoning`}>
      <ol className="grid gap-3 md:grid-cols-5">
        {trace.map((s, i) => {
          const I = STEP_ICON[s.step] || Sparkles
          return (
            <li key={i} className="relative rounded-xl border border-slate-200 p-3">
              <span className={`grid h-8 w-8 place-items-center rounded-lg ${s.ok ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}><I size={15} /></span>
              <p className="mt-2 text-xs font-semibold capitalize">{i + 1}. {s.step.replace(/_/g, ' ')}</p>
              <p className="mt-0.5 text-[11px] leading-snug text-slate-500">{s.detail}</p>
            </li>
          )
        })}
      </ol>
    </Fold>
  )
}

export function MemoryList({ memories, request }) {
  const [all, setAll] = useState(false)
  const top = memories.filter((m) => m.is_similar_incident).slice(0, 3)
  const list = all ? memories : (top.length ? top : memories.slice(0, 3))
  return (
    <Fold icon={BrainCircuit} title="Memories used" defaultOpen={false}
      hint={`${memories.length} recalled${request ? ` · scoped to ${request.tags?.join(', ')}` : ''} · showing ${all ? 'all' : 'the most relevant'}`}>
      <div className="grid gap-3 lg:grid-cols-2">{list.map((m) => <MemoryCard key={m.id} m={m} />)}</div>
      {memories.length > list.length || all ? (
        <button className="btn-secondary mt-4 text-xs" onClick={() => setAll((a) => !a)}>{all ? 'Show fewer' : `Show all ${memories.length} memories`}</button>
      ) : null}
    </Fold>
  )
}
