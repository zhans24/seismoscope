<script setup>
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useChartWidth } from '../../lib/chartWidth'
import { useFormat } from '../../lib/format'
import { linear } from '../../lib/scale'

const props = defineProps({ points: { type: Array, required: true }, model: { type: Object, required: true } })
const { t } = useI18n()
const format = useFormat()
const HEIGHT = 340
const svg = ref(null)
const width = useChartWidth(svg)
const plot = computed(() => ({ left: 52, right: width.value - 56, top: 16, bottom: 292 }))
const hovered = ref(null)

const lg = Math.log10
const extent = (values) => {
  const low = Math.min(...values)
  const high = Math.max(...values)
  const pad = Math.max((high - low) * 0.06, 0.1)
  return [low - pad, high + pad]
}
const xRange = computed(() => extent(props.points.map((point) => lg(point.distance_km))))
const yRange = computed(() => extent(props.points.map((point) => lg(point.peak_amplitude))))
const x = computed(() => linear(...xRange.value, plot.value.left, plot.value.right))
const y = computed(() => linear(...yRange.value, plot.value.bottom, plot.value.top))
const placed = computed(() => props.points.map((point) => ({ ...point, x: x.value(lg(point.distance_km)), y: y.value(lg(point.peak_amplitude)), r: 2 + Math.max(0, (point.magnitude ?? 4) - 3) * 1.1 })))
const distanceTicks = computed(() => [10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000].filter((km) => lg(km) >= xRange.value[0] && lg(km) <= xRange.value[1])
  .reduce((kept, km) => kept.length && x.value(lg(km)) - x.value(lg(kept.at(-1))) < 44 ? kept : [...kept, km], []))
const peakTicks = computed(() => Array.from({ length: 13 }, (_, index) => index - 4).filter((power) => power >= yRange.value[0] && power <= yRange.value[1]))
const lines = computed(() => {
  if (props.model.status !== 'ready') return []
  const magnitudes = props.points.map((point) => point.magnitude).filter((value) => value != null)
  const shown = [...new Set([Math.floor(Math.min(...magnitudes)), Math.round((Math.min(...magnitudes) + Math.max(...magnitudes)) / 2), Math.ceil(Math.max(...magnitudes))])]
  return shown.map((m) => {
    const value = (distance) => props.model.intercept + props.model.magnitude * m + props.model.distance * distance
    return { m, x1: plot.value.left, y1: y.value(value(xRange.value[0])), x2: plot.value.right, y2: y.value(value(xRange.value[1])) }
  })
})
</script>

<template>
  <figure class="plot">
    <figcaption class="readout"><span v-if="hovered"><b>{{ hovered.station }}</b> · {{ format.magnitude(hovered.magnitude) }}, {{ format.place(hovered.place) }} · {{ format.km(hovered.distance_km) }} · {{ format.significant(hovered.peak_amplitude) }} {{ t('units.velocity') }}</span><span v-else>{{ t('patterns.motionLead') }}</span></figcaption>
    <svg ref="svg" class="chart" :height="HEIGHT" :viewBox="`0 0 ${width} ${HEIGHT}`" role="img" :aria-label="t('patterns.motion')">
      <defs><clipPath id="motion-plot"><rect :x="plot.left" :y="plot.top" :width="plot.right - plot.left" :height="plot.bottom - plot.top" /></clipPath></defs>
      <g class="grid"><line v-for="power in peakTicks" :key="power" :x1="plot.left" :x2="plot.right" :y1="y(power)" :y2="y(power)" /></g>
      <g class="axis">
        <text v-for="power in peakTicks" :key="power" :x="plot.left - 10" :y="y(power) + 4" text-anchor="end">{{ format.significant(10 ** power) }}</text>
        <text v-for="km in distanceTicks" :key="`d${km}`" :x="x(lg(km))" :y="plot.bottom + 20" text-anchor="middle">{{ format.number(km) }}</text>
        <text :x="(plot.left + plot.right) / 2" :y="HEIGHT - 6" text-anchor="middle">{{ t('patterns.distanceAxis') }}</text>
        <text v-for="line in lines" v-show="line.y2 > plot.top && line.y2 < plot.bottom" :key="`m${line.m}`" :x="plot.right + 8" :y="line.y2 + 4">{{ format.magnitude(line.m) }}</text>
      </g>
      <g clip-path="url(#motion-plot)"><line v-for="{ m, ...line } in lines" :key="m" v-bind="line" class="fit" /></g>
      <circle v-for="(point, index) in placed" :key="index" :cx="point.x" :cy="point.y" :r="point.r" class="point soft" @pointerenter="hovered = point" @pointerleave="hovered = null" />
    </svg>
  </figure>
</template>
