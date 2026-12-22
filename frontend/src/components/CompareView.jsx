import React, { useEffect, useState } from 'react'
import Modes from './Modes'
import { Columns3, Loader2, ArrowUpRight, Plus, Trash2, SquarePen } from 'lucide-react'
import { compareModels, fetchModels } from '../api'
import MetricsBar from './MetricsBar'
import SummariseWidget from './SummariseWidget'

const TASKS_BY_MODALITY = {
  text: [
    { id: 'chat', label: 'Chat' },
    { id: 'qa', label: 'Question Answering' },
    { id: 'translation', label: 'Translation' },
    { id: 'code', label: 'Code Help' },
    { id: 'summarise', label: 'Summarise' },
  ],
  audio: [
    { id: 'tts', label: 'Text to Speech' },
    { id: 'stt', label: 'Speech to Text' },
  ],
  image: [
    { id: 'image_generation', label: 'Image Generation' },
    { id: 'image_understanding', label: 'Image Understanding' },
  ],
  video: [
    { id: 'video_generation', label: 'Video Generation' },
    { id: 'video_summarise', label: 'Summarise Clip' },
  ],
}

export default function CompareView({ providers, onHistoryRefresh }) {
  const [modality, setModality] = useState('text')
  const [task, setTask] = useState('chat')
  const [prompt, setPrompt] = useState(
    'Explain how multi-provider AI routing improves reliability and lowers cost for enterprises in 3 concise points.'
  )
  const [targets, setTargets] = useState([
    { provider: 'groq', model: 'llama-3.3-70b-versatile' },
    { provider: 'gemini', model: 'gemini-4-hydrogen' },
    { provider: 'openai', model: 'gpt-4o-mini' },
  ])
  const [modelsByProvider, setModelsByProvider] = useState({})
  const [loading, setLoading] = useState(false)
  const [compareResult, setCompareResult] = useState(null)
  const [error, setError] = useState('')

  const supportingProviders = providers.filter((p) => p.tasks.includes(task))

  useEffect(() => {
    let cancelled = false
    async function load() {
      const all = await fetchModels(null, task)
      if (cancelled) return
      const map = {}
      for (const m of all) {
        if (!map[m.provider_id]) map[m.provider_id] = []
        map[m.provider_id].push(m)
      }
      setModelsByProvider(map)

      // Ensure at least 3 valid targets for this task
      const sup = providers.filter((p) => p.tasks.includes(task))
      if (sup.length > 0) {
        setTargets([0, 1, 2].map((idx) => {
          const p = sup[idx % sup.length]
          const firstModel = map[p.id]?.[0]?.id || ''
          return { provider: p.id, model: firstModel }
        }))
      }
    }
    setModelsByProvider({})
    setError("")
    load().catch(() => { if (!cancelled) setError("Model list unavailable. Check the API connection.") })
    return () => {
      cancelled = true
    }
  }, [task, providers])

  const handleModalityChange = (m) => {
    setModality(m)
    setTask(TASKS_BY_MODALITY[m][0].id)
    setCompareResult(null)
  }

  const updateTarget = (index, field, value) => {
    setTargets((prev) =>
      prev.map((t, i) => {
        if (i !== index) return t
        if (field === 'provider') {
          const nextModel = modelsByProvider[value]?.[0]?.id || ''
          return { provider: value, model: nextModel }
        }
        return { ...t, [field]: value }
      })
    )
  }

  const addTarget = () => {
    const p = supportingProviders[targets.length % Math.max(1, supportingProviders.length)]
    if (!p) return
    setTargets((prev) => [
      ...prev,
      { provider: p.id, model: modelsByProvider[p.id]?.[0]?.id || '' },
    ])
  }

  const removeTarget = (idx) => {
    if (targets.length <= 2) return
    setTargets((prev) => prev.filter((_, i) => i !== idx))
  }

  const handleRunCompare = async () => {
    if (!prompt.trim()) return
    setLoading(true)
    setError('')
    try {
      const res = await compareModels({
        modality,
        task,
        prompt,
        targets,
      })
      setCompareResult(res)
      onHistoryRefresh?.()
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-5">
      <section className="studio compare-board">
        <Modes modality={modality} loading={loading} onChange={handleModalityChange}/>
        <div className="setup">
          <div className="row-head">
            <h2><Columns3 size={19}/>Models</h2>
            <button className="minor" disabled={loading || !supportingProviders.length} onClick={addTarget}><Plus size={15}/>Add model</button>
          </div>
          {targets.map((t,i) => (
            <div key={i} className="target">
              <b>{i+1}</b>
              <select aria-label={'Provider '+(i+1)} disabled={loading || !supportingProviders.length} value={t.provider} onChange={e=>updateTarget(i,'provider',e.target.value)}>
                {!supportingProviders.length && <option value="">No providers</option>}
                {supportingProviders.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
              <select aria-label={'Model '+(i+1)} value={t.model} disabled={loading || !modelsByProvider[t.provider]?.length} onChange={e=>updateTarget(i,'model',e.target.value)}>
                {!modelsByProvider[t.provider]?.length && <option value="">No models available</option>}
                {modelsByProvider[t.provider]?.map(m=><option key={m.id} value={m.id}>{m.id}</option>)}
              </select>
              {targets.length>3 && <button disabled={loading} aria-label={'Remove model '+(i+1)} onClick={()=>removeTarget(i)}><Trash2 size={15}/></button>}
            </div>
          ))}
        </div>
        <div className="controls">
          <div className="editor">
            <div className="row-head">
              <label htmlFor="broadcast"><SquarePen size={19}/>Shared prompt</label>
              <select aria-label="Task" value={task} disabled={loading} onChange={e=>{setTask(e.target.value);setCompareResult(null)}}>
                {TASKS_BY_MODALITY[modality].map(t=><option key={t.id} value={t.id}>{t.label}</option>)}
              </select>
            </div>
            <textarea id="broadcast" value={prompt} onChange={e=>setPrompt(e.target.value)} placeholder="Enter a prompt for all models"/>
          </div>
          <details>
            <summary>Summarise prompt</summary>
            <SummariseWidget text={prompt} compact/>
          </details>
          <div className="actions">
            {error && <p role="alert">{error}</p>}
            <button className="run" disabled={loading || !prompt.trim() || targets.some(t=>!modelsByProvider[t.provider]?.length)} onClick={handleRunCompare}>
              {loading ? <Loader2 className="animate-spin" size={18}/> : <ArrowUpRight size={18}/>}Compare {targets.length} models
            </button>
          </div>
        </div>
      </section>

      {compareResult && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {compareResult.results.map((r, idx) => {
            const badges = []
            if (compareResult.fastest_index === idx) {
              badges.push({
                label: 'Fastest',
                className: 'bg-sky-500/20 text-sky-300 border border-sky-500/30',
              })
            }
            if (compareResult.cheapest_index === idx) {
              badges.push({
                label: 'Cheapest',
                className: 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30',
              })
            }
            return (
              <div
                key={r.id}
                className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 flex flex-col justify-between gap-4"
              >
                <div className="space-y-3">
                  <div className="text-xs text-slate-400">
                    Requested: <span className="text-slate-200 font-medium">{r.requested_provider} / {r.requested_model}</span>
                  </div>
                  <MetricsBar
                    metrics={r.metrics}
                    wordCount={r.word_count}
                    providerUsed={r.provider_used}
                    modelUsed={r.model_used}
                    fallbackTriggered={r.fallback_triggered}
                    fallbackReason={r.fallback_reason}
                    badges={badges}
                  />

                  {r.media_url && r.media_mime?.startsWith('image/') && (
                    <img src={r.media_url} alt="Generated" className="w-full rounded-lg border border-slate-800" />
                  )}
                  {r.media_url && r.media_mime?.startsWith('audio/') && (
                    <audio controls src={r.media_url} className="w-full" />
                  )}
                  {r.media_url && r.media_mime?.startsWith('video/') && (
                    <video controls src={r.media_url} className="w-full rounded-lg border border-slate-800" />
                  )}

                  <div className="text-sm text-slate-200 whitespace-pre-wrap leading-relaxed bg-slate-950/60 rounded-lg p-3 border border-slate-800/80 max-h-72 overflow-y-auto">
                    {r.output_text}
                  </div>
                </div>

                {r.output_text && (
                  <SummariseWidget text={r.output_text} label="Summarise Output" compact />
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
