import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { translateCountry } from './countries'

const COMPASS = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW']
const COMPASS_RU = ['С', 'ССВ', 'СВ', 'ВСВ', 'В', 'ВЮВ', 'ЮВ', 'ЮЮВ', 'Ю', 'ЮЮЗ', 'ЮЗ', 'ЗЮЗ', 'З', 'ЗСЗ', 'СЗ', 'ССЗ']
const missing = (value) => value === null || value === undefined || Number.isNaN(value)

export function useFormat() {
  const { t, te, locale } = useI18n()
  const dateTime = computed(() => new Intl.DateTimeFormat(locale.value, { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone: 'UTC' }))
  const day = computed(() => new Intl.DateTimeFormat(locale.value, { day: 'numeric', month: 'short', timeZone: 'UTC' }))

  const number = (value, digits = 0) => missing(value) ? '—' : new Intl.NumberFormat(locale.value, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value)
  /** Three significant digits: amplitudes span many orders of magnitude. */
  const significant = (value) => {
    if (missing(value)) return '—'
    const tiny = value !== 0 && Math.abs(value) < 0.001
    return new Intl.NumberFormat(locale.value, { maximumSignificantDigits: 3, notation: tiny ? 'scientific' : 'standard' }).format(value)
  }
  const signed = (value, digits = 1) => {
    if (missing(value)) return '—'
    const rounded = Number(value.toFixed(digits))
    return `${rounded > 0 ? '+' : rounded < 0 ? '−' : ''}${number(Math.abs(rounded), digits)}`
  }

  /** USGS writes places in English: "45 km SSW of Murghob, Tajikistan". */
  function place(value) {
    if (!value) return t('common.unknownPlace')
    if (locale.value === 'en') return value
    const parts = value.match(/^(\d+) km ([NSEW]{1,3}) of (.+)$/)
    const name = (parts ? parts[3] : value).replace(/, ([^,]+)$/, (_, country) => `, ${translateCountry(country, locale.value)}`)
    return parts ? `${parts[1]} км на ${COMPASS_RU[COMPASS.indexOf(parts[2])] ?? parts[2]} от ${name}` : name
  }

  return {
    number, significant, signed, place,
    time: (value) => value ? dateTime.value.format(new Date(value)) : '—',
    date: (value) => value ? day.value.format(new Date(value)) : '—',
    magnitude: (value) => missing(value) ? '—' : `M ${number(value, 1)}`,
    km: (value) => missing(value) ? '—' : t('units.km', { value: number(value) }),
    seconds: (value, digits = 1) => missing(value) ? '—' : t('units.s', { value: number(value, digits) }),
    unit: (value) => value === 'um/s' ? t('units.velocity') : t('units.counts'),
    azimuth: (value) => missing(value) ? '—' : `${number(value)}° ${(locale.value === 'ru' ? COMPASS_RU : COMPASS)[Math.round(value / 22.5) % 16]}`,
    error: (cause) => te(`errors.${cause?.code}`) ? t(`errors.${cause.code}`) : t('errors.server'),
  }
}
