<script setup>
import { ref, onMounted } from "vue";
import DailyChart from "../components/DailyChart.vue";
import DailyHourlyChart from "../components/DailyHourlyChart.vue";
import EnergySummaryChart from "../components/EnergySummaryChart.vue";
import CurrentPowerStatus from "../components/CurrentPowerStatus.vue"
import EnergySummary from "../components/EnergySummary.vue"

const view = ref("hourly");
//const view = ref("power");

// ⭐ Mode indicator state
const mode = ref("unknown");

// ⭐ Fetch mode from backend
onMounted(async () => {
  try {
    const res = await fetch("/mode");
    const data = await res.json();
    mode.value = data.mode;
  } catch {
    mode.value = "unknown";
  }
});
</script>

<template>
  <div class="p-6 space-y-6">
    <!-- Page Title -->
    <h1 class="text-xl font-semibold tracking-tight">Current System Status</h1>


    <CurrentPowerStatus />

    <!-- Toggle Buttons (moved below) -->
    <div class="flex gap-3 mb-4 justify-center">
      <button
        @click="view = 'power'"
        :class="[
          'px-4 py-2 rounded font-medium',
          view === 'power'
            ? 'bg-blue-600 text-white'
            : 'bg-gray-200 text-gray-700'
        ]"
      >
        Dynamic Power (kW)
      </button>

      <button
        @click="view = 'hourly'"
        :class="[
          'px-4 py-2 rounded font-medium',
          view === 'hourly'
            ? 'bg-blue-600 text-white'
            : 'bg-gray-200 text-gray-700'
        ]"
      >
        Hourly Energy (kWh)
      </button>

      <button
        @click="view = 'summary'"
        :class="[
          'px-4 py-2 rounded font-medium',
          view === 'summary'
            ? 'bg-blue-600 text-white'
            : 'bg-gray-200 text-gray-700'
        ]"
      >
        Energy Summary
      </button>
    </div>

    <!-- Chart Display -->
    <div>
      <DailyHourlyChart v-if="view === 'hourly'" />
      <DailyChart v-if="view === 'power'" />
      <EnergySummaryChart v-if="view === 'summary'" />
    </div>

  </div>
</template>


<style>
/* ⭐ Mode Badge Styles */
.mode-badge {
  position: fixed;
  top: 10px;
  right: 10px;
  padding: 4px 8px;
  font-size: 10px;
  font-weight: bold;
  border-radius: 4px;
  color: white;
  z-index: 9999;
  opacity: 0.85;
}

.mode-badge.dev {
  background: #42b883; /* Vue green */
}

.mode-badge.prod {
  background: #35495e; /* Vue dark */
}

.mode-badge.unknown {
  background: #999;
}
</style>
