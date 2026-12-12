<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import RecordSection from '../components/charts/RecordSection.vue'
import SimilarityMatrix from '../components/charts/SimilarityMatrix.vue'
import TraceRow from '../components/charts/TraceRow.vue'
import StateMessage from '../components/StateMessage.vue'
import StationMap from '../components/StationMap.vue'
import { downloadUrl, request } from '../lib/api'
import { useFormat } from '../lib/format'
import { adaptTrace, strengthAt } from '../lib/traces'

const props = defineProps({ id: { type: String, required: true } })
const { t } = useI18n()
const format = useFormat()

const METRICS = {
  distance_km: format.number, azimuth_deg: format.azimuth, arrival_from_origin_seconds: (value) => format.number(value, 1), p_residual_seconds: (value) => format.signed(value, 1),
  peak_amplitude: format.significant, peak_time_seconds: (value) => format.number(value, 1), rms: format.significant, snr_db: (value) => format.number(value, 1),
  dominant_frequency_hz: (value) => format.number(value, 2), spectral_centroid_hz: (value) => format.number(value, 2), significant_duration_seconds: (value) => format.number(value), gap_seconds: (value) => format.number(value, 1),
}
const PLAY_MILLISECONDS = 16000
const analysis = ref(null)
const error = ref(null)
const time = ref(0)
const playing = ref(false)
const scale = ref('own')
let timer
let frame
let stopped = false

const event = computed(() => analysis.value.options.event)
const waiting = computed(() => ['pending', 'running'].includes(analysis.value?.status))
const traces = computed(() => analysis.value.traces.map((trace) => adaptTrace(trace, event.value)))
const window = computed(() => [-analysis.value.options.seconds_before, analysis.value.options.seconds_after])
const legacy = computed(() => traces.value.length > 0 && !analysis.value.comparison)
const missing = computed(() => analysis.value.station_results.filter((item) => item.status === 'no_data').map((item) => item.station))
const failed = computed(() => analysis.value.station_results.filter((item) => item.status === 'error'))
const unit = computed(() => new Set(traces.value.map((trace) => trace.metrics.unit)).size === 1 ? traces.value[0].metrics.unit : null)
const commonAllowed = computed(() => unit.value === 'um/s' && !analysis.value.options.normalize)
const commonPeak = computed(() => Math.max(...traces.value.map((trace) => trace.peak)))
const findings = computed(() => ['pattern', 'anomaly'].map((kind) => ({ kind, items: (analysis.value.comparison?.findings ?? []).filter((item) => item.kind === kind) })))
const loudest = computed(() => new Map(traces.value.map((trace) => [trace.station, Math.max(...trace.envelope.values, 1e-12)])))
const mapStations = computed(() => traces.value.map((trace) => ({
  key: trace.station, latitude: trace.latitude, longitude: trace.longitude, selected: true,
  strength: Math.sqrt(strengthAt(trace.envelope, time.value) / loudest.value.get(trace.station)),
  arrived: time.value >= (trace.metrics.arrival_from_origin_seconds ?? trace.metrics.predicted_p_seconds ?? Infinity),
})))
// Front radius at the current moment, interpolated between the calculated arrivals at the stations.
const fronts = computed(() => Object.fromEntries(['p', 's'].map((wave) => {
  const points = [[0, 0], ...traces.value.filter((trace) => trace.metrics[`predicted_${wave}_seconds`] != null).map((trace) => [trace.metrics[`predicted_${wave}_seconds`], trace.distance])]
  if (points.length < 2 || time.value <= 0) return [wave, 0]
  const next = points.findIndex(([seconds]) => seconds >= time.value)
  const [a, b] = next === -1 ? [points[0], points.at(-1)] : [points[next - 1] ?? points[0], points[next]]
  return [wave, b[0] === a[0] ? b[1] : a[1] + ((time.value - a[0]) / (b[0] - a[0])) * (b[1] - a[1])]
})))

