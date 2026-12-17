const BASE = import.meta.env.VITE_API_BASE || ''

async function request(path, opts = {}) {
  let res
  try {
    res = await fetch(`${BASE}${path}`, opts)
  } catch {
    throw new Error('Cannot reach the VendorSense API. Is the backend running on port 8000?')
  }
  const text = await res.text()
  const data = text ? JSON.parse(text) : null
  if (!res.ok) {
    const d = data?.detail
    const err = new Error(typeof d === 'string' ? d : d?.message || `Request failed (${res.status})`)
    err.status = res.status
    err.detail = d
    throw err
  }
  return data
}

const json = (body) => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export const api = {
  health: () => request('/api/health'),
  dashboard: () => request('/api/dashboard'),
  invoices: (q = '') => request(`/api/invoices${q}`),
  invoice: (id) => request(`/api/invoices/${id}`),
  fileUrl: (id) => `${BASE}/api/invoices/${id}/file`,
  upload: (file) => {
    const fd = new FormData()
    fd.append('file', file)
    return request('/api/invoices/upload', { method: 'POST', body: fd })
  },
  samples: () => request('/api/samples'),
  processSample: (group, name) => request(`/api/samples/${group}/${encodeURIComponent(name)}/process`, { method: 'POST' }),
  investigate: (id) => request(`/api/invoices/${id}/investigate`, { method: 'POST' }),
  decide: (id, body) => request(`/api/invoices/${id}/decision`, json(body)),
  vendors: () => request('/api/vendors'),
  vendor: (id) => request(`/api/vendors/${id}`),
  vendorMemories: (id, q) => request(`/api/vendors/${id}/memories${q ? `?q=${encodeURIComponent(q)}` : ''}`),
  vendorReflect: (id) => request(`/api/vendors/${id}/reflect`, { method: 'POST' }),
  memoryEvents: (q = '') => request(`/api/memory/events${q}`),
  memoryInvestigations: () => request('/api/memory/investigations'),
  insights: () => request('/api/insights'),
  vendorInsights: (id) => request(`/api/insights/vendors/${id}`),
  dejaVu: (id) => request(`/api/invoices/${id}/deja-vu`),
  ask: (question, vendorId) => request('/api/ask', json({ question, vendor_id: vendorId || null })),
  vendorProposal: (id) => request(`/api/invoices/${id}/vendor-proposal`),
  onboardVendor: (id, reviewer, vendor) => request(`/api/invoices/${id}/onboard-vendor`, json({ reviewer, vendor })),
  linkVendor: (id, reviewer, vendorId) => request(`/api/invoices/${id}/link-vendor`, json({ reviewer, vendor_id: vendorId })),
  reset: (includeMemory) => request(`/api/admin/reset?include_memory=${includeMemory}`, { method: 'POST' }),
}
