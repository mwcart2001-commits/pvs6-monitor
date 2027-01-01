<template>
  <div class="space-y-4">

    <div v-if="loading" class="text-gray-500 text-sm">
      Loading panel data…
    </div>

    <div v-else-if="error" class="text-red-600 text-sm">
      Failed to load panel data
    </div>

    <div v-else>
      <div
        v-for="row in rows"
        :key="row.name"
        class="flex flex-wrap justify-center gap-2"
      >
        <PanelTile
          v-for="panel in row.panels"
          :key="panel.inverter_serial"
          :label="tileLabel(panel)"
          :value="formatValue(panel)"
          :unit="unitForMetric"
          :status="panel.status"
          class="w-20 sm:w-24"
        />
      </div>
    </div>

  </div>
</template>

<script setup>
import { computed } from 'vue'
import PanelTile from './PanelTile.vue'
import { usePanels } from '../composables/usePanels'

const props = defineProps({
  metric: {
    type: String,
    required: true
  }
})

const { panels, loading, error } = usePanels()

const metricMap = {
  power: 'ac_power_kw',
  voltage: 'ac_voltage_v',
  current: 'ac_current_a',
  temperature: 'heatsink_temp_c'
}

const unitForMetric = computed(() => {
  if (props.metric === 'power') return 'W'
  if (props.metric === 'voltage') return 'V'
  if (props.metric === 'current') return 'A'
  if (props.metric === 'temperature') return '°F'
  return ''
})

function formatValue(panel) {
  const raw = panel[metricMap[props.metric]]

  if (raw == null) return '—'

  if (props.metric === 'power') {
    return (raw * 1000).toFixed(0)
  }

  if (props.metric === 'temperature') {
    return ((raw * 9/5) + 32).toFixed(1)
  }

  return raw
}

// One row per R number. Panels without an R#C# label go in a last row.
const rows = computed(() => {
  const groups = new Map()
  for (const panel of panels.value) {
    const name = panel.physical_label?.match(/^R\d+/)?.[0] ?? 'other'
    if (!groups.has(name)) groups.set(name, [])
    groups.get(name).push(panel)
  }
  const rowNumber = name => (name === 'other' ? Infinity : Number(name.slice(1)))
  return [...groups]
    .map(([name, items]) => ({ name, panels: items }))
    .sort((a, b) => rowNumber(a.name) - rowNumber(b.name))
})

// Unlabelled panels show the end of their serial so they can be told apart
function tileLabel(panel) {
  return panel.physical_label === 'UNKNOWN'
    ? panel.inverter_serial.slice(-5)
    : panel.physical_label
}
</script>
