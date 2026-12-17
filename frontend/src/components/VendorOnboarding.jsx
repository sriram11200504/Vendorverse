import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle, ArrowRight, BrainCircuit, Building2, CheckCircle2, FileText, Link2, Loader2, RefreshCw, ShieldCheck, Sparkles, UserPlus, X, XCircle,
} from 'lucide-react'
import { api } from '../lib/api'
import { humanize } from '../lib/format'

/** Banner on an invoice whose vendor is not in the vendor database. */
export function NewVendorBanner({ data, onDone }) {
  const [open, setOpen] = useState(false)
  const inv = data.invoice
  return (
    <>
      <div className="mb-5 animate-rise overflow-hidden rounded-2xl bg-gradient-to-r from-amber-400 via-orange-400 to-rose-400 p-[1px] shadow-[0_16px_40px_-20px_rgba(234,88,12,.7)]">
        <div className="flex flex-wrap items-center gap-4 rounded-[15px] bg-white/95 px-5 py-4">
          <span className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-gradient-to-br from-amber-400 to-orange-500 text-white"><UserPlus size={20} /></span>
          <div className="min-w-[260px] flex-1">
            <p className="font-display text-base font-semibold text-ink-900">New vendor: {inv.extracted?.vendor_name || 'name not found'} is not in your vendor database.</p>
            <p className="mt-0.5 text-sm text-slate-600">Review the details read from this invoice and add them. VendorSense will then re-check the invoice and start remembering this vendor.</p>
          </div>
          <button className="btn bg-ink-900 text-white hover:bg-ink-800" onClick={() => setOpen(true)}><UserPlus size={15} />Review & add vendor</button>
        </div>
      </div>
      {open && <OnboardModal invoiceId={inv.id} onClose={() => setOpen(false)} onDone={(d) => { onDone(d) }} />}
    </>
  )
}

const FIELDS = [
  { k: 'name', label: 'Legal name', req: true },
  { k: 'gstin', label: 'GSTIN', req: true, mono: true },
  { k: 'address', label: 'Address', req: true, area: true },
  { k: 'city', label: 'City', req: true },
  { k: 'state', label: 'State' },
  { k: 'pincode', label: 'PIN code' },
  { k: 'contact_email', label: 'Accounts e-mail' },
  { k: 'contact_name', label: 'Contact person' },
  { k: 'supplier_code', label: "Vendor's own code" },
]

function Step({ n, title, active, done }) {
  return (
    <div className="flex items-center gap-2">
      <span className={`grid h-7 w-7 place-items-center rounded-full text-xs font-bold ${done ? 'bg-emerald-500 text-white' : active ? 'bg-ink-900 text-white' : 'bg-slate-200 text-slate-500'}`}>{done ? <CheckCircle2 size={15} /> : n}</span>
      <span className={`text-sm ${active ? 'font-semibold text-ink-900' : 'text-slate-500'}`}>{title}</span>
    </div>
  )
}

