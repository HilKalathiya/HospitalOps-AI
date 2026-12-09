import { FormEvent, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Bot, ChevronDown, CircleCheck, CircleX, FileText, Send, User, Wrench } from 'lucide-react'
import { agentApi } from '../api/agents'
import type { AgentRunResponse } from '../types/agents'
import { Badge, Button, Card, PageHeader } from '../ui/primitives'
import { fmt } from '../lib/format'
import { cn } from '../lib/utils'
import { useAsync } from '../lib/useAsync'

const AGENT_ID = 'hospital_operations_analyst'

const SUGGESTIONS = [
  'How full is the ICU right now, and will it run out of beds this week?',
  'Which department is under the most pressure today?',
  'What happens if emergency admissions rise 30% for two weeks?',
  'What does our policy say about opening surge beds?',
]

type Turn = { id: string; role: 'user'; text: string } | { id: string; role: 'agent'; run?: AgentRunResponse; error?: string; pending?: boolean }

/** Minimal, safe renderer: paragraphs, bullet lists and **bold**. No HTML injection. */
export function RichText({ text }: { text: string }) {
  const blocks = text.split(/\n{2,}/)
  const inline = (s: string) =>
    s.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
      part.startsWith('**') && part.endsWith('**') ? <strong key={i} className="font-semibold text-fg">{part.slice(2, -2)}</strong> : <span key={i}>{part}</span>,
    )
  return (
    <div className="space-y-3 text-[14px] leading-relaxed text-fg-2">
      {blocks.map((b, i) => {
        // Group consecutive bullet lines into lists; other lines become paragraphs.
        const groups: { list: boolean; lines: string[] }[] = []
        for (const line of b.split('\n')) {
          const isBullet = /^\s*[-*•]\s+/.test(line)
          const last = groups[groups.length - 1]
          if (last && last.list === isBullet) last.lines.push(line)
          else groups.push({ list: isBullet, lines: [line] })
        }
        return (
          <div key={i} className="space-y-1.5">
            {groups.map((g, j) =>
              g.list ? (
                <ul key={j} className="space-y-1">
                  {g.lines.map((l, k) => (
                    <li key={k} className="flex gap-2"><span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-brand" /><span>{inline(l.replace(/^\s*[-*•]\s+/, ''))}</span></li>
                  ))}
                </ul>
              ) : (
                <p key={j} className="whitespace-pre-line">{inline(g.lines.join('\n'))}</p>
              ),
            )}
          </div>
        )
      })}
    </div>
  )
}

