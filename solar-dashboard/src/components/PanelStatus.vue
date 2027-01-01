<template>
  <div class="p-4 bg-white shadow rounded w-full">
    <div class="flex flex-wrap items-center justify-between gap-3 mb-4">
      <h2 class="text-xl font-semibold">Panel Status</h2>

      <div class="flex flex-wrap gap-2">
        <button
          v-for="metric in metrics"
          :key="metric.key"
          @click="selectedMetric = metric.key"
          :class="[
            'px-3 py-1 rounded text-sm font-medium',
            selectedMetric === metric.key
              ? 'bg-blue-600 text-white'
              : 'bg-gray-200 text-gray-700'
          ]"
        >
          {{ metric.label }}
        </button>
      </div>
    </div>

    <PanelGrid :metric="selectedMetric" />
  </div>
</template>

<script setup>
import { ref } from 'vue'
import PanelGrid from './PanelGrid.vue'

const metrics = [
  { key: 'power', label: 'Power (W)' },
  { key: 'voltage', label: 'Voltage (V)' },
  { key: 'current', label: 'Current (A)' },
  { key: 'temperature', label: 'Temperature (°F)' }
]

const selectedMetric = ref('power')
</script>
