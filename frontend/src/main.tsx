import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource/ibm-plex-sans/latin-400.css'
import '@fontsource/ibm-plex-sans/latin-600.css'
import '@fontsource/ibm-plex-mono/latin-400.css'
import 'maplibre-gl/dist/maplibre-gl.css'
import './style.css'
import { AtlasMap } from './atlas-map'
import { AccountPage, Administration, Moderation, api, jsonRequest, setSessionCsrf, type Session } from './access'
import { Explore, place, type Case, type StoryEvent } from './explore'

type Entry = {
  id: string; case_id: string; created_at: string; title?: string; notes?: string; status?: string
  filename?: string; provenance?: string; classification?: string; sha256?: string; size?: number
  can_manage?: boolean; publication?: string; rights?: string; source_url?: string; review_note?: string; role?: string; archive?: string; archive_record_id?: string; url?: string; captured_on?: string; event_on?: string
}
type Collection = 'evidence' | 'hypotheses' | 'sources'
type Page = 'explore' | 'overview' | 'cases' | Collection | 'reports' | 'account' | 'moderation' | 'admin'
type Dashboard = { counts: Record<'cases' | Collection, number>; recent_cases: Case[] }
type Workspace = {
  cases: Case[]; evidence: Entry[]; hypotheses: Entry[]; sources: Entry[]; dashboard: Dashboard
  health: { status: string; version: string; upload_limit: number }
}
type Modal = { kind: 'case' | Collection | 'delete'; record?: Case; caseId?: string }

const navigation: Record<Page, [string, string]> = {
  explore: ['Explore', '◎'], overview: ['Overview', '⌘'], cases: ['Cases', '▤'], evidence: ['Evidence', '◇'],
  hypotheses: ['Hypotheses', '◈'], sources: ['Sources', '↗'], reports: ['Reports', '▧'], account: ['Account', ''], moderation: ['Moderation', ''], admin: ['Administration', ''],
}
const planned = ['Media Forensics', 'Glyph Intelligence', 'Geo Intelligence', 'Correlation', 'AI Researcher', 'Knowledge Graph']
const actions: Record<Collection, string> = {
  evidence: 'Upload evidence', hypotheses: 'Add hypothesis', sources: 'Add source',
}

async function load(): Promise<Workspace> {
  const [cases, evidence, hypotheses, sources, dashboard, health] = await Promise.all([
    api<Case[]>('cases'), api<Entry[]>('evidence'), api<Entry[]>('hypotheses'),
    api<Entry[]>('sources'), api<Dashboard>('dashboard'), api<Workspace['health']>('health'),
  ])
  return { cases, evidence, hypotheses, sources, dashboard, health }
}

function readRoute() {
  const [section, id] = location.hash.slice(1).split('/')
  return { page: Object.hasOwn(navigation, section) ? section as Page : 'explore' as Page, id }
}

function Badge({ children }: { children: ReactNode }) {
  return <span className="badge">{children}</span>
}

function CaseList({ cases }: { cases: Case[] }) {
  if (!cases.length) return <p className="empty">No cases are visible.</p>
  return <ul className="records">{cases.map(record =>
    <li key={record.id}><a className="case-row" href={`#cases/${record.id}`}>
      <span><strong>{record.title}</strong>{record.summary && <small>{record.summary}</small>}</span>
      <Badge>{record.status}</Badge><span aria-hidden="true">→</span>
    </a></li>)}</ul>
}