function Trace({ run }: { run: AgentRunResponse }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="mt-4 rounded-lg border border-line bg-surface-2/60">
      <button onClick={() => setOpen((o) => !o)} className="flex w-full items-center justify-between px-3 py-2 text-[12.5px] text-fg-3 hover:text-fg-2">
        <span className="flex items-center gap-2">
          <Wrench className="h-3.5 w-3.5" />
          {run.tool_trace.length} tool call{run.tool_trace.length === 1 ? '' : 's'} · {fmt.dec(run.execution.duration_ms / 1000, 2)} s · {run.execution.provider}/{run.execution.model}
        </span>
        <ChevronDown className={cn('h-4 w-4 transition', open && 'rotate-180')} />
      </button>
      {open && (
        <div className="space-y-2 border-t border-line px-3 py-3">
          {run.task_plan && <p className="text-[12.5px] text-fg-3"><span className="text-fg-2">Plan:</span> {run.task_plan.reasoning_summary}</p>}
          {run.tool_trace.map((t) => (
            <div key={t.step_index} className="rounded-md border border-line bg-surface px-3 py-2">
              <div className="flex items-center justify-between gap-2 text-[12.5px]">
                <span className="flex items-center gap-2 font-medium text-fg">
                  {t.status === 'SUCCESS' ? <CircleCheck className="h-3.5 w-3.5 text-risk-low" /> : <CircleX className="h-3.5 w-3.5 text-risk-critical" />}
                  {t.tool_name}
                </span>
                <span className="num text-fg-3">{fmt.int(t.duration_ms)} ms</span>
              </div>
              {t.reason && <p className="mt-1 text-[12px] text-fg-3">{t.reason}</p>}
              {(t.error_message || t.output_summary) && (
                <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap rounded bg-canvas/60 p-2 text-[11.5px] text-fg-3">{t.error_message || t.output_summary}</pre>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function AgentTurn({ turn }: { turn: Extract<Turn, { role: 'agent' }> }) {
  return (
    <div className="flex gap-3">
      <div className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-brand/15 text-brand"><Bot className="h-4 w-4" /></div>
      <div className="min-w-0 flex-1">
        {turn.pending ? (
          <div className="flex items-center gap-2 pt-1.5 text-[13px] text-fg-3">
            <span className="flex gap-1">{[0, 1, 2].map((i) => <span key={i} className="h-1.5 w-1.5 animate-pulse rounded-full bg-brand" style={{ animationDelay: `${i * 150}ms` }} />)}</span>
            Checking live data…
          </div>
        ) : turn.error ? (
          <p className="text-[14px] text-risk-critical">{turn.error}</p>
        ) : turn.run ? (
          <>
            <RichText text={turn.run.final_answer} />
            {turn.run.sources.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-1.5">
                {turn.run.sources.map((s) => (
                  <span key={s.citation_id} title={s.excerpt} className="inline-flex items-center gap-1 rounded-md border border-line bg-surface-2 px-2 py-0.5 text-[11.5px] text-fg-2">
                    <FileText className="h-3 w-3" /> {s.citation_marker} {s.document_title}
                  </span>
                ))}
              </div>
            )}
            {turn.run.requires_human_review && <Badge tone="moderate" className="mt-3">Needs human review before acting</Badge>}
            <Trace run={turn.run} />
          </>
        ) : null}
      </div>
    </div>
  )
}

export default function Copilot() {
  const [params, setParams] = useSearchParams()
  const [turns, setTurns] = useState<Turn[]>([])
  const [input, setInput] = useState('')
  const [sessionId, setSessionId] = useState<string | null>(null)
  const busy = turns.some((t) => t.role === 'agent' && t.pending)
  const endRef = useRef<HTMLDivElement>(null)

  async function ask(question: string) {
    const q = question.trim()
    if (!q || busy) return
    const id = Math.random().toString(36).slice(2)
    setTurns((t) => [...t, { id: `u${id}`, role: 'user', text: q }, { id: `a${id}`, role: 'agent', pending: true }])
    setInput('')
    try {
      const run = await agentApi.executeAgent({ agent_id: AGENT_ID, task: q, session_id: sessionId })
      if (run.session_id) setSessionId(run.session_id)
      setTurns((t) => t.map((x) => (x.id === `a${id}` ? { id: x.id, role: 'agent', run } : x)))
    } catch (e) {
      setTurns((t) => t.map((x) => (x.id === `a${id}` ? { id: x.id, role: 'agent', error: e instanceof Error ? e.message : String(e) } : x)))
    }
  }

  useEffect(() => {
    const q = params.get('q')
    if (q) {
      setParams({}, { replace: true })
      void ask(q)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [turns])

  const engine = useAsync(() => agentApi.getAgentHealth(), [])
  const engineLabel = engine.data
    ? engine.data.provider_name === 'mock'
      ? 'Rule-based planner (no LLM key set)'
      : `${engine.data.provider_name} · ${engine.data.model_name}${engine.data.provider_healthy ? '' : ' (unreachable)'}`
    : null

  function submit(e: FormEvent) {
    e.preventDefault()
    void ask(input)
  }

  return (
    <div className="flex h-[calc(100vh-7.5rem)] flex-col">
      <PageHeader
        title="Operations copilot"
        description="Ask about beds, forecasts, scenarios or policy. Every answer shows which tools ran and what data they returned. Advisory only: nothing is changed in the hospital."
        actions={
          <div className="flex items-center gap-2">
            {engineLabel && <Badge tone={engine.data?.provider_name === 'mock' ? 'neutral' : 'violet'} className="hidden sm:inline-flex">Engine: {engineLabel}</Badge>}
            {turns.length > 0 && <Button size="sm" variant="ghost" onClick={() => { setTurns([]); setSessionId(null) }}>New conversation</Button>}
          </div>
        }
      />
      <Card className="flex min-h-0 flex-1 flex-col">
        <div className="min-h-0 flex-1 space-y-6 overflow-y-auto p-5">
          {turns.length === 0 ? (
            <div className="mx-auto max-w-2xl pt-8 text-center">
              <div className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-brand/15 text-brand"><Bot className="h-6 w-6" /></div>
              <h2 className="mt-4 text-[18px] font-semibold">What do you need to know?</h2>
              <div className="mt-6 grid gap-2 sm:grid-cols-2">
                {SUGGESTIONS.map((s) => (
                  <button key={s} onClick={() => ask(s)} className="rounded-xl border border-line bg-surface-2 px-4 py-3 text-left text-[13.5px] text-fg-2 transition hover:border-line-strong hover:text-fg">{s}</button>
                ))}
              </div>
            </div>
          ) : (
            turns.map((t) =>
              t.role === 'user' ? (
                <div key={t.id} className="flex gap-3">
                  <div className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-surface-3 text-fg-2"><User className="h-4 w-4" /></div>
                  <p className="pt-1 text-[14px] font-medium text-fg">{t.text}</p>
                </div>
              ) : (
                <AgentTurn key={t.id} turn={t} />
              ),
            )
          )}
          <div ref={endRef} />
        </div>
        <form onSubmit={submit} className="flex gap-2 border-t border-line p-3">
          <input className="input flex-1" placeholder="Ask about capacity, forecasts, scenarios or policy…" value={input} onChange={(e) => setInput(e.target.value)} maxLength={2000} />
          <Button type="submit" variant="primary" loading={busy} disabled={!input.trim()} icon={<Send className="h-4 w-4" />}>Ask</Button>
        </form>
      </Card>
    </div>
  )
}
