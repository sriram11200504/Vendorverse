import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  ArrowRight, BrainCircuit, CheckCircle2, FileStack, Info, MessageCircleQuestion, RotateCcw, ShieldCheck, Sparkles, TrendingUp, Upload,
} from 'lucide-react'
import { api } from '../lib/api'
import { date, humanize, inr } from '../lib/format'
import { useCountUp } from '../lib/useCountUp'
import { Card, ErrorBox, Loading, SeverityBadge, StatusBadge, useAsync } from '../components/ui'
import { DejaVuChip, GrowthChart, LearningFeed, MemoryConstellation, WatchChip } from '../components/insights'

const greeting = () => { const h = new Date().getHours(); return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening' }

function Money({ value, className = '' }) {
  const v = useCountUp(value)
  return <span className={`money ${className}`}>{inr(Math.round(v))}</span>
}

function Hero({ leak, queue, memories }) {
  const seen = queue.filter((q) => q.precedents.length).length
  return (
    <section className="relative overflow-hidden rounded-3xl bg-ink-950 p-7 text-white shadow-[0_30px_60px_-30px_rgba(13,20,40,.8)]">
      <div className="pointer-events-none absolute -right-20 -top-24 h-80 w-80 animate-aurora rounded-full bg-violet-600/40 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-32 left-1/3 h-80 w-80 animate-aurora rounded-full bg-cyan-500/25 blur-3xl" />
      <div className="pointer-events-none absolute inset-0 opacity-[.07]" style={{ backgroundImage: 'radial-gradient(#fff 1px, transparent 1px)', backgroundSize: '18px 18px' }} />
      <div className="relative grid gap-8 lg:grid-cols-[1.25fr_1fr]">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[.2em] text-violet-300">{greeting()}, AP team</p>
          <h1 className="mt-3 text-[34px] font-semibold leading-[1.1] text-white">
            {queue.length ? <>{queue.length} invoice{queue.length > 1 ? 's' : ''} need you.<br /><span className="aurora-text">{seen ? `${seen} of them I've seen before.` : 'None of them look familiar yet.'}</span></>
              : <>All clear. <span className="aurora-text">Nothing waiting for review.</span></>}
          </h1>
          <p className="mt-3 max-w-lg text-sm leading-relaxed text-slate-300">
            I remember {memories} lessons from how your team resolved past vendor exceptions. I use them to give advice. You make every decision.
          </p>
          <div className="mt-6 flex flex-wrap gap-2.5">
            <Link to="/upload" className="btn bg-white text-ink-950 hover:bg-violet-50"><Upload size={15} />Upload invoice</Link>
            <Link to="/ask" className="btn glass text-white hover:bg-white/20"><MessageCircleQuestion size={15} />Ask the memory</Link>
            {queue[0] && <Link to={`/invoices/${queue[0].id}`} className="btn text-violet-200 hover:text-white">Review next <ArrowRight size={15} /></Link>}
          </div>
        </div>

        <div className="glass rounded-2xl p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-white"><ShieldCheck size={17} className="text-emerald-300" />Leakage shield</div>
          <p className="mt-4 text-[11px] uppercase tracking-wider text-slate-400">Money protected by your team</p>
          <Money value={leak.protected_total} className="mt-1 block text-4xl font-semibold text-emerald-300" />
          <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
            <div className="rounded-xl bg-white/5 p-3"><p className="text-slate-400">Credit notes</p><p className="money mt-1 text-base text-white">{inr(leak.recovered_credit_notes)}</p><p className="text-slate-500">{leak.credit_notes} recovered</p></div>
            <div className="rounded-xl bg-white/5 p-3"><p className="text-slate-400">Blocked</p><p className="money mt-1 text-base text-white">{inr(leak.blocked_rejections)}</p><p className="text-slate-500">{leak.rejections} rejected invoice{leak.rejections === 1 ? '' : 's'}</p></div>
          </div>
          <div className="mt-3 flex items-center justify-between rounded-xl border border-amber-300/30 bg-amber-400/10 p-3 text-xs">
            <div><p className="text-amber-200">At risk right now</p><p className="text-slate-400">{leak.open_exceptions} open exception{leak.open_exceptions === 1 ? '' : 's'}</p></div>
            <Money value={leak.at_risk_open} className="text-xl font-semibold text-amber-200" />
          </div>
          <p className="mt-3 flex items-start gap-1.5 text-[10.5px] leading-snug text-slate-500"><Info size={11} className="mt-0.5 shrink-0" />{leak.basis}</p>
        </div>
      </div>
    </section>
  )
}

function QueueCard({ q }) {
  const p = q.precedents[0]
  return (
    <Link to={`/invoices/${q.id}`} className="card group relative block overflow-hidden p-4 transition hover:-translate-y-0.5 hover:border-violet-300">
      {p && <div className="pointer-events-none absolute -right-8 -top-8 h-24 w-24 rounded-full bg-violet-400/20 blur-2xl" />}
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate font-display text-[15px] font-semibold text-ink-900">{q.invoice_number}</p>
          <p className="truncate text-xs text-slate-500">{q.vendor_name}</p>
        </div>
        <StatusBadge status={q.status} />
      </div>
      <div className="mt-3 flex items-end justify-between">
        <div className="space-y-1">
          {q.exceptions.slice(0, 2).map((e, ei) => <p key={`${e.type}-${ei}`} className="flex items-center gap-1.5 text-xs text-slate-700"><SeverityBadge severity={e.severity} />{e.title}</p>)}
        </div>
        <div className="text-right">
          <p className="text-[10px] uppercase tracking-wider text-slate-400">Disputed</p>
          <p className="money text-base font-semibold text-red-600">{inr(q.disputed)}</p>
        </div>
      </div>
      <div className="mt-3 flex min-h-[22px] items-center justify-between gap-2">
        {p ? <DejaVuChip p={p} /> : !q.vendor_id ? <span className="inline-flex items-center rounded-full bg-orange-100 px-2 py-0.5 text-[11px] font-semibold text-orange-800">New vendor · needs review</span> : <span className="text-[11px] text-slate-400">No precedent for this vendor yet</span>}
        <ArrowRight size={15} className="shrink-0 text-slate-300 transition group-hover:translate-x-0.5 group-hover:text-violet-600" />
      </div>
    </Link>
  )
}

export default function Dashboard() {
  const dash = useAsync(() => api.dashboard(), [])
  const ins = useAsync(() => api.insights(), [])
  const nav = useNavigate()
  const [resetting, setResetting] = useState(false)

  async function reset() {
    if (!window.confirm('Reset demo data?\n\nThis resets the database AND the memory bank (full rehearsal reset).')) return
    setResetting(true)
    try { await api.reset(true); await Promise.all([dash.reload(), ins.reload()]) } catch (e) { alert(e.message) } finally { setResetting(false) }
  }

  if ((dash.loading && !dash.data) || (ins.loading && !ins.data)) return <Loading />
  if (dash.error || ins.error) return <ErrorBox error={dash.error || ins.error} onRetry={() => { dash.reload(); ins.reload() }} />
  const k = dash.data.kpis
  const { leakage: leak, queue, vendors, learning, growth } = ins.data

  return (
    <div className="space-y-6">
      <Hero leak={leak} queue={queue} memories={k.memories_retained} />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {[
          { l: 'Invoices processed', v: k.total_invoices, i: FileStack, c: 'text-slate-700 bg-slate-100' },
          { l: 'Clean three-way match', v: k.matched, i: CheckCircle2, c: 'text-emerald-700 bg-emerald-50' },
          { l: 'Exceptions caught', v: k.exceptions_detected, i: Sparkles, c: 'text-amber-700 bg-amber-50' },
          { l: 'Repeat patterns spotted', v: leak.repeat_exceptions, i: TrendingUp, c: 'text-violet-700 bg-violet-50' },
        ].map(({ l, v, i: I, c }) => (
          <div key={l} className="card flex items-center gap-3 p-4">
            <span className={`grid h-10 w-10 place-items-center rounded-xl ${c}`}><I size={18} /></span>
            <div><p className="font-display text-2xl font-semibold leading-none">{v}</p><p className="mt-1 text-xs text-slate-500">{l}</p></div>
          </div>
        ))}
      </div>

      {queue.length > 0 && (
        <section>
          <div className="mb-3 flex items-end justify-between">
            <div><h2 className="text-lg font-semibold">Needs you now</h2><p className="text-xs text-slate-500">Purple chips mean this vendor made the same mistake before, and your team already solved it.</p></div>
            <Link to="/invoices" className="text-xs font-medium text-violet-700 hover:underline">All invoices</Link>
          </div>
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{queue.map((q) => <QueueCard key={q.id} q={q} />)}</div>
        </section>
      )}

      <div className="grid gap-6 lg:grid-cols-5 lg:items-start">
        <Card className="lg:col-span-3" title="Memory constellation" subtitle="Each vendor's remembered lessons. Pulsing = a repeating pattern. Click a vendor."
          action={<Link to="/vendors" className="text-xs font-medium text-violet-700 hover:underline">Vendor DNA</Link>}>
          <MemoryConstellation vendors={vendors} />
          <div className="mt-2 flex flex-wrap gap-2">{vendors.map((v) => (
            <Link key={v.id} to={`/vendors/${v.id}`} className="flex items-center gap-2 rounded-full border border-slate-200 bg-white px-2.5 py-1 text-xs hover:border-violet-300">
              <span className="font-medium">{v.name.split(' ')[0]}</span><WatchChip level={v.watch_level} score={v.watch_score} title={v.score_basis} />
            </Link>))}</div>
        </Card>
        <div className="space-y-6 lg:col-span-2">
          <Card title="Knowledge growth" subtitle="Human-verified lessons the agent has learned"
            action={<span className="inline-flex items-center gap-1 text-xs font-semibold text-violet-700"><BrainCircuit size={13} />{growth.at(-1)?.total ?? 0}</span>}>
            <GrowthChart growth={growth} />
          </Card>
          <Card title="What I learned recently" subtitle="Each line was confirmed by a person, then saved to Hindsight">
            <LearningFeed items={learning.slice(0, 5)} />
          </Card>
        </div>
      </div>

      <Card title="Recent invoices" bodyClass="" action={<button className="btn-secondary !py-1 text-xs" onClick={reset} disabled={resetting}><RotateCcw size={13} />{resetting ? 'Resetting…' : 'Reset demo'}</button>}>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead><tr><th className="th">Invoice</th><th className="th">Vendor</th><th className="th">Date</th><th className="th text-right">Total</th><th className="th">Exceptions</th><th className="th">Status</th></tr></thead>
            <tbody>
              {dash.data.recent_invoices.slice(0, 8).map((i) => (
                <tr key={i.id} onClick={() => nav(`/invoices/${i.id}`)} className="cursor-pointer hover:bg-violet-50/40">
                  <td className="td font-medium">{i.invoice_number}<div className="text-[11px] text-slate-400">{i.id}</div></td>
                  <td className="td">{i.vendor_name}</td>
                  <td className="td whitespace-nowrap">{date(i.invoice_date)}</td>
                  <td className="td money text-right">{inr(i.total_amount)}</td>
                  <td className="td">{i.exception_count ? <div className="flex items-center gap-1.5"><SeverityBadge severity={i.top_severity} /><span className="text-xs text-slate-600">{i.exception_types.map(humanize).join(', ')}</span></div> : <span className="text-xs text-slate-400">None</span>}</td>
                  <td className="td"><StatusBadge status={i.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  )
}
