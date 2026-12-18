import { useEffect, useRef, useState, type PointerEvent } from 'react'
import { Box, Cable, Cloud, GripVertical, Network, Router, Unplug } from 'lucide-react'
import { apiFetch } from '../api'
import { usePolling } from '../hooks/usePolling'
import { DeviceEditor, LinkEditor } from '../components/networkMap/Editors'
import { RemoveDeviceDialog } from '../components/networkMap/RemoveDeviceDialog'
import { CableStatus } from '../components/networkMap/CableStatus'
import { cardHeight, cardWidth, layoutLink, parallelLanes, type Position } from '../components/networkMap/linkGeometry'
import {
  buttonClass, deviceKinds, fieldClass, linkState, primaryClass,
  type MapDevice, type MapLink, type MapSnapshot, type Monitoring, type PortState, type Topology,
} from '../components/networkMap/model'

type Selection = { kind: 'node' | 'link'; id: string }
type Editor = { kind: 'node' | 'link'; id?: string; from?: string }
interface Drag extends Position {
  id: string
  origin: Position
  pointer: Position
}

const statusColor = { up: '#4ade80', down: '#fb7185', unknown: '#94a3b8' } as const
const linkLabel = { up: 'Up', down: 'Down', unknown: 'Awaiting port status' } as const
const deviceIcons = { isp: Cloud, switch: Network, ont: Unplug, other: Box, edge_router: Router, customer_router: Router }

function deviceState(sample?: Monitoring) {
  if (sample?.status === 'online' || sample?.status === 'high_latency') return 'up'
  return sample?.status === 'offline' ? 'down' : 'unknown'
}

function timeLabel(value: string) {
  return new Date(value).toLocaleString()
}

function hasSamePortBinding(current: MapDevice | undefined, saved: MapDevice | undefined, name: string) {
  if (!current || !saved || current.kind !== saved.kind || current.profile_id !== saved.profile_id || current.ip !== saved.ip) return false
  const port = current.ports.find(port => port.name === name)
  const savedPort = saved.ports.find(port => port.name === name)
  return !!port && !!savedPort && port.alias === savedPort.alias
    && current.sender?.source_ip === saved.sender?.source_ip && current.sender?.hostname === saved.sender?.hostname
}

function DeviceIcon({ node }: { node: MapDevice }) {
  if (node.kind === 'olt') {
    return (
      <div aria-hidden="true" className="shrink-0 rounded border border-slate-500 bg-slate-950 px-1 py-1.5 shadow-inner">
        <div className="mb-1 flex items-center justify-between gap-2">
          <span className="text-[8px] font-bold leading-none text-slate-300">OLT</span>
          <span className="h-1 w-1 rounded-full bg-current" />
        </div>
        <div className={`grid gap-px ${node.pon_count === 4 ? 'grid-cols-4' : 'grid-cols-8'}`}>
          {Array.from({ length: node.pon_count }, (_, index) => (
            <span key={index} className="h-1.5 w-1 border border-slate-500 bg-slate-800" />
          ))}
        </div>
      </div>
    )
  }
  const Icon = deviceIcons[node.kind]
  return <Icon aria-hidden="true" className="h-6 w-6 shrink-0" />
}

function DeviceInfo({ node, sample }: { node: MapDevice; sample?: Monitoring }) {
  const state = deviceState(sample)
  const total = sample?.onu_count
  const online = sample?.online_count
  return (
    <div className="space-y-1 text-xs text-slate-300">
      <div className="font-semibold text-slate-100">{node.name}</div>
      <div>{node.ip || 'No management IP'} · <span style={{ color: statusColor[state] }}>
        {state === 'up' ? 'Reachable' : state === 'down' ? 'Unreachable' : 'Reachability unknown'}
      </span></div>
      {node.kind === 'olt' && (
        <>
          <div>{node.technology} · {node.pon_count} PON ports</div>
          {node.profile_missing ? <div>Registered OLT profile unavailable</div> : total != null && online != null ? (
            <>
              <div>{total} total · {online} online · {Math.max(0, total - online)} offline ONTs</div>
              {sample.poll_time && <div>Last inventory poll {timeLabel(sample.poll_time)}</div>}
            </>
          ) : <div>No successful ONT inventory poll</div>}
        </>
      )}
    </div>
  )
}

