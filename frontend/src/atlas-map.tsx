import { useEffect, useRef, useState } from 'react'
import type { FeatureCollection, Geometry, Position } from 'geojson'
import type { CircleLayerSpecification, GeoJSONSource, Map as GLMap } from 'maplibre-gl'
import countries from './countries.json'
import type { Case } from './explore'

export type Layers = { boundaries: boolean; cases: boolean; uncertainty: boolean; clusters: boolean }
export const defaultLayers: Layers = { boundaries: true, cases: true, uncertainty: true, clusters: true }
export const boundaries = countries as FeatureCollection<Geometry, { country: string; iso: string }>
export const countryNames = boundaries.features.map(feature => feature.properties.country).sort((a, b) => a.localeCompare(b))

type MapProps = {
  cases: Case[]
  focus?: Case
  layers?: Layers
  country?: string
  onCase?: (id: string) => void
  onCountry?: (country: string) => void
}

export function countryKey(value: string) {
  const name = value.trim().toLowerCase()
  return ['united states of america', 'usa', 'us'].includes(name) ? 'united states' : name
}

function position(record: Case): [number, number] | null {
  const { latitude, longitude } = record.story
  return latitude === null || longitude === null ? null : [longitude, latitude]
}

function points(cases: Case[]): FeatureCollection {
  return { type: 'FeatureCollection', features: cases.flatMap(record => {
    const coordinates = position(record)
    return coordinates ? [{ type: 'Feature', geometry: { type: 'Point', coordinates }, properties: { id: record.id } }] : []
  }) }
}

function uncertainty(cases: Case[]): FeatureCollection {
  return { type: 'FeatureCollection', features: cases.flatMap(record => {
    const coords = position(record)
    const radius = record.story.uncertainty_km
    if (!coords || !radius) return []
    const [lon, lat] = coords.map(degrees => degrees * Math.PI / 180)
    const angular = radius / 6371
    const coordinates = Array.from({ length: 64 }, (_, step) => {
      const bearing = -step * Math.PI / 32
      const y = Math.asin(Math.sin(lat) * Math.cos(angular) + Math.cos(lat) * Math.sin(angular) * Math.cos(bearing))
      const x = lon + Math.atan2(Math.sin(bearing) * Math.sin(angular) * Math.cos(lat), Math.cos(angular) - Math.sin(lat) * Math.sin(y))
      return [x * 180 / Math.PI, y * 180 / Math.PI]
    })
    coordinates.push(coordinates[0])
    return [{ type: 'Feature', geometry: { type: 'Polygon', coordinates: [coordinates] }, properties: {} }]
  }) }
}

const projected = ([longitude, latitude]: Position) => [(longitude + 180) * 2, (90 - latitude) * 2]
function shape(ring: Position[]) {
  return 'M' + ring.map(point => projected(point).join(',')).join('L') + 'Z'
}
const countryPaths = boundaries.features.flatMap(feature => {
  const { geometry, properties } = feature
  const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.type === 'MultiPolygon' ? geometry.coordinates : []
  return [{ ...properties, path: polygons.flatMap(polygon => polygon.map(shape)).join('') }]
})

