<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { request } from '../lib/api'
import { useFormat } from '../lib/format'

const place = defineModel({ type: Object, default: null })
const { t, locale } = useI18n()
const format = useFormat()
const text = ref(place.value?.name ?? '')
const items = ref([])
const state = ref('idle')
const error = ref(null)
const open = ref(false)
const active = ref(-1)
let timer
let controller

watch(text, (value) => {
  clearTimeout(timer)
  controller?.abort()
  if (value === place.value?.name) return
  place.value = null
  const query = value.trim()
  open.value = query.length >= 2
  items.value = []
  active.value = -1
  if (open.value) {
    state.value = 'loading'
    timer = setTimeout(() => search(query), 300)
  }
})
watch(place, (value) => { if (value && value.name !== text.value) text.value = value.name })

async function search(query) {
  controller = new AbortController()
  const { signal } = controller
  try {
    items.value = (await request('/places', { params: { query, language: locale.value }, signal })).items
    state.value = 'ready'
  } catch (cause) {
    if (signal.aborted) return
    error.value = cause
    state.value = 'error'
  }
}

function choose(item) {
  if (!item) return
  place.value = item
  text.value = item.name
  open.value = false
}

function onKey(event) {
  if (!open.value) return
  if (event.key === 'ArrowDown') active.value = Math.min(active.value + 1, items.value.length - 1)
  else if (event.key === 'ArrowUp') active.value = Math.max(active.value - 1, 0)
  else if (event.key === 'Enter') choose(items.value[Math.max(active.value, 0)])
  else if (event.key === 'Escape') open.value = false
  else return
  event.preventDefault()
}

const details = (item) => [item.region !== item.name ? item.region : null, item.country].filter(Boolean).join(', ')
onBeforeUnmount(() => { clearTimeout(timer); controller?.abort() })
</script>

<template>
  <div class="place-search" @focusout="(event) => { if (!event.currentTarget.contains(event.relatedTarget)) open = false }">
    <input v-model="text" type="search" maxlength="80" autocomplete="off" role="combobox" aria-autocomplete="list" aria-controls="place-options" :aria-expanded="open" :aria-activedescendant="active >= 0 ? `place-${active}` : undefined" :aria-label="t('filters.placeName')" :placeholder="t('filters.placeName')" @keydown="onKey" @focus="open = !place && text.trim().length >= 2" />
    <ul v-if="open" id="place-options" role="listbox">
      <li v-if="state === 'loading'" class="note">{{ t('common.loading') }}</li>
      <li v-else-if="state === 'error'" class="note">{{ format.error(error) }}</li>
      <li v-else-if="!items.length" class="note">{{ t('filters.noPlaces') }}</li>
      <li v-for="(item, index) in items" v-else :id="`place-${index}`" :key="item.id" role="option" :aria-selected="index === active" @mousedown.prevent="choose(item)"><b>{{ item.name }}</b><span>{{ details(item) }}</span></li>
    </ul>
  </div>
</template>
