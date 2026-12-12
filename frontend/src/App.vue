<script setup>
import { useI18n } from 'vue-i18n'
import { LOCALES, setLocale } from './i18n'

const { t, locale } = useI18n()
const names = { ru: 'Русский', en: 'English' }
</script>

<template>
  <a class="skip-link" href="#content">{{ t('nav.skip') }}</a>
  <header class="topbar">
    <RouterLink class="brand" to="/">Seismo<span>Scope</span></RouterLink>
    <nav :aria-label="t('nav.label')">
      <RouterLink to="/">{{ t('nav.catalogue') }}</RouterLink>
      <RouterLink to="/patterns">{{ t('nav.patterns') }}</RouterLink>
      <RouterLink to="/analyses">{{ t('nav.analyses') }}</RouterLink>
    </nav>
    <div class="segmented" role="group" :aria-label="t('nav.language')">
      <button v-for="code in LOCALES" :key="code" type="button" :lang="code" :aria-label="names[code]" :aria-pressed="locale === code" @click="setLocale(code)">{{ code.toUpperCase() }}</button>
    </div>
  </header>
  <main id="content" tabindex="-1">
    <RouterView v-slot="{ Component, route }"><component :is="Component" :key="route.path" /></RouterView>
  </main>
  <footer class="footer">{{ t('footer') }}</footer>
</template>
