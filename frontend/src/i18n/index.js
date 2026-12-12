import { createI18n } from 'vue-i18n'
import en from './en.json'
import ru from './ru.json'

export const LOCALES = ['ru', 'en']
const STORAGE_KEY = 'seismoscope.locale'

// Russian has three plural forms: 1 событие, 2 события, 5 событий.
function russianPlural(choice, choicesLength) {
  if (choicesLength < 3) return choice === 1 ? 0 : 1
  const tens = Math.abs(choice) % 100
  const ones = tens % 10
  if (tens > 10 && tens < 20) return 2
  if (ones === 1) return 0
  return ones >= 2 && ones <= 4 ? 1 : 2
}

function stored() {
  try {
    return localStorage.getItem(STORAGE_KEY)
  } catch {
    return null
  }
}

function initialLocale() {
  const saved = stored()
  if (LOCALES.includes(saved)) return saved
  const russianSpeaking = ['ru', 'kk', 'be', 'ky', 'uk', 'uz', 'tg']
  return russianSpeaking.includes(navigator.language?.slice(0, 2)) ? 'ru' : 'en'
}

export const i18n = createI18n({
  legacy: false,
  locale: initialLocale(),
  fallbackLocale: 'en',
  messages: { ru, en },
  pluralRules: { ru: russianPlural },
})

export function setLocale(locale) {
  i18n.global.locale.value = locale
  document.documentElement.lang = locale
  try {
    localStorage.setItem(STORAGE_KEY, locale)
  } catch {
    // Private mode: the choice lasts until the tab is closed.
  }
}

document.documentElement.lang = i18n.global.locale.value
