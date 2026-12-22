import React from 'react'
import { CheckCircle2, CircleSlash, Layers } from 'lucide-react'

const GROUP_ORDER = [
  'Free tier',
  'Proprietary',
  'Aggregators and media specialists',
]

export default function ProviderDrawer({ providers, selectedProvider, onSelectProvider }) {
  const configuredCount = providers.filter((p) => p.configured).length

  return (
    <aside className="w-full  shrink-0 rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-4 h-fit">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-indigo-400" />
          <h2 className="text-sm font-semibold text-slate-100">Providers</h2>
        </div>
        <span className="text-xs rounded-full bg-slate-800 px-2 py-0.5 text-slate-300 border border-slate-700">
          {configuredCount}/{providers.length} live
        </span>
      </div>

      <div className="space-y-4">
        {GROUP_ORDER.map((group) => {
          const items = providers.filter((p) => p.group === group)
          if (!items.length) return null
          return (
            <div key={group} className="space-y-1.5">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                {group}
              </div>
              <div className="space-y-1">
                {items.map((p) => {
                  const active = selectedProvider === p.id
                  return (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => onSelectProvider?.(p.id)}
                      className={`w-full flex items-center justify-between rounded-lg px-2.5 py-2 text-left text-xs transition cursor-pointer border ${
                        active
                          ? 'bg-indigo-600/20 border-indigo-500/50 text-slate-100'
                          : 'bg-slate-950/40 border-slate-800/80 text-slate-300 hover:border-slate-700'
                      }`}
                    >
                      <span className="font-medium truncate">{p.name}</span>
                      {p.configured ? (
                        <span className="inline-flex items-center gap-1 text-[10px] font-medium text-emerald-400 bg-emerald-500/10 border border-emerald-500/25 rounded px-1.5 py-0.5 shrink-0">
                          <CheckCircle2 className="h-3 w-3" />
                          Configured
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-[10px] font-medium text-slate-400 bg-slate-800 border border-slate-700 rounded px-1.5 py-0.5 shrink-0">
                          <CircleSlash className="h-3 w-3" />
                          Not configured
                        </span>
                      )}
                    </button>
                  )
                })}
              </div>
            </div>
          )
        })}
      </div>
    </aside>
  )
}
