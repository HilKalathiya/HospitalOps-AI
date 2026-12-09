import { FormEvent, useRef, useState } from 'react'
import { BookOpen, FileText, Search, ShieldAlert, Upload } from 'lucide-react'
import { knowledgeApi, type DocumentCategory, type KnowledgeAnswerResponse } from '../api/knowledge'
import { useAsync } from '../lib/useAsync'
import { fmt } from '../lib/format'
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Field, PageHeader, Skeleton } from '../ui/primitives'
import { cn } from '../lib/utils'

const CATEGORIES: DocumentCategory[] = ['POLICY', 'SOP', 'CLINICAL_PROTOCOL', 'EQUIPMENT_MANUAL', 'INFECTION_CONTROL', 'ADMINISTRATIVE', 'CAPACITY_PLANNING', 'GENERAL_REFERENCE']

const STATUS_TONE: Record<string, 'low' | 'moderate' | 'critical' | 'neutral'> = {
  ANSWERED: 'low',
  PARTIAL_ANSWER: 'moderate',
  INSUFFICIENT_EVIDENCE: 'moderate',
  CONFLICTING_EVIDENCE: 'critical',
  OUT_OF_SCOPE: 'neutral',
  GENERATION_UNAVAILABLE: 'critical',
  FAILED: 'critical',
}

function Answer({ a }: { a: KnowledgeAnswerResponse }) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={STATUS_TONE[a.status] ?? 'neutral'}>{fmt.title(a.status)}</Badge>
        <Badge>{a.metadata.provider_name}/{a.metadata.model_name}</Badge>
        <Badge>{a.metadata.retrieval_summary.selected_chunks_count} passages · {fmt.int(a.metadata.total_duration_ms)} ms</Badge>
        {a.metadata.citations_verified && <Badge tone="low">Citations verified</Badge>}
      </div>
      <p className="whitespace-pre-line text-[14.5px] leading-relaxed text-fg">{a.answer}</p>
      {a.is_clinical_query && a.clinical_disclaimer && (
        <p className="flex gap-2 rounded-lg border border-risk-moderate/30 bg-risk-moderate/10 p-3 text-[12.5px] text-risk-moderate">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" /> {a.clinical_disclaimer}
        </p>
      )}
      {a.citations.length > 0 && (
        <div>
          <div className="label mb-2">Sources</div>
          <div className="space-y-2">
            {a.citations.map((c) => (
              <div key={c.citation_id} className="rounded-lg border border-line bg-surface-2 p-3">
                <div className="flex items-center justify-between gap-2 text-[12.5px]">
                  <span className="font-medium text-fg">{c.citation_marker} {c.document_title}{c.section_title ? ` · ${c.section_title}` : ''}</span>
                  <span className="num text-fg-3">match {fmt.dec(c.similarity_score * 100, 0)}%</span>
                </div>
                <p className="mt-1 line-clamp-3 text-[12.5px] text-fg-3">{c.excerpt}</p>
              </div>
            ))}
          </div>
        </div>
      )}
      {a.limitations.length > 0 && <p className="text-[12px] text-fg-3">{a.limitations.join(' ')}</p>}
    </div>
  )
}

function UploadCard({ onDone }: { onDone: () => void }) {
  const fileRef = useRef<HTMLInputElement>(null)
  const [category, setCategory] = useState<DocumentCategory>('SOP')
  const [title, setTitle] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string }>()

  async function upload(e: FormEvent) {
    e.preventDefault()
    const file = fileRef.current?.files?.[0]
    if (!file) return
    setBusy(true)
    setMsg(undefined)
    const fd = new FormData()
    fd.append('file', file)
    fd.append('category', category)
    fd.append('access_level', 'INTERNAL')
    if (title.trim()) fd.append('title', title.trim())
    try {
      const r = await knowledgeApi.uploadDocument(fd)
      setMsg({ ok: true, text: `${r.message ?? 'Uploaded'}` })
      if (fileRef.current) fileRef.current.value = ''
      setTitle('')
      onDone()
    } catch (err) {
      setMsg({ ok: false, text: err instanceof Error ? err.message : String(err) })
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card>
      <CardHeader icon={<Upload className="h-4 w-4" />} title="Add a document" subtitle="PDF, Word, text, Markdown or HTML. Indexed for search straight away." />
      <form onSubmit={upload} className="space-y-3 p-5">
        <input ref={fileRef} type="file" accept=".pdf,.docx,.txt,.md,.html,.htm" className="block w-full text-[13px] text-fg-2 file:mr-3 file:rounded-md file:border-0 file:bg-surface-3 file:px-3 file:py-1.5 file:text-fg" required />
        <div className="grid grid-cols-2 gap-3">
          <Field label="Category">
            <select className="input" value={category} onChange={(e) => setCategory(e.target.value as DocumentCategory)}>
              {CATEGORIES.map((c) => <option key={c} value={c}>{fmt.title(c)}</option>)}
            </select>
          </Field>
          <Field label="Title (optional)"><input className="input" value={title} onChange={(e) => setTitle(e.target.value)} /></Field>
        </div>
        <Button type="submit" variant="secondary" loading={busy} className="w-full">Upload and index</Button>
        {msg && <p className={cn('text-[12.5px]', msg.ok ? 'text-risk-low' : 'text-risk-critical')}>{msg.text}</p>}
      </form>
    </Card>
  )
}

