import { ref, onMounted } from 'vue'

export function usePanels() {
  const panels = ref([])
  const loading = ref(true)
  const error = ref<string | null>(null)

  async function loadPanels() {
    loading.value = true
    error.value = null

    try {
      const res = await fetch('/api/panels')
      if (!res.ok) throw new Error(`HTTP ${res.status}`)

      const data = await res.json()

      // Sort by physical layout; numeric so R1C10 comes after R1C2
      data.sort((a: any, b: any) =>
        a.physical_label.localeCompare(b.physical_label, undefined, { numeric: true })
      )

      panels.value = data
    } catch (err) {
      error.value = err instanceof Error ? err.message : String(err)
    } finally {
      loading.value = false
    }
  }

  onMounted(loadPanels)

  return {
    panels,
    loading,
    error,
    reload: loadPanels
  }
}
