import { useEffect, useState, type FormEvent } from 'react'

type StaffRole = 'researcher' | 'moderator' | 'administrator'
export type Session = { role: 'visitor' } | { role: StaffRole; id: string; username: string; csrf: string }
type Account = { id: string; username: string; role: StaffRole; active: number }
type Audit = { id: number; occurred_at: string; actor_id: string | null; action: string; target: string | null }
type Submission = {
  id: string; filename: string; case_title: string; classification: string; sha256: string
  provenance: string; rights: string; source_url?: string
}
let csrf = ''

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers)
  if (csrf && init?.method && init.method !== 'GET') headers.set('X-Link-CSRF', csrf)
  const response = await fetch('/api/' + path, { ...init, headers })
  if (!response.ok) {
    const { detail } = await response.json().catch(() => ({}))
    const message = Array.isArray(detail) ? detail.map(item => item.msg).join('. ') : detail
    throw new Error(message || `Request failed (${response.status})`)
  }
  return response.status === 204 ? undefined as T : response.json()
}

export const jsonRequest = (method: string, body: object): RequestInit => ({
  method, body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' },
})

export function setSessionCsrf(session: Session) {
  csrf = session.role === 'visitor' ? '' : session.csrf
}

export function AccountPage({ session, changed }: { session: Session; changed: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    try {
      if (session.role === 'visitor') await api('session', jsonRequest('POST', fields))
      else await api('session', { method: 'DELETE' })
      changed()
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="card report">
    <form className="access-form" onSubmit={submit}>
      {session.role === 'visitor' ? <>
        <label>Username<input name="username" required maxLength={64} autoComplete="username" /></label>
        <label>Password<input name="password" type="password" required maxLength={128} autoComplete="current-password" /></label>
      </> : <p>Signed in as <strong>{session.username}</strong> · {session.role}</p>}
      <button disabled={busy}>{session.role === 'visitor' ? 'Sign in' : 'Sign out'}</button>
      {error && <p role="alert" className="error">{error}</p>}
    </form>
  </section>
}

const roles = ['researcher', 'moderator', 'administrator'] as const
function RoleSelect({ value }: { value?: StaffRole }) {
  return <label>Role<select name="role" defaultValue={value}>{roles.map(role => <option key={role}>{role}</option>)}</select></label>
}

export function Administration({ session, changed }: { session: Session; changed: () => void }) {
  const [accounts, setAccounts] = useState<Account[]>([])
  const [audit, setAudit] = useState<Audit[]>([])
  const [publicEnabled, setPublicEnabled] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)

  async function reload() {
    try {
      const [users, events, platform] = await Promise.all([
        api<Account[]>('admin/users'), api<Audit[]>('admin/audit'), api<{ public_enabled: number }>('admin/platform'),
      ])
      setAccounts(users)
      setAudit(events)
      setPublicEnabled(Boolean(platform.public_enabled))
    } catch (failure) { setError((failure as Error).message) }
  }
  useEffect(() => { if (session.role === 'administrator') void reload() }, [session.role])

  async function save(event: FormEvent<HTMLFormElement>, mode: 'create' | 'update' | 'platform', id?: string) {
    event.preventDefault()
    const form = event.currentTarget
    const values = new FormData(form)
    const password = String(values.get('password') || '')
    setBusy(true)
    setError('')
    setNotice('')
    try {
      if (mode === 'create') {
        await api('admin/users', jsonRequest('POST', Object.fromEntries(values)))
        form.reset()
      } else if (mode === 'update') {
        await api(`admin/users/${id}`, jsonRequest('PUT', {
          role: values.get('role'), active: values.has('active'), password: password || null,
        }))
        if (session.role !== 'visitor' && session.id === id) { changed(); return }
        const field = form.elements.namedItem('password') as HTMLInputElement
        field.value = ''
      } else {
        await api('admin/platform', jsonRequest('PUT', { public_enabled: values.has('public_enabled') }))
      }
      setNotice('Saved.')
      await reload()
      if (mode === 'platform') changed()
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }

  if (session.role !== 'administrator') return <p className="empty">Administrator access is required.</p>
  return <>
    {error && <p role="alert" className="error">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    <section className="card report"><h2>Public exploration</h2>
      <form className="access-form" onSubmit={event => void save(event, 'platform')}>
        <label className="inline-control"><input name="public_enabled" type="checkbox" checked={publicEnabled}
          onChange={event => setPublicEnabled(event.target.checked)} /> Allow access to published stories and approved evidence</label>
        <button disabled={busy}>Save configuration</button>
      </form>
    </section>
    <section className="card report"><h2>Create account</h2>
      <form className="access-form" onSubmit={event => void save(event, 'create')}>
        <label>Username<input name="username" required maxLength={64} autoComplete="off" /></label>
        <label>Initial password<input name="password" type="password" required minLength={12} maxLength={128} autoComplete="new-password" /></label>
        <RoleSelect /><button disabled={busy}>Create account</button>
      </form>
    </section>
    <section className="card report"><h2>Accounts</h2>
      {accounts.map(account => <details className="account-record" key={account.id}>
        <summary>{account.username} · {account.role}{!account.active && ' · Disabled'}</summary>
        <form className="access-form" onSubmit={event => void save(event, 'update', account.id)}>
          <RoleSelect value={account.role} />
          <label className="inline-control"><input name="active" type="checkbox" defaultChecked={Boolean(account.active)} /> Account enabled</label>
          <label>New password (optional)<input name="password" type="password" minLength={12} maxLength={128} autoComplete="new-password" /></label>
          <button disabled={busy}>Save account</button>
        </form>
      </details>)}
    </section>
    <section className="card report"><h2>Recent audit events</h2>
      <ul className="records">{audit.map(event => <li className="entry" key={event.id}>
        <time dateTime={event.occurred_at}>{new Date(event.occurred_at).toLocaleString()}</time> · {event.action.replaceAll('_', ' ')}
        {event.target && <div><small>Target {event.target}</small></div>}
      </li>)}</ul>
    </section>
  </>
}

export function Moderation({ session }: { session: Session }) {
  const [queue, setQueue] = useState<Submission[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const allowed = session.role === 'administrator' || session.role === 'moderator'
  async function reload() {
    try { setQueue(await api<Submission[]>('moderation')) }
    catch (failure) { setError((failure as Error).message) }
  }
  useEffect(() => { if (allowed) void reload() }, [allowed])

  async function review(event: FormEvent<HTMLFormElement>, record: Submission) {
    event.preventDefault()
    const submitter = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement
    const values = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      await api(`evidence/${record.id}/review`, jsonRequest('POST', { decision: submitter.value, note: values.get('note') }))
      await reload()
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }

  if (!allowed) return <p className="empty">Moderator access is required.</p>
  return <>
    {error && <p className="error" role="alert">{error}</p>}
    {!queue.length && <p className="empty">No evidence is pending review.</p>}
    {queue.map(record => <section key={record.id} className="card report">
      <h2>{record.filename}</h2><p>{record.case_title} · {record.classification}</p>
      <p className="notes">{record.provenance}</p>
      <p className="notes"><strong>Redistribution basis</strong> {record.rights}</p>
      {record.source_url && <p><a href={record.source_url} target="_blank" rel="noreferrer">Source reference</a></p>}
      <p className="hash">SHA-256 <code>{record.sha256}</code></p>
      <a className="button secondary" href={`/api/evidence/${record.id}/download`}>Download original</a>
      <form className="access-form" onSubmit={event => void review(event, record)}>
        <label>Review note<textarea name="note" maxLength={8000} placeholder="Required for rejection" /></label>
        <div className="case-actions">
          <button value="approved" disabled={busy}>Approve for publication</button>
          <button value="rejected" className="secondary" disabled={busy}>Reject</button>
        </div>
      </form>
    </section>)}
  </>
}
