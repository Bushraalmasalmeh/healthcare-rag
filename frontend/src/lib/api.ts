// Everything the page asks the server. Same origin, session cookie, JSON.

export type Role = 'staff' | 'admin'
export interface User { id: number; email: string; name: string; role: Role; language: 'en' | 'ar'; active: boolean; created: number; last_seen: number | null }
export interface Citation { number: number; source: string; title: string; pages: string; relevance: number; match: 'strong' | 'partial' | 'weak'; language: string; excerpt: string; private?: boolean; doc_id?: string }
export interface Candidate { source: string; pages: string; rerank: number | null; vector: number; used: boolean }
export interface Answer {
  question: string; answer: string; language: 'ar' | 'en'; refused: boolean; emergency: boolean; safety_notice: string | null
  citations: Citation[]; warnings: string[]; disclaimer: string; seconds: number
  details: { seconds: Record<string, number>; reranked: boolean; cut_off: number; candidates: Candidate[] } | null
}
export interface DocInfo { source: string; title: string; language: string; pages: number; warnings: string[] }
export type MyDoc = DocInfo & { doc_id: string }
export interface Health { status: 'ok' | 'degraded'; documents: number; passages: number; llm: string; embedding_model: string; reranker: string | null; problems: string[] }
export interface UploadResult { filename: string; status: 'added' | 'duplicate' | 'rejected'; message: string; warnings: string[] }
export interface Stats {
  questions: number; first?: string; last?: string; by_channel?: Record<string, number>; by_language?: Record<string, number>
  refused_pct?: number; emergencies?: number; answers_with_warning_pct?: number; warning_counts?: Record<string, number>
  seconds_median?: number; seconds_p95?: number; repeated_questions?: number
  by_day?: Record<string, number>; sample?: number
}
export interface Invite { code: string; role: Role; created: number; expires: number; state: 'valid' | 'used' | 'expired' }
export interface ResetRequest { id: number; email: string; name: string; created: number; status: 'waiting' | 'approved' }

/** Link to the original file. For PDFs the browser jumps to the page. */
export const docUrl = (source: string, pages?: string) =>
  `/documents/file/${encodeURIComponent(source)}${pages && /\.pdf$/i.test(source) ? `#page=${parseInt(pages, 10) || 1}` : ''}`

/** Link to one of the signed-in person's own private files. */
export const mineUrl = (docId: string, source = '', pages?: string) =>
  `/documents/mine/${encodeURIComponent(docId)}/file${pages && /\.pdf$/i.test(source) ? `#page=${parseInt(pages, 10) || 1}` : ''}`

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  let r: Response
  try {
    r = await fetch(path, { credentials: 'same-origin', ...init })
  } catch {
    throw new ApiError(0, 'The server is not answering. Check that Marjaa is still running on this computer.')
  }
  if (!r.ok) {
    let detail = r.statusText
    try {
      const body = await r.json()
      detail = typeof body.detail === 'string' ? body.detail : Array.isArray(body.detail) ? body.detail.map((d: { msg: string }) => d.msg).join(' ') : detail
    } catch { /* not JSON */ }
    throw new ApiError(r.status, detail)
  }
  return r.json() as Promise<T>
}
const json = (method: string, body?: unknown): RequestInit => ({ method, headers: { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) })

export const api = {
  config: () => call<{ accounts: boolean; needs_first_admin: boolean }>('/config'),
  health: () => call<Health>('/health'),
  me: () => call<User>('/auth/me'),
  login: (email: string, password: string, remember: boolean) => call<User>('/auth/login', json('POST', { email, password, remember })),
  logout: () => call('/auth/logout', json('POST')),
  checkInvite: (code: string) => call<{ state: 'valid' | 'used' | 'expired' | 'unknown'; role: Role | null }>(`/auth/invite/${encodeURIComponent(code)}`),
  join: (b: { code: string; email: string; name: string; password: string; language: 'en' | 'ar' }) => call<User>('/auth/join', json('POST', b)),
  resetRequest: (email: string) => call('/auth/reset-request', json('POST', { email })),
  reset: (email: string, code: string, password: string) => call('/auth/reset', json('POST', { email, code, password })),
  updateMe: (b: { name?: string; language?: 'en' | 'ar' }) => call<User>('/auth/me', json('PATCH', b)),
  changePassword: (current: string, next: string) => call('/auth/password', json('POST', { current, new: next })),
  logoutOthers: () => call('/auth/logout-others', json('POST')),
  documents: () => call<DocInfo[]>('/documents'),
  upload: (files: File[]) => {
    const form = new FormData()
    files.forEach((f) => form.append('files', f))
    return call<{ results: UploadResult[]; documents: number; passages: number }>('/documents', { method: 'POST', body: form })
  },
  myDocuments: () => call<MyDoc[]>('/documents/mine'),
  uploadMine: (files: File[]) => {
    const form = new FormData()
    files.forEach((f) => form.append('files', f))
    return call<{ results: UploadResult[]; documents: number; passages: number }>('/documents/mine', { method: 'POST', body: form })
  },
  removeMine: (docId: string) => call(`/documents/mine/${encodeURIComponent(docId)}`, { method: 'DELETE' }),
  stats: (days?: number) => call<Stats>(`/stats${days ? `?days=${days}` : ''}`),
  users: () => call<User[]>('/admin/users'),
  patchUser: (id: number, b: { role?: Role; active?: boolean }) => call(`/admin/users/${id}`, json('PATCH', b)),
  invites: () => call<Invite[]>('/admin/invites'),
  newInvite: (role: Role) => call<{ code: string; role: Role; expires: number }>('/admin/invites', json('POST', { role })),
  deleteInvite: (code: string) => call(`/admin/invites/${encodeURIComponent(code)}`, json('DELETE')),
  resets: () => call<ResetRequest[]>('/admin/resets'),
  approveReset: (id: number) => call<{ code: string; hours: number }>(`/admin/resets/${id}/approve`, json('POST')),
  dismissReset: (id: number) => call(`/admin/resets/${id}/dismiss`, json('POST')),
}

export interface StreamHandlers { onNotice?: (text: string) => void; onToken?: (text: string) => void }

/** Ask a question and read the answer as it is written (newline-separated JSON events). */
export async function askStream(question: string, sourceLanguage: 'ar' | 'en' | null, h: StreamHandlers, signal?: AbortSignal): Promise<Answer> {
  let r: Response
  try {
    r = await fetch('/ask/stream', { ...json('POST', { question, source_language: sourceLanguage }), credentials: 'same-origin', signal })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError(0, 'The server is not answering. Check that Marjaa is still running on this computer.')
  }
  if (!r.ok || !r.body) {
    let detail = r.statusText
    try { detail = (await r.json()).detail ?? detail } catch { /* ignore */ }
    throw new ApiError(r.status, detail)
  }
  const reader = r.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let final: Answer | null = null
  const handle = (line: string) => {
    if (!line.trim()) return
    const event = JSON.parse(line)
    if (event.type === 'token') h.onToken?.(event.text)
    else if (event.type === 'notice') h.onNotice?.(event.text)
    else if (event.type === 'done') final = event.answer
    else if (event.type === 'error') throw new ApiError(503, event.detail)
  }
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() ?? ''
    lines.forEach(handle)
  }
  handle(buffer)
  if (!final) throw new ApiError(503, 'The answer stopped before it was finished. Try again.')
  return final
}
