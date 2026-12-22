import React from 'react'
import { Clock, History, Trash2, Search, ArrowUpRight, Coins, Layers } from 'lucide-react'
import { clearHistory } from '../api'

export default function HistoryView({ items, onRefresh, onStart }) {
  const [query,setQuery] = React.useState('')
  const [error,setError] = React.useState('')
  const filtered = items.filter(item=>[item.prompt,item.output_text,item.model_used,item.provider_used,item.modality,item.task].join(' ').toLowerCase().includes(query.trim().toLowerCase()))
  const handleClear = async () => {
    if (!window.confirm('Delete all saved runs?')) return
    try {
      await clearHistory()
      setQuery('')
      setError('')
      await onRefresh()
    } catch (e) {setError(e.message)}
  }

  return (
    <section className="archive">
      <div className="stats">
        {[
          [Layers,'Recent runs',items.length],
          [Clock,'Average latency',items.length ? Math.round(items.reduce((n,i)=>n+i.latency_ms,0)/items.length)+' ms' : '?'],
          [Coins,'Estimated cost','$'+items.reduce((n,i)=>n+i.estimated_cost_usd,0).toFixed(5)]
        ].map(([Icon,label,value])=><div key={label}><Icon/><div>{label}<strong>{value}</strong></div></div>)}
      </div>
      <div className="setup">
        {error && <p role="alert">{error}</p>}
        {!items.length ? (
          <div className="empty">
            <History size={36}/>
            <h2>No runs yet</h2>
            <p>Your prompts, outputs and usage will appear here.</p>
            <button onClick={onStart}>Open Studio <ArrowUpRight size={17}/></button>
          </div>
        ) : <>
          <div className="row-head">
            <label className="lookup"><Search size={17}/><input type="search" aria-label="Search runs" placeholder="Search prompts, models or outputs" value={query} onChange={e=>setQuery(e.target.value)}/></label>
            <button className="minor" onClick={handleClear}><Trash2 size={15}/>Clear history</button>
          </div>
          {!filtered.length && <p>No matching runs.</p>}
          <div className="space-y-3">
          {filtered.map((item) => (
            <div
              key={item.id}
              className="rounded-lg border border-slate-800 bg-slate-950/70 p-4 space-y-2"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="uppercase font-semibold px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-400 border border-indigo-500/25">
                    {item.modality} · {item.task}
                  </span>
                  <span className="text-slate-300 font-medium">
                    {item.provider_used} / {item.model_used}
                  </span>
                  {item.fallback_triggered && (
                    <span className="px-2 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30">
                      Fallback
                    </span>
                  )}
                </div>
                <div className="flex items-center gap-3 text-slate-400">
                  <span className="inline-flex items-center gap-1">
                    <Clock className="h-3 w-3" /> {item.latency_ms} ms
                  </span>
                  <span>{item.usage_units} {item.unit_type}</span>
                  <span className="text-emerald-400">${item.estimated_cost_usd.toFixed(5)}</span>
                </div>
              </div>
              <div className="text-xs text-slate-400">
                <span className="font-semibold text-slate-300">Prompt:</span> {item.prompt}
              </div>
              {item.output_text && (
                <div className="text-sm text-slate-200 whitespace-pre-wrap bg-slate-900/70 rounded p-2.5 border border-slate-800/80 max-h-40 overflow-y-auto">
                  {item.output_text}
                </div>
              )}
              {item.media_url && (
                <a
                  href={item.media_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-block text-xs text-indigo-400 hover:underline"
                >
                  Open generated media ({item.media_url})
                </a>
              )}
            </div>
          ))}
        </div>
        </>}
      </div>
    </section>
  )
}
