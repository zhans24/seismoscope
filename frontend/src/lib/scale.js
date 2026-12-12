/** Round tick values that cover [low, high]. */
export function ticks(low, high, count = 6) {
  const span = high - low
  if (!(span > 0)) return [low]
  const raw = span / count
  const power = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 5, 10].find((factor) => factor * power >= raw) * power
  const first = Math.ceil(low / step - 1e-9)
  const last = Math.floor(high / step + 1e-9)
  return Array.from({ length: last - first + 1 }, (_, index) => Number(((first + index) * step).toPrecision(12)) || 0)
}

/** Time ticks on human intervals of seconds. */
export function secondTicks(low, high, count = 8) {
  const step = [5, 10, 15, 30, 60, 120, 300, 600].find((value) => (high - low) / value <= count) ?? 600
  const result = []
  for (let index = Math.ceil(low / step); index * step <= high; index += 1) result.push(index * step || 0)
  return result
}

export const linear = (d0, d1, r0, r1) => (value) => r0 + ((value - d0) / (d1 - d0 || 1)) * (r1 - r0)

/** Push labels apart vertically while keeping their order. */
export function spread(positions, gap, low, high) {
  const order = positions.map((position, index) => ({ position, index })).sort((a, b) => a.position - b.position)
  let previous = low - gap
  for (const item of order) previous = item.position = Math.max(item.position, previous + gap)
  let next = high + gap
  for (const item of order.reverse()) next = item.position = Math.min(item.position, next - gap)
  const result = []
  for (const item of order) result[item.index] = item.position
  return result
}
