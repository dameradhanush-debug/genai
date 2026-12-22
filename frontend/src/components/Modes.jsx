import React from 'react'
import { MessageSquare, AudioLines, Image as ImageIcon, Video } from 'lucide-react'

export const MODALITIES = [
  { id: 'text', label: 'Text', icon: MessageSquare },
  { id: 'audio', label: 'Audio', icon: AudioLines },
  { id: 'image', label: 'Image', icon: ImageIcon },
  { id: 'video', label: 'Video', icon: Video },
]

export default function Modes({ modality, loading, onChange }) {
  return (
    <div className="modes">
    {MODALITIES.map(({id,label,icon:Icon}) => (
      <button key={id} disabled={loading} aria-pressed={modality === id} onClick={() => onChange(id)}>
        <Icon size={23}/>{label}
        <svg className="pattern" viewBox="0 0 120 90" aria-hidden="true">
          {Array.from({length: 17}, (_, i) => {
            if (id === 'text') return <path key={i} d={`M 0 ${106-i*3} Q 60 ${86-i*6} 85 ${102-i*5} T 140 ${48-i*4}`}/>
            if (id === 'audio') {
              const height = 11 + 55 * Math.sin(i * .36) ** 2
              return <path key={i} strokeWidth="4" strokeLinecap="round" d={`M ${15+i*7} ${45-height/2} v ${height}`}/>
            }
            if (id === 'image') return <circle key={i} cx="88" cy="72" r={9+i*4}/>
            return <rect key={i} x={24+i*5} y={23-i*2} width="54" height="76" rx="9" transform="rotate(28 75 45)"/>
          })}
        </svg>
      </button>
    ))}
  </div>
  )
}
