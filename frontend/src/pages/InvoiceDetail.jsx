import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import {
  AlertTriangle, ArrowRight, BrainCircuit, CheckCircle2, ClipboardCheck, ExternalLink, FileSearch, GitCompareArrows,
  History, Loader2, Scale, ShieldAlert, Sparkles, XCircle,
} from 'lucide-react'
import { api } from '../lib/api'
import { date, dateTime, humanize, inr, num } from '../lib/format'
import { Badge, Card, Empty, ErrorBox, KV, Loading, MemorySourceBadge, SeverityBadge, StatusBadge, useAsync } from '../components/ui'
import MemoryCard from '../components/MemoryCard'
import DejaVuBanner from '../components/DejaVuBanner'
import { NewVendorBanner } from '../components/VendorOnboarding'
import { CaseTimeline, DraftEmail, Fold, FullExplanation, MemoryDiff, MemoryList, TraceStepper, Verdict, WhyAndTodo, pastCases } from '../components/InvestigationView'

const TABS = [
  { id: 'extraction', label: 'Extraction', icon: FileSearch },
  { id: 'match', label: 'Three-way match', icon: GitCompareArrows },
  { id: 'investigation', label: 'AI investigation', icon: Sparkles },
  { id: 'resolution', label: 'Human resolution', icon: ClipboardCheck },
  { id: 'audit', label: 'Audit trail', icon: History },
]
const FINAL = ['approved', 'rejected']

export default function InvoiceDetail() {
  const { id } = useParams()
  const { data, error, loading, reload, setData } = useAsync(() => api.invoice(id), [id])
  const [search] = useSearchParams()
  const [tab, setTab] = useState(() => (TABS.some((t) => t.id === search.get('tab')) ? search.get('tab') : null))

  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (loading && !data) return <Loading />
  const { invoice: inv, vendor, investigation } = data
  const m = inv.match_result
  const active = tab || (investigation ? 'investigation' : m.exceptions.length ? 'match' : 'extraction')

  return (
    <>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="mb-1 text-xs font-semibold uppercase tracking-[.18em] text-violet-700">{inv.id} · {inv.source === 'historical' ? 'Historical record' : 'Uploaded'}</p>
          <h1 className="flex flex-wrap items-center gap-3 text-3xl font-semibold tracking-tight">
            {inv.invoice_number || 'Invoice number missing'} <StatusBadge status={inv.status} />
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            {vendor ? <Link className="text-blue-700 hover:underline" to={`/vendors/${vendor.id}`}>{vendor.name}</Link> : (inv.vendor_name || 'Unknown vendor')}
            {' · '}{date(inv.invoice_date)} · PO {inv.po_number || '—'}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <div className="text-right">
            <p className="text-xs text-slate-500">Invoice total</p>
            <p className="money text-2xl font-semibold">{inr(inv.total_amount)}</p>
          </div>
          <a className="btn-secondary" href={api.fileUrl(inv.id)} target="_blank" rel="noreferrer"><ExternalLink size={15} />PDF</a>
        </div>
      </div>

      {!inv.vendor_id && <NewVendorBanner data={data} onDone={(d) => setData(d)} />}
      {m.exceptions.length > 0 && !FINAL.includes(inv.status) && <DejaVuBanner invoiceId={inv.id} onInvestigate={() => setTab('investigation')} />}

      <div className="mb-5 flex gap-1 overflow-x-auto rounded-2xl border border-slate-200 bg-white p-1">
        {TABS.map(({ id: t, label, icon: Icon }) => (
          <button key={t} onClick={() => setTab(t)} className={`flex items-center gap-2 whitespace-nowrap rounded-xl px-3.5 py-2 text-sm font-medium transition ${active === t ? 'bg-ink-900 text-white shadow' : 'text-slate-600 hover:bg-slate-100'}`}>
            <Icon size={15} />{label}
            {t === 'match' && m.exceptions.length > 0 && <span className="rounded-full bg-amber-500 px-1.5 text-[10px] text-white">{m.exceptions.length}</span>}
          </button>
        ))}
      </div>

      {active === 'extraction' && <Extraction data={data} />}
      {active === 'match' && <Match data={data} onNext={() => setTab('investigation')} />}
      {active === 'investigation' && <Investigation data={data} onDone={(ivg) => setData({ ...data, investigation: ivg, invoice: { ...inv, status: inv.status === 'exception' ? 'pending_review' : inv.status } })} onNext={() => setTab('resolution')} />}
      {active === 'resolution' && <Resolution data={data} onDone={(d) => { setData(d); }} />}
      {active === 'audit' && <Audit data={data} />}
    </>
  )
}

