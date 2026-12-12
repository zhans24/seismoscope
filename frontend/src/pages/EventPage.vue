<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { geoDistance } from 'd3-geo'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import PlaceSearch from '../components/PlaceSearch.vue'
import StateMessage from '../components/StateMessage.vue'
import StationMap from '../components/StationMap.vue'
import { post, request } from '../lib/api'
import { filters } from '../lib/filters'
import { useFormat } from '../lib/format'

const props = defineProps({ id: { type: String, required: true } })
const { t } = useI18n()
const router = useRouter()
const format = useFormat()

const MAX_STATIONS = 10
const NEAREST = 6
const ENOUGH_STATIONS = 5
const MAX_AUTO_RADIUS = 6000
const CHANNELS = ['BHZ', 'BHN', 'BHE', 'HHZ', 'SHZ']
const event = ref(null)
const eventError = ref(null)
const search = ref({ around: 'epicentre', place: filters.place, radius: 1500, channel: 'BHZ' })
const stations = ref([])
const stationState = ref('loading')
const stationError = ref(null)
const searchedChannel = ref('BHZ')
const selected = ref([])
const options = ref({ seconds_before: 60, seconds_after: 300, filter_low_hz: 0.5, filter_high_hz: 8, normalize: false, denoise: false })
const autoWindow = ref(true)
const sending = ref(false)
const sendError = ref(null)
let controller

const keyOf = (station) => `${station.network}.${station.station}`
const toEpicentre = (station) => geoDistance([event.value.longitude, event.value.latitude], [station.longitude, station.latitude]) * 6371
const listed = computed(() => stations.value.map((station) => ({ ...station, key: keyOf(station), epicentral: toEpicentre(station), selected: selected.value.includes(keyOf(station)) })))
const chosen = computed(() => listed.value.filter((station) => station.selected))
const canSearch = computed(() => search.value.around === 'epicentre' || Boolean(search.value.place))
const invalidBand = computed(() => Number(options.value.filter_low_hz) >= Number(options.value.filter_high_hz))

// The window must hold the S wave and the strongest shaking at the farthest station.
watch([chosen, autoWindow], () => {
  if (!autoWindow.value || !chosen.value.length) return
  const farthest = Math.max(...chosen.value.map((station) => station.epicentral))
  options.value.seconds_after = Math.min(1800, Math.max(180, Math.ceil((farthest / 3.5 + 90) / 30) * 30))
})

async function findStations(widen = false) {
  if (!canSearch.value) return
  controller?.abort()
  controller = new AbortController()
  const { signal } = controller
  const centre = search.value.around === 'place' ? search.value.place : event.value
  stationState.value = 'loading'
  selected.value = []
  searchedChannel.value = search.value.channel
  try {
    for (;;) {
      const params = { latitude: centre.latitude, longitude: centre.longitude, at: event.value.time, radius_km: search.value.radius, limit: 30, channel: search.value.channel }
      stations.value = (await request('/stations/nearby', { params, signal })).items
      // Remote epicentres: the first search widens itself until there is something to compare.
      if (!widen || stations.value.length >= ENOUGH_STATIONS || search.value.radius >= MAX_AUTO_RADIUS) break
      search.value.radius *= 2
    }
    stationState.value = 'ready'
    takeNearest()
  } catch (cause) {
    if (signal.aborted) return
    stations.value = []
    stationError.value = cause
    stationState.value = 'error'
  }
}

const takeNearest = () => { selected.value = stations.value.slice(0, NEAREST).map(keyOf) }

function toggle(key) {
  if (selected.value.includes(key)) selected.value = selected.value.filter((value) => value !== key)
  else if (selected.value.length < MAX_STATIONS) selected.value = [...selected.value, key]
}

async function start() {
  sending.value = true
  sendError.value = null
  try {
    const { id, time, latitude, longitude, magnitude, magnitude_type, depth_km, place } = event.value
    const body = {
      event: { id, time, latitude, longitude, magnitude, magnitude_type, depth_km, place },
      stations: chosen.value.map(({ network, station, latitude: lat, longitude: lon, elevation_m, site_name }) => ({ network, station, latitude: lat, longitude: lon, elevation_m, site_name })),
      channel: searchedChannel.value, ...options.value,
    }
    const job = await post('/analyses', body)
    router.push({ name: 'analysis', params: { id: job.id } })
  } catch (cause) {
    sendError.value = cause
  } finally {
    sending.value = false
  }
}

async function loadEvent() {
  eventError.value = null
  try {
    event.value = await request(`/events/${encodeURIComponent(props.id)}`)
    findStations(true)
  } catch (cause) {
    eventError.value = cause
  }
}

onMounted(loadEvent)
onBeforeUnmount(() => controller?.abort())
</script>

