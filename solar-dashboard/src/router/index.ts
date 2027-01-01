import { createRouter, createWebHistory } from 'vue-router'
import DashboardPage from '../pages/DashboardPage.vue'

const routes = [
  { path: '/', component: DashboardPage },
  // Old status page; its panels are now a tab on the dashboard
  { path: '/current-system', redirect: '/' }
]

export default createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes
})