function phrase(finding) {
  const params = Object.fromEntries(Object.entries(finding.params).map(([name, value]) => [name, typeof value === 'number' ? format.number(value, Number.isInteger(value) ? 0 : name === 'r2' || name === 'correlation' || name === 'exponent' || name === 'velocity' ? 2 : 1) : value]))
  return t(`findings.${finding.code}`, params)
}

function play() {
  if (playing.value) return pause()
  if (time.value >= window.value[1] - 1) time.value = Math.max(window.value[0], -5)
  playing.value = true
  const rate = (window.value[1] - Math.max(window.value[0], -5)) / PLAY_MILLISECONDS
  let previous = performance.now()
  const step = (now) => {
    time.value = Math.min(window.value[1], time.value + (now - previous) * rate)
    previous = now
    if (time.value >= window.value[1]) playing.value = false
    if (playing.value) frame = requestAnimationFrame(step)
  }
  frame = requestAnimationFrame(step)
}
function pause() {
  playing.value = false
  cancelAnimationFrame(frame)
}
function moveTo(value) {
  if (!playing.value) time.value = value
}

async function load() {
  error.value = null
  try {
    const data = await request(`/analyses/${props.id}`)
    if (stopped) return
    const first = !analysis.value || waiting.value
    analysis.value = data
    if (waiting.value) timer = setTimeout(load, 2000)
    else if (first && data.traces.length) {
      const strong = traces.value[0].metrics
      time.value = (strong.arrival_from_origin_seconds ?? strong.predicted_p_seconds ?? 0) + 5
    }
  } catch (cause) {
    if (!stopped) error.value = cause
  }
}
onMounted(load)
onBeforeUnmount(() => { stopped = true; clearTimeout(timer); pause() })
</script>

