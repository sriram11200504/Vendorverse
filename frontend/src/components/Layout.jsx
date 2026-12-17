import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import {
  BrainCircuit, Building2, Command, Cpu, Database, FileStack, LayoutDashboard, MessageCircleQuestion, Search, ShieldCheck, Upload,
} from 'lucide-react'
import { api } from '../lib/api'
import { useAsync } from './ui'
import CommandPalette from './CommandPalette'

const NAV = [
  { to: '/', label: 'Command centre', icon: LayoutDashboard, end: true },
  { to: '/upload', label: 'Upload invoice', icon: Upload },
  { to: '/invoices', label: 'Invoices', icon: FileStack },
  { to: '/vendors', label: 'Vendor DNA', icon: Building2 },
  { to: '/ask', label: 'Ask the memory', icon: MessageCircleQuestion, fresh: true },
  { to: '/memory', label: 'Memory inspector', icon: BrainCircuit },
]

function StatusDot({ ok, warn, icon: Icon, label, title }) {
  const tone = ok ? 'text-emerald-700 bg-emerald-50 ring-emerald-200' : warn ? 'text-amber-800 bg-amber-50 ring-amber-200' : 'text-red-700 bg-red-50 ring-red-200'
  const dot = ok ? 'bg-emerald-500' : warn ? 'bg-amber-500' : 'bg-red-500'
  return (
    <span title={title} className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ring-1 ring-inset ${tone}`}>
      <span className="relative flex h-2 w-2">
        {ok && <span className={`absolute inline-flex h-full w-full rounded-full ${dot} animate-pulse-ring`} />}
        <span className={`relative inline-flex h-2 w-2 rounded-full ${dot}`} />
      </span>
      <Icon size={13} /> {label}
    </span>
  )
}

/** Sidebar orb: the number of verified lessons the agent currently remembers. */
function MemoryOrb({ count, live }) {
  return (
    <div className="relative mx-3 mb-3 overflow-hidden rounded-2xl border border-white/10 bg-white/[.04] p-4">
      <div className="pointer-events-none absolute -right-10 -top-10 h-32 w-32 animate-aurora rounded-full bg-violet-500/30 blur-2xl" />
      <div className="pointer-events-none absolute -bottom-12 -left-6 h-28 w-28 animate-aurora rounded-full bg-cyan-400/20 blur-2xl" />
      <div className="relative flex items-center gap-3">
        <div className="relative grid h-11 w-11 place-items-center">
          <span className="absolute inset-0 rounded-full bg-violet-500/40 animate-pulse-ring" />
          <span className="relative grid h-11 w-11 place-items-center rounded-full memory-gradient text-white shadow-lg"><BrainCircuit size={20} /></span>
        </div>
        <div>
          <p className="font-display text-2xl font-semibold leading-none text-white">{count ?? '—'}</p>
          <p className="mt-1 text-[11px] text-slate-400">lessons remembered</p>
        </div>
      </div>
      <p className="relative mt-3 text-[11px] leading-relaxed text-slate-400">
        {live ? 'Live in Hindsight Cloud. Grows with every human decision.' : 'Memory is not on Hindsight right now.'}
      </p>
    </div>
  )
}

export default function Layout() {
  const { data: h, error } = useAsync(() => api.health(), [])
  const loc = useLocation()
  const { data: dash } = useAsync(() => api.dashboard(), [loc.pathname])
  const [palette, setPalette] = useState(false)
  const mem = h?.memory
  const llm = h?.llm

  useEffect(() => {
    const onKey = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setPalette((p) => !p) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col overflow-hidden bg-ink-950 text-slate-300 md:flex">
        <div className="pointer-events-none absolute -left-24 top-0 h-72 w-72 rounded-full bg-indigo-600/20 blur-3xl" />
        <div className="relative flex items-center gap-3 px-5 py-6">
          <div className="relative grid h-10 w-10 place-items-center rounded-xl memory-gradient whitespace-nowrap font-display text-[15px] font-bold text-white shadow-[0_8px_24px_-6px_rgba(109,40,217,.8)]">
            <span>V<span className="text-cyan-200">S</span></span>
          </div>
          <div>
            <p className="font-display text-[17px] font-semibold tracking-tight text-white">VendorSense</p>
            <p className="text-[11px] text-slate-400">Remembers every vendor</p>
          </div>
        </div>
        <button onClick={() => setPalette(true)} className="relative mx-3 mb-4 flex items-center gap-2 rounded-xl border border-white/10 bg-white/[.04] px-3 py-2 text-left text-xs text-slate-400 hover:bg-white/[.08]">
          <Search size={14} /> <span className="flex-1">Search or ask…</span>
          <kbd className="flex items-center gap-0.5 rounded bg-white/10 px-1.5 py-0.5 text-[10px] text-slate-300"><Command size={10} />K</kbd>
        </button>
        <nav className="relative flex-1 space-y-1 px-3">
          {NAV.map(({ to, label, icon: Icon, end, fresh }) => (
            <NavLink key={to} to={to} end={end}
              className={({ isActive }) => `group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition ${isActive ? 'bg-white/10 font-medium text-white' : 'hover:bg-white/5 hover:text-white'}`}>
              {({ isActive }) => (<>
                {isActive && <span className="absolute left-0 top-2 bottom-2 w-1 rounded-r-full bg-gradient-to-b from-violet-400 to-cyan-300" />}
                <Icon size={17} className={isActive ? 'text-violet-300' : ''} /> {label}
                {fresh && <span className="ml-auto rounded-full bg-violet-500/20 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wider text-violet-200">New</span>}
              </>)}
            </NavLink>
          ))}
        </nav>
        <MemoryOrb count={dash?.kpis?.memories_retained} live={mem?.is_hindsight && !mem?.last_error} />
        <p className="relative px-5 pb-4 text-[10px] leading-relaxed text-slate-500">Deccan Precision Components · synthetic demo data. No payments are executed.</p>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="no-print sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-slate-200/70 bg-paper/80 px-6 py-3 backdrop-blur-md">
          <nav className="flex gap-3 text-sm md:hidden">
            {NAV.map(({ to, label, end }) => <NavLink key={to} to={to} end={end} className={({ isActive }) => (isActive ? 'font-semibold text-violet-700' : 'text-slate-600')}>{label.split(' ')[0]}</NavLink>)}
          </nav>
          <div className="hidden text-sm text-slate-500 md:block">{h?.company || 'Deccan Precision Components Pvt. Ltd.'} · Accounts Payable</div>
          <div className="flex flex-wrap items-center gap-2">
            {error && <StatusDot icon={Database} label="API offline" title={error.message} />}
            {mem && (
              <StatusDot icon={BrainCircuit} ok={mem.is_hindsight && mem.configured && !mem.last_error} warn={!mem.is_hindsight || !!mem.last_error}
                label={mem.is_hindsight ? 'Hindsight' : mem.label}
                title={mem.last_error || (mem.is_hindsight ? `${mem.base_url} · bank ${mem.bank_id}` : 'Set HINDSIGHT_API_KEY to use Hindsight Cloud')} />
            )}
            {llm && (
              <StatusDot icon={Cpu} ok={llm.configured} warn={!llm.configured}
                label={llm.configured ? llm.model.replace('openai/', '') : 'Rule-based agent'}
                title={llm.configured ? `Groq · fallback ${llm.fallback_model}` : 'Set GROQ_API_KEY to enable the LLM'} />
            )}
            <StatusDot icon={ShieldCheck} ok label="Human approves" title="VendorSense never approves or pays automatically" />
          </div>
        </header>
        {h && !h.seeded && (
          <div className="border-b border-amber-200 bg-amber-50 px-6 py-2 text-sm text-amber-900">
            Database is empty. Run <code className="font-mono">python -m scripts.seed</code> in <code className="font-mono">backend/</code>.
          </div>
        )}
        <main key={loc.pathname} className="mx-auto w-full max-w-7xl flex-1 animate-rise px-6 py-7">
          <Outlet />
        </main>
      </div>
      <CommandPalette open={palette} onClose={() => setPalette(false)} />
    </div>
  )
}
