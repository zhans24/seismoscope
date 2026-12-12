import { geoBounds } from 'd3-geo'
import codes from 'i18n-iso-countries/codes.json'
import { feature } from 'topojson-client'
import world from 'world-atlas/countries-110m.json'

const alpha2ByNumeric = new Map(codes.map(([alpha2, , numeric]) => [numeric, alpha2]))
const english = new Intl.DisplayNames(['en'], { type: 'region' })
// USGS spellings that differ from the CLDR names.
const codeByEnglishName = new Map([
  ...codes.map(([alpha2]) => [english.of(alpha2), alpha2]),
  ['Turkey', 'TR'], ['Burma', 'MM'], ['Burma (Myanmar)', 'MM'], ['Myanmar', 'MM'], ['Czech Republic', 'CZ'], ['Russia', 'RU'], ['Bosnia and Herzegovina', 'BA'], ['Democratic Republic of the Congo', 'CD'],
])

export const countries = feature(world, world.objects.countries).features.map((country) => ({
  key: country.id ?? country.properties.name,
  alpha2: alpha2ByNumeric.get(country.id) ?? null,
  englishName: country.properties.name,
  shape: country,
}))

export function countryName(country, locale) {
  return country.alpha2 ? new Intl.DisplayNames([locale], { type: 'region' }).of(country.alpha2) : country.englishName
}

export function translateCountry(name, locale) {
  const code = codeByEnglishName.get(name)
  return code ? new Intl.DisplayNames([locale], { type: 'region' }).of(code) : name
}

export function countryBounds(country) {
  const [[west, south], [east, north]] = geoBounds(country.shape)
  // Russia, Fiji and the USA cross the antimeridian: keep the box continuous.
  return { min_latitude: south, max_latitude: north, min_longitude: west, max_longitude: west > east ? east + 360 : east }
}
