import { onBeforeUnmount, onMounted, ref } from 'vue'

/** Width of an SVG in CSS pixels, so chart text keeps its size on any screen. */
export function useChartWidth(element, initial = 760) {
  const width = ref(initial)
  const observer = new ResizeObserver(([entry]) => {
    if (entry.contentRect.width) width.value = Math.round(entry.contentRect.width)
  })
  onMounted(() => observer.observe(element.value))
  onBeforeUnmount(() => observer.disconnect())
  return width
}