function OfflineMap({ cases, focus, layers = defaultLayers, country, onCase, onCountry }: MapProps) {
  const target = focus ? position(focus) : null
  const [center, setCenter] = useState(target ? projected(target) : [360, 180])
  const [zoom, setZoom] = useState(target ? 6 : 1)
  const drag = useRef<{ x: number; y: number; moved: boolean } | null>(null)
  const width = 720 / zoom
  const height = 360 / zoom
  const left = Math.min(720 - width, Math.max(0, center[0] - width / 2))
  const top = Math.min(360 - height, Math.max(0, center[1] - height / 2))
  const move = (x: number, y: number) => setCenter(current => [
    Math.min(720, Math.max(0, current[0] + x)),
    Math.min(360, Math.max(0, current[1] + y)),
  ])
  const groups = new Map<string, { x: number; y: number; cases: Case[] }>()
  for (const record of layers.cases ? cases : []) {
    const coordinates = position(record)
    if (!coordinates) continue
    const [x, y] = projected(coordinates)
    const cell = 22 / zoom
    const key = layers.clusters ? `${Math.round(x / cell)}:${Math.round(y / cell)}` : record.id
    const group = groups.get(key)
    if (group) group.cases.push(record)
    else groups.set(key, { x, y, cases: [record] })
  }
  return <div className="offline-map">
    <svg viewBox={`${left} ${top} ${width} ${height}`} aria-label="Interactive offline world map"
      onPointerDown={event => { drag.current = { x: event.clientX, y: event.clientY, moved: false } }}
      onPointerUp={() => { if (!drag.current?.moved) drag.current = null }}
      onPointerLeave={() => { drag.current = null }}
      onPointerMove={event => {
        if (!event.buttons || !drag.current) return
        const dx = event.clientX - drag.current.x
        const dy = event.clientY - drag.current.y
        if (!drag.current.moved && Math.abs(dx) + Math.abs(dy) < 4) return
        const rect = event.currentTarget.getBoundingClientRect()
        const scale = Math.max(width / rect.width, height / rect.height)
        drag.current = { x: event.clientX, y: event.clientY, moved: true }
        move(-dx * scale, -dy * scale)
      }} onClickCapture={event => {
        if (drag.current?.moved) { event.stopPropagation(); drag.current = null }
      }}>
      <rect width="720" height="360" className="ocean" />
      {countryPaths.map(item => <path key={item.iso} d={item.path}
        className={`atlas-country${layers.boundaries ? ' boundaries' : ''}${countryKey(item.country) === countryKey(country || '') ? ' active' : ''}`}
        onClick={() => onCountry?.(item.country)}><title>{item.country}</title></path>)}
      {layers.uncertainty && uncertainty(cases).features.map((feature, index) => feature.geometry.type === 'Polygon'
        && feature.geometry.coordinates.map(ring => <path className="atlas-uncertainty" key={index} d={shape(ring)} />))}
      {[...groups.values()].map(group => {
        const { x, y, cases: members } = group
        function activate() {
          if (members.length > 1 && zoom < 16) { setCenter([x, y]); setZoom(Math.min(16, zoom * 2)) }
          else onCase?.(members[0].id)
        }
        return <g key={members[0].id} role={onCase ? 'button' : undefined} tabIndex={onCase ? 0 : undefined}
          aria-label={members.length > 1 ? `Zoom to ${members.length} cases` : members[0].title}
          className="atlas-dot" onClick={activate} onKeyDown={event => {
            if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); activate() }
          }}>
          <circle cx={x} cy={y} r={members.length > 1 ? 10 / zoom : 5 / zoom} />
          {members.length > 1 && <text x={x} y={y} fontSize={10 / zoom} textAnchor="middle" dominantBaseline="central">{members.length}</text>}
          <title>{members.map(item => item.title).join(', ')}</title>
        </g>
      })}
    </svg>
    <div className="map-zoom" aria-label="Offline map navigation">
      <button className="secondary" aria-label="Zoom in" disabled={zoom >= 16} onClick={() => setZoom(Math.min(16, zoom * 2))}>+</button>
      <button className="secondary" aria-label="Zoom out" disabled={zoom <= 1} onClick={() => setZoom(Math.max(1, zoom / 2))}>−</button>
    </div>
  </div>
}

