<script setup>
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useChartWidth } from '../../lib/chartWidth'
import { useFormat } from '../../lib/format'
import { linear, ticks } from '../../lib/scale'

const props = defineProps({ data: { type: Object, required: true } })
const { t } = useI18n()
const format = useFormat()
const HEIGHT = 340
const svg = ref(null)
const width = useChartWidth(svg)
const plot = computed(() => ({ left: 44, right: width.value - 12, top: 16, bottom: 292 }))
const hovered = ref(null)

const low = computed(() => props.data.bins[0].magnitude - 0.1)
const high = computed(() => props.data.bins.at(-1).magnitude + 0.1)
const decades = computed(() => Math.max(1, Math.ceil(Math.log10(props.data.bins[0].cumulative))))
const x = computed(() => linear(low.value, high.value, plot.value.left, plot.value.right))
const y = computed(() => linear(0, decades.value, plot.value.bottom, plot.value.top))
const points = computed(() => props.data.bins.filter((bin) => bin.count).map((bin) => ({ ...bin, x: x.value(bin.magnitude), y: y.value(Math.log10(bin.cumulative)), complete: !props.data.fit || bin.magnitude >= props.data.fit.completeness - 0.01 })))
const line = computed(() => {
  if (!props.data.fit) return null
  const { a, b, completeness } = props.data.fit
  const end = Math.min(high.value, a / b)
  return { x1: x.value(completeness), y1: y.value(a - b * completeness), x2: x.value(end), y2: y.value(a - b * end) }
})
function follow(event) {
  const box = event.currentTarget.getBoundingClientRect()
  const position = ((event.clientX - box.left) / box.width) * width.value
  hovered.value = points.value.reduce((best, point) => Math.abs(point.x - position) < Math.abs(best.x - position) ? point : best)
}
</script>

<template>
  <figure class="plot">
    <figcaption class="readout"><span v-if="hovered">{{ format.magnitude(hovered.magnitude) }}: {{ t('patterns.cumulative').toLowerCase() }} — <b>{{ format.number(hovered.cumulative) }}</b></span>
      <ul v-else class="legend"><li><i class="key-ink"></i>{{ t('patterns.observed') }}</li><template v-if="line"><li><i class="key-hollow"></i>{{ t('patterns.belowCompleteness') }}</li><li><i class="key-line"></i>{{ t('patterns.fitLine') }}</li></template></ul>
    </figcaption>
    <svg ref="svg" class="chart" :height="HEIGHT" :viewBox="`0 0 ${width} ${HEIGHT}`" role="img" :aria-label="t('patterns.gr')" @pointermove="follow" @pointerleave="hovered = null">
      <g class="grid"><line v-for="power in decades + 1" :key="power" :x1="plot.left" :x2="plot.right" :y1="y(power - 1)" :y2="y(power - 1)" /></g>
      <g class="axis">
        <text v-for="power in decades + 1" :key="power" :x="plot.left - 10" :y="y(power - 1) + 4" text-anchor="end">{{ format.number(10 ** (power - 1)) }}</text>
        <text v-for="tick in ticks(low, high, Math.max(3, Math.round(width / 90)))" :key="`m${tick}`" :x="x(tick)" :y="plot.bottom + 20" text-anchor="middle">{{ format.number(tick, 1) }}</text>
        <text :x="(plot.left + plot.right) / 2" :y="HEIGHT - 6" text-anchor="middle">{{ t('patterns.magnitudeAxis') }}</text>
      </g>
      <line v-if="line" v-bind="line" class="fit" />
      <circle v-for="point in points" :key="point.magnitude" :cx="point.x" :cy="point.y" :r="hovered === point ? 6 : 4" class="point" :class="{ hollow: !point.complete }" />
    </svg>
  </figure>
</template>