export function NetworkMapView({ isAdmin }: { isAdmin: boolean }) {
  const [snapshot, setSnapshot] = useState<MapSnapshot | null>(null)
  const [draft, setDraft] = useState<Topology | null>(null)
  const [selected, setSelected] = useState<Selection | null>(null)
  const [editor, setEditor] = useState<Editor | null>(null)
  const [removing, setRemoving] = useState<string | null>(null)
  const [drag, setDrag] = useState<Drag | null>(null)
  const [vlanFilter, setVlanFilter] = useState('')
  const [ispFilter, setIspFilter] = useState('')
  const [error, setError] = useState('')
  const [refreshError, setRefreshError] = useState('')
  const [saving, setSaving] = useState(false)
  const requestInFlight = useRef(false)
  const refreshVersion = useRef(0)
  const topology = draft ?? snapshot

  async function refresh() {
    if (requestInFlight.current || saving) return
    requestInFlight.current = true
    const version = refreshVersion.current
    try {
      const data = await apiFetch<MapSnapshot>(`/api/network_map${isAdmin ? '?options=1' : ''}`, { timeout: 4500 })
      if (version !== refreshVersion.current) return
      setSnapshot(data)
      setRefreshError('')
    } catch (err) {
      if (version === refreshVersion.current) setRefreshError((err as Error).message)
    } finally {
      requestInFlight.current = false
    }
  }

  usePolling(refresh, 5000)
  useEffect(() => {
    if (!draft) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [draft])

  async function save() {
    if (!draft) return
    setSaving(true)
    setError('')
    ++refreshVersion.current
    try {
      const { version } = await apiFetch<{ version: number }>('/api/network_map', {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(draft),
      })
      setSnapshot(current => {
        if (!current) return current
        const oldNodes = new Map(current.nodes.map(node => [node.id, node]))
        const states = Object.fromEntries(draft.nodes.map(node => [
          node.id,
          Object.fromEntries(Object.entries(current.port_states[node.id] ?? {}).filter(([name]) =>
            hasSamePortBinding(node, oldNodes.get(node.id), name))),
        ]))
        return { ...current, ...draft, version, port_states: states }
      })
      setDraft(null)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(false)
    }
  }

  if (!topology || !snapshot) {
    return <p role={refreshError ? 'alert' : 'status'} className="p-4 text-slate-300">{refreshError || 'Loading network map…'}</p>
  }

  const nodeById = new Map(topology.nodes.map(node => [node.id, node]))
  const linkById = new Map(topology.links.map(link => [link.id, link]))
  const sites = new Map<string, MapDevice[]>(topology.sites.map(site => [site, []]))
  for (const node of topology.nodes) {
    const site = sites.get(node.site)
    if (site) site.push(node)
    else sites.set(node.site, [node])
  }
  const positions = new Map<string, Position>()
  const { lanes, padding } = parallelLanes(topology.links)
  let canvasHeight = padding
  let canvasWidth = 670
  const bands = [...sites].map(([site, nodes]) => {
    const top = canvasHeight
    const height = nodes.length ? Math.max(172, ...nodes.map(node => node.y + 120)) : 64
    canvasHeight += height + 18
    for (const node of nodes) {
      canvasWidth = Math.max(canvasWidth, node.x + cardWidth + 32)
      positions.set(node.id, {
        x: padding + (drag?.id === node.id ? drag.x : node.x),
        y: top + (drag?.id === node.id ? drag.y : node.y),
      })
    }
    return { site, top, height, empty: nodes.length === 0 }
  })
  canvasWidth += padding * 2
  canvasHeight += padding
  const routes = new Map(topology.links.flatMap(link => {
    const a = positions.get(link.a.node)
    const b = positions.get(link.b.node)
    if (!a || !b) return []
    const lane = lanes.get(link.id)
    const obstacles = [...positions.entries()].filter(([id]) => id !== link.a.node && id !== link.b.node)
      .map(([, position]) => position)
    const route = layoutLink(a, b, lane?.index ?? 0, lane?.extent ?? 0, obstacles)
    canvasWidth = Math.max(canvasWidth, route.labelX + 92)
    canvasHeight = Math.max(canvasHeight, route.labelY + 24)
    return [[link.id, route] as const]
  }))
  const vlans = topology.links.flatMap(link => link.vlans)
  const vlanIds = [...new Set(vlans.map(vlan => vlan.id))].sort((a, b) => a - b)
  const isps = [...new Set(vlans.map(vlan => vlan.isp).filter(Boolean))].sort()
  const highlight = (link: MapLink) => (!vlanFilter && !ispFilter) || link.vlans.some(vlan =>
    (!vlanFilter || vlan.id === Number(vlanFilter)) && (!ispFilter || vlan.isp === ispFilter))
  const sampleFor = (node: MapDevice) => node.profile_missing ? undefined : snapshot.monitoring[node.id]
  const sampleNode = (node: MapDevice) => {
    const profile = snapshot.profiles?.find(item => item.id === node.profile_id)
    return profile ? { ...node, ip: profile.ip, profile_missing: false } : node
  }
  // A changed alias is a draft mapping and must not inherit saved telemetry from the previous binding.
  function portState(endpoint: MapLink['a']): PortState | undefined {
    const current = nodeById.get(endpoint.node)
    const saved = snapshot?.nodes.find(node => node.id === endpoint.node)
    if (!hasSamePortBinding(current, saved, endpoint.port)) return
    return snapshot?.port_states[endpoint.node]?.[endpoint.port]
  }
  const selectedNode = selected?.kind === 'node' ? nodeById.get(selected.id) : undefined
  const selectedLink = selected?.kind === 'link' ? linkById.get(selected.id) : undefined
  const removalTarget = removing ? nodeById.get(removing) : undefined
  const removalCables = removalTarget
    ? topology.links.filter(link => link.a.node === removalTarget.id || link.b.node === removalTarget.id)
    : []

  function stage(nodes: MapDevice[], links: MapLink[], siteNames?: string[]) {
    if (!topology) return
    const sites = [...new Set([...(siteNames ?? topology.sites), ...nodes.map(node => node.site)])]
    setDraft({ version: topology.version, sites, nodes, links })
    setError('')
  }
  function applyNode(node: MapDevice, renamedPorts?: Map<string, string>) {
    if (!topology) return
    function renameEndpoint(endpoint: MapLink['a']) {
      const port = endpoint.node === node.id ? renamedPorts?.get(endpoint.port) : undefined
      return port ? { ...endpoint, port } : endpoint
    }
    const links = renamedPorts?.size
      ? topology.links.map(link => ({ ...link, a: renameEndpoint(link.a), b: renameEndpoint(link.b) }))
      : topology.links
    stage(nodeById.has(node.id) ? topology.nodes.map(item => item.id === node.id ? node : item) : [...topology.nodes, node], links)
    setSelected({ kind: 'node', id: node.id })
    setEditor(null)
  }
  function applyLink(link: MapLink) {
    if (!topology) return
    stage(topology.nodes, linkById.has(link.id) ? topology.links.map(item => item.id === link.id ? link : item) : [...topology.links, link])
    setSelected({ kind: 'link', id: link.id })
    setEditor(null)
  }
  function moveDevice(node: MapDevice, x: number, y: number) {
    applyNode({ ...node, x: Math.round(Math.max(0, Math.min(x, 20000))), y: Math.round(Math.max(32, Math.min(y, 20000))) })
  }
  function startDrag(event: PointerEvent<HTMLButtonElement>, node: MapDevice) {
    if (event.button !== 0) return
    event.currentTarget.setPointerCapture(event.pointerId)
    setDrag({ id: node.id, x: node.x, y: node.y, origin: node, pointer: { x: event.clientX, y: event.clientY } })
  }
  function describe(endpoint: MapLink['a']) {
    return `${nodeById.get(endpoint.node)?.name ?? 'Device'} · ${endpoint.port}`
  }
  function selectCable(id: string) {
    setSelected({ kind: 'link', id })
    setEditor(null)
  }

  return (
    <section className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-semibold text-slate-100">
            <Network className="h-5 w-5 text-cyan-400" /> Network Map
            <span className="rounded-full border border-amber-500/30 bg-amber-500/15 px-2 py-0.5 text-xs font-semibold text-amber-300">Beta</span>
          </h2>
          <p className="mt-1 text-xs text-slate-400">Port mappings and link status may be incomplete. This feature may change in future releases.</p>
          <div className="mt-1 flex flex-wrap gap-3 text-xs text-slate-300">
            <span><span className="text-emerald-400">●</span> Reachable / up</span>
            <span><span className="text-rose-400">●</span> Unreachable / down</span>
            <span><span className="text-slate-400">●</span> Unknown</span>
          </div>
        </div>
        {isAdmin && (
          <div className="flex flex-wrap items-center gap-2">
            <button className={buttonClass} disabled={saving} onClick={() => setEditor({ kind: 'node' })}>Add device</button>
            <button className={buttonClass} disabled={saving || topology.nodes.length < 2} onClick={() => setEditor({ kind: 'link' })}>Add link</button>
            {draft && (
              <>
                <button className={buttonClass} disabled={saving} onClick={() => { setDraft(null); setEditor(null); setSelected(null); setError('') }}>Discard changes</button>
                <button className={primaryClass} disabled={saving || !!editor} onClick={() => void save()}>{saving ? 'Saving…' : 'Save map'}</button>
              </>
            )}
          </div>
        )}
      </header>
      {error && <p role="alert" className="text-sm text-rose-400">{error}</p>}
      {refreshError && <p role="status" className="text-sm text-amber-400">Live updates unavailable. Showing last-known data.</p>}
      {(vlanIds.length > 0 || vlanFilter || ispFilter) && (
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-2 text-sm text-slate-300">VLAN
            <select className={fieldClass} value={vlanFilter} onChange={event => setVlanFilter(event.target.value)}>
              <option value="">All VLANs</option>
              {vlanIds.map(id => <option key={id} value={id}>{id}</option>)}
            </select>
          </label>
          <label className="flex items-center gap-2 text-sm text-slate-300">ISP
            <select className={fieldClass} value={ispFilter} onChange={event => setIspFilter(event.target.value)}>
              <option value="">All ISPs</option>
              {isps.map(isp => <option key={isp}>{isp}</option>)}
            </select>
          </label>
          {(vlanFilter || ispFilter) && <p className="text-xs text-slate-400">Highlight shows the recorded VLAN configuration.</p>}
        </div>
      )}
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="rounded-2xl border border-slate-800 bg-slate-950/80">
          {sites.size === 0 ? (
            <div className="flex min-h-56 items-center justify-center p-4 text-sm text-slate-300">
              {isAdmin ? 'Add a device to start mapping your network.' : 'The network map has no devices yet.'}
            </div>
          ) : (
            <div className="max-h-[68vh] overflow-auto p-4" aria-label="Network topology">
              <div className="relative isolate" style={{ width: canvasWidth, height: canvasHeight }}>
                {bands.map(band => (
                  <div key={band.site} className="absolute inset-x-0 rounded-xl border border-slate-800 bg-slate-900/60"
                    style={{ top: band.top, height: band.height }}>
                    <h3 className="px-3 py-2 text-xs font-semibold text-slate-300">{band.site}</h3>
                    {band.empty && <div className="px-3 text-xs text-slate-500">No devices</div>}
                  </div>
                ))}
                <svg aria-label="Physical links" className="pointer-events-none absolute inset-0 overflow-visible" width={canvasWidth} height={canvasHeight}>
                  {topology.links.map(link => {
                    const route = routes.get(link.id)
                    if (!route) return null
                    const state = linkState(portState(link.a), portState(link.b))
                    const active = selectedLink?.id === link.id
                    const { path, labelX, labelY, vertical, forward } = route
                    const ports = forward ? [link.a.port, link.b.port] : [link.b.port, link.a.port]
                    return (
                      <g key={link.id} opacity={active || highlight(link) ? 1 : 0.22}>
                        <CableStatus path={path} state={state} color={statusColor[state]} selected={active} />
                        <path d={path} fill="none" stroke="transparent" strokeWidth={16} role="button" tabIndex={0} aria-pressed={active}
                          aria-label={`${describe(link.a)} ↔ ${describe(link.b)} · ${linkLabel[state]}`}
                          className="cursor-pointer focus-visible:stroke-cyan-400/40 [pointer-events:stroke]"
                          onClick={() => selectCable(link.id)} onKeyDown={event => {
                            if (event.key !== 'Enter' && event.key !== ' ') return
                            event.preventDefault()
                            selectCable(link.id)
                          }}>
                          <title>{describe(link.a)} ↔ {describe(link.b)} · {linkLabel[state]}</title>
                        </path>
                        <text x={labelX} y={labelY} textAnchor={vertical ? 'start' : 'middle'}
                          className="fill-slate-300 text-[10px] [paint-order:stroke] [stroke-width:4] stroke-slate-950">
                          {ports.join(' ↔ ')}
                        </text>
                      </g>
                    )
                  })}
                </svg>
                {topology.nodes.map(node => {
                  const position = positions.get(node.id)!
                  const sample = sampleFor(node)
                  const state = deviceState(sample)
                  const active = selectedNode?.id === node.id
                  return (
                    <div key={node.id} className="group absolute z-10 flex rounded-xl border bg-slate-950 shadow-lg hover:z-20 focus-within:z-20"
                      style={{ width: cardWidth, minHeight: cardHeight, left: position.x, top: position.y, borderColor: active ? '#22d3ee' : statusColor[state] }}>
                      <button type="button" aria-pressed={active} className="flex min-w-0 flex-1 items-center gap-2 px-2.5 py-3 text-left"
                        onClick={() => { setSelected({ kind: 'node', id: node.id }); setEditor(null) }}>
                        <span style={{ color: statusColor[state] }}><DeviceIcon node={node} /></span>
                        <span className="min-w-0">
                          <span className="block truncate text-sm font-semibold text-slate-100">{node.name}</span>
                          <span className="block truncate text-[11px] text-slate-400">
                            {node.kind === 'olt' ? `${node.technology} · ${node.pon_count} PON` : deviceKinds[node.kind]}
                          </span>
                        </span>
                      </button>
                      {isAdmin && <button type="button" aria-label={`Move ${node.name}. Use arrow keys to adjust its position.`}
                        disabled={saving || !!editor} className="touch-none cursor-grab px-1 text-slate-400 active:cursor-grabbing disabled:cursor-default"
                        onPointerDown={event => startDrag(event, node)}
                        onPointerMove={event => {
                          if (drag?.id !== node.id) return
                          setDrag({ ...drag, x: Math.max(0, drag.origin.x + event.clientX - drag.pointer.x), y: Math.max(32, drag.origin.y + event.clientY - drag.pointer.y) })
                        }}
                        onPointerUp={event => {
                          if (drag?.id !== node.id) return
                          const dx = event.clientX - drag.pointer.x
                          const dy = event.clientY - drag.pointer.y
                          if (dx || dy) moveDevice(node, drag.origin.x + dx, drag.origin.y + dy)
                          setDrag(null)
                        }}
                        onLostPointerCapture={() => setDrag(null)}
                        onKeyDown={event => {
                          const steps: Record<string, [number, number]> = { ArrowLeft: [-16, 0], ArrowRight: [16, 0], ArrowUp: [0, -16], ArrowDown: [0, 16] }
                          const step = steps[event.key]
                          if (!step) return
                          event.preventDefault()
                          moveDevice(node, node.x + step[0], node.y + step[1])
                        }}><GripVertical className="h-4 w-4" /></button>}
                      {!drag && (
                        <div role="tooltip" className="pointer-events-none absolute left-0 top-full mt-1 hidden w-60 rounded-lg border border-slate-700 bg-slate-950 p-3 shadow-xl group-hover:block group-focus-within:block">
                          <DeviceInfo node={sampleNode(node)} sample={sample} />
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            </div>
          )}
        </div>
        <aside className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
          {editor?.kind === 'node' && isAdmin ? (
            <DeviceEditor key={editor.id ?? 'new'} device={editor.id ? nodeById.get(editor.id) : undefined}
              nodes={topology.nodes} links={topology.links} profiles={snapshot.profiles ?? []} senders={snapshot.senders ?? []}
              sites={[...sites.keys()]} onCreateSite={site => stage(topology.nodes, topology.links, [...sites.keys(), site])}
              onApply={applyNode} onCancel={() => setEditor(null)} />
          ) : editor?.kind === 'link' && isAdmin ? (
            <LinkEditor key={editor.id ?? editor.from ?? 'new'} link={editor.id ? linkById.get(editor.id) : undefined}
              from={editor.from} nodes={topology.nodes} links={topology.links} onApply={applyLink} onCancel={() => setEditor(null)} />
          ) : selectedLink ? (
            <div className="space-y-3">
              <h3 className="font-semibold text-slate-100">Physical link</h3>
              {([selectedLink.a, selectedLink.b]).map(endpoint => {
                const state = portState(endpoint)
                const role = nodeById.get(endpoint.node)?.ports.find(port => port.name === endpoint.port)?.role
                return <div key={endpoint.node} className="text-xs text-slate-300">
                  <div className="font-medium text-slate-100">{describe(endpoint)}</div>
                  {role && <div>{role}</div>}
                  <div style={{ color: statusColor[state?.state ?? 'unknown'] }}>{state
                    ? `${linkLabel[state.state]} · ${state.source === 'uplink' ? 'Uplink poll' : 'Syslog'} · ${timeLabel(state.received_at)}`
                    : linkLabel.unknown}</div>
                </div>
              })}
              <div className="space-y-1 text-xs text-slate-300">
                {selectedLink.vlans.length === 0 ? 'No VLAN assignments' : selectedLink.vlans.map(vlan => (
                  <div key={vlan.id} className="rounded border border-slate-800 p-2">
                    <div className="font-semibold text-cyan-300">VLAN {vlan.id}{vlan.isp && ` · ${vlan.isp}`}</div>
                    <div>A {vlan.a} · B {vlan.b}</div>
                  </div>
                ))}
              </div>
              {isAdmin && <div className="flex gap-2">
                <button className={buttonClass} disabled={saving} onClick={() => setEditor({ kind: 'link', id: selectedLink.id })}>Edit link</button>
                <button className={buttonClass} disabled={saving} onClick={() => {
                  stage(topology.nodes, topology.links.filter(link => link.id !== selectedLink.id))
                  setSelected(null)
                }}>Remove link</button>
              </div>}
            </div>
          ) : selectedNode ? (
            <div className="space-y-3">
              <DeviceInfo node={sampleNode(selectedNode)} sample={sampleFor(selectedNode)} />
              {isAdmin && <div className="flex flex-wrap gap-2">
                <button className={buttonClass} disabled={saving} onClick={() => setEditor({ kind: 'node', id: selectedNode.id })}>Edit device</button>
                <button className={buttonClass} disabled={saving || topology.nodes.length < 2} onClick={() => setEditor({ kind: 'link', from: selectedNode.id })}>Connect</button>
                <button className={`${buttonClass} border-rose-500/30 !text-rose-300`} disabled={saving}
                  onClick={() => setRemoving(selectedNode.id)}>Remove device</button>
              </div>}
              <div>
                <h4 className="mb-1 text-xs font-semibold text-slate-200">Ports</h4>
                <ul className="max-h-36 space-y-1 overflow-y-auto text-xs text-slate-300">
                  {selectedNode.ports.map(port => {
                    const link = topology.links.find(item => [item.a, item.b].some(endpoint => endpoint.node === selectedNode.id && endpoint.port === port.name))
                    const peer = link && (link.a.node === selectedNode.id ? link.b : link.a)
                    return <li key={port.name} className="flex flex-wrap gap-x-1.5">
                      <span className="font-mono text-slate-100">{port.name}</span>
                      {port.role && <span>{port.role}</span>}
                      {peer && <span className="text-cyan-300">↔ {describe(peer)}</span>}
                    </li>
                  })}
                </ul>
              </div>
            </div>
          ) : <p className="text-sm text-slate-300">Select a device or cable to view its details.</p>}
          {!editor && topology.links.length > 0 && (
            <div className="mt-4 space-y-2 border-t border-slate-800 pt-3">
              <h3 className="text-xs font-semibold text-slate-300">Links</h3>
              {topology.links.filter(highlight).map(link => {
                const state = linkState(portState(link.a), portState(link.b))
                return <button type="button" key={link.id} aria-pressed={selectedLink?.id === link.id}
                  className="flex w-full items-start gap-2 rounded-lg border border-slate-800 p-2 text-left text-xs text-slate-200 hover:bg-slate-800 aria-pressed:border-cyan-500"
                  onClick={() => setSelected({ kind: 'link', id: link.id })}>
                  <Cable className="h-4 w-4 shrink-0" style={{ color: statusColor[state] }} />
                  <span>{describe(link.a)} ↔ {describe(link.b)}<span className="block text-slate-400">{linkLabel[state]}</span></span>
                </button>
              })}
            </div>
          )}
        </aside>
      </div>
      {isAdmin && removalTarget && (
        <RemoveDeviceDialog device={removalTarget.name}
          cables={removalCables.map(link => ({ id: link.id, label: `${describe(link.a)} ↔ ${describe(link.b)}` }))}
          onCancel={() => setRemoving(null)}
          onConfirm={() => {
            const removed = new Set(removalCables.map(link => link.id))
            stage(topology.nodes.filter(node => node.id !== removalTarget.id), topology.links.filter(link => !removed.has(link.id)))
            setSelected(null)
            setRemoving(null)
          }} />
      )}
    </section>
  )
}
