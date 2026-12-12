<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import CatalogueFilters from '../components/CatalogueFilters.vue'
import ActivityBars from '../components/charts/ActivityBars.vue'
import GroundMotion from '../components/charts/GroundMotion.vue'
import MagnitudeFrequency from '../components/charts/MagnitudeFrequency.vue'
import StateMessage from '../components/StateMessage.vue'
import { request } from '../lib/api'
import { filterProblem, queryParams } from '../lib/filters'
import { useFormat } from '../lib/format'

const LIMIT = 5000
const { t } = useI18n()
const format = useFormat()
const state = ref('loading')
const error = ref(null)
const statistics = ref(null)
const records = ref(null)
const recordsError = ref(null)
let controller

const depthPeak = computed(() => Math.max(1, ...statistics.value.depth_classes.map((item) => item.count)))
const model = computed(() => {
  const { intercept, magnitude, distance } = records.value.ground_motion
  return { a: format.number(intercept, 2), b: `${magnitude < 0 ? '−' : '+'} ${format.number(Math.abs(magnitude), 2)}`, c: `${distance < 0 ? '−' : '+'} ${format.number(Math.abs(distance), 2)}` }
})

function eventReason(item) {
  const value = { magnitude: format.number(item.magnitude, 1), depth: format.km(item.depth_km), isolation: format.km(item.nearest_event_km) }[item.reason]
  return t(`patterns.reasons.${item.reason}`, { value })
}

async function load() {
  if (filterProblem()) return
  controller?.abort()
  controller = new AbortController()
  const { signal } = controller
  state.value = 'loading'
  try {
    statistics.value = await request('/events/statistics', { params: queryParams(LIMIT), signal })
    state.value = statistics.value.count ? 'ready' : 'empty'
  } catch (cause) {
    if (signal.aborted) return
    error.value = cause
    state.value = 'error'
  }
}
async function loadRecords() {
  recordsError.value = null
  try {
    records.value = await request('/analyses/statistics')
  } catch (cause) {
    recordsError.value = cause
  }
}
onMounted(() => { load(); loadRecords() })
onBeforeUnmount(() => controller?.abort())
</script>

