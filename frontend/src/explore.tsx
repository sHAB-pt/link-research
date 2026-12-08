import { useMemo, useState } from 'react'
import { AtlasMap, countryKey, countryNames, defaultLayers, type Layers } from './atlas-map'

export type StoryEvent = { date: string; title: string; description: string; classification: string }
export type Story = {
  country: string; region: string; location_note: string; latitude: number | null
  longitude: number | null; uncertainty_km: number | null; topic: string; analysis: string
  category: string; historical_context: string; witness_claims: string; contradictions: string; timeline: StoryEvent[]
}
export type Case = { id: string; title: string; summary: string; status: string; story: Story }

export function place(record: Case) {
  return [record.story.region, record.story.country].filter(Boolean).join(', ') || 'Location unknown'
}

const initialFilter = { country: '', region: '', category: '', from: '', to: '', query: '' }
const distinct = (items: string[]) => [...new Set(items.filter(Boolean))].sort((a, b) => a.localeCompare(b))
const eventYear = (event: StoryEvent) => Number(event.date.slice(0, 4))
const layerNames: Record<keyof Layers, string> = {
  boundaries: 'Country boundaries', cases: 'Case markers', uncertainty: 'Uncertainty areas', clusters: 'Cluster markers',
}

function Histogram({ cases, from, to, select }: {
  cases: Case[]; from: string; to: string; select: (start: string, end: string) => void
}) {
  const years = cases.flatMap(record => record.story.timeline.map(eventYear))
  if (!years.length) return <p className="empty">No dated events for the current filters.</p>
  const start = years.reduce((a, b) => Math.min(a, b))
  const end = years.reduce((a, b) => Math.max(a, b))
  const width = Math.max(1, Math.ceil((end - start + 1) / 24))
  const bins = Array.from({ length: Math.ceil((end - start + 1) / width) }, (_, index) => {
    const low = start + index * width
    const high = Math.min(end, low + width - 1)
    return { low, high, count: cases.filter(record => record.story.timeline.some(event => eventYear(event) >= low && eventYear(event) <= high)).length }
  })
  const max = Math.max(...bins.map(bin => bin.count))
  return <div className="histogram">
    <div className="histogram-bars">{bins.map(({ low, high, count }) => {
      const label = low === high ? String(low) : `${low}–${high}`
      const active = !!(from || to) && (!from || high >= Number(from)) && (!to || low <= Number(to))
      return <button type="button" className="histogram-bar" key={low} aria-pressed={active}
        aria-label={`${label}: ${count} ${count === 1 ? 'case' : 'cases'}`} title={`${label} · ${count} cases`}
        onClick={() => select(String(low), String(high))}>
        <svg viewBox="0 0 16 32" preserveAspectRatio="none" aria-hidden="true">
          <rect y={32 - Math.max(1, count / max * 32)} width="16" height={Math.max(1, count / max * 32)} />
        </svg>
      </button>
    })}</div>
    <div className="histogram-axis"><span>{start}</span>{end !== start && <span>{end}</span>}</div>
  </div>
}

