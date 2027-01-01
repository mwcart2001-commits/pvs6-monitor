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

        <button
          type="button"
          @click="shift(-1)"
          :aria-label="`Previous ${period}`"
          :title="`Previous ${period}`"
          class="px-3 py-1 rounded text-sm font-medium bg-gray-200 text-gray-700 disabled:opacity-40 disabled:cursor-not-allowed"
        >
          ◀
        </button>

        <input
          type="date"
          v-model="selectedDate"
          @change="loadData"
          class="border rounded px-2 py-1 text-sm"
        />

        <button
          type="button"
          @click="shift(1)"
          :disabled="atLatest"
          :aria-label="`Next ${period}`"
          :title="`Next ${period}`"
          class="px-3 py-1 rounded text-sm font-medium bg-gray-200 text-gray-700 disabled:opacity-40 disabled:cursor-not-allowed"
        >
          ▶
        </button>

        <a
          :href="exportUrl"
          download
          class="px-3 py-1 rounded text-sm font-medium bg-green-600 text-white"
        >
          Export CSV
        </a>
      </div>
    </div>

    <p class="text-sm text-gray-600 mb-2">{{ rangeText }}<span v-if="loading"> Loading…</span></p>
    <p v-if="error" class="text-sm text-red-600 mb-2">{{ error }}</p>

    <div v-if="totals" class="flex flex-wrap gap-6 text-sm mb-3">
      <span>Generation: <b>{{ totals.production_kwh }} kWh</b></span>
      <span v-if="totals.grid_kwh === null">Grid and home use: <b>not measured</b></span>
      <span v-if="totals.grid_kwh !== null">
        Grid: <b>{{ totals.grid_kwh }} kWh</b>
        ({{ totals.grid_kwh >= 0 ? "net import" : "net export" }})
      </span>
      <span v-if="totals.consumption_kwh !== null">Home use: <b>{{ totals.consumption_kwh }} kWh</b></span>
    </div>

    <div style="height: 380px;">
      <canvas ref="canvas"></canvas>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from "vue";
import Chart from "chart.js/auto";

const periods = [
  { value: "day", label: "Day (24 h)" },
  { value: "week", label: "Week (7 d)" },
  { value: "month", label: "Month" },
  { value: "year", label: "Year" }
];

const canvas = ref(null);
const period = ref("day");
// Local date, not toISOString() (which is UTC and can be off by a day).
function toIso(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
const selectedDate = ref(toIso(new Date()));
const loading = ref(false);
let requestId = 0;
const totals = ref(null);
const range = ref(null);
const error = ref("");
let chart = null;

const query = computed(() => `period=${period.value}&date=${selectedDate.value}`);
const exportUrl = computed(() => `/api/summary/export?${query.value}`);
const rangeText = computed(() =>
  range.value ? `${range.value.start.replace("T", " ")} to ${range.value.end.replace("T", " ")}` : ""
);

// True when the selected period already includes today, so there is nothing newer.
const atLatest = computed(() => {
  const len = { day: 10, week: 10, month: 7, year: 4 }[period.value];
  return selectedDate.value.slice(0, len) >= toIso(new Date()).slice(0, len);
});

// Move one day / week / month / year back (-1) or forward (+1), never past today.
function shift(step) {
  if (!selectedDate.value) return;
  const [y, m, d] = selectedDate.value.split("-").map(Number);
  let next;
  if (period.value === "day" || period.value === "week") {
    next = new Date(y, m - 1, d + step * (period.value === "week" ? 7 : 1));
  } else {
    const month = m - 1 + step * (period.value === "year" ? 12 : 1);
    const lastDay = new Date(y, month + 1, 0).getDate();
    next = new Date(y, month, Math.min(d, lastDay)); // e.g. Mar 31 -> Feb 28
  }
  const iso = toIso(next);
  const today = toIso(new Date());
  selectedDate.value = iso > today ? today : iso;
  loadData();
}

function setPeriod(p) {
  period.value = p;
  loadData();
}

async function loadData() {
  const id = ++requestId; // ignore replies that a newer click has overtaken
  error.value = "";
  loading.value = true;
  let data;
  try {
    const res = await fetch(`/api/summary?${query.value}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    data = await res.json();
  } catch (e) {
    if (id === requestId) {
      error.value = `Could not load summary: ${e.message}`;
      loading.value = false;
    }
    return;
  }
  if (id !== requestId || !canvas.value) return;
  loading.value = false;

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
