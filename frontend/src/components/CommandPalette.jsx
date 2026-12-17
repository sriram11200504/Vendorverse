import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { BrainCircuit, Building2, CornerDownLeft, FileText, LayoutDashboard, MessageCircleQuestion, Search, Upload } from 'lucide-react'
import { api } from '../lib/api'

const PAGES = [
  { label: 'Command centre', hint: 'Dashboard', to: '/', icon: LayoutDashboard },
  { label: 'Upload invoice', hint: 'Drop a PDF', to: '/upload', icon: Upload },
  { label: 'Ask the memory', hint: 'Question any vendor history', to: '/ask', icon: MessageCircleQuestion },
  { label: 'All invoices', hint: 'List', to: '/invoices', icon: FileText },
  { label: 'Vendor DNA', hint: 'Vendors', to: '/vendors', icon: Building2 },
  { label: 'Memory inspector', hint: 'Proof of memory', to: '/memory', icon: BrainCircuit },
]

/** ⌘K / Ctrl+K: jump to any page, invoice or vendor, or send a question straight to Ask Memory. */
export default function CommandPalette({ open, onClose }) {
  const [q, setQ] = useState('')
  const [idx, setIdx] = useState(0)
  const [data, setData] = useState({ invoices: [], vendors: [] })
  const nav = useNavigate()
  const input = useRef(null)

  useEffect(() => {
    if (!open) return
    setQ(''); setIdx(0)
    setTimeout(() => input.current?.focus(), 10)
    Promise.all([api.invoices(), api.vendors()]).then(([invoices, vendors]) => setData({ invoices, vendors })).catch(() => {})
  }, [open])

  const items = useMemo(() => {
    const s = q.trim().toLowerCase()
    const m = (t) => !s || t.toLowerCase().includes(s)
    const out = PAGES.filter((p) => m(p.label + p.hint)).map((p) => ({ ...p, group: 'Go to' }))
    data.vendors.filter((v) => m(`${v.name} ${v.id}`)).slice(0, 4)
      .forEach((v) => out.push({ group: 'Vendors', label: v.name, hint: v.id, to: `/vendors/${v.id}`, icon: Building2 }))
    data.invoices.filter((i) => m(`${i.invoice_number} ${i.id} ${i.vendor_name}`)).slice(0, 5)
      .forEach((i) => out.push({ group: 'Invoices', label: i.invoice_number || i.id, hint: i.vendor_name, to: `/invoices/${i.id}`, icon: FileText }))
    if (s.length > 3) out.push({ group: 'Ask', label: `Ask the memory: “${q.trim()}”`, hint: 'Hindsight reflect', to: `/ask?q=${encodeURIComponent(q.trim())}`, icon: MessageCircleQuestion })
    return out
  }, [q, data])

  if (!open) return null
  const go = (it) => { onClose(); nav(it.to) }
  const onKey = (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setIdx((i) => Math.min(items.length - 1, i + 1)) }
    if (e.key === 'ArrowUp') { e.preventDefault(); setIdx((i) => Math.max(0, i - 1)) }
    if (e.key === 'Enter' && items[idx]) go(items[idx])
    if (e.key === 'Escape') onClose()
  }
  let lastGroup = null
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-ink-950/50 p-4 pt-[12vh] backdrop-blur-sm" onMouseDown={onClose}>
      <div className="w-full max-w-xl animate-rise overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl" onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-3 border-b border-slate-100 px-4">
          <Search size={18} className="text-slate-400" />
          <input ref={input} value={q} onChange={(e) => { setQ(e.target.value); setIdx(0) }} onKeyDown={onKey}
            placeholder="Search invoices, vendors, pages — or ask a question…" className="h-14 flex-1 bg-transparent text-[15px] outline-none" />
          <kbd className="rounded-md border border-slate-200 px-1.5 py-0.5 text-[10px] text-slate-500">ESC</kbd>
        </div>
        <div className="max-h-[50vh] overflow-y-auto p-2">
          {items.length === 0 && <p className="p-6 text-center text-sm text-slate-500">No matches</p>}
          {items.map((it, i) => {
            const head = it.group !== lastGroup ? (lastGroup = it.group) : null
            const Icon = it.icon
            return (
              <div key={`${it.group}-${it.to}`}>
                {head && <p className="px-3 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400">{head}</p>}
                <button onMouseEnter={() => setIdx(i)} onClick={() => go(it)}
                  className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm ${i === idx ? 'bg-violet-50 text-violet-900' : 'text-slate-700'}`}>
                  <Icon size={16} className={i === idx ? 'text-violet-600' : 'text-slate-400'} />
                  <span className="flex-1 truncate font-medium">{it.label}</span>
                  <span className="truncate text-xs text-slate-400">{it.hint}</span>
                  {i === idx && <CornerDownLeft size={14} className="text-violet-500" />}
                </button>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
