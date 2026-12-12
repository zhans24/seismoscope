<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

const page = defineModel({ type: Number, required: true })
const props = defineProps({ total: { type: Number, required: true }, size: { type: Number, required: true }, label: { type: String, required: true } })
const { t } = useI18n()
const pages = computed(() => Math.ceil(props.total / props.size))
const range = computed(() => ({ from: (page.value - 1) * props.size + 1, to: Math.min(page.value * props.size, props.total), total: props.total }))
</script>

<template>
  <nav v-if="pages > 1" class="pager" :aria-label="label">
    <button type="button" class="button" :disabled="page === 1" @click="page -= 1">{{ t('common.previous') }}</button>
    <span class="figures">{{ t('common.range', range) }}</span>
    <button type="button" class="button" :disabled="page >= pages" @click="page += 1">{{ t('common.next') }}</button>
  </nav>
</template>
