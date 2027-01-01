<template>
  <div class="grid grid-cols-4 gap-4">
    <div class="p-4 bg-gray-800 rounded-lg shadow">
      <h2 class="text-sm text-gray-400">Solar Generation</h2>
      <p class="text-2xl font-bold text-green-400">{{ current.production_kw }} kW</p>
    </div>

    <div class="p-4 bg-gray-800 rounded-lg shadow">
      <h2 class="text-sm text-gray-400">Home Load</h2>
      <p class="text-2xl font-bold text-yellow-400">{{ show(current.consumption_kw) }}</p>
    </div>

    <div class="p-4 bg-gray-800 rounded-lg shadow">
      <h2 class="text-sm text-gray-400">Net Power</h2>
      <p class="text-2xl font-bold" :class="netColor">
        {{ show(current.net_kw) }}
      </p>
    </div>

    <div class="p-4 bg-gray-800 rounded-lg shadow">
      <h2 class="text-sm text-gray-400">Grid Import</h2>
      <p class="text-2xl font-bold text-blue-400">{{ show(current.grid_kw) }}</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'

// null = not measured (no consumption meter)
type Power = number | null

const current = ref<Record<'production_kw' | 'consumption_kw' | 'net_kw' | 'grid_kw', Power>>({
  production_kw: 0,
  consumption_kw: 0,
  net_kw: 0,
  grid_kw: 0
})

const round = (v: Power): Power => (v === null ? null : Number(v.toFixed(2)))
const show = (v: Power) => (v === null ? "Not measured" : `${v} kW`)

const netColor = computed(() =>
  (current.value.net_kw ?? 0) >= 0 ? "text-green-400" : "text-red-400"
)

async function loadCurrent() {
  const res = await fetch("/api/current")
  const data = await res.json()

  // ⭐ Store rounded values directly
  current.value = {
    production_kw: round(data.production_kw),
    consumption_kw: round(data.consumption_kw),
    grid_kw: round(data.grid_kw),
    // solar minus home load: positive when producing more than the home uses
    net_kw: data.consumption_kw === null ? null : round(data.production_kw - data.consumption_kw)
  }
}

onMounted(() => {
  loadCurrent()
  setInterval(loadCurrent, 5000)
})
</script>