export function Explore({ cases, index }: { cases: Case[]; index: ReadonlyMap<string, string> }) {
  const [filter, setFilter] = useState(initialFilter)
  const [layers, setLayers] = useState(defaultLayers)
  const [selection, setSelection] = useState<string>()
  const { country, region, category, from, to, query } = filter
  const fields = useMemo(() => cases.map(record => ({
    record, text: [record.title, record.summary, record.story.historical_context, record.story.analysis,
      record.story.location_note, record.story.topic, record.story.witness_claims, record.story.contradictions,
      record.story.category, place(record),
      ...record.story.timeline.flatMap(event => [event.date, event.title, event.description]), index.get(record.id),
    ].join(' ').toLowerCase(),
  })), [cases, index])
  const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
  const matches = fields.filter(({ record, text }) =>
    (!country || (country === '?' ? !record.story.country : countryKey(record.story.country) === countryKey(country))) &&
    terms.every(term => text.includes(term)))
  const regions = distinct(matches.map(({ record }) => record.story.region))
  const categories = distinct(cases.map(record => record.story.category))
  const base = matches.map(({ record }) => record).filter(record =>
    (!region || record.story.region === region) && (!category || (category === '?' ? !record.story.category : record.story.category === category)))
  const invalid = (from && (Number(from) < 1 || Number(from) > 9999 || !Number.isInteger(Number(from)))) ||
    (to && (Number(to) < 1 || Number(to) > 9999 || !Number.isInteger(Number(to)))) ||
    (!!from && !!to && Number(from) > Number(to))
  const inRange = (event: StoryEvent) => (!from || eventYear(event) >= Number(from)) && (!to || eventYear(event) <= Number(to))
  const visible = invalid ? [] : base.filter(record => (!from && !to) || record.story.timeline.some(inRange))
  const dated = visible.flatMap(record => record.story.timeline.filter(inRange).map(event => ({ record, event })))
    .sort((a, b) => a.event.date.localeCompare(b.event.date))
  const selected = visible.find(item => item.id === selection)
  const countries = distinct([...countryNames.map(name => countryKey(name) === 'united states' ? 'United States' : name),
    ...cases.map(record => record.story.country)])
  function selectCountry(value: string) {
    setFilter(current => ({ ...current, country: countryKey(value) === 'united states' ? 'United States' : value, region: '' }))
  }
  return <div className="atlas">
    <section className="atlas-filters" aria-label="Atlas search and filters">
      <label className="atlas-search">Global search<input type="search" value={query} placeholder="Search cases, events, evidence…"
        onChange={event => setFilter({ ...filter, query: event.target.value, region: '' })} /></label>
      <label>Country<select value={country} onChange={event => selectCountry(event.target.value)}>
        <option value="">All countries</option><option value="?">Unknown country</option>
        {countries.map(value => <option key={value}>{value}</option>)}
      </select></label>
      <label>Region<select value={region} onChange={event => setFilter({ ...filter, region: event.target.value })}>
        <option value="">All regions</option>{regions.map(value => <option key={value}>{value}</option>)}
      </select></label>
      <label>Category<select value={category} onChange={event => setFilter({ ...filter, category: event.target.value })}>
        <option value="">All categories</option><option value="?">Uncategorized</option>
        {categories.filter(value => value !== '?').map(value => <option key={value}>{value}</option>)}
      </select></label>
      <button className="secondary" onClick={() => { setFilter(initialFilter); setSelection(undefined) }}>Reset</button>
    </section>
    <div className="atlas-stage">
      <section className="atlas-canvas" aria-label="Earth Explorer">
        <AtlasMap cases={visible} country={country} layers={layers} onCase={setSelection} onCountry={selectCountry} />
        <details className="atlas-layers"><summary>Layers</summary>
          {(Object.keys(layerNames) as (keyof Layers)[]).map(key => <label key={key}>
            <input type="checkbox" checked={layers[key]} onChange={event => setLayers({ ...layers, [key]: event.target.checked })} />
            {layerNames[key]}
          </label>)}
        </details>
      </section>
      <aside className="atlas-context" aria-label="Case context">
        <div className="atlas-panel-title"><h2>{selected ? 'Case context' : 'Cases'}</h2><small role="status">{visible.length} matched</small></div>
        {selected ? <div className="atlas-case-context">
          <button className="secondary" onClick={() => setSelection(undefined)}>← Results</button>
          <h3>{selected.title}</h3><span className="badge">{selected.status}</span>
          <p>{place(selected)}</p><p className="notes">{selected.story.location_note}</p>
          <p className="notes">{selected.summary}</p>
          <a className="button" href={`#cases/${selected.id}`}>Open case story</a>
        </div> : <ul className="atlas-results">
          {visible.map(record => <li key={record.id}><button className="atlas-result" onClick={() => setSelection(record.id)}>
            <strong>{record.title}</strong><small>{place(record)}</small>
            <small>{record.story.timeline[0]?.date || 'Date unknown'} · {record.story.category || 'Uncategorized'}</small>
          </button></li>)}
          {!visible.length && <li className="empty">No matching cases.</li>}
        </ul>}
      </aside>
    </div>
    <section className="atlas-time" aria-label="Case timeline">
      <div className="atlas-panel-title"><h2>Timeline <small>· Case density</small></h2>
        <div className="atlas-range">
          <label>From year<input type="number" min="1" max="9999" value={from} placeholder="Any"
            onChange={event => setFilter({ ...filter, from: event.target.value })} /></label>
          <label>Through year<input type="number" min="1" max="9999" value={to} placeholder="Any"
            onChange={event => setFilter({ ...filter, to: event.target.value })} /></label>
          <button className="secondary" onClick={() => setFilter({ ...filter, from: '', to: '' })}>All years</button>
        </div>
      </div>
      {invalid && <p role="alert" className="error">Enter a valid year range.</p>}
      <Histogram cases={base} from={from} to={to} select={(from, to) => setFilter(current => ({ ...current, from, to }))} />
      <ol className="atlas-events">{dated.map(({ record, event }, index) => <li key={`${record.id}-${index}`}>
        <button className="atlas-result" onClick={() => setSelection(record.id)}>
          <time dateTime={event.date}>{event.date}</time><strong>{event.title}</strong>
          <small>{record.title} · {event.classification}</small>
        </button>
      </li>)}</ol>
    </section>
  </div>
}
