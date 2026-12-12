<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import CatalogueFilters from '../components/CatalogueFilters.vue'
import PagerNav from '../components/PagerNav.vue'
import StateMessage from '../components/StateMessage.vue'
import WorldMap from '../components/WorldMap.vue'
import { request } from '../lib/api'
import { filterProblem, filters, queryParams, selectCountry } from '../lib/filters'
import { useFormat } from '../lib/format'

const LIMIT = 500
const PAGE_SIZE = 15
const { t } = useI18n()
const router = useRouter()
const format = useFormat()

const state = ref('loading')
const slow = ref(false)
const error = ref(null)
const events = ref([])
const truncated = ref(false)
const page = ref(1)
const sort = ref({ field: 'time', descending: true })
let controller

const COLUMNS = { time: 'time', magnitude: 'magnitude', place: 'epicentre', depth_km: 'depth' }
const strongest = computed(() => events.value.reduce((best, event) => (event.magnitude ?? -9) > (best?.magnitude ?? -9) ? event : best, null))
const sorted = computed(() => {
  const { field, descending } = sort.value
  const direction = descending ? -1 : 1
  return [...events.value].sort((a, b) => {
    if (a[field] == null || b[field] == null) return (a[field] == null) - (b[field] == null)
    return direction * (typeof a[field] === 'string' ? a[field].localeCompare(b[field]) : a[field] - b[field])
  })
})
const visible = computed(() => sorted.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE))
watch(sort, () => { page.value = 1 })

const sortBy = (field) => { sort.value = { field, descending: sort.value.field === field ? !sort.value.descending : field !== 'place' } }
const open = (event) => router.push({ name: 'event', params: { id: event.id } })

async function load() {
  if (filterProblem()) return
  controller?.abort()
  controller = new AbortController()
  const { signal } = controller
  state.value = 'loading'
  slow.value = false
  const timer = setTimeout(() => { if (!signal.aborted) slow.value = true }, 8000)
  try {
    const data = await request('/events', { params: queryParams(LIMIT), signal })
    events.value = data.items
    truncated.value = data.truncated
    page.value = 1
    state.value = data.items.length ? 'ready' : 'empty'
  } catch (cause) {
    if (signal.aborted) return
    events.value = []
    error.value = cause
    state.value = 'error'
  } finally {
    clearTimeout(timer)
  }
}

function searchCountry(country) {
  selectCountry(country)
  load()
}

onMounted(load)
onBeforeUnmount(() => controller?.abort())
</script>

<template>
  <div class="page">
    <header class="page-head">
      <div><h1>{{ t('catalogue.title') }}</h1><p>{{ t('catalogue.lead') }}</p></div>
      <dl class="figures-row" aria-live="polite">
        <div><dt>{{ t('catalogue.found') }}</dt><dd>{{ state === 'loading' ? '—' : `${format.number(events.length)}${truncated ? '+' : ''}` }}</dd></div>
        <div><dt>{{ t('catalogue.strongest') }}</dt><dd>{{ state === 'loading' ? '—' : format.magnitude(strongest?.magnitude) }}</dd></div>
      </dl>
    </header>
    <CatalogueFilters :loading="state === 'loading'" @apply="load" />
    <p v-if="filters.region === 'country'" class="hint">{{ t('catalogue.countryNote') }}</p>

    <div class="map-frame">
      <WorldMap :events="events" :country="filters.country" @select-country="searchCountry" @select-event="open" />
      <p v-if="state === 'loading'" class="map-status" role="status">{{ t(slow ? 'catalogue.slow' : 'catalogue.searching') }}</p>
    </div>

    <StateMessage v-if="state === 'error'" error :title="t('catalogue.failed')" :text="format.error(error)"><button class="button" @click="load">{{ t('common.retry') }}</button></StateMessage>
    <StateMessage v-else-if="state === 'empty'" :title="t('catalogue.emptyTitle')" :text="t('catalogue.emptyText')" />
    <section v-else-if="events.length" :aria-busy="state === 'loading'">
      <p v-if="truncated" class="hint">{{ t('catalogue.truncated', { n: format.number(LIMIT) }) }}</p>
      <table class="data-table event-table">
        <thead><tr><th v-for="(label, field) in COLUMNS" :key="field" scope="col" :class="field" :aria-sort="sort.field === field ? (sort.descending ? 'descending' : 'ascending') : undefined"><button type="button" :title="t('catalogue.sort', { column: t(`catalogue.${label}`).toLowerCase() })" @click="sortBy(field)">{{ t(`catalogue.${label}`) }}</button></th></tr></thead>
        <tbody>
          <tr v-for="event in visible" :key="event.id" @click="open(event)">
            <td class="time"><time :datetime="event.time">{{ format.time(event.time) }}</time></td>
            <td class="magnitude">{{ format.magnitude(event.magnitude) }}</td>
            <td class="place"><RouterLink :to="{ name: 'event', params: { id: event.id } }" @click.stop>{{ format.place(event.place) }}</RouterLink></td>
            <td class="depth_km">{{ format.km(event.depth_km) }}</td>
          </tr>
        </tbody>
      </table>
      <PagerNav v-model="page" :total="events.length" :size="PAGE_SIZE" :label="t('catalogue.pages')" />
    </section>
  </div>
</template>
