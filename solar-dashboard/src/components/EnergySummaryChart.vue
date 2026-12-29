<template>
  <div class="p-4 bg-white shadow rounded w-full">
    <div class="flex flex-wrap items-center justify-between gap-3 mb-4">
      <h2 class="text-xl font-semibold">Energy Summary (kWh)</h2>

      <div class="flex flex-wrap items-center gap-2">
        <button
          v-for="p in periods"
          :key="p.value"
          @click="setPeriod(p.value)"
          :class="[
            'px-3 py-1 rounded text-sm font-medium',
            period === p.value ? 'bg-blue-600 text-white' : 'bg-gray-200 text-gray-700'
          ]"
        >
          {{ p.label }}
        </button>

        <input
          type="date"
          v-model="selectedDate"
          @change="loadData"
          class="border rounded px-2 py-1 text-sm"
        />

        <a
          :href="exportUrl"
          download
          class="px-3 py-1 rounded text-sm font-medium bg-green-600 text-white"
        >
          Export CSV
        </a>
      </div>
    </div>

    <p class="text-sm text-gray-600 mb-2">{{ rangeText }}</p>
    <p v-if="error" class="text-sm text-red-600 mb-2">{{ error }}</p>

    <div v-if="totals" class="flex flex-wrap gap-6 text-sm mb-3">
      <span>Generation: <b>{{ totals.production_kwh }} kWh</b></span>
      <span>
        Grid: <b>{{ totals.grid_kwh }} kWh</b>
        ({{ totals.grid_kwh >= 0 ? "net import" : "net export" }})
      </span>
      <span>Home use: <b>{{ totals.consumption_kwh }} kWh</b></span>
    </div>

    <div style="height: 380px;">
      <canvas ref="canvas"></canvas>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from "vue";
import Chart from "chart.js/auto";

// Same host as the dashboard, API port (matches the other charts' direct-to-API calls).
const API = `http://${window.location.hostname}:8000`;

const periods = [
  { value: "day", label: "Day (24 h)" },
  { value: "week", label: "Week (7 d)" },
  { value: "month", label: "Month" },
  { value: "year", label: "Year" }
];

const canvas = ref(null);
const period = ref("day");
// Local date, not toISOString() (which is UTC and can be off by a day).
const today = new Date();
const selectedDate = ref(
  `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`
);
const totals = ref(null);
const range = ref(null);
const error = ref("");
let chart = null;

const query = computed(() => `period=${period.value}&date=${selectedDate.value}`);
const exportUrl = computed(() => `${API}/api/summary/export?${query.value}`);
const rangeText = computed(() =>
  range.value ? `${range.value.start.replace("T", " ")} to ${range.value.end.replace("T", " ")}` : ""
);

function setPeriod(p) {
  period.value = p;
  loadData();
}

async function loadData() {
  error.value = "";
  let data;
  try {
    const res = await fetch(`${API}/api/summary?${query.value}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    data = await res.json();
  } catch (e) {
    error.value = `Could not load summary: ${e.message}`;
    return;
  }

  totals.value = data.totals;
  range.value = { start: data.start, end: data.end };

  const labels = data.buckets.map((b) => b.label);
  const config = {
    data: {
      labels,
      datasets: [
        {
          type: "bar",
          label: "Generation (kWh)",
          data: data.buckets.map((b) => b.production_kwh),
          backgroundColor: "rgba(34, 197, 94, 0.6)",
          borderColor: "#22c55e",
          borderWidth: 1
        },
        {
          type: "bar",
          label: "Home use (kWh)",
          data: data.buckets.map((b) => b.consumption_kwh),
          backgroundColor: "rgba(59, 130, 246, 0.6)",
          borderColor: "#3b82f6",
          borderWidth: 1
        },
        {
          type: "line",
          label: "Grid (kWh, + import / − export)",
          data: data.buckets.map((b) => b.grid_kwh),
          borderColor: "#f97316",
          backgroundColor: "rgba(249, 115, 22, 0.2)",
          borderWidth: 3,
          tension: 0.25
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: { y: { title: { display: true, text: "kWh" } } },
      interaction: { mode: "index", intersect: false }
    }
  };

  if (chart) chart.destroy();
  chart = new Chart(canvas.value.getContext("2d"), config);
}

onMounted(loadData);
onBeforeUnmount(() => chart && chart.destroy());
</script>
