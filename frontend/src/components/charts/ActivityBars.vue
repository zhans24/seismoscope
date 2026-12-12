<script setup>
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useFormat } from '../../lib/format'

const props = defineProps({ data: { type: Object, required: true } })
const { t } = useI18n()
const format = useFormat()
const hovered = ref(null)
const peak = computed(() => Math.max(1, ...props.data.bins.map((bin) => bin.count)))
const strongest = computed(() => props.data.bins.reduce((best, bin) => bin.count > best.count ? bin : best))
const shown = computed(() => hovered.value ?? strongest.value)
</script>

<template>
  <figure class="activity">
    <figcaption class="readout">{{ format.date(shown.start) }}: <b>{{ t('common.events', { n: format.number(shown.count) }, shown.count) }}</b></figcaption>
    <div class="bars" role="img" :aria-label="t('patterns.activity')" @pointerleave="hovered = null">
      <span v-for="bin in data.bins" :key="bin.start" :class="{ lead: bin === shown }" @pointerenter="hovered = bin"><i :style="{ height: `${(bin.count / peak) * 100}%` }"></i></span>
    </div>
    <div class="bar-axis"><span>{{ format.date(data.bins[0].start) }}</span><span>{{ format.date(data.bins.at(-1).start) }}</span></div>
  </figure>
</template>
