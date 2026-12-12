<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { countries, countryName } from '../lib/countries'
import { clearRegion, filterProblem, filters, selectCountry, selectPlace, setPeriod } from '../lib/filters'
import PlaceSearch from './PlaceSearch.vue'

defineProps({ loading: Boolean })
const emit = defineEmits(['apply'])
const { t, locale } = useI18n()

const PERIODS = { day: 1, week: 7, month: 30, year: 365 }
const options = computed(() => countries.map((country) => ({ country, name: countryName(country, locale.value) })).sort((a, b) => a.name.localeCompare(b.name, locale.value)))
const problem = computed(filterProblem)
const countryKey = computed({
  get: () => filters.country?.key ?? '',
  set: (key) => selectCountry(countries.find((country) => country.key === key) ?? null),
})
const place = computed({ get: () => filters.place, set: selectPlace })

function changeRegion(region) {
  if (region === 'world') clearRegion()
  else filters.region = region
}
</script>

<template>
  <form class="filters" @submit.prevent="!problem && emit('apply')">
    <fieldset>
      <legend>{{ t('filters.period') }}</legend>
      <div class="row">
        <input v-model="filters.start" type="datetime-local" required :aria-label="t('filters.start')" :title="t('filters.start')" />
        <input v-model="filters.end" type="datetime-local" required :aria-label="t('filters.end')" :title="t('filters.end')" />
      </div>
      <div class="presets"><button v-for="(days, name) in PERIODS" :key="name" type="button" @click="setPeriod(days)">{{ t(`filters.${name}`) }}</button></div>
    </fieldset>
    <fieldset>
      <legend>{{ t('filters.magnitude') }}</legend>
      <div class="row pair">
        <label><span>{{ t('filters.from') }}</span><input v-model="filters.minMagnitude" type="number" min="-2" max="10" step="0.1" /></label>
        <label><span>{{ t('filters.to') }}</span><input v-model="filters.maxMagnitude" type="number" min="-2" max="10" step="0.1" /></label>
      </div>
    </fieldset>
    <fieldset>
      <legend>{{ t('filters.depth') }}</legend>
      <div class="row pair">
        <label><span>{{ t('filters.from') }}</span><input v-model="filters.minDepth" type="number" min="0" max="1000" step="any" /></label>
        <label><span>{{ t('filters.to') }}</span><input v-model="filters.maxDepth" type="number" min="0" max="1000" step="any" /></label>
      </div>
    </fieldset>
    <fieldset class="region">
      <legend>{{ t('filters.region') }}</legend>
      <div class="row">
        <select :value="filters.region" :aria-label="t('filters.region')" @change="changeRegion($event.target.value)">
          <option v-for="region in ['world', 'country', 'place']" :key="region" :value="region">{{ t(`filters.${region}`) }}</option>
        </select>
        <select v-if="filters.region === 'country'" v-model="countryKey" :aria-label="t('filters.country')">
          <option value="" disabled>{{ t('filters.chooseCountry') }}</option>
          <option v-for="{ country, name } in options" :key="country.key" :value="country.key">{{ name }}</option>
        </select>
        <template v-if="filters.region === 'place'">
          <PlaceSearch v-model="place" />
          <label class="radius"><span>{{ t('filters.radius') }}</span><input v-model.number="filters.radius" type="number" min="10" max="20000" step="10" required /></label>
        </template>
      </div>
    </fieldset>
    <div class="submit">
      <button class="button primary" :disabled="loading || Boolean(problem)">{{ loading ? t('filters.loading') : t('filters.apply') }}</button>
      <p v-if="problem" class="hint is-error" role="status">{{ t(`filters.problems.${problem}`) }}</p>
    </div>
  </form>
</template>
