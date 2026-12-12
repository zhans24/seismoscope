<script setup>
import { computed, onMounted, ref } from 'vue'
import { geoNaturalEarth1, geoPath } from 'd3-geo'
import { useI18n } from 'vue-i18n'
import { request } from '../lib/api'
import { countries, countryName } from '../lib/countries'
import { useFormat } from '../lib/format'

const props = defineProps({ events: { type: Array, default: () => [] }, country: { type: Object, default: null } })
const emit = defineEmits(['select-country', 'select-event'])
const { t, locale } = useI18n()
const format = useFormat()

const WIDTH = 1020
const HEIGHT = 500
const projection = geoNaturalEarth1().fitExtent([[6, 6], [WIDTH - 6, HEIGHT - 6]], { type: 'Sphere' })
const path = geoPath(projection)
const sphere = path({ type: 'Sphere' })
const shapes = countries.map((country) => ({ country, d: path(country.shape) }))
const boundaries = ref([])
const hovered = ref(null)
const viewport = ref(null)

const radius = (magnitude) => 1.5 + Math.max(0, (magnitude ?? 3) - 3) ** 1.6 * 0.95
// Strong events last, so that they stay on top.
const markers = computed(() => props.events
  .map((event) => ({ event, point: projection([event.longitude, event.latitude]), r: radius(event.magnitude) }))
  .sort((a, b) => a.r - b.r))
const tooltip = computed(() => hovered.value && {
  left: `${(hovered.value.point[0] / WIDTH) * 100}%`, top: `${((hovered.value.point[1] - hovered.value.r) / HEIGHT) * 100}%`,
  edge: hovered.value.point[0] < WIDTH * 0.18 ? 'start' : hovered.value.point[0] > WIDTH * 0.82 ? 'end' : 'middle',
})

onMounted(async () => {
  const element = viewport.value
  element.scrollLeft = (element.scrollWidth - element.clientWidth) / 2
  // The map works without plate boundaries, so a failure here is not shown.
  const layer = await request('/layers/plate-boundaries').catch(() => ({ features: [] }))
  boundaries.value = layer.features.map((item) => ({ d: path(item), kind: item.properties.kind }))
})
</script>

<template>
  <div class="world-map">
    <div ref="viewport" class="viewport">
      <div class="canvas">
        <svg :viewBox="`0 0 ${WIDTH} ${HEIGHT}`" role="img" :aria-label="t('map.label')">
          <path :d="sphere" class="ocean" />
          <path v-for="{ country: item, d } in shapes" :key="item.key" :d="d" class="land" :class="{ active: country?.key === item.key }" @click="emit('select-country', item)"><title>{{ countryName(item, locale) }}</title></path>
          <path v-for="(boundary, index) in boundaries" :key="index" :d="boundary.d" class="boundary" :class="boundary.kind" />
          <g v-for="marker in markers" :key="marker.event.id" class="marker" :transform="`translate(${marker.point})`" @mouseenter="hovered = marker" @mouseleave="hovered = null" @click="emit('select-event', marker.event)">
            <circle class="hit" :r="Math.max(marker.r + 2, 7)" /><circle class="dot" :r="marker.r" />
          </g>
        </svg>
        <div v-if="hovered" class="tooltip" :class="tooltip.edge" :style="{ left: tooltip.left, top: tooltip.top }"><b>{{ format.magnitude(hovered.event.magnitude) }}</b> {{ format.place(hovered.event.place) }}<small>{{ format.time(hovered.event.time) }} · {{ format.km(hovered.event.depth_km) }}</small></div>
      </div>
      <slot />
    </div>
    <ul class="legend" :aria-label="t('map.legend')">
      <li><i class="key-dot"></i>{{ t('map.epicentre') }}</li>
      <li v-for="kind in ['convergent', 'divergent', 'transform']" :key="kind"><svg width="20" height="6" aria-hidden="true"><line x1="0" x2="20" y1="3" y2="3" class="boundary" :class="kind" /></svg>{{ t(`map.${kind}`) }}</li>
      <li class="map-hint">{{ t('map.hint') }}</li>
    </ul>
  </div>
</template>
