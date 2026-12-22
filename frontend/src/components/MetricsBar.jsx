import React from 'react'
import { AlertTriangle, Clock, Coins, Cpu, FileText, Sparkles } from 'lucide-react'

export default function MetricsBar({
  metrics,
  wordCount,
  providerUsed,
  modelUsed,
  fallbackTriggered,
  fallbackReason,
  routingNote,
  badges = [],
}) {
  if (!metrics) return null
  const costStr =
    metrics.estimated_cost_usd === 0
      ? '$0.0000'
      : `$${metrics.estimated_cost_usd.toFixed(5)}`

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="inline-flex items-center gap-1 rounded-md bg-indigo-500/15 px-2 py-1 font-medium text-indigo-300 border border-indigo-500/25">
          <Cpu className="h-3.5 w-3.5" />
          {providerUsed} / {modelUsed}
        </span>
        <span className="inline-flex items-center gap-1 rounded-md bg-slate-800 px-2 py-1 text-slate-300 border border-slate-700">
          <Clock className="h-3.5 w-3.5 text-sky-400" />
          {metrics.latency_ms} ms
        </span>
        <span className="inline-flex items-center gap-1 rounded-md bg-slate-800 px-2 py-1 text-slate-300 border border-slate-700">
          <Sparkles className="h-3.5 w-3.5 text-violet-400" />
          {metrics.usage_units} {metrics.unit_type}
        </span>
        <span className="inline-flex items-center gap-1 rounded-md bg-slate-800 px-2 py-1 text-slate-300 border border-slate-700">
          <Coins className="h-3.5 w-3.5 text-emerald-400" />
          {costStr}
        </span>
        {typeof wordCount === 'number' && wordCount > 0 && (
          <span className="inline-flex items-center gap-1 rounded-md bg-slate-800 px-2 py-1 text-slate-300 border border-slate-700">
            <FileText className="h-3.5 w-3.5 text-amber-400" />
            {wordCount} words
          </span>
        )}
        {badges.map((b) => (
          <span
            key={b.label}
            className={`inline-flex items-center rounded-md px-2 py-1 font-semibold ${b.className}`}
          >
            {b.label}
          </span>
        ))}
      </div>

      {routingNote && (
        <div className="text-xs text-sky-300/90 bg-sky-500/10 border border-sky-500/20 rounded-md px-2.5 py-1.5">
          {routingNote}
        </div>
      )}

      {fallbackTriggered && (
        <div className="flex items-start gap-2 rounded-md bg-amber-500/10 border border-amber-500/30 px-3 py-2 text-xs text-amber-200">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400 mt-0.5" />
          <div>
            <span className="font-semibold">Visible Fallback Activated: </span>
            {fallbackReason || `Routed to ${providerUsed} / ${modelUsed}`}
          </div>
        </div>
      )}
    </div>
  )
}
