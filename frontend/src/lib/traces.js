import { geoDistance } from 'd3-geo'

const EARTH_RADIUS_KM = 6371

/** One shape for the charts, whether a result is new or was stored before units and comparison existed. */
export function adaptTrace(trace, event) {
  const raw = trace.metrics
  const distance = raw.distance_km ?? geoDistance([event.longitude, event.latitude], [trace.longitude, trace.latitude]) * EARTH_RADIUS_KM
  const offset = (new Date(trace.start_time) - new Date(event.time)) / 1000
  const { values, step_seconds: step } = trace.series
  return {
    ...trace,
    distance,
    metrics: { ...raw, distance_km: distance, unit: raw.unit ?? 'counts', peak_amplitude: raw.peak_amplitude ?? raw.peak_amplitude_counts ?? null },
    offset, step, values,
    peak: values.reduce((peak, value) => Math.max(peak, Math.abs(value)), 0) || 1,
    envelope: trace.series.envelope ?? coarseEnvelope(values, step, offset),
  }
}

function coarseEnvelope(values, step, offset) {
  const size = Math.max(1, Math.round(1 / step))
  const result = []
  for (let index = 0; index < values.length; index += size) result.push(Math.max(...values.slice(index, index + size).map(Math.abs)))
  return { start_offset_seconds: offset, step_seconds: size * step, values: result }
}

export function strengthAt(envelope, time) {
  const position = (time - envelope.start_offset_seconds) / envelope.step_seconds
  const index = Math.floor(position)
  if (index < 0 || index >= envelope.values.length) return 0
  const next = envelope.values[index + 1] ?? envelope.values[index]
  return envelope.values[index] + (next - envelope.values[index]) * (position - index)
}

export function tracePath(trace, x, y0, height, peak = trace.peak) {
  let path = ''
  trace.values.forEach((value, index) => {
    path += `${index ? 'L' : 'M'}${x(trace.offset + index * trace.step).toFixed(1)},${(y0 - (value / peak) * height).toFixed(1)}`
  })
  return path
}
