import { reactive } from 'vue'
import { countryBounds } from './countries'

const DAY = 86400000

/** Value for <input type="datetime-local">. All times in the interface are UTC. */
const toInput = (date) => date.toISOString().slice(0, 16)
const fromInput = (value) => new Date(`${value}Z`)

function lastDays(days) {
  const end = new Date()
  // Five-minute steps let identical searches share the server cache.
  end.setUTCMinutes(Math.floor(end.getUTCMinutes() / 5) * 5, 0, 0)
  return { start: toInput(new Date(end - days * DAY)), end: toInput(end) }
}

/** One selection for the catalogue and the statistics page. */
export const filters = reactive({
  ...lastDays(7),
  minMagnitude: 4.5, maxMagnitude: '', minDepth: '', maxDepth: '',
  region: 'world', country: null, place: null, radius: 500,
})

export const setPeriod = (days) => Object.assign(filters, lastDays(days))

export function clearRegion() {
  Object.assign(filters, { region: 'world', country: null, place: null })
}

export function selectCountry(country) {
  Object.assign(filters, { region: 'country', country, place: null })
}

export function selectPlace(place) {
  Object.assign(filters, { region: 'place', place, country: null })
}

/** Name of the first rule the form breaks, or null. */
export function filterProblem() {
  const exceeds = (low, high) => low !== '' && high !== '' && Number(low) > Number(high)
  if (!filters.start || !filters.end || fromInput(filters.start) >= fromInput(filters.end)) return 'period'
  if (exceeds(filters.minMagnitude, filters.maxMagnitude)) return 'magnitude'
  if (exceeds(filters.minDepth, filters.maxDepth)) return 'depth'
  if (filters.region === 'country' && !filters.country) return 'country'
  if (filters.region === 'place' && !filters.place) return 'place'
  return null
}

export function queryParams(limit) {
  const params = { start: fromInput(filters.start).toISOString(), end: fromInput(filters.end).toISOString(), limit }
  const optional = { min_magnitude: filters.minMagnitude, max_magnitude: filters.maxMagnitude, min_depth_km: filters.minDepth, max_depth_km: filters.maxDepth }
  for (const [name, value] of Object.entries(optional)) if (value !== '' && value !== null) params[name] = value
  if (filters.region === 'country') Object.assign(params, countryBounds(filters.country))
  if (filters.region === 'place') Object.assign(params, { latitude: filters.place.latitude, longitude: filters.place.longitude, radius_km: filters.radius })
  return params
}
