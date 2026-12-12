<script setup>
/** Classic seismological record section: every trace drawn at its distance from the epicentre. */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useFormat } from '../../lib/format'
import { linear, secondTicks, spread, ticks } from '../../lib/scale'
import { tracePath } from '../../lib/traces'

const props = defineProps({ traces: { type: Array, required: true }, window: { type: Array, required: true }, time: { type: Number, required: true } })
const emit = defineEmits(['update:time'])
const { t } = useI18n()
const format = useFormat()

const WIDTH = 760
const HEIGHT = 520
const PLOT = { left: 52, right: 686, top: 22, bottom: 476 }
const distances = computed(() => props.traces.map((trace) => trace.distance))
const range = computed(() => {
  const low = Math.min(...distances.value)
  const high = Math.max(...distances.value)
  const pad = Math.max((high - low) * 0.1, high * 0.04, 5)
  return [Math.max(0, low - pad), high + pad]
})
const x = computed(() => linear(props.window[0], props.window[1], PLOT.left, PLOT.right))
const y = computed(() => linear(range.value[0], range.value[1], PLOT.bottom, PLOT.top))
const height = computed(() => Math.min(34, Math.max(14, (PLOT.bottom - PLOT.top) / props.traces.length / 1.6)))
const rows = computed(() => {
  const labels = spread(distances.value.map(y.value), 14, PLOT.top, PLOT.bottom)
  return props.traces.map((trace, index) => ({
    key: trace.station, y: y.value(trace.distance), labelY: labels[index], path: tracePath(trace, x.value, y.value(trace.distance), height.value),
    pick: trace.metrics.arrival_from_origin_seconds,
  }))
})
const waves = computed(() => ['p', 's'].map((wave) => ({
  wave,
  path: props.traces.filter((trace) => trace.metrics[`predicted_${wave}_seconds`] != null).map((trace, index) => `${index ? 'L' : 'M'}${x.value(trace.metrics[`predicted_${wave}_seconds`])},${y.value(trace.distance)}`).join(''),
})))
const timeTicks = computed(() => secondTicks(props.window[0], props.window[1]))
const distanceTicks = computed(() => ticks(range.value[0], range.value[1], 6))

function follow(event) {
  const box = event.currentTarget.getBoundingClientRect()
  const position = ((event.clientX - box.left) / box.width) * WIDTH
  const time = linear(PLOT.left, PLOT.right, props.window[0], props.window[1])(position)
  emit('update:time', Math.min(Math.max(time, props.window[0]), props.window[1]))
}
</script>

<template>
  <svg class="chart record-section" :viewBox="`0 0 ${WIDTH} ${HEIGHT}`" role="img" :aria-label="`${t('analysis.section')}. ${t('analysis.sectionLead')}`" @pointermove="follow" @pointerdown="follow">
    <defs><clipPath id="section-plot"><rect :x="PLOT.left" y="0" :width="PLOT.right - PLOT.left" :height="PLOT.bottom" /></clipPath></defs>
    <g class="grid"><line v-for="tick in timeTicks" :key="tick" :x1="x(tick)" :x2="x(tick)" :y1="PLOT.top - 12" :y2="PLOT.bottom" :class="{ origin: tick === 0 }" /></g>
    <g class="axis">
      <text v-for="tick in timeTicks" :key="tick" :x="x(tick)" :y="PLOT.bottom + 18" text-anchor="middle">{{ format.number(tick) }}</text>
      <text v-for="tick in distanceTicks" :key="`d${tick}`" :x="PLOT.left - 8" :y="y(tick) + 4" text-anchor="end">{{ format.number(tick) }}</text>
      <text :x="(PLOT.left + PLOT.right) / 2" :y="HEIGHT - 6" text-anchor="middle">{{ t('analysis.secondsAfter') }}</text>
      <text x="4" y="10">{{ t('analysis.distance') }}</text>
    </g>
    <g clip-path="url(#section-plot)">
      <path v-for="row in rows" :key="row.key" :d="row.path" class="trace" />
      <path v-for="{ wave, path } in waves" :key="wave" :d="path" class="predicted" :class="wave" />
      <line v-for="row in rows" v-show="row.pick != null" :key="`p${row.key}`" :x1="x(row.pick ?? 0)" :x2="x(row.pick ?? 0)" :y1="row.y - height * 0.7" :y2="row.y + height * 0.7" class="pick" />
      <line :x1="x(time)" :x2="x(time)" :y1="0" :y2="PLOT.bottom" class="cursor" />
    </g>
    <g v-for="row in rows" :key="`l${row.key}`" class="station-label"><line :x1="PLOT.right" :y1="row.y" :x2="PLOT.right + 8" :y2="row.labelY" /><text :x="PLOT.right + 11" :y="row.labelY + 4">{{ row.key }}</text></g>
  </svg>
</template>
