import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { BrainCircuit, Loader2, Printer, Repeat, Search, Sparkles } from 'lucide-react'
import { DnaLegend, DnaStrip, WatchChip } from '../components/insights'
import { OnboardingStory } from '../components/VendorOnboarding'
import { api } from '../lib/api'
import { date, dateTime, humanize, inr } from '../lib/format'
import { Badge, Card, Empty, ErrorBox, KV, Loading, MemorySourceBadge, PageHeader, SeverityBadge, Stat, StatusBadge, useAsync } from '../components/ui'
import MemoryCard from '../components/MemoryCard'

export default function VendorProfile() {
  const { id } = useParams()
  const nav = useNavigate()
  const { data, error, loading, reload } = useAsync(() => api.vendor(id), [id])
  const mems = useAsync(() => api.vendorMemories(id), [id])
  const dna = useAsync(() => api.vendorInsights(id), [id])
  const [q, setQ] = useState('')
  const [search, setSearch] = useState(null)
  const [reflect, setReflect] = useState(null)
  const [busy, setBusy] = useState(null)

  async function runSearch(e) {
    e.preventDefault()
    if (!q.trim()) return setSearch(null)
    setBusy('search')
    try { setSearch(await api.vendorMemories(id, q)) } catch (err) { setSearch({ ok: false, error: err.message, results: [] }) } finally { setBusy(null) }
  }
  async function runReflect() {
    setBusy('reflect')
    try { setReflect(await api.vendorReflect(id)) } catch (err) { setReflect({ ok: false, error: err.message }) } finally { setBusy(null) }
  }

  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (loading) return <Loading />
  const { vendor: v, stats } = data
  const memItems = search ? search.results : mems.data?.items || []

  return (
    <>
      <PageHeader eyebrow={`Vendor · ${v.id}`} title={v.name} subtitle={`${v.category} · ${v.city}`}
        actions={<div className="flex items-center gap-2">
          {stats.invoices === 0 && <Badge tone="blue">New vendor: no history yet</Badge>}
          <button className="btn-secondary" onClick={async () => { if (!reflect) await runReflect(); setTimeout(() => window.print(), 300) }} disabled={busy === 'reflect'}
            title="One-page vendor handover playbook for a new team member (uses Hindsight reflect)"><Printer size={15} />Handover playbook</button>
        </div>} />

      <OnboardingStory rows={data.onboarding} />
      {dna.data && (
        <div className="card mb-6 p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div><h3 className="font-display text-[15px] font-semibold">Behaviour DNA</h3><p className="text-xs text-slate-500">One tile per invoice, oldest first. Hover for details.</p></div>
            <WatchChip level={dna.data.watch_level} score={dna.data.watch_score} title={dna.data.score_basis} />
          </div>
          {dna.data.timeline.length ? <DnaStrip timeline={dna.data.timeline} /> : <p className="text-sm text-slate-500">No invoices yet.</p>}
          <div className="mt-2"><DnaLegend types={dna.data.timeline.flatMap((t) => t.types)} /></div>
        </div>
      )}

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Invoices" value={stats.invoices} />
        <Stat label="With exceptions" value={stats.with_exceptions} tone="amber" />
        <Stat label="Total billed" value={inr(stats.billed)} tone="slate" />
        <Stat label="Credit notes" value={stats.credit_notes} tone="green" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <div className="space-y-6">
          <Card title="Vendor details">
            <dl className="grid grid-cols-1 gap-3">
              <KV label="GSTIN" value={v.gstin} mono />
              <KV label="Address" value={v.address?.join(', ')} />
              <KV label="Payment terms" value={v.payment_terms} />
              <KV label="Freight terms" value={v.freight_terms} />
              <KV label="Contact" value={`${v.contact_name} · ${v.contact_email}`} />
              <KV label="Onboarded" value={date(v.onboarded_on)} />
            </dl>
          </Card>
          <Card title={<span className="flex items-center gap-2"><Repeat size={15} />Repeated exception patterns</span>} subtitle="Counted from recorded invoices">
            {data.repeated_patterns.length === 0 ? <p className="text-sm text-slate-500">No exception type has occurred more than once.</p> : (
              <ul className="space-y-2">{data.repeated_patterns.map((p) => <li key={p.type} className="flex justify-between text-sm"><span>{humanize(p.type)}</span><Badge tone="red">{p.count}×</Badge></li>)}</ul>
            )}
          </Card>
          <Card title="Outstanding issues">
            {data.outstanding.length === 0 ? <p className="text-sm text-slate-500">Nothing open.</p> : (
              <ul className="space-y-2">{data.outstanding.map((i) => (
                <li key={i.id}><Link to={`/invoices/${i.id}`} className="flex items-center justify-between gap-2 text-sm hover:text-blue-700"><span>{i.invoice_number}</span><StatusBadge status={i.status} /></Link></li>
              ))}</ul>
            )}
          </Card>
        </div>

        <div className="space-y-6 lg:col-span-2">
          <Card title={<span className="flex items-center gap-2"><Sparkles size={15} className="text-violet-600" />Vendor behaviour insight (Hindsight reflect)</span>}
            subtitle="Synthesised from this vendor's memories only"
            action={<button className="btn-secondary !py-1.5" onClick={runReflect} disabled={busy === 'reflect'}>{busy === 'reflect' ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}Reflect</button>}>
            {!reflect ? <p className="text-sm text-slate-500">Ask Hindsight to reason over everything remembered about this vendor.</p>
              : !reflect.ok ? <ErrorBox error={new Error(reflect.error)} />
                : (<>
                  <div className="whitespace-pre-line text-sm text-slate-700">{reflect.text}</div>
                  {reflect.based_on?.length > 0 && <p className="mt-3 text-xs text-slate-500">Based on {reflect.based_on.length} memories: {reflect.based_on.slice(0, 4).map((b) => b.metadata?.invoice_number || b.document_id).filter(Boolean).join(', ')}</p>}
                </>)}
          </Card>

          <Card title={<span className="flex items-center gap-2"><BrainCircuit size={15} className="text-violet-600" />Vendor memory</span>}
            subtitle={search ? `Recall results for “${q}” · tag vendor:${v.id}` : `All memories tagged vendor:${v.id}`}
            action={<MemorySourceBadge backend={(search || mems.data)?.backend} />}>
            <form onSubmit={runSearch} className="mb-4 flex gap-2">
              <div className="relative flex-1"><Search size={15} className="absolute left-3 top-2.5 text-slate-400" />
                <input className="input pl-9" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Recall: e.g. freight charges, credit notes, price disputes" /></div>
              <button className="btn-secondary" disabled={busy === 'search'}>{busy === 'search' ? <Loader2 size={15} className="animate-spin" /> : 'Recall'}</button>
              {search && <button type="button" className="btn-secondary" onClick={() => { setSearch(null); setQ('') }}>Clear</button>}
            </form>
            {mems.loading ? <Loading /> : (search || mems.data)?.ok === false ? <ErrorBox error={new Error((search || mems.data).error)} /> :
              memItems.length === 0 ? <Empty title="No memories" icon={BrainCircuit}>Nothing retained for this vendor yet.</Empty> : (
                <div className="max-h-[520px] space-y-3 overflow-y-auto pr-1">{memItems.map((m) => <MemoryCard key={m.id} m={m} compact />)}</div>
              )}
          </Card>

          <Card title="Exception & resolution history" bodyClass="">
            {data.exceptions.length === 0 ? <Empty title="No exceptions recorded" /> : (
              <table className="w-full">
                <thead><tr>{['Invoice', 'Date', 'Exception', 'Severity', 'Amount', 'Status'].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
                <tbody>{data.exceptions.map((e, i) => (
                  <tr key={i} className="cursor-pointer hover:bg-slate-50" onClick={() => nav(`/invoices/${e.invoice_id}`)}>
                    <td className="td font-medium">{e.invoice_number}</td><td className="td whitespace-nowrap">{date(e.invoice_date)}</td><td className="td">{e.title}</td>
                    <td className="td"><SeverityBadge severity={e.severity} /></td><td className="td tabular-nums">{inr(e.difference)}</td><td className="td"><StatusBadge status={e.status} /></td>
                  </tr>))}</tbody>
              </table>
            )}
            {data.resolutions.filter((d) => d.final_outcome).length > 0 && (
              <div className="space-y-3 border-t border-slate-100 p-5">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Human-verified resolutions</p>
                {data.resolutions.filter((d) => d.final_outcome && d.notes !== 'Three-way match clean. Approved per payment terms.').map((d) => (
                  <div key={d.id} className="rounded-lg bg-slate-50 p-3 text-sm">
                    <p className="font-medium">{d.invoice_number} · {humanize(d.action)} by {d.reviewer} <span className="text-xs font-normal text-slate-500">· {dateTime(d.created_at)}</span></p>
                    <p className="mt-0.5 text-slate-600">{d.final_outcome}</p>
                    {d.credit_note_number && <p className="mt-0.5 text-xs text-emerald-700">Credit note {d.credit_note_number} · {inr(d.credit_note_amount)}</p>}
                  </div>
                ))}
              </div>
            )}
          </Card>

          <Card title="Invoice history" bodyClass="">
            {data.invoices.length === 0 ? <Empty title="No invoices yet" /> : (
              <table className="w-full">
                <thead><tr>{['Invoice', 'Date', 'PO', 'Total', 'Exceptions', 'Status'].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
                <tbody>{data.invoices.map((i) => (
                  <tr key={i.id} className="cursor-pointer hover:bg-slate-50" onClick={() => nav(`/invoices/${i.id}`)}>
                    <td className="td font-medium">{i.invoice_number}</td><td className="td whitespace-nowrap">{date(i.invoice_date)}</td><td className="td font-mono text-xs">{i.po_number}</td>
                    <td className="td tabular-nums">{inr(i.total_amount)}</td><td className="td text-xs">{i.exception_types.map(humanize).join(', ') || '—'}</td><td className="td"><StatusBadge status={i.status} /></td>
                  </tr>))}</tbody>
              </table>
            )}
          </Card>
        </div>
      </div>
    </>
  )
}