export default function Knowledge() {
  const [query, setQuery] = useState('')
  const [asking, setAsking] = useState(false)
  const [answer, setAnswer] = useState<KnowledgeAnswerResponse>()
  const [askError, setAskError] = useState<unknown>()
  const [filter, setFilter] = useState<DocumentCategory | ''>('')
  const docs = useAsync(() => knowledgeApi.listDocuments({ category: filter || undefined, limit: 100 }), [filter])
  const stats = useAsync(() => knowledgeApi.getStats(), [])

  async function ask(e: FormEvent) {
    e.preventDefault()
    if (!query.trim()) return
    setAsking(true)
    setAskError(undefined)
    try {
      setAnswer(await knowledgeApi.generateAnswer({ query: query.trim(), top_k: 5, require_citations: true }))
    } catch (err) {
      setAskError(err)
    } finally {
      setAsking(false)
    }
  }

  const reloadAll = () => {
    docs.reload()
    stats.reload()
  }

  return (
    <>
      <PageHeader
        title="Policies & SOPs"
        description="Search the hospital's own procedures. Answers quote the passages they come from, and say so when the documents do not cover the question."
        actions={stats.data && <Badge>{stats.data.total_documents} documents · {fmt.int(stats.data.total_chunks)} passages</Badge>}
      />
      <div className="grid gap-4 xl:grid-cols-[1fr_380px]">
        <div className="space-y-4">
          <Card>
            <form onSubmit={ask} className="flex gap-2 p-4">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" />
                <input className="input pl-9" placeholder="e.g. When do we open ICU surge beds?" value={query} onChange={(e) => setQuery(e.target.value)} />
              </div>
              <Button type="submit" variant="primary" loading={asking}>Ask</Button>
            </form>
            {(answer || askError !== undefined) && (
              <div className="border-t border-line p-5">{askError !== undefined ? <ErrorState error={askError} /> : answer ? <Answer a={answer} /> : null}</div>
            )}
          </Card>

          <Card>
            <CardHeader
              icon={<BookOpen className="h-4 w-4" />}
              title="Document library"
              action={
                <select className="input h-8 w-48 py-0 text-[12.5px]" value={filter} onChange={(e) => setFilter(e.target.value as DocumentCategory | '')}>
                  <option value="">All categories</option>
                  {CATEGORIES.map((c) => <option key={c} value={c}>{fmt.title(c)}</option>)}
                </select>
              }
            />
            <div className="p-3">
              {docs.error ? (
                <ErrorState error={docs.error} onRetry={docs.reload} />
              ) : !docs.data ? (
                <Skeleton className="h-40" />
              ) : docs.data.length === 0 ? (
                <EmptyState title="No documents yet" body="Upload SOPs and policies so the copilot can cite them." />
              ) : (
                <table className="w-full text-[13px]">
                  <thead>
                    <tr className="text-left">
                      <th className="label px-2 pb-2">Document</th>
                      <th className="label px-2 pb-2">Category</th>
                      <th className="label px-2 pb-2 text-right">Passages</th>
                      <th className="label px-2 pb-2 text-right">Updated</th>
                    </tr>
                  </thead>
                  <tbody>
                    {docs.data.map((d) => (
                      <tr key={d.document_id} className="border-t border-line/60">
                        <td className="px-2 py-2.5">
                          <span className="flex items-center gap-2 text-fg"><FileText className="h-4 w-4 shrink-0 text-fg-3" />{d.title}</span>
                          {d.is_quarantined && <Badge tone="critical" className="ml-6 mt-1">Quarantined</Badge>}
                        </td>
                        <td className="px-2 py-2.5 text-fg-2">{fmt.title(d.category)}</td>
                        <td className="num px-2 py-2.5 text-right text-fg-2">{d.total_chunks}</td>
                        <td className="px-2 py-2.5 text-right text-fg-3">{fmt.ago(d.updated_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </Card>
        </div>
        <div className="space-y-4">
          <UploadCard onDone={reloadAll} />
          {stats.data && Object.keys(stats.data.documents_by_category).length > 0 && (
            <Card className="card-pad">
              <div className="label mb-3">By category</div>
              <div className="space-y-2">
                {Object.entries(stats.data.documents_by_category).map(([k, v]) => (
                  <div key={k} className="flex items-center justify-between text-[13px]">
                    <span className="text-fg-2">{fmt.title(k)}</span>
                    <span className="num text-fg">{v}</span>
                  </div>
                ))}
              </div>
            </Card>
          )}
        </div>
      </div>
    </>
  )
}
