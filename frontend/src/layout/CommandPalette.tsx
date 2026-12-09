import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bot, CornerDownLeft } from 'lucide-react'
import { NAV } from './nav'
import { cn } from '../lib/utils'

export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [q, setQ] = useState('')
  const [idx, setIdx] = useState(0)
  const navigate = useNavigate()
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (open) {
      setQ('')
      setIdx(0)
      setTimeout(() => inputRef.current?.focus(), 10)
    }
  }, [open])

  const items = useMemo(() => {
    const all = NAV.flatMap((g) => g.items.map((i) => ({ ...i, group: g.label })))
    const query = q.trim().toLowerCase()
    const pages = query
      ? all.filter((i) => `${i.label} ${i.keywords ?? ''} ${i.group}`.toLowerCase().includes(query))
      : all
    const ask = query ? [{ kind: 'ask' as const, label: `Ask the copilot: “${q.trim()}”` }] : []
    return [...pages.map((p) => ({ kind: 'page' as const, ...p })), ...ask]
  }, [q])

  if (!open) return null

  const run = (i: number) => {
    const item = items[i]
    if (!item) return
    if (item.kind === 'page') navigate(item.to)
    else navigate(`/copilot?q=${encodeURIComponent(q.trim())}`)
    onClose()
  }

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 px-4 pt-[12vh] backdrop-blur-sm" onClick={onClose}>
      <div className="card w-full max-w-xl overflow-hidden animate-fade-up" onClick={(e) => e.stopPropagation()}>
        <input
          ref={inputRef}
          value={q}
          onChange={(e) => {
            setQ(e.target.value)
            setIdx(0)
          }}
          onKeyDown={(e) => {
            if (e.key === 'Escape') onClose()
            if (e.key === 'ArrowDown') setIdx((i) => Math.min(items.length - 1, i + 1))
            if (e.key === 'ArrowUp') setIdx((i) => Math.max(0, i - 1))
            if (e.key === 'Enter') run(idx)
          }}
          placeholder="Go to a page, or type a question…"
          className="h-14 w-full border-b border-line bg-transparent px-5 text-[15px] outline-none placeholder:text-fg-3"
        />
        <ul className="max-h-[50vh] overflow-y-auto p-2">
          {items.map((item, i) => (
            <li key={item.kind === 'page' ? item.to : 'ask'}>
              <button
                onMouseEnter={() => setIdx(i)}
                onClick={() => run(i)}
                className={cn(
                  'flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-[14px]',
                  i === idx ? 'bg-surface-3 text-fg' : 'text-fg-2',
                )}
              >
                {item.kind === 'page' ? <item.icon className="h-4 w-4 text-fg-3" /> : <Bot className="h-4 w-4 text-brand" />}
                <span className="flex-1">{item.label}</span>
                {item.kind === 'page' && <span className="text-[11px] text-fg-3">{item.group}</span>}
                {i === idx && <CornerDownLeft className="h-3.5 w-3.5 text-fg-3" />}
              </button>
            </li>
          ))}
          {!items.length && <li className="px-3 py-6 text-center text-sm text-fg-3">No matches</li>}
        </ul>
      </div>
    </div>
  )
}
