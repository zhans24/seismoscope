<script setup>
import { onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import PagerNav from '../components/PagerNav.vue'
import StateMessage from '../components/StateMessage.vue'
import { request } from '../lib/api'
import { useFormat } from '../lib/format'

const SIZE = 20
const { t } = useI18n()
const format = useFormat()
const page = ref(1)
const data = ref(null)
const error = ref(null)

async function load() {
  error.value = null
  try {
    data.value = await request('/analyses', { params: { limit: SIZE, offset: (page.value - 1) * SIZE } })
  } catch (cause) {
    error.value = cause
  }
}
onMounted(load)
watch(page, load)
</script>

<template>
  <div class="page">
    <header class="page-head"><div><h1>{{ t('analyses.title') }}</h1><p>{{ t('analyses.lead') }}</p></div></header>
    <StateMessage v-if="error" error :title="format.error(error)"><button class="button" @click="load">{{ t('common.retry') }}</button></StateMessage>
    <p v-else-if="!data" class="hint" role="status">{{ t('common.loading') }}</p>
    <StateMessage v-else-if="!data.total" :title="t('analyses.empty')" :text="t('analyses.emptyText')"><RouterLink class="button" to="/">{{ t('nav.catalogue') }}</RouterLink></StateMessage>
    <template v-else>
      <table class="data-table analyses-table">
        <thead><tr><th scope="col">{{ t('analyses.event') }}</th><th scope="col">{{ t('analyses.stations') }}</th><th scope="col">{{ t('analyses.status') }}</th><th scope="col">{{ t('analyses.created') }}</th></tr></thead>
        <tbody>
          <tr v-for="item in data.items" :key="item.id" @click="$router.push({ name: 'analysis', params: { id: item.id } })">
            <td class="place"><RouterLink :to="{ name: 'analysis', params: { id: item.id } }" @click.stop><span class="magnitude">{{ format.magnitude(item.event?.magnitude) }}</span> {{ format.place(item.event?.place) }}</RouterLink><small>{{ format.time(item.event?.time) }}</small></td>
            <td class="codes" :title="item.stations.join(', ')">{{ item.stations.join(', ') }}</td>
            <td>{{ t(`status.${item.status}`) }}<small v-if="item.status === 'succeeded'">{{ t('analyses.available', { available: item.available, total: item.stations.length }) }}</small></td>
            <td class="time">{{ format.time(item.created_at) }}</td>
          </tr>
        </tbody>
      </table>
      <PagerNav v-model="page" :total="data.total" :size="SIZE" :label="t('analyses.pages')" />
    </template>
  </div>
</template>
