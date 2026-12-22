import React, { useState } from 'react'
import { AudioLines, SquarePen, Image, Video, Loader2, Play, Upload, FileText, X } from 'lucide-react'
import { fileToBase64, runChain } from '../api'
import MetricsBar from './MetricsBar'

export default function ChainView({ onHistoryRefresh }) {
  const [textFallback, setTextFallback] = useState(
    'A solar-powered eco-city suspended above turquoise ocean cliffs at golden sunrise, with electric airships gliding between terraced botanical towers.'
  )
  const [audioFile, setAudioFile] = useState(null)
  const [wordLimit, setWordLimit] = useState(40)
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')

  const handleRun = async () => {
    setLoading(true)
    setError('')
    try {
      let audio_b64 = null
      let audio_mime = null
      if (audioFile) {
        audio_b64 = await fileToBase64(audioFile)
        audio_mime = audioFile.type || 'audio/wav'
      }
      const res = await runChain({
        audio_b64,
        audio_mime,
        text_fallback: textFallback,
        word_limit: Number(wordLimit),
      })
      setResult(res)
      onHistoryRefresh?.()
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-5">
      <section className="studio workflow">
        <aside className="setup">
          <h2>Pipeline stages</h2>
          <ol>
            {[
              [AudioLines, audioFile ? 'Transcribe audio' : 'Read script', audioFile ? audioFile.name : 'Text input'],
              [FileText, 'Summarise', wordLimit + ' words (?10%)'],
              [Image, 'Create image', 'Concept artwork'],
              [Video, 'Generate video', 'Final clip']
            ].map(([Icon,title,info],i)=>(
              <li key={i}><b><Icon size={21}/></b><div><strong>{title}</strong><small>{info}</small></div></li>
            ))}
          </ol>
        </aside>
        <div className="controls">
          <div className="editor">
            <div className="row-head">
              <label htmlFor="script"><SquarePen size={19}/>Source script</label>
              <label className="minor upload"><Upload size={15}/>Upload audio
                <input type="file" className="sr-only" accept="audio/*" onChange={e=>{setAudioFile(e.target.files[0] || null);e.target.value=''}}/>
              </label>
            </div>
            {audioFile ? <div className="sound">
              <AudioLines/><span>{audioFile.name}</span>
              <button aria-label="Remove audio" onClick={()=>setAudioFile(null)}><X size={18}/></button>
            </div> : <textarea id="script" placeholder="Write a script or upload audio" value={textFallback} onChange={e=>setTextFallback(e.target.value)}/>}
          </div>
          <label className="limit">Summary length <strong>{wordLimit} words</strong>
            <input type="range" min={25} max={500} step={5} value={wordLimit} onChange={e=>setWordLimit(Number(e.target.value))}/>
          </label>
          <div className="actions">
            {error && <p role="alert">{error}</p>}
            <button className="run" disabled={loading || (!audioFile && !textFallback.trim())} onClick={handleRun}>
              {loading ? <Loader2 className="animate-spin" size={18}/> : <Play size={17}/>}
              {loading ? 'Running pipeline...' : 'Run pipeline'}
            </button>
          </div>
        </div>
      </section>

      {result && (
        <div className="space-y-4">
          <div className="flex items-center justify-between text-xs text-slate-300 bg-slate-900/80 border border-slate-800 rounded-lg px-4 py-2.5">
            <span>Pipeline ID: <span className="font-mono text-indigo-300">{result.chain_id}</span></span>
            <span>
              Total Latency: <strong className="text-white">{result.total_latency_ms} ms</strong> · Total Cost:{' '}
              <strong className="text-emerald-400">${result.total_cost_usd.toFixed(5)}</strong>
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {result.steps.map((s) => (
              <div key={s.step} className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3">
                <h3 className="text-sm font-semibold text-indigo-300">{s.step}</h3>
                <MetricsBar
                  metrics={s.metrics}
                  wordCount={s.word_count}
                  providerUsed={s.provider_used}
                  modelUsed={s.model_used}
                  fallbackTriggered={s.fallback_triggered}
                  fallbackReason={s.fallback_reason}
                />
                {s.output_text && (
                  <p className="text-sm text-slate-200 whitespace-pre-wrap bg-slate-950/60 p-3 rounded-lg border border-slate-800">
                    {s.output_text}
                  </p>
                )}
                {s.media_url && s.media_mime?.startsWith('image/') && (
                  <img src={s.media_url} alt={s.step} className="w-full rounded-lg border border-slate-800" />
                )}
                {s.media_url && s.media_mime?.startsWith('video/') && (
                  <video controls src={s.media_url} className="w-full rounded-lg border border-slate-800" />
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