function OnboardModal({ invoiceId, onClose, onDone }) {
  const [prop, setProp] = useState(null)
  const [err, setErr] = useState(null)
  const [form, setForm] = useState({})
  const [reviewer, setReviewer] = useState('Anitha Rao (AP Lead)')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)

  useEffect(() => {
    api.vendorProposal(invoiceId).then((p) => {
      setProp(p)
      setForm({ ...p.prefill, address: (p.prefill.address || []).join('\n') })
    }).catch(setErr)
  }, [invoiceId])

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))
  const missing = prop ? prop.required.filter((k) => !String(form[k] || '').trim()) : []
  const blocked = prop && !prop.can_onboard

  async function submit() {
    setBusy(true); setErr(null)
    try {
      const r = await api.onboardVendor(invoiceId, reviewer, form)
      setResult(r)
      onDone(r.invoice)
    } catch (e) { setErr(e) } finally { setBusy(false) }
  }
  async function linkTo(vid) {
    setBusy(true); setErr(null)
    try { const r = await api.linkVendor(invoiceId, reviewer, vid); onDone(r.invoice); onClose() } catch (e) { setErr(e) } finally { setBusy(false) }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-ink-950/50 p-4 pt-[6vh] backdrop-blur-sm" onMouseDown={onClose}>
      <div className="w-full max-w-4xl animate-rise overflow-hidden rounded-3xl bg-white shadow-2xl" onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4">
          <div className="flex items-center gap-3">
            <span className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-amber-400 to-orange-500 text-white"><UserPlus size={18} /></span>
            <div><h2 className="text-lg font-semibold">Add new vendor</h2><p className="text-xs text-slate-500">Pre-filled from invoice {prop?.invoice_number || '…'}. You review; nothing is added until you confirm.</p></div>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100" aria-label="Close"><X size={18} /></button>
        </div>

        {!prop && !err && <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500"><Loader2 className="animate-spin" size={18} />Reading the invoice…</div>}
        {err && !prop && <p className="m-6 rounded-xl bg-red-50 p-4 text-sm text-red-800">{err.message}</p>}

        {prop && !result && (
          <>
            <div className="flex flex-wrap gap-6 border-b border-slate-100 bg-slate-50/60 px-6 py-3">
              <Step n="1" title="Check details" active done={missing.length === 0} />
              <Step n="2" title="Safety checks" active={!blocked} done={!blocked} />
              <Step n="3" title="Confirm & remember" active={!missing.length && !blocked} />
            </div>
            <div className="grid gap-6 p-6 lg:grid-cols-[1.3fr_1fr]">
              {/* details */}
              <div>
                <p className="mb-3 flex items-center gap-2 text-sm font-semibold"><FileText size={15} />Vendor details</p>
                <div className="grid gap-3 sm:grid-cols-2">
                  {FIELDS.map(({ k, label, req, mono, area }) => {
                    const fromPdf = prop.source[k] === 'invoice PDF'
                    const edited = fromPdf && String(form[k] || '') !== String(k === 'address' ? (prop.prefill.address || []).join('\n') : prop.prefill[k] || '')
                    return (
                      <label key={k} className={area || k === 'name' ? 'sm:col-span-2' : ''}>
                        <span className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-slate-600">
                          {label}{req && <span className="text-red-500">*</span>}
                          {fromPdf && !edited && <span className="rounded bg-emerald-50 px-1.5 text-[10px] font-medium text-emerald-700">from invoice</span>}
                          {edited && <span className="rounded bg-violet-50 px-1.5 text-[10px] font-medium text-violet-700">edited</span>}
                        </span>
                        {area ? <textarea rows={2} className="input" value={form[k] || ''} onChange={set(k)} />
                          : <input className={`input ${mono ? 'font-mono' : ''}`} value={form[k] || ''} onChange={set(k)} />}
                      </label>
                    )
                  })}
                </div>
                <div className="mt-4 rounded-2xl border border-amber-200 bg-amber-50/60 p-4">
                  <p className="mb-2 text-xs font-semibold text-amber-900">Not printed on the invoice. Please fill in:</p>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <label className="sm:col-span-2"><span className="label">What they supply <span className="text-red-500">*</span></span>
                      <input className="input" placeholder="e.g. Steel plates & flats" value={form.category || ''} onChange={set('category')} />
                      {prop.items_billed.length > 0 && <span className="mt-1 block text-[11px] text-slate-500">On this invoice: {prop.items_billed.join(' · ')}</span>}
                    </label>
                    <label><span className="label">Payment terms <span className="text-red-500">*</span></span>
                      <select className="input" value={form.payment_terms || ''} onChange={set('payment_terms')}>
                        <option value="">Choose…</option>
                        {[...new Set([form.payment_terms, ...prop.options.payment_terms].filter(Boolean))].map((o) => <option key={o}>{o}</option>)}
                      </select>
                    </label>
                    <label><span className="label">Freight terms <span className="text-red-500">*</span></span>
                      <select className="input" value={form.freight_terms || ''} onChange={set('freight_terms')}>
                        <option value="">Choose…</option>
                        {prop.options.freight_terms.map((o) => <option key={o}>{o}</option>)}
                      </select>
                      {prop.freight_on_invoice > 0 && <span className="mt-1 block text-[11px] text-amber-800">This invoice charges freight of ₹{prop.freight_on_invoice.toLocaleString('en-IN')}.</span>}
                    </label>
                  </div>
                </div>
              </div>

              {/* checks + confirm */}
              <div className="space-y-4">
                <div>
                  <p className="mb-3 flex items-center gap-2 text-sm font-semibold"><ShieldCheck size={15} />Safety checks</p>
                  <ul className="space-y-2">
                    {prop.checks.map((c) => (
                      <li key={c.id} className={`flex gap-2.5 rounded-xl border p-2.5 text-sm ${c.ok ? 'border-emerald-200 bg-emerald-50/40' : c.blocking ? 'border-red-200 bg-red-50' : 'border-amber-200 bg-amber-50'}`}>
                        {c.ok ? <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-emerald-600" /> : c.blocking ? <XCircle size={16} className="mt-0.5 shrink-0 text-red-600" /> : <AlertTriangle size={16} className="mt-0.5 shrink-0 text-amber-600" />}
                        <span><span className="font-medium">{c.label}</span><span className="block text-xs text-slate-500">{c.detail}</span></span>
                      </li>
                    ))}
                  </ul>
                </div>
                {prop.waiting_pos?.length > 0 && (
                  <div className="rounded-2xl border border-blue-200 bg-blue-50/50 p-3">
                    <p className="mb-1.5 text-xs font-semibold text-blue-900">{prop.waiting_pos.length} purchase order(s) from Procurement are waiting for this GSTIN</p>
                    <p className="text-[11px] leading-relaxed text-blue-800">{prop.waiting_pos.map((p) => p.po_number).join(' · ')}</p>
                    <p className="mt-1 text-[11px] text-slate-500">They will be attached to the new vendor.</p>
                  </div>
                )}
                {prop.similar_vendors.length > 0 && (
                  <div className="rounded-2xl border border-slate-200 p-3">
                    <p className="mb-2 text-xs font-semibold text-slate-600">Is it one of these instead?</p>
                    {prop.similar_vendors.map((s) => (
                      <button key={s.id} disabled={busy} onClick={() => linkTo(s.id)} className="mb-1.5 flex w-full items-center gap-2 rounded-xl border border-slate-200 px-3 py-2 text-left text-sm hover:border-violet-300">
                        <Link2 size={14} className="text-violet-600" /><span className="flex-1">{s.name} <span className="text-xs text-slate-400">{s.id}</span></span><span className="text-xs text-violet-700">Link invoice</span>
                      </button>
                    ))}
                  </div>
                )}
                <div className="rounded-2xl bg-ink-950 p-4 text-white">
                  <p className="mb-2 text-sm font-semibold">When you confirm</p>
                  <ul className="space-y-1.5 text-xs text-slate-300">
                    <li className="flex gap-2"><Building2 size={14} className="shrink-0 text-violet-300" />Added to the vendor database as <b className="text-white">{prop.next_vendor_id}</b></li>
                    <li className="flex gap-2"><RefreshCw size={14} className="shrink-0 text-violet-300" />Re-check {prop.will_link.length > 1 ? `${prop.will_link.length} invoices from this GSTIN` : 'this invoice'} against the new vendor</li>
                    <li className="flex gap-2"><BrainCircuit size={14} className="shrink-0 text-violet-300" />Save the vendor profile to Hindsight, so future invoices start with history</li>
                    <li className="flex gap-2"><ShieldCheck size={14} className="shrink-0 text-violet-300" />Record who approved it and what was changed</li>
                  </ul>
                  <label className="mt-3 block"><span className="text-[11px] text-slate-400">Approved by</span>
                    <input className="mt-1 w-full rounded-xl border border-white/15 bg-white/10 px-3 py-2 text-sm text-white outline-none focus:border-violet-400" value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
                  </label>
                  {err && <p className="mt-3 rounded-lg bg-red-500/20 p-2 text-xs text-red-100">{err.message}</p>}
                  <button className="btn-memory mt-3 w-full" disabled={busy || missing.length > 0 || blocked || reviewer.trim().length < 2} onClick={submit}>
                    {busy ? <Loader2 size={15} className="animate-spin" /> : <UserPlus size={15} />}
                    {blocked ? 'Fix the red checks first' : missing.length ? `Fill in ${missing.map(humanize).join(', ').toLowerCase()}` : `Add vendor ${prop.next_vendor_id}`}
                  </button>
                </div>
              </div>
            </div>
          </>
        )}

        {result && (
          <div className="p-8 text-center">
            <span className="mx-auto grid h-16 w-16 animate-float place-items-center rounded-2xl bg-gradient-to-br from-emerald-400 to-teal-500 text-white shadow-lg"><CheckCircle2 size={30} /></span>
            <h3 className="mt-4 text-2xl font-semibold">{result.vendor.name} is now {result.vendor.id}</h3>
            <p className="mt-1 text-sm text-slate-500">Added by {result.vendor.onboarded_by}. {result.edits.length ? `${result.edits.length} field(s) changed from the invoice.` : 'All details as printed on the invoice.'}</p>
            <div className="mx-auto mt-6 max-w-xl space-y-2 text-left">
              {result.claimed_pos?.length > 0 && <div className="rounded-2xl bg-blue-50 p-3 text-sm text-blue-900">{result.claimed_pos.length} waiting purchase order(s) attached: {result.claimed_pos.join(', ')}</div>}
              {result.linked.map((l) => (
                <div key={l.id} className="rounded-2xl border border-slate-200 p-3 text-sm">
                  <p className="font-medium">{l.invoice_number} re-checked</p>
                  <p className="mt-1 flex flex-wrap items-center gap-1.5 text-xs">
                    {l.before.map((t) => <span key={`b${t}`} className={`rounded-full px-2 py-0.5 ${l.after.includes(t) ? 'bg-slate-100 text-slate-600' : 'bg-red-50 text-red-700 line-through'}`}>{humanize(t)}</span>)}
                    <ArrowRight size={12} className="text-slate-400" />
                    {l.after.length ? l.after.map((t) => <span key={`a${t}`} className="rounded-full bg-amber-50 px-2 py-0.5 text-amber-800">{humanize(t)}</span>) : <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-emerald-700">No exceptions</span>}
                  </p>
                </div>
              ))}
              <div className={`flex items-center gap-2 rounded-2xl p-3 text-sm ${result.memory.ok ? 'bg-violet-50 text-violet-900' : 'bg-red-50 text-red-800'}`}>
                <BrainCircuit size={16} />{result.memory.ok ? `Vendor profile saved to ${result.memory.backend === 'hindsight' ? 'Hindsight' : 'local memory'}. History starts today.` : `Memory not saved: ${result.memory.error}`}
              </div>
            </div>
            <div className="mt-6 flex justify-center gap-2">
              <Link to={`/vendors/${result.vendor.id}`} className="btn-secondary"><Building2 size={15} />Open vendor profile</Link>
              <button className="btn-primary" onClick={onClose}><Sparkles size={15} />Back to invoice</button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

/** Small card for the vendor profile: how and when this vendor joined. */
export function OnboardingStory({ rows }) {
  if (!rows?.length) return null
  const r = rows[0]
  return (
    <div className="card mb-6 flex flex-wrap items-center gap-4 p-5">
      <span className="grid h-11 w-11 place-items-center rounded-xl bg-gradient-to-br from-amber-400 to-orange-500 text-white"><UserPlus size={20} /></span>
      <div className="min-w-[240px] flex-1">
        <p className="font-display text-[15px] font-semibold">Joined from an invoice review</p>
        <p className="text-sm text-slate-600">
          Added on {new Date(r.created_at).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })} by <b>{r.reviewer}</b> after reviewing{' '}
          <Link to={`/invoices/${r.invoice_id}`} className="font-medium text-violet-700 hover:underline">{r.invoice_id}</Link>.
          {' '}{(r.edits || []).length ? `${r.edits.length} field(s) corrected during review.` : 'Details accepted as printed.'}
          {' '}{r.memory_ok ? 'Profile saved to memory.' : 'Profile not saved to memory.'}
        </p>
      </div>
      <span className="text-xs text-slate-500">{(r.linked_invoices || []).length} invoice(s) linked</span>
    </div>
  )
}
