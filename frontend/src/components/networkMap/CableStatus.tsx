import { useLayoutEffect, useRef, useState } from 'react'
import type { LinkState } from './model'

export function CableStatus({ path, state, color, selected }: {
  path: string
  state: LinkState
  color: string
  selected: boolean
}) {
  const line = useRef<SVGPathElement>(null)
  const [midpoint, setMidpoint] = useState<{ x: number; y: number } | null>(null)

  useLayoutEffect(() => {
    const element = line.current
    if (state !== 'down' || !element) return
    const point = element.getPointAtLength(element.getTotalLength() / 2)
    setMidpoint({ x: point.x, y: point.y })
  }, [path, state])

  return (
    <g aria-hidden="true">
      {selected && <path d={path} fill="none" stroke="#22d3ee" strokeWidth={9} opacity={0.55} />}
      <path ref={line} d={path} fill="none" stroke={color} strokeWidth={selected ? 5 : 3}
        strokeLinecap="round" strokeDasharray={state === 'up' ? '1 9' : state === 'unknown' ? '1 7' : undefined}
        className={state === 'up' ? 'network-map-flow' : undefined} />
      {state === 'down' && midpoint && (
        <g data-link-down-marker transform={`translate(${midpoint.x} ${midpoint.y})`} stroke={color} strokeLinecap="round">
          <circle r={7} className="fill-slate-950" strokeWidth={1.5} />
          <path d="M -2.5 -2.5 L 2.5 2.5 M 2.5 -2.5 L -2.5 2.5" strokeWidth={1.7} />
        </g>
      )}
    </g>
  )
}