<template>
  <div class="page">
    <RouterLink class="back" to="/analyses">{{ t('nav.analyses') }}</RouterLink>
    <StateMessage v-if="error" error :title="format.error(error)"><button class="button" @click="load">{{ t('common.retry') }}</button></StateMessage>
    <p v-else-if="!analysis" class="hint" role="status">{{ t('common.loading') }}</p>
    <template v-if="analysis">
      <header class="page-head event-head">
        <div><h1><span class="magnitude">{{ format.magnitude(event.magnitude) }}</span> {{ format.place(event.place) }}</h1><p>{{ format.time(event.time) }} UTC · {{ t('event.depth', { value: format.km(event.depth_km) }) }} · {{ t('common.stations', { n: analysis.options.stations.length }, analysis.options.stations.length) }}</p></div>
        <div class="head-actions"><RouterLink class="button" :to="{ name: 'event', params: { id: event.id } }">{{ t('analysis.toEvent') }}</RouterLink><a v-if="traces.length" class="button" :href="downloadUrl(`/analyses/${id}/export.csv`)" download>{{ t('analysis.csv') }}</a></div>
      </header>

      <StateMessage v-if="waiting" :title="t('analysis.pendingTitle')" :text="t('analysis.pendingText')"><progress :aria-label="t('analysis.pendingTitle')"></progress></StateMessage>
      <StateMessage v-else-if="!traces.length" error :title="t('analysis.failedTitle')" :text="t('analysis.failedText')" />
      <p v-if="legacy" class="notice">{{ t('analysis.legacy') }}</p>
      <p v-if="missing.length" class="notice">{{ t('analysis.missing', { stations: missing.join(', ') }) }}</p>
      <p v-for="item in failed" :key="item.station" class="notice">{{ t('analysis.stationFailed', { station: item.station, reason: item.code ? format.error(item) : item.message }) }}</p>

      <template v-if="traces.length">
        <section class="wave" aria-labelledby="wave-title">
          <div class="wave-map">
            <div class="section-head"><div><h2 id="wave-title">{{ t('analysis.propagation') }}</h2><p>{{ t('analysis.propagationLead') }}</p></div></div>
            <StationMap :event="event" :stations="mapStations" :fronts="fronts" :label="t('analysis.propagation')" />
            <div class="player"><button type="button" class="button primary" @click="play">{{ t(playing ? 'analysis.pause' : 'analysis.play') }}</button><input v-model.number="time" type="range" :min="window[0]" :max="window[1]" step="0.5" :aria-label="t('analysis.timeFromOrigin')" :aria-valuetext="format.seconds(time, 0)" @input="pause" /><output>{{ format.seconds(time, 0) }}</output></div>
          </div>
          <div class="wave-section">
            <div class="section-head"><div><h2>{{ t('analysis.section') }}</h2><p>{{ t('analysis.sectionLead') }}</p></div></div>
            <RecordSection :traces="traces" :window="window" :time="time" @update:time="moveTo" />
            <ul class="legend"><li><i class="key-pick"></i>{{ t('analysis.pick') }}</li><li><i class="key-p"></i>{{ t('analysis.predictedP') }}</li><li><i class="key-s"></i>{{ t('analysis.predictedS') }}</li></ul>
          </div>
        </section>

        <section v-if="analysis.comparison" aria-labelledby="findings-title">
          <h2 id="findings-title">{{ t('analysis.findings') }}</h2>
          <div class="findings">
            <div v-for="group in findings" :key="group.kind" :class="group.kind"><h3>{{ t(group.kind === 'pattern' ? 'analysis.patterns' : 'analysis.anomalies') }}</h3><ul v-if="group.items.length"><li v-for="(item, index) in group.items" :key="index">{{ phrase(item) }}</li></ul><p v-else class="hint">{{ group.kind === 'anomaly' ? t('analysis.noAnomalies') : '—' }}</p></div>
          </div>
        </section>

        <section aria-labelledby="traces-title">
          <div class="section-head"><h2 id="traces-title">{{ t('analysis.traces') }}</h2>
            <div v-if="commonAllowed" class="segmented" role="group" :aria-label="t('analysis.scale')"><button type="button" :aria-pressed="scale === 'own'" @click="scale = 'own'">{{ t('analysis.ownScale') }}</button><button type="button" :aria-pressed="scale === 'common'" @click="scale = 'common'">{{ t('analysis.commonScale') }}</button></div>
            <p v-else-if="!analysis.options.normalize" class="hint">{{ t('analysis.commonScaleNote') }}</p>
          </div>
          <TraceRow v-for="(trace, index) in traces" :key="trace.waveform_id" :trace="trace" :window="window" :time="time" :peak="scale === 'common' && commonAllowed ? commonPeak : trace.peak" :analysis-id="id" :axis="index === traces.length - 1" @update:time="moveTo" />
        </section>

        <section v-if="!legacy" aria-labelledby="metrics-title">
          <h2 id="metrics-title">{{ t('analysis.metrics') }}</h2>
          <div class="table-scroll" tabindex="0" :aria-label="t('analysis.metrics')">
            <table class="data-table metrics-table">
              <thead><tr><th scope="col">{{ t('metrics.station') }}</th><th v-for="(_, name) in METRICS" :key="name" scope="col">{{ t(`metrics.${name}`, { unit: format.unit(unit) }) }}</th></tr></thead>
              <tbody><tr v-for="trace in traces" :key="trace.waveform_id"><th scope="row">{{ trace.station }}</th><td v-for="(show, name) in METRICS" :key="name">{{ show(trace.metrics[name]) }}</td></tr></tbody>
            </table>
          </div>
        </section>

        <section v-if="analysis.comparison?.similarity.length" aria-labelledby="similarity-title">
          <div class="section-head"><div><h2 id="similarity-title">{{ t('analysis.similarity') }}</h2><p>{{ t('analysis.similarityLead') }}</p></div></div>
          <SimilarityMatrix :pairs="analysis.comparison.similarity" :stations="traces.map((trace) => trace.station)" />
        </section>

        <section v-if="!legacy"><h2>{{ t('analysis.processing') }}</h2><p class="prose">{{ t('analysis.processingText', { low: format.significant(analysis.options.filter_low_hz), high: format.significant(analysis.options.filter_high_hz) }) }} <template v-if="analysis.options.denoise">{{ t('analysis.denoised') }}</template></p></section>
      </template>
    </template>
  </div>
</template>
