import React, { useEffect, useState } from 'react'
import {
  Columns3,
  GitBranch,
  History,
  Loader2,
  ShieldAlert,
  Upload,
  ArrowUpRight, Settings2, LayoutGrid, SlidersHorizontal, X, WandSparkles, SquarePen, Trash2, Scissors, Boxes, PanelTop, Cpu,
} from 'lucide-react'
import {
  executeTask,
  fetchHistory,
  fetchModels,
  fetchProviders,
  fileToBase64,
  streamTask,
} from './api'
import ChainView from './components/ChainView'
import CompareView from './components/CompareView'
import HistoryView from './components/HistoryView'
import MetricsBar from './components/MetricsBar'
import ProviderDrawer from './components/ProviderDrawer'
import SummariseWidget from './components/SummariseWidget'

import Modes, { MODALITIES } from './components/Modes'

const TASKS_BY_MODALITY = {
  text: [
    { id: 'chat', label: 'Chat' },
    { id: 'qa', label: 'Question Answering' },
    { id: 'translation', label: 'Translation' },
    { id: 'code', label: 'Code Help' },
    { id: 'summarise', label: 'Summarise (±10%)' },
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
    { id: 'video_summarise', label: 'Summarise Uploaded Clip' },
  ],
}

export default function App() {
  const drawer = React.useRef(null)
  const [advanced, setAdvanced] = useState(false)
  const [summaryOpen, setSummaryOpen] = useState(false)
  const [activeTab, setActiveTab] = useState('studio') // studio | compare | chain | history
  const [providers, setProviders] = useState([])
  const [history, setHistory] = useState([])

  // Studio controls
  const [modality, setModality] = useState('text')
  const [task, setTask] = useState('chat')
  const [provider, setProvider] = useState('groq')
  const [models, setModels] = useState([])
  const [model, setModel] = useState('')
  const [prompt, setPrompt] = useState('')
  const [targetLanguage, setTargetLanguage] = useState('Spanish')
  const [wordLimit, setWordLimit] = useState(100)
  const [useStreaming, setUseStreaming] = useState(false)
  const [simulateFailure, setSimulateFailure] = useState('')
  const [uploadedFile, setUploadedFile] = useState(null)

  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')

  const refreshHistory = async () => {
    try {
      const h = await fetchHistory()
      setHistory(h)
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    fetchProviders().then(setProviders).catch(() => {})
    refreshHistory()
  }, [])

  const supportingProviders = providers.filter((p) => p.tasks.includes(task))

  useEffect(() => {
    if (
      provider !== 'auto:fastest' &&
      provider !== 'auto:cheapest' &&
      supportingProviders.length > 0 &&
      !supportingProviders.some((p) => p.id === provider)
    ) {
      setProvider(supportingProviders[0].id)
    }
  }, [task, providers])

  useEffect(() => {
    let cancelled = false
    async function loadModels() {
      if (provider === 'auto:fastest' || provider === 'auto:cheapest') {
        setModels([])
        setModel('auto')
        return
      }
      const list = await fetchModels(provider, task)
      if (cancelled) return
      setModels(list)
      setModel(list[0]?.id || '')
    }
    loadModels().catch(() => { if (!cancelled) { setModels([]); setModel("") } })
    return () => {
      cancelled = true
    }
  }, [provider, task])

  const handleModalityChange = (m) => {
    setModality(m)
    setTask(TASKS_BY_MODALITY[m][0].id)
    setUploadedFile(null)
    setResult(null)
    setError('')
  }

  const needsFileUpload =
    task === 'stt' || task === 'image_understanding' || task === 'video_summarise'

  const handleRun = async () => {
    setLoading(true)
    setError('')
    try {
      let media_b64 = null
      let media_mime = null
      let media_filename = null
      if (needsFileUpload && uploadedFile) {
        media_b64 = await fileToBase64(uploadedFile)
        media_mime = uploadedFile.type || 'application/octet-stream'
        media_filename = uploadedFile.name
      }

      const payload = {
        modality,
        task,
        provider,
        model: model && model !== 'auto' ? model : null,
        prompt,
        target_language: task === 'translation' ? targetLanguage : null,
        word_limit: Number(wordLimit),
        media_b64,
        media_mime,
        media_filename,
        simulate_failure: simulateFailure || null,
      }

      if (modality === 'text' && useStreaming && task !== 'summarise') {
        let acc = ''
        let meta = {}
        setResult({
          output_text: '',
          provider_used: provider,
          model_used: model || 'auto',
          metrics: { latency_ms: 0, usage_units: 0, unit_type: 'tokens', estimated_cost_usd: 0 },
        })
        await streamTask(payload, (evt) => {
          if (evt.type === 'meta') {
            meta = evt
            setResult((prev) => ({ ...prev, ...evt }))
          } else if (evt.type === 'delta') {
            acc += evt.text
            setResult((prev) => ({ ...prev, output_text: acc }))
          } else if (evt.type === 'done') {
            setResult((prev) => ({
              ...prev,
              ...meta,
              output_text: evt.output_text || acc,
              word_count: evt.word_count,
              metrics: evt.metrics,
            }))
          }
        })
      } else {
        const res = await executeTask(payload)
        setResult(res)
      }
      refreshHistory()
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  const pages = [
    ['studio', 'Studio', WandSparkles, 'Generation Studio', 'Create text, audio, images and video with AI.'],
    ['compare', 'Compare', Columns3, 'Compare Models', 'Run one prompt across multiple models.'],
    ['chain', 'Pipeline', GitBranch, 'Pipeline', 'Connect model outputs across tasks.'],
    ['history', 'History', History, 'Run History', 'Review previous generations and usage.'],
  ]
  const page = pages.find(([id]) => id === activeTab)
  const canRun = !loading && (needsFileUpload ? uploadedFile : prompt.trim())

  return (
    <>
      <header className="mast">
        <div className="wrap">
          <button className="brand" aria-label="PolyGen home" onClick={() => setActiveTab('studio')}>
            <svg width="35" height="35" viewBox="0 0 40 40" aria-hidden="true">
              {Array.from({length: 12}, (_, i) => (
                <rect key={i} x="17.9" y="0.5" width="4.2" height="13" rx="2.1"
                  fill={i % 3 === 0 ? '#ffba80' : '#ff733c'} transform={`rotate(${i * 30} 20 20)`}/>
              ))}
            </svg>
            PolyGen
          </button>
          <nav aria-label="Main navigation">
            {pages.map(([id, label, Icon]) => (
              <button key={id} aria-current={activeTab === id ? 'page' : undefined} onClick={() => setActiveTab(id)}>
                <Icon size={17}/>{label}
              </button>
            ))}
          </nav>
          <button className="providers" onClick={() => drawer.current.showModal()}><LayoutGrid size={16}/>Providers</button>
        </div>
      </header>
      <dialog ref={drawer} aria-label="Providers" onClick={e => {if(e.target === drawer.current) drawer.current.close()}}>
        <div>
          <button className="close" aria-label="Close providers" onClick={() => drawer.current.close()}><X size={18}/></button>
          <ProviderDrawer providers={providers} selectedProvider={provider} onSelectProvider={pid => {
            const chosen = providers.find(p => p.id === pid)
            if (!chosen.tasks.includes(task)) {
              const mode = MODALITIES.find(m => TASKS_BY_MODALITY[m.id].some(t => chosen.tasks.includes(t.id)))
              if (!mode) return
              handleModalityChange(mode.id)
              setTask(TASKS_BY_MODALITY[mode.id].find(t => chosen.tasks.includes(t.id)).id)
            }
            setProvider(pid)
            setActiveTab('studio')
            drawer.current.close()
          }}/>
          {!providers.length && <p className="p-4 text-sm">Provider list unavailable. Check the API connection.</p>}
        </div>
      </dialog>
      <main className="wrap">
        <section className="banner">
          <h1>{page[3]}</h1>
          <p>{page[4]}</p>
        </section>
        <div className="space-y-5">
          {activeTab === 'studio' && (
            <>
              <section className="studio">
                <Modes modality={modality} loading={loading} onChange={handleModalityChange}/>
                <aside className="setup">
                <h2><Settings2 size={19}/>Configuration</h2>
                <div className="fields">
                  <div>
                    <label htmlFor="task">Task</label>
                    <PanelTop/>
                    <select id="task" value={task} disabled={loading} onChange={e => {setTask(e.target.value); setUploadedFile(null); setResult(null); setError('')}}>
                      {TASKS_BY_MODALITY[modality].map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div><label htmlFor="provider">Provider</label><Boxes/>
                    <select id="provider"
                      value={provider}
                      onChange={(e) => setProvider(e.target.value)}
                      className="w-full rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-sm text-slate-100"
                    >
                      {!supportingProviders.length && !provider.startsWith("auto:") && <option value={provider}>{provider === "groq" ? "Groq" : provider}</option>}
                      <option value="auto:fastest">Auto Router — Fastest</option>
                      <option value="auto:cheapest">Auto Router — Cheapest</option>
                      {supportingProviders.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div><label htmlFor="model">Model</label><Cpu/>
                    <select id="model"
                      value={model}
                      onChange={(e) => setModel(e.target.value)}
                      disabled={provider.startsWith('auto:')}
                      className="w-full rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-sm text-slate-100 disabled:opacity-50"
                    >
                      {provider.startsWith('auto:') ? (
                        <option value="auto">Automatically selected by router</option>
                      ) : (
                        !models.length ? <option value="">Default model</option> : models.map((m) => (
                          <option key={m.id} value={m.id}>
                            {m.id}
                          </option>
                        ))
                      )}
                    </select>
                  </div>
                </div>

                {/* Extra Task Options */}
                <div className="extras flex flex-wrap items-center gap-4 text-xs">
                  {task === 'translation' && (
                    <div className="flex items-center gap-2">
                      <span className="text-slate-400">Target Language:</span>
                      <input
                        type="text"
                        value={targetLanguage}
                        onChange={(e) => setTargetLanguage(e.target.value)}
                        className="rounded-md bg-slate-950 border border-slate-700 px-2.5 py-1 text-slate-100 w-36"
                      />
                    </div>
                  )}

                  {task === 'summarise' && (
                    <div className="flex items-center gap-2">
                      <span className="text-slate-400">Word Limit ({wordLimit}w ±10%):</span>
                      <input
                        type="range"
                        min={25}
                        max={500}
                        step={5}
                        value={wordLimit}
                        onChange={(e) => setWordLimit(Number(e.target.value))}
                        className="accent-indigo-500"
                      />
                    </div>
                  )}

                  {advanced && (<div className="flex items-center gap-2 ">
                    <ShieldAlert className="h-3.5 w-3.5 text-amber-400" />
                    <span className="text-slate-400">Test Fallback:</span>
                    <select
                      value={simulateFailure}
                      onChange={(e) => setSimulateFailure(e.target.value)}
                      className="rounded-md bg-slate-950 border border-slate-700 px-2 py-1 text-xs text-slate-200"
                    >
                      <option value="">Off (Normal)</option>
                      <option value="rate_limit">Simulate 429 Rate Limit</option>
                      <option value="timeout">Simulate Timeout</option>
                      <option value="missing_key">Simulate Missing Key</option>
                    </select>
                  </div>)}
                </div>

                </aside>
                <div className="controls">
                {/* File Upload for Audio / Vision / Video Summarise */}
                {needsFileUpload && (
                  <label className="flex items-center justify-center gap-2 rounded-lg border border-dashed border-slate-700 bg-slate-950/70 p-4 text-xs text-slate-300 hover:border-indigo-500 cursor-pointer">
                    <Upload className="h-4 w-4 text-indigo-400" />
                    <span>
                      {uploadedFile
                        ? `Uploaded: ${uploadedFile.name} (${Math.round(uploadedFile.size / 1024)} KB)`
                        : `Upload ${
                            task === 'stt'
                              ? 'Audio file (WAV, MP3, WebM)'
                              : task === 'image_understanding'
                              ? 'Image file (PNG, JPG, WebP)'
                              : 'Video clip (MP4, WebM)'
                          }`}
                    </span>
                    <input
                      type="file"
                      accept={
                        task === 'stt'
                          ? 'audio/*'
                          : task === 'image_understanding'
                          ? 'image/*'
                          : 'video/*'
                      }
                      className="hidden"
                      onChange={(e) => setUploadedFile(e.target.files?.[0] || null)}
                    />
                  </label>
                )}

                {/* Prompt Input + Default Input Summarise */}
                <div className="editor">
                  <div className="editor-title">
                    <label htmlFor="prompt"><SquarePen size={19}/>Prompt</label>
                    <span>{prompt.length} characters</span>
                  </div>
                  <textarea id="prompt" onKeyDown={e => {if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && canRun) handleRun()}}
                    rows={4}
                    value={prompt}
                    onChange={(e) => setPrompt(e.target.value)}
                    placeholder={
                      task === 'tts'
                        ? 'Enter text to convert into natural speech...'
                        : task === 'image_generation'
                        ? 'Describe the image you want to generate...'
                        : task === 'video_generation'
                        ? 'Describe the video scene and camera motion...'
                        : 'What would you like to create?'
                    }
                    className="w-full rounded-lg bg-slate-950 border border-slate-700 p-3 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
                  />

                  <div className="toolbar">
                    <button aria-expanded={summaryOpen} onClick={() => setSummaryOpen(!summaryOpen)}><Scissors size={15}/>Summarise</button>
                    <button title="Clear prompt" aria-label="Clear prompt" disabled={!prompt} onClick={() => setPrompt('')}><Trash2 size={15}/>Clear</button>
                  </div>
                </div>
                {summaryOpen && <SummariseWidget text={prompt} label="Summarise Input" compact />}
                <div className="actions">
                  {modality === 'text' && task !== 'summarise' && (
                    <label className="inline-flex items-center gap-2 text-slate-300 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={useStreaming}
                        onChange={(e) => setUseStreaming(e.target.checked)}
                        className="accent-indigo-500 rounded"
                      />
                      Stream response
                    </label>
                  )}

                  
                  <button className="advanced" aria-expanded={advanced} onClick={() => setAdvanced(!advanced)}><SlidersHorizontal size={16}/>Advanced</button>
                  <button className="run" onClick={handleRun} disabled={!canRun} title="Ctrl / Cmd + Enter">
                    {loading ? <Loader2 className="animate-spin" size={18}/> : <ArrowUpRight size={19}/>}
                    {loading ? 'Running...' : 'Generate'}
                  </button>
                </div>
                {error && <div role="alert" className="text-sm text-rose-400">{error}</div>}
                </div>
              </section>

              {/* Output Panel + Output Summarise */}
              {result && (
                <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
                  <MetricsBar
                    metrics={result.metrics}
                    wordCount={result.word_count}
                    providerUsed={result.provider_used}
                    modelUsed={result.model_used}
                    fallbackTriggered={result.fallback_triggered}
                    fallbackReason={result.fallback_reason}
                    routingNote={result.routing_note}
                  />

                  {result.media_url && result.media_mime?.startsWith('audio/') && (
                    <audio controls src={result.media_url} className="w-full" />
                  )}
                  {result.media_url && result.media_mime?.startsWith('image/') && (
                    <img
                      src={result.media_url}
                      alt="Generated output"
                      className="max-h-[460px] rounded-lg border border-slate-800"
                    />
                  )}
                  {result.media_url && result.media_mime?.startsWith('video/') && (
                    <video
                      controls
                      src={result.media_url}
                      className="max-h-[460px] w-full rounded-lg border border-slate-800"
                    />
                  )}

                  {result.output_text && (
                    <div className="rounded-lg bg-slate-950/80 border border-slate-800 p-4 text-sm text-slate-100 whitespace-pre-wrap leading-relaxed">
                      {result.output_text}
                    </div>
                  )}

                  {result.output_text && (
                    <SummariseWidget text={result.output_text} label="Summarise Output" />
                  )}
                </div>
              )}
            </>
          )}

          {activeTab === 'compare' && (
            <CompareView providers={providers} onHistoryRefresh={refreshHistory} />
          )}

          {activeTab === 'chain' && <ChainView onHistoryRefresh={refreshHistory} />}

          {activeTab === 'history' && (
            <HistoryView onStart={() => setActiveTab("studio")} items={history} onRefresh={refreshHistory} />
          )}
        </div>
      </main>
    </>
  )
}
