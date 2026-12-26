import {
  AttributionControl,
  type GeoJSONSource,
  LngLatBounds,
  Map as MapLibre,
  type MapLayerMouseEvent,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
} from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { Place, Trip } from '../lib/api'
import { clock } from '../lib/clock'
import { isSmallScreen } from '../lib/screen'
import { dayTime, duration, routeName, shortPlace, zoneName } from '../lib/format'
import { type HeatLayer, LEVEL_COLOR, LEVEL_LABEL, LEVELS } from '../lib/risk'
import type { HeatField } from './heatField'
import { truckPath } from './truckPath'

setWorkerUrl(workerUrl)

const STYLE = 'https://tiles.openfreemap.org/styles/positron'
const HEAT = 'heat'
const EMPTY = { type: 'FeatureCollection' as const, features: [] }

const levelColor = [
  'match',
  ['get', 'level'],
  ...LEVELS.flatMap((level) => [level, LEVEL_COLOR[level]]),
  LEVEL_COLOR.unknown,
] as unknown as string

type Props = {
  trip: Trip | null
  field: HeatField | null
  layer: HeatLayer
  selectedId: string | null
  onSelect: (routeId: string) => void
  /** Checkpoint picked in the list. A new object each time, so repeats work. */
  focus: { index: number } | null
  /** Marked on the map, in the form as well as in the results. */
  origin: Place | null
  destination: Place | null
  /** Set while the driver is choosing a place on the map. Other clicks are ignored then. */
  onPick: ((lat: number, lon: number) => void) | null
}

/** Keeps routes clear of the floating panel and timeline. */
function padding() {
  const wide = !isSmallScreen()
  return wide
    ? { top: 60, right: 80, bottom: 210, left: 480 }
    : { top: 50, right: 56, bottom: 185, left: 56 }
}

function element(className: string, text = '') {
  const node = document.createElement('div')
  node.className = className
  node.textContent = text
  return node
}

