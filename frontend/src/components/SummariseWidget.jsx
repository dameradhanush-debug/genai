import React, { useState } from 'react'
import { CheckCircle2, Loader2, Scissors } from 'lucide-react'
import { summariseText } from '../api'

export default function SummariseWidget({
  text,
  label = 'Summarise',
  defaultLimit = 100,
  compact = false,
}) {
  const [wordLimit, setWordLimit] = useState(defaultLimit)
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')

  const handleSummarise = async () => {
    if (!text?.trim()) return
    setLoading(true)
    setError('')
    try {
      const res = await summariseText({
        text: text.trim(),
        word_limit: Number(wordLimit),
        provider: 'auto:fastest',
      })
      setResult(res)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className={`rounded-lg border border-slate-800 bg-slate-900/70 ${compact ? 'p-2.5' : 'p-3'} space-y-2.5`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs text-slate-300">
          <Scissors className="h-3.5 w-3.5 text-indigo-400" />
          <span className="font-medium">{label}</span>
          <span className="text-slate-400">({wordLimit} words ±10%)</span>
        </div>
        <div className="flex items-center gap-3 flex-1 min-w-[180px] max-w-xs">
          <input
            type="range"
            min={25}
            max={500}
            step={5}
            value={wordLimit}
            onChange={(e) => setWordLimit(Number(e.target.value))}
            className="w-full accent-indigo-500 cursor-pointer"
          />
          <button
            type="button"
            onClick={handleSummarise}
            disabled={loading || !text?.trim()}
            className="inline-flex items-center gap-1.5 rounded-md bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 px-3 py-1.5 text-xs font-medium text-white transition shrink-0 cursor-pointer"
          >
            {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Scissors className="h-3.5 w-3.5" />}
            Summarise
          </button>
        </div>
      </div>

      {error && <div className="text-xs text-rose-400">{error}</div>}

      {result && (
        <div className="rounded-md bg-slate-950/80 border border-indigo-500/25 p-3 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="inline-flex items-center gap-1.5 font-medium text-emerald-300">
              <CheckCircle2 className="h-3.5 w-3.5" />
              {result.word_count} words (target {result.target_words}w ·{' '}
              {result.within_tolerance ? 'within ±10%' : 'closest fit'})
            </span>
            <span className="text-slate-400">
              {result.provider_used}/{result.model_used} · {result.metrics.latency_ms} ms
            </span>
          </div>
          <p className="text-sm text-slate-200 leading-relaxed whitespace-pre-wrap">
            {result.summary}
          </p>
        </div>
      )}
    </div>
  )
}
