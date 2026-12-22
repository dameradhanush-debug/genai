export async function fetchProviders() {
  const res = await fetch('/api/providers')
  if (!res.ok) throw new Error('Failed to load providers')
  return res.json()
}

export async function fetchModels(provider, task) {
  const params = new URLSearchParams()
  if (provider) params.set('provider', provider)
  if (task) params.set('task', task)
  const res = await fetch(`/api/models?${params.toString()}`)
  if (!res.ok) throw new Error('Failed to load models')
  return res.json()
}

export async function executeTask(payload) {
  const res = await fetch('/api/execute', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error(`Execution failed (${res.status})`)
  return res.json()
}

export async function streamTask(payload, onEvent) {
  const res = await fetch('/api/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error(`Stream failed (${res.status})`)
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split('\n\n')
    buffer = parts.pop() || ''
    for (const part of parts) {
      const line = part.trim()
      if (!line.startsWith('data: ')) continue
      try {
        onEvent(JSON.parse(line.slice(6)))
      } catch {
        // ignore malformed chunk
      }
    }
  }
}

export async function compareModels(payload) {
  const res = await fetch('/api/compare', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error(`Compare failed (${res.status})`)
  return res.json()
}

export async function summariseText(payload) {
  const res = await fetch('/api/summarise', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error(`Summarise failed (${res.status})`)
  return res.json()
}

export async function runChain(payload) {
  const res = await fetch('/api/chain', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error(`Chain failed (${res.status})`)
  return res.json()
}

export async function fetchHistory() {
  const res = await fetch('/api/history?limit=60')
  if (!res.ok) throw new Error('Failed to load history')
  return res.json()
}

export async function clearHistory() {
  const res = await fetch('/api/history', { method: 'DELETE' })
  if (!res.ok) throw new Error('Failed to clear history')
  return res.json()
}

export function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      const result = String(reader.result || '')
      const idx = result.indexOf(',')
      resolve(idx >= 0 ? result.slice(idx + 1) : result)
    }
    reader.onerror = reject
    reader.readAsDataURL(file)
  })
}
