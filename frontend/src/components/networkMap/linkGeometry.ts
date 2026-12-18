import type { MapLink } from './model'

export interface Position { x: number; y: number }
export const cardWidth = 194
export const cardHeight = 66
const laneGap = 28

export function parallelLanes(links: MapLink[]) {
  const groups = new Map<string, MapLink[]>()
  for (const link of links) {
    const pair = JSON.stringify([link.a.node, link.b.node].sort())
    const group = groups.get(pair)
    if (group) group.push(link)
    else groups.set(pair, [link])
  }
  const lanes = new Map<string, { index: number; extent: number }>()
  let padding = 0
  for (const group of groups.values()) {
    group.sort((a, b) => a.id.localeCompare(b.id))
    const extent = (group.length - 1) / 2
    group.forEach((link, index) => lanes.set(link.id, { index: index - extent, extent }))
    padding = Math.max(padding, Math.ceil(extent * laneGap - 12))
  }
  return { lanes, padding }
}

export function layoutLink(a: Position, b: Position, lane: number, extent: number, obstacles: Position[]) {
  const dx = b.x - a.x
  const dy = b.y - a.y
  const horizontalGap = Math.abs(dx) - cardWidth
  const verticalGap = Math.abs(dy) - cardHeight
  const vertical = verticalGap >= 12 && verticalGap > horizontalGap
  const forward = vertical ? dy >= 0 : dx >= 0
  const first = forward ? a : b
  const second = forward ? b : a
  const bend = lane * laneGap
  const crossSize = vertical ? cardWidth : cardHeight
  const spread = Math.max(-crossSize / 2 + 7, Math.min(crossSize / 2 - 7, lane * 10))
  const start = vertical
    ? { x: first.x + cardWidth / 2 + spread, y: first.y + cardHeight }
    : { x: first.x + cardWidth, y: first.y + cardHeight / 2 + spread }
  const end = vertical
    ? { x: second.x + cardWidth / 2 + spread, y: second.y }
    : { x: second.x, y: second.y + cardHeight / 2 + spread }
  const middle = { x: (start.x + end.x) / 2, y: (start.y + end.y) / 2 }
  const along = vertical ? 'y' : 'x'
  const cross = vertical ? 'x' : 'y'
  const alongSize = vertical ? cardHeight : cardWidth
  const margin = 16 + extent * laneGap
  const nearby = obstacles.filter(card => card[along] < end[along] && card[along] + alongSize > start[along])
  const low = Math.min(start[cross], end[cross]) - spread - margin
  const high = Math.max(start[cross], end[cross]) - spread + margin
  if (end[along] - start[along] >= 48 &&
      nearby.some(card => card[cross] < high && card[cross] + crossSize > low)) {
    const nearSide = Math.min(...nearby.map(card => card[cross])) - margin
    const farSide = Math.max(...nearby.map(card => card[cross] + crossSize)) + margin
    const center = middle[cross] - spread
    const goNear = nearSide >= margin && center - nearSide < farSide - center
    const track = (goNear ? nearSide : farSide) + bend
    const point = (longitudinal: number, lateral: number) =>
      vertical ? `${lateral} ${longitudinal}` : `${longitudinal} ${lateral}`
    const entry = start[along] + 18
    const exit = end[along] - 18
    return {
      path: `M ${start.x} ${start.y} C ${point(entry - 9, start[cross])}, ${point(entry - 9, track)}, ${point(entry, track)} L ${point(exit, track)} C ${point(exit + 9, track)}, ${point(exit + 9, end[cross])}, ${end.x} ${end.y}`,
      labelX: vertical ? track + 5 : middle.x,
      labelY: vertical ? middle.y + lane * 15 - 5 : track - 6,
      vertical,
      forward,
    }
  }
  // The control points produce the requested offset at the middle of the cable.
  const controlOffset = (bend - spread) * 4 / 3
  const controls = vertical
    ? [start.x + controlOffset, middle.y, end.x + controlOffset, middle.y]
    : [middle.x, start.y + controlOffset, middle.x, end.y + controlOffset]
  return {
    path: `M ${start.x} ${start.y} C ${controls.join(' ')}, ${end.x} ${end.y}`,
    labelX: vertical ? middle.x + bend - spread + 5 : middle.x,
    labelY: vertical ? middle.y + lane * 15 - 5 : middle.y + bend - spread - 6,
    vertical,
    forward,
  }
}
