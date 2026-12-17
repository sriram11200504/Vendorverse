import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { date, humanize, inr } from '../lib/format'
import { Card, Empty, ErrorBox, Loading, PageHeader, StatusBadge, useAsync } from '../components/ui'

const FILTERS = ['', 'exception', 'pending_review', 'awaiting_evidence', 'under_investigation', 'matched', 'approved', 'rejected']

export default function Invoices() {
  const [status, setStatus] = useState('')
  const { data, error, loading, reload } = useAsync(() => api.invoices(status ? `?status=${status}` : ''), [status])
  const nav = useNavigate()
  return (
    <>
      <PageHeader title="Invoices" subtitle="Every invoice received, with its match status and review state." />
      <div className="mb-4 flex flex-wrap gap-2">
        {FILTERS.map((f) => (
          <button key={f || 'all'} onClick={() => setStatus(f)} className={`rounded-full px-3 py-1 text-xs font-medium ring-1 ring-inset ${status === f ? 'bg-navy-900 text-white ring-navy-900' : 'bg-white text-slate-600 ring-slate-200 hover:bg-slate-50'}`}>
            {f ? humanize(f) : 'All'}
          </button>
        ))}
      </div>
      {error ? <ErrorBox error={error} onRetry={reload} /> : loading ? <Loading /> : (
        <Card bodyClass="">
          {data.length === 0 ? <Empty title="No invoices match this filter" /> : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead><tr>{['Record', 'Invoice no.', 'Vendor', 'Invoice date', 'PO', 'Total', 'Exceptions', 'Source', 'Status'].map((h) => <th key={h} className={`th ${h === 'Total' ? 'text-right' : ''}`}>{h}</th>)}</tr></thead>
                <tbody>
                  {data.map((i) => (
                    <tr key={i.id} className="cursor-pointer hover:bg-slate-50" onClick={() => nav(`/invoices/${i.id}`)}>
                      <td className="td font-mono text-xs text-slate-500">{i.id}</td>
                      <td className="td font-medium">{i.invoice_number || <span className="text-red-600">Missing</span>}</td>
                      <td className="td">{i.vendor_name || '—'}</td>
                      <td className="td whitespace-nowrap">{date(i.invoice_date)}</td>
                      <td className="td font-mono text-xs">{i.po_number || '—'}</td>
                      <td className="td text-right tabular-nums">{inr(i.total_amount)}</td>
                      <td className="td text-xs">{i.exception_count ? i.exception_types.map(humanize).join(', ') : <span className="text-slate-400">None</span>}</td>
                      <td className="td text-xs capitalize text-slate-500">{i.source}</td>
                      <td className="td"><StatusBadge status={i.status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </>
  )
}
