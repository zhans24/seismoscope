<script setup>
/**
 * Azimuthal equidistant map centred on the epicentre: distances from the centre are true,
 * so circles are equal distances and a wavefront is a circle.
 */
import { computed, onMounted, ref } from 'vue'
import { geoAzimuthalEquidistant, geoCircle, geoDistance, geoPath } from 'd3-geo'
import { feature } from 'topojson-client'
import { useI18n } from 'vue-i18n'
import { useFormat } from '../lib/format'
import { spread, ticks } from '../lib/scale'

const props = defineProps({
  event: { type: Object, required: true },
  /** [{ key, latitude, longitude, selected, strength (0..1), arrived }] */
  stations: { type: Array, required: true },
  /** Wavefront radii in km: { p, s } */
  fronts: { type: Object, default: null },
  selectable: Boolean,
  label: { type: String, required: true },
})
const emit = defineEmits(['toggle'])
const { t } = useI18n()
const format = useFormat()

const SIZE = 520
const CENTRE = SIZE / 2
const KM = 6371
const LABEL_WIDTH = 76
const land = ref(null)
const centre = computed(() => [props.event.longitude, props.event.latitude])
const reach = computed(() => Math.max(50, ...props.stations.map((station) => geoDistance(centre.value, [station.longitude, station.latitude]) * KM)) * 1.12)
const projection = computed(() => {
  const angle = Math.min(reach.value / KM, Math.PI)
  return geoAzimuthalEquidistant().rotate([-centre.value[0], -centre.value[1]]).translate([CENTRE, CENTRE]).scale((CENTRE - 4) / angle).clipAngle(Math.min((angle * 180) / Math.PI, 179.9)).precision(0.3)
})
const path = computed(() => geoPath(projection.value))
const toPixels = (km) => (km / reach.value) * (CENTRE - 4)
const rings = computed(() => ticks(0, reach.value, 3).filter((km) => km > 0 && km < reach.value * 0.97))
const landPath = computed(() => land.value && path.value(land.value))
const horizon = computed(() => path.value(geoCircle().center(centre.value).radius(Math.min((reach.value / KM) * (180 / Math.PI), 179.9) * 0.9999)()))
const points = computed(() => {
  const placed = props.stations.map((station) => {
    const [x, y] = projection.value([station.longitude, station.latitude])
    // Labels point away from the centre, except next to the edge, where they would be cut off.
    return { ...station, x, y, left: x < CENTRE ? x > LABEL_WIDTH : x > SIZE - LABEL_WIDTH }
  })
  for (const side of [true, false]) {
    const group = placed.filter((point) => point.left === side)
    const labels = spread(group.map((point) => point.y), 15, 12, SIZE - 8)
    group.forEach((point, index) => { point.labelY = labels[index] })
  }
  return placed
})

onMounted(async () => {
  const world = (await import('world-atlas/countries-50m.json')).default
  land.value = feature(world, world.objects.countries)
})
</script>

<template>
  <svg class="station-map" :class="{ selectable }" :viewBox="`0 0 ${SIZE} ${SIZE}`" role="img" :aria-label="label">
    <path :d="horizon" class="ocean" />
    <path v-if="landPath" :d="landPath" class="land" />
    <g v-for="km in rings" :key="km"><circle :cx="CENTRE" :cy="CENTRE" :r="toPixels(km)" class="ring" /><text :x="CENTRE" :y="CENTRE - toPixels(km) - 4" class="ring-label">{{ format.km(km) }}</text></g>
    <template v-if="fronts">
      <circle v-for="wave in ['s', 'p']" v-show="fronts[wave] > 0 && fronts[wave] < reach" :key="wave" :cx="CENTRE" :cy="CENTRE" :r="toPixels(Math.max(fronts[wave] ?? 0, 0))" class="front" :class="wave" />
    </template>
    <g class="epicentre"><title>{{ t('analysis.epicentre') }}</title><path :d="`M${CENTRE - 7},${CENTRE}H${CENTRE + 7}M${CENTRE},${CENTRE - 7}V${CENTRE + 7}`" /><circle :cx="CENTRE" :cy="CENTRE" r="3" /></g>
    <g v-for="point in points" :key="point.key" class="station" :class="{ selected: point.selected, arrived: point.arrived }" @click="selectable && emit('toggle', point.key)">
      <line v-if="point.selected" :x1="point.x" :y1="point.y" :x2="point.x + (point.left ? -12 : 12)" :y2="point.labelY - 3" class="leader" />
      <circle v-if="point.strength" :cx="point.x" :cy="point.y" :r="5 + point.strength * 20" class="strength" />
      <circle :cx="point.x" :cy="point.y" r="4.5" class="dot" /><circle v-if="selectable" :cx="point.x" :cy="point.y" r="11" class="hit" />
      <text v-if="point.selected" :x="point.x + (point.left ? -14 : 14)" :y="point.labelY" :text-anchor="point.left ? 'end' : 'start'">{{ point.key }}</text>
      <title v-else>{{ point.key }}</title>
    </g>
  </svg>
</template>