function EvidenceControls({ entry, saved }: { entry: Entry; saved: () => Promise<void> }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const editable = entry.publication === 'private' || entry.publication === 'rejected'
  async function change(action: 'submit' | 'withdraw' | 'rights', event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault()
    const payload = event && Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    try {
      await api(`evidence/${entry.id}/${action}`, payload ? jsonRequest('PUT', payload) : { method: 'POST' })
      await saved()
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  return <div className="access-form">
    {entry.review_note && <p className="notes">Review note: {entry.review_note}</p>}
    {editable ? <>
      <details><summary>Edit source and redistribution rights</summary>
        <form className="access-form" onSubmit={event => void change('rights', event)}>
          <label>Source URL<input type="url" name="source_url" maxLength={2083} defaultValue={entry.source_url} /></label>
          <label>License or permission<textarea name="rights" maxLength={2000} defaultValue={entry.rights} /></label>
          <button className="secondary" disabled={busy}>Save rights</button>
        </form>
      </details>
      <button className="secondary" disabled={busy || !entry.rights} onClick={() => void change('submit')}>Submit for review</button>
    </> : <button className="secondary" disabled={busy} onClick={() => void change('withdraw')}>Withdraw to private</button>}
    {error && <p role="alert" className="error">{error}</p>}
  </div>
}

function Entries({ entries, kind, cases, saved }: { entries: Entry[]; kind: Collection; cases: Case[]; saved?: () => Promise<void> }) {
  if (!entries.length) return <p className="empty">{{
    evidence: 'No original files have been uploaded.', hypotheses: 'No hypotheses have been recorded.',
    sources: 'No sources have been recorded.',
  }[kind]}</p>
  return <ul className="records">{entries.map(entry =>
    <li key={entry.id} className="entry">
      <div className="entry-heading"><strong>{entry.filename || entry.title}</strong>
        {entry.classification && <Badge>{entry.classification}</Badge>}
        {entry.status && <Badge>{entry.status}</Badge>}
        {entry.publication && <Badge>{entry.publication}</Badge>}
      </div>
      <small><a href={`#cases/${entry.case_id}`}>{cases.find(record => record.id === entry.case_id)?.title}</a>
        {' · '}{new Date(entry.created_at).toLocaleDateString()}</small>
      {(entry.provenance || entry.notes) && <p className="notes">{entry.provenance || entry.notes}</p>}
      {entry.sha256 && <><p className="hash">SHA-256 <code>{entry.sha256}</code> · {entry.size?.toLocaleString()} bytes</p>
        <a className="button secondary" href={`/api/evidence/${entry.id}/download`}>Download original</a></>}
      {entry.rights && <p className="notes"><strong>Redistribution basis</strong> {entry.rights}</p>}
      {entry.source_url && <p><a href={entry.source_url} target="_blank" rel="noreferrer">Evidence source</a></p>}
      {entry.can_manage && saved && <EvidenceControls entry={entry} saved={saved} />}
      {entry.url && <p><a className="external" href={entry.url} target="_blank" rel="noreferrer">{entry.url}</a></p>}
      {entry.archive && <p><small>{entry.archive}{entry.archive_record_id && ` · ${entry.archive_record_id}`}</small></p>}
      {entry.captured_on && <small>Captured {entry.captured_on} </small>}
      {entry.event_on && <small>Event {entry.event_on}</small>}
    </li>)}</ul>
}

function RecordDialog({ modal, workspace, close, saved, administrator }: {
  modal: Modal; workspace: Workspace; close: () => void; saved: () => Promise<void>; administrator: boolean
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const { kind, record, caseId } = modal
  const story = record?.story
  const [timeline, setTimeline] = useState(() => (story?.timeline || []).map(event => ({
    ...event, key: crypto.randomUUID(),
  })))
  function editEvent(key: string, field: keyof StoryEvent, value: string) {
    setTimeline(entries => entries.map(event => event.key === key ? { ...event, [field]: value } : event))
  }
  const heading = kind === 'delete' ? 'Delete case?' : kind === 'case'
    ? record ? 'Edit case' : 'New case' : actions[kind]
  useEffect(() => { dialog.current?.showModal() }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const values = Object.fromEntries(fields)
    const json = (method: string, body: object): RequestInit => ({
      method, body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' },
    })
    setBusy(true)
    setError('')
    try {
      if (kind === 'delete') {
        await api(`cases/${record?.id}`, { method: 'DELETE' })
        location.hash = 'cases'
      } else if (kind === 'case') {
        const { title, summary, status, visibility, latitude, longitude, uncertainty_km, ...storyFields } = values
        const result = await api<Case>(record ? `cases/${record.id}` : 'cases', json(record ? 'PUT' : 'POST', {
          title, summary, status, visibility, story: {
            ...storyFields, latitude: latitude === '' ? null : Number(latitude),
            longitude: longitude === '' ? null : Number(longitude),
            uncertainty_km: uncertainty_km === '' ? null : Number(uncertainty_km),
            timeline: timeline.map(({ key, ...event }) => event),
          },
        }))
        location.hash = `cases/${result.id}`
      } else {
        const path = `cases/${caseId || values.caseId}/${kind}`
        if (kind === 'evidence') {
          const file = fields.get('file') as File
          if (!file.size) throw new Error('Choose a non-empty original file.')
          if (file.size > workspace.health.upload_limit) throw new Error('File exceeds the upload limit.')
          const query = new URLSearchParams({
            filename: file.name, provenance: String(values.provenance), classification: String(values.classification), role: String(values.role),
            source_url: String(values.source_url), rights: String(values.rights),
          })
          await api(`${path}?${query}`, { method: 'POST', body: file })
        } else {
          const { caseId: selectedCase, ...payload } = values
          await api(path, json('POST', kind === 'sources'
            ? { ...payload, captured_on: payload.captured_on || null, event_on: payload.event_on || null, archive_record_id: payload.archive_record_id || null }
            : payload))
        }
      }
      close()
      await saved()
    } catch (failure) {
      setError((failure as Error).message)
      setBusy(false)
    }
  }

  return <dialog ref={dialog} aria-labelledby="dialog-heading" onCancel={event => {
    event.preventDefault()
    if (!busy) close()
  }}>
    <form onSubmit={submit}>
      <h2 id="dialog-heading">{heading}</h2>
      {kind === 'delete' ? <p>This deletes <strong>{record?.title}</strong> and its hypotheses and sources. Cases with original evidence cannot be deleted.</p> :
        <fieldset disabled={busy}>
          {!caseId && kind !== 'case' && <label>Case<select name="caseId" required defaultValue="">
            <option value="" disabled>Choose a case</option>
            {workspace.cases.filter(item => kind === 'evidence' ? item.can_upload : item.can_edit).map(item => <option value={item.id} key={item.id}>{item.title}</option>)}
          </select></label>}
          {kind !== 'evidence' && <label>Title<input name="title" required maxLength={160} defaultValue={record?.title} /></label>}
          {kind === 'case' && <>
            <label>Summary<textarea name="summary" maxLength={8000} defaultValue={record?.summary} /></label>
            {administrator && <label>Story visibility<select name="visibility" defaultValue={record?.visibility || 'private'}>
              <option value="private">Private</option><option value="public">Public story and research notes</option>
            </select></label>}
            <label>Category<input name="category" maxLength={160} defaultValue={story?.category} /></label>
            <label>Historical context<textarea name="historical_context" maxLength={8000} defaultValue={story?.historical_context} /></label>
            <label>Witness claims<textarea name="witness_claims" maxLength={8000} defaultValue={story?.witness_claims} /></label>
            <label>Contradictions<textarea name="contradictions" maxLength={8000} defaultValue={story?.contradictions} /></label>
            <label>Status<select name="status" defaultValue={record?.status || 'open'}><option>open</option><option>closed</option></select></label>
            <div className="date-fields">
              <label>Country<input name="country" maxLength={160} defaultValue={story?.country} /></label>
              <label>Region<input name="region" maxLength={160} defaultValue={story?.region} /></label>
              <label>Approximate latitude<input name="latitude" type="number" step="any" min="-90" max="90" defaultValue={story?.latitude ?? ''} /></label>
              <label>Approximate longitude<input name="longitude" type="number" step="any" min="-180" max="180" defaultValue={story?.longitude ?? ''} /></label>
            </div>
            <label>Uncertainty radius (km)<input name="uncertainty_km" type="number" step="any" min="0" max="10000" defaultValue={story?.uncertainty_km ?? ''} /></label>
            <label>Location note<textarea name="location_note" maxLength={8000} defaultValue={story?.location_note}
              placeholder="Explain what the marker represents and how certain it is" /></label>
            <label>Related-case topic<input name="topic" maxLength={160} defaultValue={story?.topic}
              placeholder="Cases with the same topic are linked" /></label>
            <label>Analysis notes<textarea name="analysis" maxLength={8000} defaultValue={story?.analysis} /></label>
            <div className="timeline-editor">
              <h3>Timeline</h3>
              {timeline.map(event => <fieldset key={event.key} className="event-editor">
                <label>Date<input placeholder="YYYY, YYYY-MM or YYYY-MM-DD" required pattern="[0-9]{4}(-[0-9]{2}){0,2}"
                  value={event.date} onChange={input => editEvent(event.key, 'date', input.target.value)} /></label>
                <label>Event title<input required maxLength={160} value={event.title}
                  onChange={input => editEvent(event.key, 'title', input.target.value)} /></label>
                <label>Classification<select value={event.classification}
                  onChange={input => editEvent(event.key, 'classification', input.target.value)}>
                  {['reported', 'unverified claim', 'verified fact', 'observation', 'hypothesis', 'generated material'].map(value => <option key={value}>{value}</option>)}
                </select></label>
                <label>Description<textarea maxLength={8000} value={event.description}
                  onChange={input => editEvent(event.key, 'description', input.target.value)} /></label>
                <button type="button" className="secondary" onClick={() => setTimeline(timeline.filter(item => item.key !== event.key))}>Remove event</button>
              </fieldset>)}
              <button type="button" className="secondary" disabled={timeline.length >= 50} onClick={() => setTimeline([
                ...timeline, { key: crypto.randomUUID(), date: '', title: '', description: '', classification: 'reported' },
              ])}>Add timeline event</button>
            </div>
          </>}
          {kind === 'evidence' && <>
            <label>Original file <small>(up to {workspace.health.upload_limit / 1048576} MiB)</small><input type="file" name="file" required /></label>
            <label>Provenance<textarea name="provenance" required maxLength={4000} placeholder="Where the file came from and how it was obtained" /></label>
            <label>Source URL (optional)<input type="url" name="source_url" maxLength={2083} /></label>
            <label>License or permission (required for review)<textarea name="rights" maxLength={2000} /></label>
            <label>Evidence role<select name="role"><option>original</option><option>location photograph</option><option>document</option></select></label>
            <label>Classification<select name="classification" defaultValue="unverified claim">
              <option>unverified claim</option><option>observation</option><option>verified fact</option><option>generated material</option>
            </select></label>
          </>}
          {kind === 'hypotheses' && <label>Status<select name="status">
            <option>proposed</option><option>under review</option><option>withdrawn</option>
          </select></label>}
          {kind === 'sources' && <>
            <label>Source URL<input name="url" type="url" required /></label>
            <div className="date-fields">
              <label>Archive<input name="archive" list="archive-names" maxLength={160} /></label>
              <datalist id="archive-names"><option value="AFU" /><option value="NARA" /><option value="NUFORC" /></datalist>
              <label>Archive record ID<input name="archive_record_id" maxLength={160} /></label>
            </div>
            <div className="date-fields"><label>Capture date<input type="date" name="captured_on" /></label>
              <label>Event date<input type="date" name="event_on" /></label></div>
          </>}
          {(kind === 'sources' || kind === 'hypotheses') && <label>Notes<textarea name="notes" maxLength={8000} /></label>}
        </fieldset>}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="form-actions"><button type="button" className="secondary" onClick={close} disabled={busy}>Cancel</button>
        <button type="submit" className={kind === 'delete' ? 'danger' : 'primary'} disabled={busy}>
          {busy ? 'Saving…' : kind === 'delete' ? 'Delete case' : kind === 'evidence' ? 'Upload original' : 'Save'}
        </button></div>
    </form>
  </dialog>
}

function ImagePreview({ entry }: { entry: Entry }) {
  const [shown, setShown] = useState(false)
  const [failed, setFailed] = useState(false)
  return <>
    <button className="secondary" aria-expanded={shown} onClick={() => { setShown(!shown); setFailed(false) }}>
      {shown ? 'Hide image' : 'Preview image'}
    </button>
    {shown && <div className="image-preview">{failed
      ? <p role="status">Image preview unavailable. The original can still be downloaded.</p>
      : <img src={`/api/evidence/${entry.id}/image`} alt={entry.filename || 'Evidence image'} onError={() => setFailed(true)} />}
    </div>}
  </>
}

function MediaPlayer({ entry }: { entry: Entry }) {
  const [shown, setShown] = useState(false)
  const [failed, setFailed] = useState(false)
  const video = /\.(?:mp4|webm|m4v)$/i.test(entry.filename || '')
  const Player = video ? 'video' : 'audio'
  const supported = video || /\.(?:mp3|wav|flac)$/i.test(entry.filename || '')
  if (!supported) return null
  return <>
    <button className="secondary" aria-expanded={shown} onClick={() => { setShown(!shown); setFailed(false) }}>
      {shown ? 'Hide player' : 'Open player'}
    </button>
    {shown && <div className="image-preview">{failed ?
      <p role="status">Playback unavailable. Download the original to use a local player.</p> :
      <Player controls preload="metadata" aria-label={entry.filename} src={`/api/evidence/${entry.id}/play`} onError={() => setFailed(true)} />}
    </div>}
  </>
}

function CaseStory({ record, workspace, open, saved }: { record: Case; workspace: Workspace; open: (modal: Modal) => void; saved: () => Promise<void> }) {
  const { story, id } = record
  const evidence = workspace.evidence.filter(entry => entry.case_id === id)
  const media = evidence.filter(entry => /\.(?:avif|gif|jpe?g|png|webp|tiff?|heic|mp4|mov|webm|mkv|avi|m4v|mp3|wav|flac|ogg|m4a|aac)$/i.test(entry.filename || ''))
  const photos = evidence.filter(entry => entry.role === 'location photograph')
  const documents = evidence.filter(entry => entry.role === 'document' || /\.(?:pdf|txt|docx?|odt|rtf|csv)$/i.test(entry.filename || ''))
  const topic = story.topic.toLowerCase()
  const related = topic ? workspace.cases.filter(item => item.id !== id && item.story.topic.toLowerCase() === topic) : []
  return <>
    <div className="story-grid">
      <section className="card">
        <div className="section-heading"><h2>Summary</h2></div>
        <p className="entry notes">{record.summary || 'No summary has been recorded.'}</p>
        <div className="section-heading"><h3>Historical context</h3></div>
        <p className="entry notes">{story.historical_context || 'No historical context has been recorded.'}</p>
      </section>
      <section className="card story-location">
        <div className="section-heading"><h2>Approximate location</h2></div>
        <div className="entry"><strong>{place(record)}</strong>
          <p className="notes">{story.location_note || 'No location description has been recorded.'}</p>
          <p>{story.uncertainty_km ? `Recorded uncertainty radius: ${story.uncertainty_km} km` : 'Uncertainty radius unspecified.'}</p>
        </div>
        {story.latitude !== null && <AtlasMap key={record.id} cases={[record]} focus={record} />}
      </section>
      <section className="card">
        <div className="section-heading"><h2>Timeline</h2></div>
        {story.timeline.length === 0 && <p className="empty">No dated events yet.</p>}
        <ol className="time-list">{story.timeline.map((event, index) => <li key={index}>
          <div className="event-meta"><time dateTime={event.date}>{event.date}</time><Badge>{event.classification}</Badge></div>
          <strong>{event.title}</strong>{event.description && <p className="notes">{event.description}</p>}
        </li>)}</ol>
      </section>
    </div>
    <section className="card">
      <div className="section-heading"><h2>Witness claims</h2><Badge>Unverified claims</Badge></div>
      <p className="entry notes">{story.witness_claims || 'No witness claims have been recorded.'}</p>
      <div className="section-heading"><h2>Contradictions</h2></div>
      <p className="entry notes">{story.contradictions || 'No contradictions have been recorded.'}</p>
    </section>
    <section className="card">
      <div className="section-heading"><h2>Original evidence</h2>
        {record.can_upload && <button className="secondary" onClick={() => open({ kind: 'evidence', caseId: id })}>{actions.evidence}</button>}</div>
      <Entries kind="evidence" entries={evidence} cases={workspace.cases} saved={saved} />
    </section>
    <section className="card">
      <div className="section-heading"><h2>Location photographs</h2></div>
      {photos.length ? <ul className="records">{photos.map(entry =>
        <li key={entry.id} className="entry media-row"><strong>{entry.filename}</strong> <Badge>{entry.classification}</Badge>
          {/\.(?:png|jpe?g)$/i.test(entry.filename || '') && <ImagePreview entry={entry} />}
          <a className="button secondary" href={`/api/evidence/${entry.id}/download`}>Download original</a>
        </li>)}</ul> : <p className="empty">No evidence has been marked as a location photograph.</p>}
    </section>
    <section className="card">
      <div className="section-heading"><h2>Images, video and audio</h2></div>
      {media.length ? <ul className="records">{media.map(entry =>
        <li key={entry.id} className="entry media-row"><strong>{entry.filename}</strong> <Badge>{entry.classification}</Badge>
          {/\.(?:png|jpe?g)$/i.test(entry.filename || '') && <ImagePreview entry={entry} />}
          <MediaPlayer entry={entry} />
          <a className="button secondary" href={`/api/evidence/${entry.id}/download`}>Download original</a>
        </li>)}</ul> : <p className="empty">No media files have been added to the evidence.</p>}
    </section>
    <section className="card">
      <div className="section-heading"><h2>Documents and sources</h2>
        {record.can_edit && <button className="secondary" onClick={() => open({ kind: 'sources', caseId: id })}>{actions.sources}</button>}</div>
      {documents.length > 0 && <Entries kind="evidence" entries={documents} cases={workspace.cases} />}
      <Entries kind="sources" entries={workspace.sources.filter(entry => entry.case_id === id)} cases={workspace.cases} />
    </section>
    <section className="card">
      <div className="section-heading"><h2>Analysis</h2>
        {record.can_edit && <button className="secondary" onClick={() => open({ kind: 'hypotheses', caseId: id })}>{actions.hypotheses}</button>}</div>
      <p className="entry notes">{story.analysis || 'No analysis notes have been recorded.'}</p>
      <div className="section-heading"><h3>Hypotheses</h3></div>
      <Entries kind="hypotheses" entries={workspace.hypotheses.filter(entry => entry.case_id === id)} cases={workspace.cases} />
    </section>
    <section className="card">
      <div className="section-heading"><h2>Related cases</h2>{story.topic && <Badge>{story.topic}</Badge>}</div>
      {related.length ? <CaseList cases={related} /> : <p className="empty">No cases currently share this topic.</p>}
    </section>
  </>
}

function App() {
  const [route, setRoute] = useState(readRoute)
  const [workspace, setWorkspace] = useState<Workspace>()
  const [session, setSession] = useState<Session>({ role: 'visitor' })
  const [modal, setModal] = useState<Modal>()
  const [error, setError] = useState('')
  const refreshEpoch = useRef(0)
  async function refresh() {
    const epoch = ++refreshEpoch.current
    setError('')
    try {
      const current = await api<Session>('session')
      if (epoch !== refreshEpoch.current) return
      setSessionCsrf(current)
      setSession(current)
      const loaded = await load()
      if (epoch === refreshEpoch.current) setWorkspace(loaded)
    } catch (failure) {
      if (epoch === refreshEpoch.current) setError((failure as Error).message)
    }
  }
  useEffect(() => {
    void refresh()
    const update = () => setRoute(readRoute())
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])

  function accessChanged() {
    setWorkspace(undefined)
    setSessionCsrf({ role: 'visitor' })
    setSession({ role: 'visitor' })
    setModal(undefined)
    void refresh()
  }

  const searchIndex = useMemo(() => {
    const index = new Map<string, string>()
    if (workspace) for (const entry of [...workspace.evidence, ...workspace.sources, ...workspace.hypotheses]) {
      const text = [entry.title, entry.filename, entry.archive, entry.archive_record_id, entry.notes, entry.provenance, entry.url].join(' ')
      index.set(entry.case_id, (index.get(entry.case_id) || '') + ' ' + text)
    }
    return index
  }, [workspace])
  const { page, id } = route
  const record = workspace?.cases.find(item => item.id === id)
  const signedIn = session.role !== 'visitor'
  const administrator = session.role === 'administrator'
  const review = administrator || session.role === 'moderator'
  const collection = page === 'evidence' || page === 'hypotheses' || page === 'sources' ? page : undefined

  return <div className={page === 'explore' ? 'shell atlas-shell' : 'shell'}>
    <a className="skip" href="#main-content" onClick={event => {
      event.preventDefault()
      document.getElementById('main-content')?.focus()
    }}>Skip to content</a>
    <aside className="sidebar">
      <a className="brand" href="#explore"><span className="mark" aria-hidden="true">◈</span>
        <span>LINK Research</span></a>
      <nav aria-label="Workspace"><h2>Workspace</h2>{(Object.keys(navigation) as Page[]).filter(key =>
        (key !== 'admin' || administrator) && (key !== 'moderation' || review) && (key !== 'reports' || signedIn)
      ).map(key =>
        <a href={`#${key}`} aria-current={page === key ? 'page' : undefined} key={key}>
          <span aria-hidden="true">{navigation[key][1]}</span>{navigation[key][0]}
        </a>)}
        <a href="https://github.com/sHAB-pt/link-research" target="_blank" rel="noreferrer">Source code</a>
      </nav>
      <section className="planned" aria-label="Planned modules"><h2>Roadmap</h2>
        <ul>{planned.map(module => <li key={module}>{module}<small>Planned</small></li>)}</ul>
      </section>
      <div className="local"><span aria-hidden="true" />Local workspace</div>
    </aside>
    <div className="surface">
      <header className="top"><span>Workspace <span aria-hidden="true">/</span> {navigation[page][0]}</span>
        {workspace && <span className="version">v{workspace.health.version}</span>}</header>
      <main id="main-content" tabIndex={-1}>
        {error && <div className="error" role="alert">{error} <button className="secondary" onClick={() => void refresh()}>Retry</button></div>}
        {!workspace && !error && <p role="status">Loading workspace…</p>}
        {workspace && <>
          <div className="page-heading"><div>
            {page === 'cases' && id && <a className="back" href="#cases">← All cases</a>}
            <h1>{record?.title || navigation[page][0]}</h1>
            {page === 'overview' && <p>Track cases, preserve original files, and document research.</p>}
            {record && <div className="case-summary"><Badge>{record.status}</Badge> <Badge>{record.visibility}</Badge> <small>{place(record)}</small></div>}
          </div><div className="heading-actions">
            {signedIn && (page === 'explore' || page === 'overview' || (page === 'cases' && !id)) &&
              <button onClick={() => setModal({ kind: 'case' })}>＋ New case</button>}
            {page === 'cases' && record?.can_edit && <button className="secondary" onClick={() => setModal({ kind: 'case', record })}>Edit case</button>}
            {collection && workspace.cases.some(item => collection === 'evidence' ? item.can_upload : item.can_edit) && <button onClick={() => setModal({ kind: collection })}>{actions[collection]}</button>}
          </div></div>
          {page === 'explore' && <Explore cases={workspace.cases} index={searchIndex} />}
          {page === 'overview' && <>
            <div className="metrics">{(['cases', 'evidence', 'hypotheses', 'sources'] as const).map(key =>
              <a className="card metric" key={key} href={`#${key}`}>
                <span><span aria-hidden="true">{navigation[key][1]}</span>{navigation[key][0]}</span>
                <strong>{workspace.dashboard.counts[key]}</strong>
              </a>)}</div>
            <section className="card"><div className="section-heading"><h2>Recent cases</h2><a href="#cases">View all →</a></div>
              <CaseList cases={workspace.dashboard.recent_cases} /></section>
          </>}
          {page === 'cases' && !id && <section className="card"><CaseList cases={workspace.cases} /></section>}
          {page === 'cases' && id && (record ? <>
            <CaseStory record={record} workspace={workspace} open={setModal} saved={refresh} />
            {signedIn && <div className="case-actions"><a className="button secondary" href={`/api/export?case_id=${id}`}>Export case metadata</a>
              {record.can_edit && <button className="secondary danger-text" onClick={() => setModal({ kind: 'delete', record })}>Delete case</button>}</div>}
          </> : <p className="empty">Case not found.</p>)}
          {collection && <section className="card"><Entries kind={collection} entries={workspace[collection]} cases={workspace.cases} saved={refresh} />
            {signedIn && !workspace.cases.length && <p className="empty"><a href="#cases">Create a case</a> to add records.</p>}</section>}
          {page === 'account' && <AccountPage session={session} changed={accessChanged} />}
          {page === 'admin' && <Administration session={session} changed={accessChanged} />}
          {page === 'moderation' && <Moderation session={session} />}
          {page === 'reports' && signedIn && <section className="card report">
            <h2>Workspace export</h2>
            <p>Download case records, hypotheses, sources, and evidence metadata including SHA-256 hashes. Original file bytes stay in local storage.</p>
            <a className="button" href="/api/export">Download JSON</a>
          </section>}
          {modal && <RecordDialog modal={modal} workspace={workspace} close={() => setModal(undefined)} saved={refresh} administrator={administrator} />}
        </>}
      </main>
    </div>
  </div>
}

createRoot(document.getElementById('root')!).render(<App />)