<template>
  <div class="page">
    <header class="page-head"><div><h1>{{ t('patterns.title') }}</h1><p>{{ t('patterns.lead') }}</p></div></header>
    <CatalogueFilters :loading="state === 'loading'" @apply="load" />

    <StateMessage v-if="state === 'error'" error :title="t('catalogue.failed')" :text="format.error(error)"><button class="button" @click="load">{{ t('common.retry') }}</button></StateMessage>
    <StateMessage v-else-if="state === 'empty'" :title="t('catalogue.emptyTitle')" :text="t('catalogue.emptyText')" />
    <p v-else-if="!statistics" class="hint" role="status">{{ t('common.loading') }}</p>
    <section v-else class="statistics" :aria-busy="state === 'loading'" :aria-label="t('patterns.catalogueTitle')">
      <dl class="figures-row">
        <div><dt>{{ t('patterns.count') }}</dt><dd>{{ format.number(statistics.count) }}{{ statistics.truncated ? '+' : '' }}</dd></div>
        <div><dt>{{ t('patterns.median') }}</dt><dd>{{ format.magnitude(statistics.magnitude?.median) }}</dd></div>
        <div><dt>{{ t('patterns.max') }}</dt><dd>{{ format.magnitude(statistics.magnitude?.max) }}</dd></div>
        <div><dt>{{ t('patterns.medianDepth') }}</dt><dd>{{ format.km(statistics.depth_km?.median) }}</dd></div>
      </dl>
      <p v-if="statistics.truncated" class="notice">{{ t('patterns.truncated', { n: format.number(statistics.count) }) }}</p>

      <div class="split">
        <section class="panel">
          <h2>{{ t('patterns.gr') }}</h2><p class="hint">{{ t('patterns.grLead') }}</p>
          <MagnitudeFrequency v-if="statistics.magnitude_frequency.bins.length" :data="statistics.magnitude_frequency" />
          <p v-if="statistics.magnitude_frequency.fit"><b>{{ t('patterns.grFit', { b: format.number(statistics.magnitude_frequency.fit.b, 2), error: format.number(statistics.magnitude_frequency.fit.b_error, 2), completeness: format.number(statistics.magnitude_frequency.fit.completeness, 1), n: format.number(statistics.magnitude_frequency.fit.events) }) }}</b><br />{{ t('patterns.grHint') }}</p>
          <p v-else class="hint">{{ t('patterns.grNeed', { n: statistics.magnitude_frequency.required_events }) }}</p>
        </section>
        <div class="side">
          <section><h2>{{ t('patterns.activity') }}</h2><p class="hint">{{ t('patterns.activityLead', { n: statistics.activity.step_days }, statistics.activity.step_days) }}</p><ActivityBars :data="statistics.activity" /></section>
          <section><h2>{{ t('patterns.depth') }}</h2><ul class="share-list"><li v-for="item in statistics.depth_classes" :key="item.code"><span>{{ t(`patterns.${item.code}`) }}</span><b>{{ format.number(item.count) }}</b><i :style="{ width: `${(item.count / depthPeak) * 100}%` }"></i></li></ul></section>
        </div>
      </div>

      <section>
        <div class="section-head"><div><h2>{{ t('patterns.clusters') }}</h2><p v-if="statistics.clusters.status === 'ready'">{{ t('patterns.clustersLead', { min: statistics.clusters.min_events, radius: format.number(statistics.clusters.radius_km), share: format.number(statistics.clusters.clustered_share * 100) }) }}</p></div></div>
        <p v-if="statistics.clusters.status !== 'ready'" class="hint">{{ t('patterns.needEvents', { n: statistics.clusters.required_events }) }}</p>
        <p v-else-if="!statistics.clusters.items.length" class="hint">{{ t('patterns.noClusters') }}</p>
        <template v-else>
          <div class="table-scroll" tabindex="0" :aria-label="t('patterns.clusters')"><table class="data-table">
            <thead><tr><th scope="col">{{ t('patterns.strongest') }}</th><th scope="col" class="num">{{ t('patterns.size') }}</th><th scope="col" class="num">{{ t('patterns.medianDepth') }}</th><th scope="col">{{ t('patterns.span') }}</th></tr></thead>
            <tbody><tr v-for="item in statistics.clusters.items" :key="item.strongest.id"><td class="place"><RouterLink :to="{ name: 'event', params: { id: item.strongest.id } }"><span class="magnitude">{{ format.magnitude(item.strongest.magnitude) }}</span> {{ format.place(item.strongest.place) }}</RouterLink></td><td class="num">{{ format.number(item.count) }}</td><td class="num">{{ format.km(item.median_depth_km) }}</td><td>{{ format.date(item.first_time) }} — {{ format.date(item.last_time) }}</td></tr></tbody>
          </table></div>
          <p v-if="statistics.clusters.total > statistics.clusters.items.length" class="hint">{{ t('patterns.more', { shown: statistics.clusters.items.length, total: statistics.clusters.total }) }}</p>
        </template>
      </section>

      <section>
        <div class="section-head"><div><h2>{{ t('patterns.anomalies') }}</h2><p>{{ t('patterns.anomaliesLead') }}</p></div></div>
        <p v-if="statistics.anomalies.status !== 'ready'" class="hint">{{ t('patterns.needEvents', { n: statistics.anomalies.required_events }) }}</p>
        <div v-else class="table-scroll" tabindex="0" :aria-label="t('patterns.anomalies')"><table class="data-table">
          <thead><tr><th scope="col">{{ t('analyses.event') }}</th><th scope="col">{{ t('patterns.reason') }}</th><th scope="col">{{ t('catalogue.time') }}</th></tr></thead>
          <tbody><tr v-for="item in statistics.anomalies.items" :key="item.id"><td class="place"><RouterLink :to="{ name: 'event', params: { id: item.id } }"><span class="magnitude">{{ format.magnitude(item.magnitude) }}</span> {{ format.place(item.place) }}</RouterLink></td><td>{{ eventReason(item) }}</td><td class="time">{{ format.time(item.time) }}</td></tr></tbody>
        </table></div>
      </section>
    </section>

    <section class="records" aria-labelledby="records-title">
      <div class="section-head"><div><h2 id="records-title" class="major">{{ t('patterns.recordsTitle') }}</h2><p v-if="records?.records">{{ t('patterns.recordsLead', { records: format.number(records.records), events: format.number(records.events), stations: format.number(records.stations), usable: format.number(records.usable_records) }) }}</p></div></div>
      <StateMessage v-if="recordsError" error :title="format.error(recordsError)"><button class="button" @click="loadRecords">{{ t('common.retry') }}</button></StateMessage>
      <p v-else-if="!records" class="hint" role="status">{{ t('common.loading') }}</p>
      <p v-else-if="!records.usable_records" class="hint">{{ t('patterns.noRecords') }}</p>
      <template v-else>
        <div class="split">
          <section class="panel">
            <h2>{{ t('patterns.motion') }}</h2>
            <GroundMotion :points="records.points" :model="records.ground_motion" />
            <p v-if="records.ground_motion.status === 'ready'"><b class="formula">{{ t('patterns.model', model) }}</b><br />{{ t('patterns.modelFit', { r2: format.number(records.ground_motion.r2, 2), sigma: format.number(records.ground_motion.sigma, 2), n: records.ground_motion.records }) }}</p>
            <p v-else class="hint">{{ t('patterns.needRecords', { records: records.ground_motion.required_records, events: records.ground_motion.required_events, have: records.usable_records }) }}</p>
          </section>
          <div v-if="records.stations_bias.length" class="side"><section><h2>{{ t('patterns.bias') }}</h2><p class="hint">{{ t('patterns.biasLead') }}</p>
            <table class="data-table compact"><thead><tr><th scope="col">{{ t('metrics.station') }}</th><th scope="col" class="num">{{ t('patterns.ratio') }}</th></tr></thead><tbody><tr v-for="item in records.stations_bias" :key="item.station"><th scope="row">{{ item.station }}</th><td class="num">×{{ format.number(item.ratio, 2) }}</td></tr></tbody></table></section></div>
        </div>
        <section><h2>{{ t('patterns.summary') }}</h2>
          <div class="table-scroll" tabindex="0" :aria-label="t('patterns.summary')"><table class="data-table">
            <thead><tr><th scope="col">{{ t('patterns.metric') }}</th><th v-for="name in ['q1', 'medianShort', 'q3', 'mean', 'std']" :key="name" scope="col" class="num">{{ t(`patterns.${name}`) }}</th></tr></thead>
            <tbody><tr v-for="item in records.summary" :key="item.metric"><th scope="row">{{ t(`metrics.${item.metric}`, { unit: t('units.velocity') }) }}</th><td v-for="name in ['q1', 'median', 'q3', 'mean', 'std']" :key="name" class="num">{{ format.significant(item[name]) }}</td></tr></tbody>
          </table></div>
        </section>
        <section><div class="section-head"><div><h2>{{ t('patterns.unusualRecords') }}</h2><p>{{ t('patterns.unusualRecordsLead') }}</p></div></div>
          <p v-if="records.anomalies.status !== 'ready'" class="hint">{{ t('patterns.needMoreRecords', { n: records.anomalies.required_records, have: records.usable_records }) }}</p>
          <div v-else class="table-scroll" tabindex="0" :aria-label="t('patterns.unusualRecords')"><table class="data-table"><thead><tr><th scope="col">{{ t('metrics.station') }}</th><th scope="col">{{ t('analyses.event') }}</th><th scope="col" class="num">{{ t('metrics.distance_km') }}</th><th scope="col">{{ t('patterns.reason') }}</th></tr></thead>
            <tbody><tr v-for="(item, index) in records.anomalies.items" :key="index"><th scope="row">{{ item.station }}</th><td class="place"><RouterLink :to="{ name: 'event', params: { id: item.event_id } }"><span class="magnitude">{{ format.magnitude(item.magnitude) }}</span> {{ format.place(item.place) }}</RouterLink></td><td class="num">{{ format.number(item.distance_km) }}</td><td>{{ t(`patterns.reasons.${item.reason}`) }}</td></tr></tbody></table></div>
        </section>
      </template>
    </section>
  </div>
</template>