<template>
  <div class="page">
    <RouterLink class="back" to="/">{{ t('common.back') }}</RouterLink>
    <StateMessage v-if="eventError" error :title="t('event.title')" :text="format.error(eventError)"><button class="button" @click="loadEvent">{{ t('common.retry') }}</button></StateMessage>
    <p v-else-if="!event" class="hint" role="status">{{ t('common.loading') }}</p>
    <template v-else>
      <header class="page-head event-head">
        <div><h1><span class="magnitude">{{ format.magnitude(event.magnitude) }}</span> {{ format.place(event.place) }}</h1><p>{{ format.time(event.time) }} UTC · {{ t('event.depth', { value: format.km(event.depth_km) }) }} · <a v-if="event.url?.startsWith('https://')" :href="event.url" target="_blank" rel="noopener">{{ t('event.usgs') }}</a></p></div>
      </header>

      <section aria-labelledby="stations-title">
        <div class="section-head"><div><h2 id="stations-title">{{ t('event.stationsTitle') }}</h2><p>{{ t('event.stationsLead') }}</p></div></div>
        <form class="station-search" @submit.prevent="findStations()">
          <label><span>{{ t('event.around') }}</span><select v-model="search.around"><option value="epicentre">{{ t('event.epicentre') }}</option><option value="place">{{ t('event.place') }}</option></select></label>
          <div v-if="search.around === 'place'" class="field"><span>{{ t('filters.place') }}</span><PlaceSearch v-model="search.place" /></div>
          <label><span>{{ t('event.radius') }}</span><input v-model.number="search.radius" type="number" min="10" max="20000" step="10" required /></label>
          <label><span>{{ t('event.channel') }}</span><select v-model="search.channel"><option v-for="code in CHANNELS" :key="code" :value="code">{{ t(`channels.${code}`) }}</option></select></label>
          <button class="button" :disabled="!canSearch || stationState === 'loading'">{{ t('event.search') }}</button>
        </form>

        <p v-if="stationState === 'loading'" class="hint" role="status">{{ t('event.searching') }}</p>
        <StateMessage v-else-if="stationState === 'error'" error :title="format.error(stationError)"><button class="button" @click="findStations()">{{ t('common.retry') }}</button></StateMessage>
        <StateMessage v-else-if="!stations.length" :title="t('event.none', { channel: searchedChannel })" />
        <div v-else class="station-picker">
          <StationMap :event="event" :stations="listed" selectable :label="t('event.stationsTitle')" @toggle="toggle" />
          <div>
            <div class="picker-bar"><span role="status">{{ t('event.chosen', { n: selected.length, max: MAX_STATIONS }) }}</span><button type="button" class="link" @click="takeNearest">{{ t('event.nearest', { n: Math.min(NEAREST, stations.length) }) }}</button><button type="button" class="link" :disabled="!selected.length" @click="selected = []">{{ t('event.clear') }}</button></div>
            <p v-if="stations[0].has_data === null" class="hint">{{ t('event.unchecked') }}</p>
            <ul class="station-list">
              <li v-for="station in listed" :key="station.key"><label><input type="checkbox" :checked="station.selected" :disabled="!station.selected && selected.length >= MAX_STATIONS" @change="toggle(station.key)" /><b>{{ station.key }}</b><span>{{ station.site_name || t('event.unnamed') }}</span><small>{{ format.km(station.epicentral) }}</small></label></li>
            </ul>
          </div>
        </div>
      </section>

      <form v-if="stations.length" class="processing" aria-labelledby="processing-title" @submit.prevent="start">
        <h2 id="processing-title">{{ t('event.parametersTitle') }}</h2>
        <div class="fields">
          <label><span>{{ t('event.before') }}</span><input v-model.number="options.seconds_before" type="number" min="10" max="600" required /></label>
          <label><span>{{ t('event.after') }}</span><input v-model.number="options.seconds_after" type="number" min="30" max="1800" required @input="autoWindow = false" /></label>
          <label><span>{{ t('event.low') }}</span><input v-model.number="options.filter_low_hz" type="number" min="0.01" max="20" step="any" required /></label>
          <label><span>{{ t('event.high') }}</span><input v-model.number="options.filter_high_hz" type="number" min="0.02" max="40" step="any" required /></label>
        </div>
        <div class="checks">
          <label><input v-model="options.denoise" type="checkbox" /><span>{{ t('event.denoise') }}<small>{{ t('event.denoiseHint') }}</small></span></label>
          <label><input v-model="options.normalize" type="checkbox" /><span>{{ t('event.normalize') }}<small>{{ t('event.normalizeHint') }}</small></span></label>
          <label><input v-model="autoWindow" type="checkbox" /><span>{{ t('event.autoWindow') }}</span></label>
        </div>
        <div class="submit">
          <button class="button primary" :disabled="sending || !selected.length || invalidBand">{{ t(sending ? 'event.starting' : 'event.start') }}</button>
          <p v-if="!selected.length || invalidBand" class="hint">{{ t(invalidBand ? 'event.invalidBand' : 'event.chooseStation') }}</p>
          <p v-if="sendError" class="hint is-error" role="alert">{{ format.error(sendError) }}</p>
        </div>
      </form>
    </template>
  </div>
</template>
