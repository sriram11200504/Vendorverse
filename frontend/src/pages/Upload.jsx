import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { FileText, FlaskConical, Loader2, PlayCircle, UploadCloud, TestTubes, UserPlus } from 'lucide-react'
import { api } from '../lib/api'
import { inr } from '../lib/format'
import { Badge, Card, ErrorBox, Loading, PageHeader, useAsync } from '../components/ui'

export default function UploadPage() {
  const nav = useNavigate()
  const input = useRef(null)
  const [drag, setDrag] = useState(false)
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  const samples = useAsync(() => api.samples(), [])

  async function handle(promise, label) {
    setBusy(label)
    setError(null)
    try {
      const res = await promise
      nav(`/invoices/${res.invoice.id}`)
    } catch (e) {
      if (e.status === 409 && e.detail?.invoice_id) {
        setError(new Error(`${e.message} Opening existing record ${e.detail.invoice_id}…`))
        setTimeout(() => nav(`/invoices/${e.detail.invoice_id}`), 1200)
      } else setError(e)
    } finally {
      setBusy(null)
    }
  }

  function onFile(file) {
    if (!file) return
    if (!file.name.toLowerCase().endsWith('.pdf')) return setError(new Error('Only PDF files are accepted.'))
    if (file.size > 10 * 1024 * 1024) return setError(new Error('File exceeds 10 MB.'))
    handle(api.upload(file), file.name)
  }

  const groups = { demo: [], scenarios: [], testing: [], new_vendor: [] }
  ;(samples.data || []).forEach((s) => groups[s.group]?.push(s))

  return (
    <>
      <PageHeader eyebrow="Step 1" title="Upload invoice" subtitle="PDF invoices are extracted, validated and three-way matched against the PO and GRN." />
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-4 lg:col-span-3">
          <div
            onDragOver={(e) => { e.preventDefault(); setDrag(true) }}
            onDragLeave={() => setDrag(false)}
            onDrop={(e) => { e.preventDefault(); setDrag(false); onFile(e.dataTransfer.files[0]) }}
            onClick={() => !busy && input.current?.click()}
            className={`card flex cursor-pointer flex-col items-center justify-center border-2 border-dashed px-6 py-16 text-center transition ${drag ? 'border-blue-500 bg-blue-50' : 'border-slate-300 hover:border-blue-400'}`}>
            {busy ? <Loader2 className="animate-spin text-blue-600" size={36} /> : <UploadCloud className="text-blue-600" size={36} />}
            <p className="mt-3 text-sm font-semibold">{busy ? `Processing ${busy}…` : 'Drop a PDF invoice here, or click to browse'}</p>
            <p className="mt-1 text-xs text-slate-500">Text-based PDF · max 10 MB · scanned images are rejected (OCR not implemented)</p>
            <input ref={input} type="file" accept="application/pdf,.pdf" className="hidden" onChange={(e) => onFile(e.target.files[0])} />
          </div>
          <ErrorBox error={error} />
          <Card title="What happens next">
            <ol className="grid gap-3 text-sm text-slate-600 sm:grid-cols-2">
              {['Extract fields with PyMuPDF; missing values are flagged, never guessed',
                'Identify vendor by code, GSTIN and name; flag conflicts',
                'Deterministic three-way match: Invoice vs PO vs GRN',
                'Recall this vendor’s history from Hindsight; recommend; a human decides'].map((t, i) => (
                <li key={t} className="flex gap-2"><span className="grid h-5 w-5 shrink-0 place-items-center rounded-full bg-blue-50 text-[11px] font-semibold text-blue-700">{i + 1}</span>{t}</li>
              ))}
            </ol>
          </Card>
        </div>

        <div className="space-y-4 lg:col-span-2">
          {samples.loading ? <Loading /> : samples.error ? <ErrorBox error={samples.error} /> : (
            <>
              <SampleList title="Live demo invoices" icon={PlayCircle} items={groups.demo} busy={busy} onPick={(s) => handle(api.processSample(s.group, s.name), s.name)} />
              <SampleList title="Edge-case scenarios" icon={FlaskConical} items={groups.scenarios} busy={busy} onPick={(s) => handle(api.processSample(s.group, s.name), s.name)} />
              <SampleList title="Testing pack (T01–T11)" icon={TestTubes} items={groups.testing} busy={busy} onPick={(s) => handle(api.processSample(s.group, s.name), s.name)} />
              <SampleList title="New vendor journey (J01–J11)" icon={UserPlus} items={groups.new_vendor} busy={busy} onPick={(s) => handle(api.processSample(s.group, s.name), s.name)} />
            </>
          )}
        </div>
      </div>
    </>
  )
}

function SampleList({ title, icon: Icon, items, onPick, busy }) {
  return (
    <Card title={<span className="flex items-center gap-2"><Icon size={15} className="text-blue-700" />{title}</span>} subtitle="Synthetic PDFs bundled with the repo" bodyClass="divide-y divide-slate-100">
      {items.map((s) => (
        <button key={s.name} disabled={!!busy} onClick={() => onPick(s)} className="flex w-full items-start gap-3 px-5 py-3 text-left hover:bg-slate-50 disabled:opacity-50">
          <FileText size={16} className="mt-0.5 shrink-0 text-slate-400" />
          <div className="min-w-0 flex-1">
            <div className="flex items-center justify-between gap-2">
              <p className="truncate text-sm font-medium">{s.invoice_number || s.name}</p>
              {s.key && <Badge tone={s.group === 'demo' ? 'blue' : s.group === 'testing' ? 'violet' : s.group === 'new_vendor' ? 'amber' : 'slate'}>{s.key}</Badge>}
            </div>
            <p className="text-xs text-slate-500">{s.vendor} · {inr(s.total)}</p>
            {s.description && <p className="mt-0.5 text-xs text-slate-600">{s.description}</p>}
          </div>
        </button>
      ))}
    </Card>
  )
}
