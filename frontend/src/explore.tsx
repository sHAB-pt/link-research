import { useState } from 'react'
import { land } from './world-land'

export type StoryEvent = { date: string; title: string; description: string; classification: string }
export type Story = {
  country: string; region: string; location_note: string; latitude: number | null
  longitude: number | null; topic: string; analysis: string; timeline: StoryEvent[]
}
export type Case = { id: string; title: string; summary: string; status: string; story: Story }

export function place(record: Case) {
  return [record.story.region, record.story.country].filter(Boolean).join(', ') || 'Location unknown'
}

export function marker(record: Case) {
  const { latitude, longitude } = record.story
  if (latitude === null || longitude === null) return null
  return { x: (longitude + 180) * 2, y: (90 - latitude) * 2 }
}

export function WorldMap({ cases, focus }: { cases: Case[]; focus?: Case }) {
  const point = focus ? marker(focus) : null
  const zoom = point ? 3 : 1
  const left = point ? Math.min(480, Math.max(0, point.x - 120)) : 0
  const top = point ? Math.min(240, Math.max(0, point.y - 60)) : 0
  return <figure className="earth">
    <svg viewBox={`${left} ${top} ${720 / zoom} ${360 / zoom}`} aria-label="World map of approximate case locations">
      <title>World map of approximate case locations</title>
      <rect width="720" height="360" className="ocean" />
      <path className="graticule" d="M60 0V360 M120 0V360 M180 0V360 M240 0V360 M300 0V360 M360 0V360 M420 0V360 M480 0V360 M540 0V360 M600 0V360 M660 0V360 M0 60H720 M0 120H720 M0 180H720 M0 240H720 M0 300H720" />
      <path d={land} className="land" />
      {cases.map(record => {
        const position = marker(record)
        if (!position) return null
        const title = `${record.title} · ${place(record)} · Approximate marker`
        const dot = <><title>{title}</title><circle cx={position.x} cy={position.y} r={13 / zoom} className="marker-hit" />
          <circle cx={position.x} cy={position.y} r={7 / zoom} className="marker-ring" />
          <circle cx={position.x} cy={position.y} r={3.5 / zoom} className="marker-dot" /></>
        return focus ? <g key={record.id}>{dot}</g> :
          <a key={record.id} href={`#cases/${record.id}`} aria-label={title} className="map-link">{dot}</a>
      })}
    </svg>
    <figcaption><span>{point || !focus ? 'Approximate case markers' : 'No location marker available'}</span>
      <span>Made with Natural Earth</span></figcaption>
  </figure>
}

type Filter = { country: string; region: string; from: string; to: string }
const initialFilter: Filter = { country: '', region: '', from: '', to: '' }

function values(cases: Case[], field: 'country' | 'region') {
  return [...new Set(cases.map(item => item.story[field]))].sort((a, b) => a.localeCompare(b))
}

export function Explore({ cases }: { cases: Case[] }) {
  const [filter, setFilter] = useState(initialFilter)
  const { country, region, from, to } = filter
  const countries = values(cases, 'country')
  const countryCases = cases.filter(record => !country || (country === '?' ? !record.story.country : country === record.story.country))
  const regions = values(countryCases, 'region')
  const invalidRange = !!(from && to && Number(from) > Number(to))
  const visible = countryCases.filter(record => {
    if (invalidRange || (region && (region === '?' ? record.story.region : region !== record.story.region))) return false
    return (!from && !to) || record.story.timeline.some(event => {
      const year = Number(event.date.slice(0, 4))
      return (!from || year >= Number(from)) && (!to || year <= Number(to))
    })
  })
  const dated = visible.flatMap(record => record.story.timeline
    .filter(event => (!from || Number(event.date.slice(0, 4)) >= Number(from)) &&
                     (!to || Number(event.date.slice(0, 4)) <= Number(to)))
    .map(event => ({ record, event })))
    .sort((a, b) => a.event.date.localeCompare(b.event.date))
  const undated = visible.filter(record => record.story.timeline.length === 0)
  return <>
    <section className="explore-filters card" aria-label="Explore filters">
      <label>Country<select value={country} onChange={event => setFilter({ ...filter, country: event.target.value, region: '' })}>
        <option value="">All countries</option>
        {countries.map(value => <option value={value || '?'} key={value}>{value || 'Unknown country'}</option>)}
      </select></label>
      <label>Region<select value={region} onChange={event => setFilter({ ...filter, region: event.target.value })}>
        <option value="">All regions</option>
        {regions.map(value => <option value={value || '?'} key={value}>{value || 'Unknown region'}</option>)}
      </select></label>
      <label>From year<input type="number" min="1" max="9999" placeholder="Any year" value={from}
        onChange={event => setFilter({ ...filter, from: event.target.value })} /></label>
      <label>Through year<input type="number" min="1" max="9999" placeholder="Any year" value={to}
        onChange={event => setFilter({ ...filter, to: event.target.value })} /></label>
      <button className="secondary" onClick={() => setFilter(initialFilter)}>Reset filters</button>
    </section>
    {invalidRange && <p className="error" role="alert">The starting year must be at or before the ending year.</p>}
    <div className="explore-grid">
      <section className="card map-card">
        <div className="section-heading"><h2>Global map</h2><small>{visible.filter(marker).length} mapped</small></div>
        <WorldMap cases={visible} />
      </section>
      <section className="card explore-timeline">
        <div className="section-heading"><h2>Timeline</h2><small role="status">{visible.length} {visible.length === 1 ? 'case' : 'cases'}</small></div>
        {visible.length === 0 && <p className="empty">No cases match these filters.</p>}
        <ol className="time-list">
          {dated.map(({ record, event }, index) => <li key={`${record.id}-${index}`}>
            <time dateTime={event.date}>{event.date}</time>
            <a href={`#cases/${record.id}`}>{record.title}</a>
            <p>{event.title}</p><small>{place(record)}</small>
          </li>)}
          {undated.map(record => <li key={record.id}>
            <small>Date unknown</small><a href={`#cases/${record.id}`}>{record.title}</a><small>{place(record)}</small>
          </li>)}
        </ol>
      </section>
    </div>
  </>
}
