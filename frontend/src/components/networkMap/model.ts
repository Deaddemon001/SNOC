export const deviceKinds = {
  olt: 'OLT',
  switch: 'Switch',
  edge_router: 'Edge router',
  customer_router: 'Customer router',
  ont: 'ONT',
  isp: 'ISP handoff',
  other: 'Other',
} as const

export type DeviceKind = keyof typeof deviceKinds
export type LinkState = 'up' | 'down' | 'unknown'
export type Tagging = 'tagged' | 'untagged'
export interface Sender { source_ip: string; hostname: string }
export interface Port { name: string; alias?: string; role?: string }
export interface Profile { id: number; name: string; ip: string; olt_model: string | null }
export interface MapDevice {
  id: string
  name: string
  kind: DeviceKind
  site: string
  x: number
  y: number
  ip: string
  profile_id: number | null
  profile_missing?: boolean
  technology: string
  pon_count: number
  sender?: Sender | null
  ports: Port[]
}
export interface Endpoint { node: string; port: string }
export interface Vlan { id: number; isp: string; a: Tagging; b: Tagging }
export interface MapLink { id: string; a: Endpoint; b: Endpoint; vlans: Vlan[] }
export interface Topology { version: number; sites: string[]; nodes: MapDevice[]; links: MapLink[] }
export interface PortState { state: LinkState; received_at: string; source: 'syslog' | 'uplink' }
export interface Monitoring {
  status: string
  last_check: string | null
  poll_time: string | null
  onu_count: number | null
  online_count: number | null
}
export interface MapSnapshot extends Topology {
  monitoring: Record<string, Monitoring>
  port_states: Record<string, Record<string, PortState>>
  profiles?: Profile[]
  senders?: Sender[]
}

export const fieldClass = 'w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-sm text-slate-100'
export const buttonClass = 'rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm font-medium text-slate-100 hover:bg-slate-700 disabled:opacity-50'
export const primaryClass = 'rounded-lg bg-cyan-400 px-3 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-300 disabled:opacity-50'

export const mapId = () => Array.from(crypto.getRandomValues(new Uint8Array(12)), byte => byte.toString(16).padStart(2, '0')).join('')
export const senderKey = (sender?: Sender | null) => sender ? JSON.stringify([sender.source_ip, sender.hostname]) : ''

export function linkState(a?: PortState, b?: PortState): LinkState {
  if (a?.state === 'down' || b?.state === 'down') return 'down'
  if (a?.state === 'up' || b?.state === 'up') return 'up'
  return 'unknown'
}

export function ponPorts(count: number): Port[] {
  return Array.from({ length: count }, (_, index) => ({ name: `PON${index + 1}`, alias: '' }))
}

export function oltLayout(model?: string | null) {
  const normalized = model?.trim().toUpperCase()
  if (normalized === 'V1600G1') return { model: normalized, pon: 8, ge: 16 }
  if (normalized === 'V1600G1B') return { model: normalized, pon: 8, ge: 8 }
  return undefined
}

export function gePorts(count: number): Port[] {
  return Array.from({ length: count }, (_, index) => ({ name: `GE${index + 1}`, alias: '' }))
}
