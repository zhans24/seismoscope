<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useFormat } from '../../lib/format'

const props = defineProps({ pairs: { type: Array, required: true }, stations: { type: Array, required: true } })
const { t } = useI18n()
const format = useFormat()
const names = computed(() => props.stations.filter((name) => props.pairs.some((pair) => pair.a === name || pair.b === name)))
const values = computed(() => new Map(props.pairs.flatMap(({ a, b, correlation }) => [[`${a}|${b}`, correlation], [`${b}|${a}`, correlation]])))
const value = (a, b) => values.value.get(`${a}|${b}`)
const shade = (correlation) => ({ '--share': `${Math.round(Math.max(0, correlation) * 100)}%` })
</script>

<template>
  <div class="table-scroll" tabindex="0" :aria-label="t('analysis.similarity')">
    <table class="matrix">
      <thead><tr><td></td><th v-for="name in names" :key="name" scope="col">{{ name }}</th></tr></thead>
      <tbody><tr v-for="row in names" :key="row"><th scope="row">{{ row }}</th><td v-for="column in names" :key="column" :class="{ self: row === column, strong: value(row, column) >= 0.6 }" :style="row === column ? null : shade(value(row, column) ?? 0)">{{ row === column ? '' : format.number(value(row, column), 2) }}</td></tr></tbody>
    </table>
  </div>
</template>