function MapView({ trip, field, layer, selectedId, onSelect, focus, origin, destination, onPick }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const [map, setMap] = useState<MapLibre | null>(null)
  const [failed, setFailed] = useState(false)
  const popup = useRef<Popup | null>(null)
  const select = useRef(onSelect)
  const pick = useRef(onPick)
  useEffect(() => {
    select.current = onSelect
    pick.current = onPick
  })

  const index = trip?.routes.findIndex((route) => route.id === selectedId) ?? -1
  const selected = trip && index >= 0 ? trip.routes[index] : null

  // Create the map once.
  useEffect(() => {
    let instance: MapLibre
    try {
      instance = new MapLibre({
        container: container.current!,
        style: STYLE,
        bounds: [-124, 25, -67, 49],
        fitBoundsOptions: {
          padding: isSmallScreen() ? 12 : { top: 24, right: 24, bottom: 24, left: 460 },
        },
        attributionControl: false,
        dragRotate: false,
        pitchWithRotate: false,
      })
    } catch {
      // Only happens once, when the browser has no WebGL.
      // oxlint-disable-next-line react/set-state-in-effect
      setFailed(true)
      return
    }
    instance.touchZoomRotate.disableRotation()
    instance.addControl(new NavigationControl({ showCompass: false }), 'top-right')
    // On small screens the panel covers the bottom corner, so the credit sits at the top.
    const small = isSmallScreen()
    instance.addControl(new AttributionControl({ compact: small }), small ? 'top-right' : 'bottom-right')
    instance.on('load', () => {
      if (small) {
        container.current?.querySelector('.maplibregl-ctrl-attrib')?.classList.remove('maplibregl-compact-show')
      }
      instance.addSource('routes', { type: 'geojson', data: EMPTY })
      instance.addSource('checkpoints', { type: 'geojson', data: EMPTY })
      const round = { 'line-cap': 'round', 'line-join': 'round' } as const
      const width = (thin: number, wide: number) =>
        ['interpolate', ['linear'], ['zoom'], 4, thin, 10, wide] as unknown as number
      const isSelected = ['==', ['get', 'selected'], true] as never
      const isOther = ['==', ['get', 'selected'], false] as never
      instance.addLayer({
        id: 'other-casing', type: 'line', source: 'routes', filter: isOther, layout: round,
        paint: { 'line-color': '#fff', 'line-width': width(4, 8), 'line-opacity': 0.8 },
      })
      instance.addLayer({
        id: 'other', type: 'line', source: 'routes', filter: isOther, layout: round,
        paint: { 'line-color': levelColor, 'line-width': width(2, 4), 'line-opacity': 0.5 },
      })
      instance.addLayer({
        id: 'selected-casing', type: 'line', source: 'routes', filter: isSelected, layout: round,
        paint: { 'line-color': '#fff', 'line-width': width(7.5, 13) },
      })
      instance.addLayer({
        id: 'selected', type: 'line', source: 'routes', filter: isSelected, layout: round,
        paint: { 'line-color': levelColor, 'line-width': width(4, 7.5) },
      })
      instance.addLayer({
        id: 'route-hit', type: 'line', source: 'routes',
        paint: { 'line-color': '#000', 'line-opacity': 0, 'line-width': 22 },
      })
      instance.addLayer({
        id: 'checkpoints', type: 'circle', source: 'checkpoints',
        paint: {
          'circle-radius': width(2.5, 7),
          'circle-color': '#fff',
          'circle-stroke-color': levelColor,
          'circle-stroke-width': width(1.5, 3),
        },
      })
      instance.addLayer({
        id: 'checkpoint-hit', type: 'circle', source: 'checkpoints',
        paint: { 'circle-radius': 13, 'circle-opacity': 0 },
      })
      for (const id of ['route-hit', 'checkpoint-hit']) {
        instance.on('mouseenter', id, () => (instance.getCanvas().style.cursor = 'pointer'))
        instance.on('mouseleave', id, () => (instance.getCanvas().style.cursor = ''))
      }
      instance.on('click', 'route-hit', (event: MapLayerMouseEvent) => {
        if (pick.current) return
        const [checkpoint] = instance.queryRenderedFeatures(event.point, { layers: ['checkpoint-hit'] })
        const id = event.features?.[0].properties.route
        if (!checkpoint && id) select.current(id)
      })
      instance.on('click', ({ lngLat }) => {
        const { lat, lng } = lngLat.wrap()
        pick.current?.(lat, lng)
      })
      setMap(instance)
    })
    return () => {
      setMap(null)
      instance.remove()
    }
  }, [])

  // Frame each new trip.
  const tripId = trip?.id
  useEffect(() => {
    if (!map || !trip) return
    const bounds = new LngLatBounds()
    for (const route of trip.routes)
      for (const segment of route.segments) segment.coordinates.forEach((at) => bounds.extend(at))
    map.fitBounds(bounds, { padding: padding(), duration: 1100 })
    // Changing the spacing keeps the trip id, so it does not move the map.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [map, tripId])

  // Route lines, coloured by risk.
  useEffect(() => {
    if (!map) return
    map.getSource<GeoJSONSource>('routes')!.setData({
      type: 'FeatureCollection',
      features: (trip?.routes ?? []).flatMap((route) =>
        route.segments.map(({ level, coordinates }) => ({
          type: 'Feature' as const,
          properties: { level, route: route.id, selected: route.id === selectedId },
          geometry: { type: 'LineString' as const, coordinates },
        })),
      ),
    })
    map.getSource<GeoJSONSource>('checkpoints')!.setData({
      type: 'FeatureCollection',
      features: (selected?.checkpoints ?? []).map((point, i) => ({
        type: 'Feature' as const,
        properties: { level: point.level, index: i },
        geometry: { type: 'Point' as const, coordinates: [point.lon, point.lat] },
      })),
    })
  }, [map, trip, selected, selectedId])

  // Origin and destination.
  useEffect(() => {
    if (!map) return
    const markers = [origin, destination].map(
      (place, i) =>
        place &&
        new Marker({ element: element(`pin ${i ? 'pin-end' : ''}`, shortPlace(place.label)), anchor: 'bottom' })
          .setLngLat([place.lon, place.lat])
          .addTo(map),
    )
    return () => markers.forEach((marker) => marker?.remove())
  }, [map, origin, destination])

  // A tag on each route.
  useEffect(() => {
    if (!map || !trip) return
    const markers = trip.routes.map((route, i) => {
      // Spread along the routes, so tags do not pile up where roads meet.
      const at = truckPath(route, trip.departure)
      const { position } = at((route.duration_seconds / 3600) * [0.5, 0.42, 0.58][i % 3])
      const tag = document.createElement('button')
      tag.type = 'button'
      tag.className = `route-tag ${route.id === selectedId ? 'is-selected' : ''}`
      tag.textContent = `${routeName(i)} · ${duration(route.duration_seconds)}`
      tag.style.setProperty('--level', LEVEL_COLOR[route.worst_level])
      tag.setAttribute('aria-label', `Show route ${routeName(i)}`)
      tag.addEventListener('click', (event) => {
        event.stopPropagation()
        select.current(route.id)
      })
      return new Marker({ element: tag }).setLngLat(position).addTo(map)
    })
    return () => markers.forEach((marker) => marker.remove())
  }, [map, trip, selectedId])

  // Checkpoint details.
  const showCheckpoint = useMemo(() => {
    if (!map || !selected || !trip) return null
    return (i: number) => {
      const point = selected.checkpoints[i]
      const zone = trip.origin.time_zone
      const body = element('checkpoint')
      const title = element('checkpoint-title', `Mile ${Math.round(point.mile)}`)
      const level = element('level', LEVEL_LABEL[point.level])
      level.style.setProperty('--level', LEVEL_COLOR[point.level])
      title.append(level)
      body.append(title, element('checkpoint-eta', `${dayTime(point.eta, zone)} ${zoneName(point.eta, zone)}`))
      const list = document.createElement('dl')
      const rows: [string, number | null, string][] = [
        ['Wind', point.wind, 'mph'],
        ['Gusts', point.gust, 'mph'],
        ['Rain', point.rain, 'in/hr'],
        ['Snow', point.snow, 'in/hr'],
      ]
      for (const [name, value, unit] of rows) {
        const row = document.createElement('div')
        const term = document.createElement('dt')
        const detail = document.createElement('dd')
        term.textContent = name
        detail.textContent = value === null ? 'No data' : `${value} ${unit}`
        row.append(term, detail)
        list.append(row)
      }
      body.append(list, ...point.reasons.map((reason) => element('checkpoint-reason', reason)))
      popup.current?.remove()
      popup.current = new Popup({ offset: 12, maxWidth: '260px', closeButton: true })
        .setLngLat([point.lon, point.lat])
        .setDOMContent(body)
        .addTo(map)
    }
  }, [map, selected, trip])

  useEffect(() => {
    if (!map || !showCheckpoint) return
    const open = (event: MapLayerMouseEvent) => {
      if (!pick.current) showCheckpoint(event.features![0].properties.index as number)
    }
    map.on('click', 'checkpoint-hit', open)
    return () => {
      map.off('click', 'checkpoint-hit', open)
      popup.current?.remove()
    }
  }, [map, showCheckpoint])

  useEffect(() => {
    const point = focus && selected?.checkpoints[focus.index]
    if (!map || !point || !showCheckpoint) return
    showCheckpoint(focus.index)
    map.easeTo({
      center: [point.lon, point.lat],
      zoom: Math.max(map.getZoom(), 7),
      padding: padding(),
      duration: 700,
    })
    // Padding set by easeTo sticks to the camera, so clear it afterwards.
    map.once('moveend', () => map.setPadding({ top: 0, right: 0, bottom: 0, left: 0 }))
    // Only a new pick should move the map.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [focus])

  // Weather layer: an image that repaints as the clock moves.
  useEffect(() => {
    if (!map || !field) return
    const firstLabel = map.getStyle().layers.find((one) => one.type === 'symbol')?.id
    field.draw(clock.get(), layer)
    map.addSource(HEAT, { type: 'canvas', canvas: field.canvas, coordinates: field.corners, animate: false })
    map.addLayer(
      { id: HEAT, type: 'raster', source: HEAT, paint: { 'raster-fade-duration': 0 } },
      map.getLayer('other-casing') ? 'other-casing' : firstLabel,
    )
    let frame = 0
    const paint = () => {
      frame = 0
      field.draw(clock.get(), layer)
      const source = map.getSource(HEAT) as unknown as { play(): void; pause(): void }
      source.play()
      map.once('render', () => source.pause())
      map.triggerRepaint()
    }
    const unsubscribe = clock.subscribe(() => {
      frame ||= requestAnimationFrame(paint)
    })
    return () => {
      unsubscribe()
      cancelAnimationFrame(frame)
      if (!map.style) return // the map itself was removed
      if (map.getLayer(HEAT)) map.removeLayer(HEAT)
      if (map.getSource(HEAT)) map.removeSource(HEAT)
    }
  }, [map, field, layer])

  // The truck follows the clock along the selected route.
  useEffect(() => {
    if (!map || !selected || !trip) return
    const at = truckPath(selected, trip.departure)
    const marker = new Marker({ element: element('truck') })
      .setLngLat(at(clock.get()).position)
      .addTo(map)
    const unsubscribe = clock.subscribe(() => marker.setLngLat(at(clock.get()).position))
    return () => {
      unsubscribe()
      marker.remove()
    }
  }, [map, selected, trip])

  return (
    <div className="map-area">
      <div ref={container} className="map" role="region" aria-label="Route map" />
      {failed && <p className="map-failed">This browser cannot draw the map, but the results still work.</p>}
    </div>
  )
}

export default MapView