export function AtlasMap(props: MapProps) {
  const [mode, setMode] = useState<'globe' | 'mercator' | 'offline'>(props.focus ? 'mercator' : 'globe')
  const [imagery, setImagery] = useState(false)
  const [failed, setFailed] = useState(false)
  const [ready, setReady] = useState(false)
  const node = useRef<HTMLDivElement>(null)
  const mapRef = useRef<GLMap | null>(null)
  const current = useRef(props)
  current.current = props
  const { focus, cases, country, layers = defaultLayers } = props
  const offline = mode === 'offline' || failed

  useEffect(() => {
    if (offline) return
    let disposed = false
    let map: GLMap | undefined
    let timer: ReturnType<typeof setTimeout> | undefined
    const container = node.current
    const fail = () => { if (!disposed) { setReady(false); setFailed(true) } }
    async function initialize() {
      const library = await import('maplibre-gl')
      if (disposed || !container) return
      library.setWorkerCount(1)
      const center = current.current.focus ? position(current.current.focus) : null
      map = new library.Map({
        container, center: center || [0, 15], zoom: center ? 5 : 1.15,
        maxZoom: 12, maxPitch: 0, dragRotate: false, touchPitch: false,
        renderWorldCopies: false, pixelRatio: Math.min(devicePixelRatio, 1.5),
        attributionControl: false, cancelPendingTileRequestsWhileZooming: true,
        canvasContextAttributes: { powerPreference: 'low-power' },
        style: {
          version: 8, projection: { type: 'globe' },
          sources: {
            countries: { type: 'geojson', data: boundaries },
            markers: { type: 'geojson', data: points([]), cluster: true, clusterRadius: 38, clusterMaxZoom: 8 },
            individual: { type: 'geojson', data: points([]) },
            uncertainty: { type: 'geojson', data: uncertainty([]) },
          },
          layers: [
            { id: 'ocean', type: 'background', paint: { 'background-color': '#0b1520' } },
            { id: 'countries', type: 'fill', source: 'countries', paint: { 'fill-color': '#233743' } },
            { id: 'selected-country', type: 'fill', source: 'countries', filter: ['==', ['get', 'country'], ''], paint: { 'fill-color': '#22536c' } },
            { id: 'borders', type: 'line', source: 'countries', paint: { 'line-color': '#4a6271', 'line-width': 0.65 } },
            { id: 'uncertainty', type: 'fill', source: 'uncertainty', paint: { 'fill-color': '#38bdf8', 'fill-opacity': 0.18 } },
            { id: 'uncertainty-outline', type: 'line', source: 'uncertainty', paint: { 'line-color': '#38bdf8', 'line-dasharray': [2, 2] } },
            { id: 'clusters', type: 'circle', source: 'markers', filter: ['has', 'point_count'], paint: {
              'circle-radius': ['step', ['get', 'point_count'], 9, 10, 13, 30, 18],
              'circle-color': '#075985', 'circle-stroke-width': 2, 'circle-stroke-color': '#7dd3fc',
            } },
            ...(['markers', 'individual'] as const).map<CircleLayerSpecification>(id => ({
              id, source: id, type: 'circle' as const, ...(id === 'markers' ? { filter: ['!', ['has', 'point_count']] } : {}),
              paint: { 'circle-radius': 5, 'circle-color': '#7dd3fc', 'circle-stroke-width': 2, 'circle-stroke-color': '#123348' },
            })),
          ],
        },
      })
      mapRef.current = map
      map.addControl(new library.NavigationControl({ showCompass: false }), 'top-right')
      map.on('webglcontextlost', fail)
      timer = setTimeout(fail, 7000)
      map.once('load', () => { clearTimeout(timer); if (!disposed) setReady(true) })
      map.on('click', event => {
        if (!map?.loaded()) return
        const [feature] = map.queryRenderedFeatures(event.point, { layers: ['clusters', 'markers', 'individual', 'countries'] })
        if (!feature) return
        if (feature.layer.id === 'clusters') {
          const source = map.getSource<GeoJSONSource>('markers')
          void source?.getClusterExpansionZoom(feature.properties.cluster_id).then(zoom => {
            if (!disposed && feature.geometry.type === 'Point') map?.easeTo({ center: feature.geometry.coordinates as [number, number], zoom })
          }).catch(() => undefined)
        } else if (feature.layer.id === 'countries') current.current.onCountry?.(feature.properties.country)
        else current.current.onCase?.(feature.properties.id)
      })
    }
    void initialize().catch(fail)
    return () => { disposed = true; clearTimeout(timer); mapRef.current = null; map?.remove() }
  }, [offline])

  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map || offline) return
    map.setProjection({ type: mode })
    map.getSource<GeoJSONSource>('markers')?.setData(points(cases))
    map.getSource<GeoJSONSource>('individual')?.setData(points(cases))
    map.getSource<GeoJSONSource>('uncertainty')?.setData(uncertainty(cases))
    map.setFilter('selected-country', ['==', ['get', 'country'], countryNames.find(name => countryKey(name) === countryKey(country || '')) || ''])
    const visibility = (id: string, value: boolean) => map.setLayoutProperty(id, 'visibility', value ? 'visible' : 'none')
    visibility('borders', layers.boundaries)
    visibility('markers', layers.cases && layers.clusters)
    visibility('clusters', layers.cases && layers.clusters)
    visibility('individual', layers.cases && !layers.clusters)
    visibility('uncertainty', layers.uncertainty)
    visibility('uncertainty-outline', layers.uncertainty)
  }, [cases, country, layers, mode, offline, ready])

  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map || offline) return
    if (imagery && !map.getSource('satellite')) {
      map.addSource('satellite', {
        type: 'raster', tileSize: 256, maxzoom: 8,
        tiles: ['https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/BlueMarble_NextGeneration/default/GoogleMapsCompatible_Level8/{z}/{y}/{x}.jpeg'],
      })
      map.addLayer({ id: 'satellite', type: 'raster', source: 'satellite', paint: { 'raster-opacity': 0.85 } }, 'selected-country')
    } else if (!imagery && map.getSource('satellite')) {
      map.removeLayer('satellite')
      map.removeSource('satellite')
    }
  }, [imagery, offline, ready])

  return <div className="atlas-map">
    {!offline && <div ref={node} className="gl-map" aria-label="Interactive Earth map" />}
    {(!ready || offline) && <OfflineMap {...props} key={focus?.id} />}
    <div className="map-mode" aria-label="Map renderer">
      {(['globe', 'mercator', 'offline'] as const).map(item => <button key={item} className="secondary" type="button"
        aria-pressed={(offline ? 'offline' : mode) === item} disabled={failed && item !== 'offline'}
        onClick={() => { if (item === 'offline') setReady(false); setMode(item) }}>
        {item === 'globe' ? 'Globe' : item === 'mercator' ? 'Flat map' : 'Offline map'}
      </button>)}
      {!focus && !offline && ready && <button className="secondary" type="button" aria-pressed={imagery}
        title="Requests basemap tiles from NASA. No case data is sent." onClick={() => setImagery(!imagery)}>Satellite (online)</button>}
    </div>
    <small className="map-credit">{failed && 'WebGL unavailable · '}Made with Natural Earth{!offline && ready && ' · MapLibre'}
      {imagery && !offline && ready && <> · <a href="https://earthdata.nasa.gov/gibs" target="_blank" rel="noreferrer">NASA GIBS / Blue Marble</a></>}
    </small>
  </div>
}
