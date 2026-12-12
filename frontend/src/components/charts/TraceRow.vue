<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { downloadUrl } from '../../lib/api'
import { useFormat } from '../../lib/format'
import { linear, secondTicks } from '../../lib/scale'
import { tracePath } from '../../lib/traces'

const props = defineProps({ trace: { type: Object, required: true }, window: { type: Array, required: true }, time: { type: Number, required: true }, peak: { type: Number, required: true }, analysisId: { type: String, required: true }, axis: Boolean })
const emit = defineEmits(['update:time'])
const { t } = useI18n()
const format = useFormat()

const WIDTH = 1100
const HEIGHT = 96
const x = computed(() => linear(props.window[0], props.window[1], 0, WIDTH))
const path = computed(() => tracePath(props.trace, x.value, HEIGHT / 2, HEIGHT / 2 - 4, props.peak))
const timeTicks = computed(() => secondTicks(props.window[0], props.window[1], 12))
const percent = (seconds) => `${((seconds - props.window[0]) / (props.window[1] - props.window[0])) * 100}%`
const metrics = computed(() => props.trace.metrics)

function follow(event) {
  const box = event.currentTarget.getBoundingClientRect()
  const share = Math.min(Math.max((event.clientX - box.left) / box.width, 0), 1)
  emit('update:time', props.window[0] + share * (props.window[1] - props.window[0]))
}
</script>

<template>
  <article class="trace-row">
    <header>
      <h3>{{ trace.station }} <small>{{ trace.channel }}</small></h3>
      <p>{{ trace.site_name }}</p>
      <dl>
        <div><dd>{{ format.km(metrics.distance_km) }}</dd></div>
        <div><dd>{{ t('analysis.peakLabel', { value: format.significant(metrics.peak_amplitude), unit: format.unit(metrics.unit) }) }}</dd></div>
        <div v-if="metrics.arrival_from_origin_seconds != null" class="pick-value"><dt>P</dt><dd>{{ format.seconds(metrics.arrival_from_origin_seconds) }}</dd></div>
      </dl>
      <a :href="downloadUrl(`/analyses/${analysisId}/waveforms/${trace.waveform_id}/original`)" download>{{ t('analysis.original') }}</a>
    </header>
    <div class="trace-plot">
      <svg :viewBox="`0 0 ${WIDTH} ${HEIGHT}`" preserveAspectRatio="none" role="img" :aria-label="`${t('analysis.traces')}: ${trace.station}`" @pointermove="follow" @pointerdown="follow">
        <line v-for="tick in timeTicks" :key="tick" :x1="x(tick)" :x2="x(tick)" y1="0" :y2="HEIGHT" class="grid-line" :class="{ origin: tick === 0 }" />
        <path :d="path" class="trace" />
        <template v-for="wave in ['p', 's']" :key="wave"><line v-if="metrics[`predicted_${wave}_seconds`] != null" :x1="x(metrics[`predicted_${wave}_seconds`])" :x2="x(metrics[`predicted_${wave}_seconds`])" y1="0" :y2="HEIGHT" class="predicted" :class="wave" /></template>
        <line v-if="metrics.arrival_from_origin_seconds != null" :x1="x(metrics.arrival_from_origin_seconds)" :x2="x(metrics.arrival_from_origin_seconds)" y1="8" :y2="HEIGHT - 8" class="pick" />
        <line :x1="x(time)" :x2="x(time)" y1="0" :y2="HEIGHT" class="cursor" />
      </svg>
      <div v-if="axis" class="time-axis" aria-hidden="true"><span v-for="tick in timeTicks" :key="tick" :style="{ left: percent(tick) }">{{ format.number(tick) }}</span></div>
    </div>
  </article>
</template>
