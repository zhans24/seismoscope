import { watch } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import { i18n } from './i18n'
import CataloguePage from './pages/CataloguePage.vue'

export const router = createRouter({
  history: createWebHistory(),
  scrollBehavior: (to, from, saved) => saved ?? (to.path === from.path ? undefined : { top: 0 }),
  routes: [
    { path: '/', name: 'catalogue', component: CataloguePage, meta: { title: 'nav.catalogue' } },
    { path: '/patterns', name: 'patterns', component: () => import('./pages/PatternsPage.vue'), meta: { title: 'nav.patterns' } },
    { path: '/events/:id', name: 'event', component: () => import('./pages/EventPage.vue'), props: true, meta: { title: 'event.title' } },
    { path: '/analyses', name: 'analyses', component: () => import('./pages/AnalysesPage.vue'), meta: { title: 'nav.analyses' } },
    { path: '/analyses/:id', name: 'analysis', component: () => import('./pages/AnalysisPage.vue'), props: true, meta: { title: 'analysis.title' } },
    { path: '/:rest(.*)*', redirect: '/' },
  ],
})

watch([router.currentRoute, i18n.global.locale], ([route]) => {
  const title = route.meta.title
  document.title = title ? `${i18n.global.t(title)} · SeismoScope` : 'SeismoScope'
})