/* ------------------------------------------------------------------ extraction */
function Extraction({ data }) {
  const e = data.invoice.extracted
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <Card title="Extracted header fields" subtitle="PyMuPDF text extraction · values never guessed" className="lg:col-span-1">
        {e.missing_fields?.length > 0 && (
          <div className="mb-4 rounded-lg bg-red-50 p-3 text-xs text-red-800"><b>Missing:</b> {e.missing_fields.map(humanize).join(', ')}</div>
        )}
        <dl className="grid grid-cols-2 gap-4">
          <KV label="Vendor name" value={e.vendor_name} />
          <KV label="Vendor code" value={e.vendor_id} mono />
          <KV label="Vendor GSTIN" value={e.vendor_gstin} mono />
          <KV label="Invoice no." value={e.invoice_number} mono />
          <KV label="Invoice date" value={date(e.invoice_date)} />
          <KV label="Due date" value={date(e.due_date)} />
          <KV label="PO number" value={e.po_number} mono />
          <KV label="Payment terms" value={e.payment_terms} />
        </dl>
      </Card>
      <Card title="Line items & totals" className="lg:col-span-2" bodyClass="">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead><tr>{['#', 'Item code', 'Description', 'Qty', 'UOM', 'Unit price', 'Amount'].map((h) => <th key={h} className={`th ${['Qty', 'Unit price', 'Amount'].includes(h) ? 'text-right' : ''}`}>{h}</th>)}</tr></thead>
            <tbody>
              {e.line_items.map((l) => (
                <tr key={l.line_no}>
                  <td className="td text-slate-400">{l.line_no}</td><td className="td font-mono text-xs">{l.item_code}</td><td className="td">{l.description}</td>
                  <td className="td text-right tabular-nums">{num(l.quantity)}</td><td className="td">{l.uom}</td>
                  <td className="td text-right tabular-nums">{inr(l.unit_price)}</td><td className="td text-right tabular-nums">{inr(l.amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex justify-end p-5">
          <dl className="w-72 space-y-1.5 text-sm">
            {[['Sub total', e.subtotal], ['Freight & handling', e.freight], ['Taxable value', e.taxable_value], [`GST @ ${e.tax_rate ?? '?'}%`, e.tax_amount]].map(([k, v]) => (
              <div key={k} className="flex justify-between"><dt className="text-slate-500">{k}</dt><dd className="tabular-nums">{inr(v)}</dd></div>
            ))}
            <div className="flex justify-between border-t border-slate-200 pt-1.5 font-semibold"><dt>Total</dt><dd className="tabular-nums">{inr(e.total_amount)}</dd></div>
          </dl>
        </div>
        {e.warnings?.length > 0 && <div className="mx-5 mb-5 rounded-lg bg-amber-50 p-3 text-xs text-amber-900"><b>Arithmetic warnings:</b><ul className="ml-4 list-disc">{e.warnings.map((w) => <li key={w}>{w}</li>)}</ul></div>}
      </Card>
    </div>
  )
}

/* ------------------------------------------------------------------ match */
function Match({ data, onNext }) {
  const m = data.invoice.match_result
  const t = m.totals || {}
  const status = (s) => s === 'ok' ? <CheckCircle2 size={15} className="text-emerald-600" /> : s === 'mismatch' ? <XCircle size={15} className="text-red-600" /> : <Badge tone="amber">{humanize(s)}</Badge>
  return (
    <div className="space-y-6">
      <div className="grid gap-4 md:grid-cols-4">
        <Box label="PO value (pre-GST)" value={inr(t.po_subtotal)} sub={data.purchase_order ? data.purchase_order.po_number : 'PO not found'} />
        <Box label="GRN value (accepted)" value={inr(t.grn_value)} sub={m.grn_numbers.join(', ') || 'No GRN'} />
        <Box label="Invoice taxable value" value={inr(t.invoice_taxable)} sub={`incl. freight ${inr(t.invoice_freight)}`} />
        <Box label="Variance vs expected payable" value={inr(t.total_variance)} sub={`Expected ${inr(t.expected_total)} incl. GST`} tone={t.total_variance > 1 ? 'red' : 'green'} />
      </div>

      <Card title="Line comparison" subtitle="Invoice vs Purchase Order vs Goods Receipt Note (deterministic Python logic)" bodyClass="">
        {m.lines.length === 0 ? <Empty title="No PO lines to compare" /> : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead><tr>{['Item', 'PO qty', 'GRN accepted', 'Invoiced qty', 'Qty', 'PO price', 'Invoice price', 'Price'].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
              <tbody>
                {m.lines.map((l) => (
                  <tr key={l.item_code}>
                    <td className="td"><span className="font-mono text-xs">{l.item_code}</span><div className="text-xs text-slate-500">{l.description}</div></td>
                    <td className="td tabular-nums">{num(l.po_qty)}</td><td className="td tabular-nums">{num(l.grn_qty)}</td><td className="td tabular-nums">{num(l.invoice_qty)}</td>
                    <td className="td">{status(l.qty_status)}</td>
                    <td className="td tabular-nums">{inr(l.po_price)}</td><td className="td tabular-nums">{inr(l.invoice_price)}</td>
                    <td className="td">{status(l.price_status)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title={`Exceptions (${m.exceptions.length})`} className="lg:col-span-2">
          {m.exceptions.length === 0 ? <Empty title="Fully matched" icon={CheckCircle2}>Invoice, PO and GRN agree on every check.</Empty> : (
            <div className="space-y-3">
              {m.exceptions.map((e) => (
                <div key={e.id} className="rounded-lg border border-slate-200 p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <AlertTriangle size={15} className={e.severity === 'high' ? 'text-red-600' : 'text-amber-600'} />
                    <span className="text-sm font-semibold">{e.title}</span>
                    <SeverityBadge severity={e.severity} /><Badge>{e.category}</Badge>
                    {e.difference != null && <span className="ml-auto text-sm font-semibold tabular-nums text-red-700">{inr(e.difference)}</span>}
                  </div>
                  <p className="mt-1.5 text-sm text-slate-600">{e.description}</p>
                  {(e.expected != null || e.actual != null) && (
                    <div className="mt-2 flex gap-6 text-xs"><span><span className="text-slate-500">Expected:</span> <b>{typeof e.expected === 'number' ? inr(e.expected) : String(e.expected ?? '—')}</b></span>
                      <span><span className="text-slate-500">Actual:</span> <b>{typeof e.actual === 'number' ? inr(e.actual) : String(e.actual ?? '—')}</b></span></div>
                  )}
                  {e.evidence?.length > 0 && <ul className="mt-2 space-y-0.5 text-xs text-slate-500">{e.evidence.map((ev) => <li key={ev}>• {ev}</li>)}</ul>}
                </div>
              ))}
              <button className="btn-primary" onClick={onNext}><Sparkles size={15} />Investigate with vendor memory <ArrowRight size={15} /></button>
            </div>
          )}
        </Card>
        <Card title="Checks run">
          <ul className="space-y-2.5">
            {m.checks.map((c) => (
              <li key={c.check} className="flex gap-2 text-sm">
                {c.passed ? <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-emerald-600" /> : <XCircle size={16} className="mt-0.5 shrink-0 text-red-600" />}
                <div><p className="font-medium">{c.check}</p><p className="text-xs text-slate-500">{c.detail}</p></div>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  )
}

const Box = ({ label, value, sub, tone }) => (
  <div className="card p-4">
    <p className="text-xs text-slate-500">{label}</p>
    <p className={`mt-1 text-lg font-semibold tabular-nums ${tone === 'red' ? 'text-red-700' : tone === 'green' ? 'text-emerald-700' : ''}`}>{value}</p>
    <p className="mt-0.5 truncate text-xs text-slate-500">{sub}</p>
  </div>
)

/* ------------------------------------------------------------------ investigation */
function Investigation({ data, onDone, onNext }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const ivg = data.investigation
  const final = FINAL.includes(data.invoice.status)

  async function run() {
    setBusy(true); setError(null)
    try { onDone(await api.investigate(data.invoice.id)) } catch (e) { setError(e) } finally { setBusy(false) }
  }

  if (!ivg) {
    return (
      <Card>
        <div className="flex flex-col items-center py-10 text-center">
          <div className="grid h-14 w-14 place-items-center rounded-2xl bg-violet-50 text-violet-700"><BrainCircuit size={28} /></div>
          <h3 className="mt-4 text-lg font-semibold">Investigate with vendor memory</h3>
          <p className="mt-1 max-w-lg text-sm text-slate-500">The agent recalls this vendor's history from Hindsight (scoped to <code className="font-mono">vendor:{data.vendor?.id || '?'}</code>), relates it to the current exceptions, and drafts an evidence-backed recommendation. It also runs once without memory, so you can compare the two.</p>
          <button className="btn-primary mt-5" onClick={run} disabled={busy}>{busy ? <><Loader2 size={15} className="animate-spin" />Recalling & reasoning…</> : <><Sparkles size={15} />Run investigation</>}</button>
          <div className="mt-4 w-full max-w-lg"><ErrorBox error={error} /></div>
        </div>
      </Card>
    )
  }

  const mem = ivg.memory
  const w = ivg.with_memory.recommendation
  const wo = ivg.without_memory.recommendation
  const similar = mem.memories.filter((x) => x.is_similar_incident)
  const cases = pastCases(mem.memories)

  return (
    <div className="space-y-6">
      {!mem.ok && (
        <div className="flex gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          <ShieldAlert size={18} className="shrink-0" />
          <div><b>Memory retrieval failed. No historical context was used.</b><p className="mt-0.5 text-xs">{mem.error}</p></div>
        </div>
      )}
      {mem.ok && mem.backend !== 'hindsight' && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">Memories came from the <b>local fallback store</b>, not Hindsight. Set <code>HINDSIGHT_API_KEY</code> to use Hindsight Cloud.</div>
      )}

      <Verdict rec={w} variance={data.invoice.match_result.totals?.total_variance} cases={cases} onNext={onNext} final={final} />
      <MemoryDiff without={wo} withMem={w} changed={ivg.memory_changed_action} recalled={mem.memories.length} similar={cases.length} />
      <CaseTimeline cases={cases} current={{ invoice: data.invoice.invoice_number, disputed: data.invoice.match_result.exceptions.reduce((t, e) => t + Math.abs(e.difference || 0), 0) }} />
      <WhyAndTodo rec={w} />
      <div className="space-y-3">
        <DraftEmail text={w.draft_vendor_message} />
        <FullExplanation rec={w} />
        <MemoryList memories={mem.memories} request={mem.request} />
        <TraceStepper trace={ivg.trace} />
        <Fold icon={GitCompareArrows} title="Both AI answers in full" hint="Side-by-side, without and with memory">
          <div className="grid gap-4 lg:grid-cols-2">
            <RecCard title="Without memory" subtitle="Same agent, no recalled history" rec={wo} meta={ivg.without_memory} muted />
            <RecCard title="With vendor memory" subtitle={`${mem.memories.length} memories recalled · ${similar.length} similar incident(s)`} rec={w} meta={ivg.with_memory} highlight={ivg.memory_changed_action} />
          </div>
          {mem.excluded_by_isolation_guard > 0 && <p className="mt-3 rounded bg-amber-50 p-2 text-xs text-amber-900">{mem.excluded_by_isolation_guard} memory item(s) from other vendors excluded by the isolation guard.</p>}
          <Link to="/memory" className="mt-4 inline-flex items-center gap-1 text-xs font-medium text-violet-700 hover:underline">Open memory inspector <ArrowRight size={12} /></Link>
        </Fold>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4">
        <p className="text-xs text-slate-500">{ivg.disclaimer} · Generated {dateTime(ivg.created_at)}</p>
        <div className="flex gap-2">
          {!final && <button className="btn-secondary" onClick={run} disabled={busy}>{busy ? <Loader2 size={15} className="animate-spin" /> : null}Re-run</button>}
          <button className="btn-primary" onClick={onNext}><Scale size={15} />{final ? 'View resolution' : 'Proceed to human resolution'}<ArrowRight size={15} /></button>
        </div>
      </div>
    </div>
  )
}

function RecCard({ title, subtitle, rec, meta, muted, highlight }) {
  const strengthTone = { high: 'green', medium: 'amber', low: 'red' }[rec.evidence_strength]
  return (
    <div className={`card p-5 ${muted ? 'bg-slate-50/60' : ''} ${highlight ? 'ring-2 ring-violet-400' : ''}`}>
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className={`text-xs font-semibold uppercase tracking-wide ${muted ? 'text-slate-500' : 'text-violet-700'}`}>{title}</p>
          <p className="text-[11px] text-slate-500">{subtitle}</p>
        </div>
        <div className="flex flex-col items-end gap-1">
          {highlight && <Badge tone="violet" icon={Sparkles}>Memory changed the action</Badge>}
          <Badge tone="slate">{meta.mode === 'llm' ? `LLM · ${meta.model}` : 'Deterministic agent'}</Badge>
        </div>
      </div>
      <p className={`mt-3 text-lg font-semibold ${muted ? 'text-slate-600' : 'text-navy-900'}`}>{rec.action_label}</p>
      <p className="mt-1 text-sm text-slate-600">{rec.action_detail}</p>
      <div className="mt-3 flex items-center gap-2 text-xs"><span className="text-slate-500">Evidence strength</span><Badge tone={strengthTone}>{humanize(rec.evidence_strength)}</Badge></div>
      <p className="mt-1 text-xs text-slate-500">{rec.evidence_strength_reason}</p>
      {meta.fallback_reason && <p className="mt-2 text-[11px] text-amber-700">Fallback: {meta.fallback_reason}</p>}
    </div>
  )
}

const Section = ({ title, children }) => (
  <div className="mb-4"><p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">{title}</p><div className="text-sm text-slate-700">{children}</div></div>
)
function ListBlock({ title, items, tone, empty = '—' }) {
  const dot = { green: 'bg-emerald-500', amber: 'bg-amber-500', red: 'bg-red-500', slate: 'bg-slate-400' }[tone]
  return (
    <div>
      <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">{title}</p>
      {items?.length ? <ul className="space-y-1">{items.map((x, i) => <li key={i} className="flex gap-2 text-xs text-slate-700"><span className={`mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full ${dot}`} />{x}</li>)}</ul> : <p className="text-xs text-slate-400">{empty}</p>}
    </div>
  )
}

/* ------------------------------------------------------------------ resolution */
const ACTIONS = [
  { id: 'approve', label: 'Approve', desc: 'Approve for payment (no payment is executed here)', tone: 'emerald' },
  { id: 'reject', label: 'Reject', desc: 'Reject and return to vendor', tone: 'red' },
  { id: 'request_evidence', label: 'Request additional evidence', desc: 'Interim: ask vendor/buyer for documents', tone: 'amber' },
  { id: 'under_investigation', label: 'Mark under investigation', desc: 'Interim: keep open for follow-up', tone: 'violet' },
]

function Resolution({ data, onDone }) {
  const inv = data.invoice
  const final = FINAL.includes(inv.status)
  const hasEx = inv.match_result.exceptions.length > 0
  const rec = data.investigation?.with_memory?.recommendation
  const [f, setF] = useState({ action: '', reviewer: 'Anitha Rao (AP Lead)', notes: '', final_outcome: '', credit_note_number: '', credit_note_amount: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const closing = ['approve', 'reject'].includes(f.action)

  async function submit(e) {
    e.preventDefault()
    setBusy(true); setError(null)
    try {
      const body = { ...f, credit_note_amount: f.credit_note_amount === '' ? null : Number(f.credit_note_amount) }
      const res = await api.decide(inv.id, body)
      setResult(res)
      onDone(res.invoice)
    } catch (err) { setError(err) } finally { setBusy(false) }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-5">
      <div className="space-y-6 lg:col-span-3">
        {result && <RetainResult result={result} />}
        {final ? (
          <Card title="Decision recorded"><p className="text-sm text-slate-600">This invoice is <StatusBadge status={inv.status} />. Final decisions are immutable; see the audit trail.</p></Card>
        ) : (
          <Card title="Record human decision" subtitle="Only final, human-confirmed outcomes are retained to vendor memory">
            <form onSubmit={submit} className="space-y-4">
              <div className="grid gap-2 sm:grid-cols-2">
                {ACTIONS.map((a) => (
                  <label key={a.id} className={`cursor-pointer rounded-lg border p-3 transition ${f.action === a.id ? 'border-blue-600 bg-blue-50 ring-2 ring-blue-100' : 'border-slate-200 hover:border-slate-300'}`}>
                    <input type="radio" name="action" className="sr-only" value={a.id} checked={f.action === a.id} onChange={set('action')} />
                    <p className="text-sm font-semibold">{a.label}</p><p className="text-xs text-slate-500">{a.desc}</p>
                  </label>
                ))}
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div><label className="label">Reviewer</label><input className="input" value={f.reviewer} onChange={set('reviewer')} required minLength={2} /></div>
              </div>
              <div><label className="label">Reviewer notes {hasEx && <span className="text-red-600">*</span>}</label>
                <textarea className="input min-h-20" value={f.notes} onChange={set('notes')} placeholder="What did you verify? Who did you speak to?" required={hasEx} /></div>
              {closing && (
                <>
                  <div><label className="label">Final outcome {hasEx && <span className="text-red-600">*</span>}</label>
                    <input className="input" value={f.final_outcome} onChange={set('final_outcome')} placeholder="e.g. Vendor issued credit note for freight; approved net of credit note." required={hasEx} /></div>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <div><label className="label">Credit note number (if any)</label><input className="input" value={f.credit_note_number} onChange={set('credit_note_number')} placeholder="CN-…" /></div>
                    <div><label className="label">Credit note amount (INR)</label><input className="input" type="number" min="0" step="0.01" value={f.credit_note_amount} onChange={set('credit_note_amount')} /></div>
                  </div>
                </>
              )}
              <ErrorBox error={error} />
              <div className="flex items-center justify-between gap-3">
                <p className="text-xs text-slate-500">{closing ? 'Submitting will retain this verified outcome to Hindsight.' : f.action ? 'Interim action: recorded in audit trail, not retained as an outcome.' : 'Choose an action.'}</p>
                <button className="btn-primary" disabled={!f.action || busy}>{busy && <Loader2 size={15} className="animate-spin" />}Submit decision</button>
              </div>
            </form>
          </Card>
        )}
      </div>
      <div className="space-y-6 lg:col-span-2">
        <Card title="AI recommendation (suggestion only)">
          {rec ? (<><p className="font-semibold">{rec.action_label}</p><p className="mt-1 text-sm text-slate-600">{rec.action_detail}</p>
            {rec.draft_vendor_message && <pre className="mt-3 whitespace-pre-wrap rounded-lg bg-slate-50 p-3 font-sans text-xs">{rec.draft_vendor_message}</pre>}</>)
            : <Empty title="No investigation run">You can still decide; running the investigation first adds vendor history.</Empty>}
        </Card>
        <Card title="Exceptions on this invoice">
          {hasEx ? <ul className="space-y-2">{inv.match_result.exceptions.map((e) => <li key={e.id} className="flex items-center justify-between gap-2 text-sm"><span>{e.title}</span><span className="tabular-nums text-red-700">{inr(e.difference)}</span></li>)}</ul> : <p className="text-sm text-slate-500">None. Fully matched.</p>}
        </Card>
      </div>
    </div>
  )
}

function RetainResult({ result }) {
  const mem = result.memory
  if (mem?.skipped) return <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-600">Decision recorded. {mem.reason}</div>
  if (mem?.ok) return (
    <div className="rounded-xl border border-violet-200 bg-violet-50 p-4">
      <p className="flex items-center gap-2 text-sm font-semibold text-violet-900"><BrainCircuit size={16} />Verified outcome retained to {mem.backend === 'hindsight' ? 'Hindsight' : 'local fallback memory'} · document {mem.document_id}</p>
      <pre className="mt-2 max-h-56 overflow-auto whitespace-pre-wrap rounded-lg bg-white p-3 font-sans text-xs text-slate-700 ring-1 ring-violet-200">{mem.content}</pre>
    </div>
  )
  return <ErrorBox error={new Error(`Decision saved, but memory retain FAILED: ${mem?.error}. The outcome is in the audit trail and was not silently dropped.`)} />
}

/* ------------------------------------------------------------------ audit */
function Audit({ data }) {
  const ev = [
    { at: data.invoice.created_at, title: 'Invoice received & matched', detail: `${data.invoice.match_result.exceptions.length} exception(s) · ${data.invoice.file_name}` },
    ...(data.memory_events || []).map((e) => ({ at: e.created_at, title: `Memory ${e.operation} (${e.backend})`, detail: e.success ? `OK · ${e.latency_ms} ms` : `FAILED · ${e.error}`, mem: true, ok: e.success })),
    ...(data.onboarding || []).map((o) => ({ at: o.created_at, title: o.approved?.linked_to_existing ? `Linked to existing vendor ${o.vendor_id} by ${o.reviewer}` : `New vendor ${o.vendor_id} added by ${o.reviewer}`,
      detail: [o.approved?.name, (o.edits || []).length ? `${o.edits.length} field(s) corrected` : null, `${(o.linked_invoices || []).length} invoice(s) re-checked`,
        o.approved?.linked_to_existing ? null : o.memory_ok ? 'Vendor profile saved to memory' : `Memory: ${o.memory_error || 'not saved'}`].filter(Boolean).join(' · '), onboard: true })),
    ...(data.decisions || []).map((d) => ({ at: d.created_at, title: `Human decision: ${humanize(d.action)} by ${d.reviewer}`,
      detail: [d.notes, d.final_outcome && `Outcome: ${d.final_outcome}`, d.credit_note_number && `Credit note ${d.credit_note_number} (${inr(d.credit_note_amount)})`,
        d.ai_recommended_action && `AI had suggested: ${humanize(d.ai_recommended_action)}`, d.retained ? `Retained to memory as ${d.memory_document_id}` : d.memory_error ? `Memory error: ${d.memory_error}` : null].filter(Boolean).join(' · ') })),
  ].sort((a, b) => (a.at > b.at ? 1 : -1))
  return (
    <Card title="Audit trail" subtitle="Every system and human action on this invoice">
      <ol className="relative ml-2 border-l border-slate-200">
        {ev.map((e, i) => (
          <li key={i} className="mb-5 ml-5">
            <span className={`absolute -left-1.5 mt-1.5 h-3 w-3 rounded-full ring-4 ring-white ${e.onboard ? 'bg-orange-500' : e.mem ? (e.ok ? 'bg-violet-500' : 'bg-red-500') : 'bg-blue-600'}`} />
            <p className="text-sm font-medium">{e.title}</p>
            <p className="text-xs text-slate-500">{dateTime(e.at)}</p>
            {e.detail && <p className="mt-0.5 text-xs text-slate-600">{e.detail}</p>}
          </li>
        ))}
      </ol>
    </Card>
  )
}
