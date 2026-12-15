import { useState, type FormEvent } from 'react'
import {
  buttonClass, deviceKinds, fieldClass, gePorts, mapId, oltLayout, ponPorts, primaryClass, senderKey,
  type DeviceKind, type Endpoint, type MapDevice, type MapLink, type Port, type Profile, type Sender, type Tagging,
} from './model'

const defaultPorts: Record<DeviceKind, Port[]> = {
  olt: gePorts(4),
  switch: gePorts(4).map(port => ({ ...port, alias: port.name })),
  edge_router: [{ name: 'WAN' }, { name: 'LAN' }],
  customer_router: [{ name: 'WAN' }, { name: 'LAN' }],
  ont: [{ name: 'PON' }, { name: 'LAN1' }],
  isp: [{ name: 'Handoff' }],
}

const fieldLabel = 'block space-y-1 text-xs font-medium text-slate-300'
interface PortDraft extends Port {
  key: string
  originalName?: string
}
const newPort = (port: Port): PortDraft => ({ ...port, key: mapId() })

interface DeviceEditorProps {
  device?: MapDevice
  nodes: MapDevice[]
  links: MapLink[]
  profiles: Profile[]
  senders: Sender[]
  onApply: (device: MapDevice, renamedPorts: Map<string, string>) => void
  onCancel: () => void
}

export function DeviceEditor({ device, nodes, links, profiles, senders, onApply, onCancel }: DeviceEditorProps) {
  const [kind, setKind] = useState<DeviceKind>(device?.kind ?? 'olt')
  const [name, setName] = useState(device?.name ?? '')
  const [site, setSite] = useState(device?.site ?? 'Main site')
  const [ip, setIp] = useState(device?.ip ?? '')
  const [profileId, setProfileId] = useState(device?.profile_id ?? 0)
  const [technology, setTechnology] = useState(device?.technology || 'GPON')
  const [ponCount, setPonCount] = useState(device?.pon_count || 4)
  const [sender, setSender] = useState(senderKey(device?.sender))
  const [portRows, setPortRows] = useState<PortDraft[]>(() => {
    if (!device) return defaultPorts.olt.map(newPort)
    const generated = new Set(device.kind === 'olt' ? ponPorts(device.pon_count).map(port => port.name) : [])
    return device.ports.filter(port => !generated.has(port.name))
      .map(port => ({ ...newPort(port), originalName: port.name }))
  })
  const [error, setError] = useState('')
  const profile = profiles.find(item => item.id === profileId)
  const layout = oltLayout(profile?.olt_model)
  const availableProfiles = profiles.filter(item => item.id === profileId || !nodes.some(node => node.profile_id === item.id))
  const attached = new Map(links.flatMap(link => [[link.a, link.b], [link.b, link.a]])
    .filter(([endpoint]) => endpoint.node === device?.id)
    .map(([endpoint, peer]) => [endpoint.port, `${nodes.find(node => node.id === peer.node)?.name ?? 'Device'} · ${peer.port}`]))

  function selectProfile(id: number) {
    setProfileId(id)
    const selected = profiles.find(item => item.id === id)
    if (!selected) return
    setName(selected.name)
    setIp(selected.ip)
    const candidates = senders.filter(item => item.source_ip === selected.ip)
    setSender(candidates.length === 1 ? senderKey(candidates[0]) : '')
    const selectedLayout = oltLayout(selected.olt_model)
    if (!device) {
      setPonCount(selectedLayout?.pon ?? 4)
      setPortRows((selectedLayout ? gePorts(selectedLayout.ge) : defaultPorts.olt).map(newPort))
    }
  }

  function applyLayout() {
    if (!layout) return
    setPonCount(layout.pon)
    setPortRows(current => {
      const names = new Set(current.map(port => port.name.trim().toLowerCase()))
      return [...current, ...gePorts(layout.ge).filter(port => !names.has(port.name.toLowerCase())).map(newPort)]
    })
  }

  function updatePort(key: string, fields: Partial<Port>) {
    setPortRows(rows => rows.map(port => port.key === key ? { ...port, ...fields } : port))
  }

  function apply(event: FormEvent) {
    event.preventDefault()
    const ports = kind === 'olt' ? ponPorts(ponCount).map(port =>
      device?.ports.find(existing => existing.name === port.name) ?? port) : []
    const renamedPorts = new Map<string, string>()
    for (const port of portRows) {
      const portName = port.name.trim()
      const alias = port.alias?.trim() ?? ''
      if (!portName || portName.length > 40 || (alias && !/^[a-z0-9][a-z0-9/_.:-]{0,39}$/i.test(alias))) {
        setError('Each port needs a name. Use letters, numbers, or interface separators in Syslog aliases.')
        return
      }
      if (ports.some(port => port.name.toLowerCase() === portName.toLowerCase())) {
        setError(`The port ${portName} appears more than once.`)
        return
      }
      ports.push({ name: portName, alias: alias.toLowerCase(), role: port.role?.trim() ?? '' })
      if (port.originalName && port.originalName !== portName) renamedPorts.set(port.originalName, portName)
    }
    if (!name.trim() || !site.trim() || !ports.length || ports.length > 64) {
      setError('Enter a name, a site, and between 1 and 64 ports.')
      return
    }
    const removed = [...attached.keys()].find(port => !ports.some(item => item.name === (renamedPorts.get(port) ?? port)))
    if (removed) {
      setError(`Remove the link using ${removed} before removing that port.`)
      return
    }
    const siteNodes = nodes.filter(node => node.site === site.trim())
    const nextX = (siteNodes.length % 4) * 230 + 28
    const nextY = Math.floor(siteNodes.length / 4) * 118 + 52
    onApply({
      id: device?.id ?? mapId(), kind, name: name.trim(), site: site.trim(),
      x: device?.site === site.trim() ? device.x : nextX,
      y: device?.site === site.trim() ? device.y : nextY,
      ip: kind === 'olt' ? profile?.ip || ip : ip.trim(),
      profile_id: kind === 'olt' ? profileId : null,
      technology: kind === 'olt' ? technology : '', pon_count: kind === 'olt' ? ponCount : 0,
      profile_missing: kind === 'olt' && !profile,
      sender: senders.find(item => senderKey(item) === sender) ?? (sender === senderKey(device?.sender) ? device?.sender ?? null : null),
      ports,
    }, renamedPorts)
  }

  return (
    <form className="space-y-3" onSubmit={apply}>
      <h3 className="font-semibold text-slate-100">{device ? 'Edit device' : 'Add device'}</h3>
      <label className={fieldLabel}>Equipment type
        <select className={fieldClass} value={kind} onChange={event => {
          const value = event.target.value as DeviceKind
          setKind(value)
          setProfileId(0)
          setSender('')
          setPortRows(defaultPorts[value].map(newPort))
        }}>
          {Object.entries(deviceKinds).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </label>
      {kind === 'olt' && (
        <>
          <label className={fieldLabel}>Registered OLT
            <select required className={fieldClass} value={profileId || ''} onChange={event => selectProfile(Number(event.target.value))}>
              <option value="">Select a profile</option>
              {!!profileId && !profile && <option value={profileId}>Deleted profile – {device?.name}</option>}
              {availableProfiles.map(item => <option key={item.id} value={item.id}>{item.name} · {item.ip}</option>)}
            </select>
          </label>
          {layout && (
            <button className={buttonClass} type="button" onClick={applyLayout}>
              Apply {layout.model} layout · {layout.pon} PON / {layout.ge} GE
            </button>
          )}
          <div className="grid grid-cols-2 gap-2">
            <label className={fieldLabel}>Technology
              <select className={fieldClass} value={technology} onChange={event => setTechnology(event.target.value)}>
                <option>GPON</option><option>EPON</option>
              </select>
            </label>
            <label className={fieldLabel}>PON ports
              <select className={fieldClass} value={ponCount} onChange={event => setPonCount(Number(event.target.value))}>
                {[4, 8, 16].map(count => <option key={count} value={count}>{count} ports</option>)}
              </select>
            </label>
          </div>
        </>
      )}
      <label className={fieldLabel}>Map label
        <input required maxLength={100} className={fieldClass} value={name} onChange={event => setName(event.target.value)} />
      </label>
      <label className={fieldLabel}>Site
        <input required maxLength={100} list="network-map-sites" className={fieldClass} value={site} onChange={event => setSite(event.target.value)} />
        <datalist id="network-map-sites">{[...new Set(nodes.map(node => node.site))].map(value => <option key={value} value={value} />)}</datalist>
      </label>
      {kind !== 'olt' && (
        <label className={fieldLabel}>Management IP (optional)
          <input maxLength={100} className={fieldClass} value={ip} onChange={event => setIp(event.target.value)} />
        </label>
      )}
      <label className={fieldLabel}>Approved Syslog sender
        <select className={fieldClass} value={sender} onChange={event => setSender(event.target.value)}>
          <option value="">No sender linked</option>
          {sender && !senders.some(item => senderKey(item) === sender) && <option value={sender}>Previously linked sender (unavailable)</option>}
          {senders.map(item => <option key={senderKey(item)} value={senderKey(item)}>{item.hostname} · {item.source_ip}</option>)}
        </select>
      </label>
      <fieldset className="space-y-2">
        <legend className="text-sm font-semibold text-slate-100">{kind === 'olt' ? 'Ethernet and additional ports' : 'Ports'} · {portRows.length}</legend>
        <p className="text-xs text-slate-400">Enter the alias from an actual Syslog event, such as 0/2.</p>
        <div className="max-h-80 space-y-2 overflow-y-auto pr-1">
          {portRows.map((port, index) => {
            const connected = port.originalName ? attached.get(port.originalName) : undefined
            const targets = layout && connected && !/^GE\d+$/i.test(port.originalName ?? '')
              ? portRows.filter(candidate => /^GE\d+$/i.test(candidate.name) && !candidate.alias && !candidate.role
                && !attached.has(candidate.originalName ?? '')) : []
            return (
              <div key={port.key} className="space-y-1 rounded-lg border border-slate-800 p-2">
                <div className="grid grid-cols-2 gap-2">
                  <label className={fieldLabel}>Port {index + 1}
                    <input required maxLength={40} className={fieldClass} value={port.name}
                      onChange={event => updatePort(port.key, { name: event.target.value })} />
                  </label>
                  <label className={fieldLabel}>Syslog alias
                    <input maxLength={40} className={fieldClass} value={port.alias ?? ''}
                      onChange={event => updatePort(port.key, { alias: event.target.value })} />
                  </label>
                </div>
                <label className={fieldLabel}>Role (optional)
                  <input maxLength={100} className={fieldClass} value={port.role ?? ''}
                    onChange={event => updatePort(port.key, { role: event.target.value })} />
                </label>
                {connected ? <p className="text-xs text-cyan-300">Connected to {connected}</p> : (
                  <button className="text-xs text-rose-400" type="button"
                    onClick={() => setPortRows(rows => rows.filter(item => item.key !== port.key))}>Remove port</button>
                )}
                {targets.length > 0 && (
                  <label className={fieldLabel}>Reassign cable to a physical GE port
                    <select className={fieldClass} value="" onChange={event => {
                      const target = targets.find(item => item.key === event.target.value)
                      if (target) setPortRows(rows => rows.filter(item => item.key !== target.key)
                        .map(item => item.key === port.key ? { ...item, name: target.name } : item))
                    }}>
                      <option value="">Select a GE port</option>
                      {targets.map(item => <option key={item.key} value={item.key}>{item.name}</option>)}
                    </select>
                  </label>
                )}
              </div>
            )
          })}
        </div>
        <button className={buttonClass} type="button" disabled={portRows.length + (kind === 'olt' ? ponCount : 0) >= 64}
          onClick={() => setPortRows(rows => [...rows, newPort({ name: '' })])}>Add port</button>
      </fieldset>
      {error && <p role="alert" className="text-sm text-rose-400">{error}</p>}
      <div className="flex gap-2">
        <button className={primaryClass} type="submit">Apply device</button>
        <button className={buttonClass} type="button" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  )
}

interface LinkEditorProps {
  link?: MapLink
  from?: string
  nodes: MapDevice[]
  links: MapLink[]
  onApply: (link: MapLink) => void
  onCancel: () => void
}

export function LinkEditor({ link, from, nodes, links, onApply, onCancel }: LinkEditorProps) {
  const [a, setA] = useState<Endpoint>(link?.a ?? { node: from ?? '', port: '' })
  const [b, setB] = useState<Endpoint>(link?.b ?? { node: '', port: '' })
  const [vlans, setVlans] = useState(link?.vlans ?? [])
  const [error, setError] = useState('')
  const busy = links.filter(item => item.id !== link?.id).flatMap(item => [item.a, item.b])

  function endpointFields(label: string, endpoint: Endpoint, other: Endpoint, set: (endpoint: Endpoint) => void) {
    const node = nodes.find(item => item.id === endpoint.node)
    const ports = node?.ports.filter(port => !busy.some(item => item.node === node.id && item.port === port.name)) ?? []
    return (
      <fieldset className="grid grid-cols-2 gap-2">
        <legend className="mb-1 text-sm text-slate-200">{label}</legend>
        <label className={fieldLabel}>Device
          <select required className={fieldClass} value={endpoint.node} onChange={event => set({ node: event.target.value, port: '' })}>
            <option value="">Select a device</option>
            {nodes.filter(item => item.id !== other.node).map(item => <option key={item.id} value={item.id}>{item.name} · {item.site}</option>)}
          </select>
        </label>
        <label className={fieldLabel}>Port
          <select required className={fieldClass} value={endpoint.port} onChange={event => set({ ...endpoint, port: event.target.value })}>
            <option value="">Select a port</option>
            {ports.map(port => <option key={port.name} value={port.name}>{port.name}{port.role && ` · ${port.role}`}</option>)}
          </select>
        </label>
      </fieldset>
    )
  }

  function apply(event: FormEvent) {
    event.preventDefault()
    if (new Set(vlans.map(vlan => vlan.id)).size !== vlans.length) {
      setError('Each VLAN ID can appear only once on a link.')
      return
    }
    if (vlans.filter(vlan => vlan.a === 'untagged').length > 1 || vlans.filter(vlan => vlan.b === 'untagged').length > 1) {
      setError('A port can have at most one untagged VLAN.')
      return
    }
    onApply({ id: link?.id ?? mapId(), a, b, vlans })
  }

  return (
    <form className="space-y-3" onSubmit={apply}>
      <h3 className="font-semibold text-slate-100">{link ? 'Edit physical link' : 'Add physical link'}</h3>
      {endpointFields('Endpoint A', a, b, setA)}
      {endpointFields('Endpoint B', b, a, setB)}
      {vlans.map((vlan, index) => (
        <fieldset key={index} className="grid grid-cols-2 gap-2 rounded-lg border border-slate-700 p-2">
          <legend className="px-1 text-xs text-slate-300">VLAN {index + 1}</legend>
          <label className={fieldLabel}>VLAN ID
            <input required type="number" min={1} max={4094} className={fieldClass} value={vlan.id || ''}
              onChange={event => setVlans(items => items.map((item, i) => i === index ? { ...item, id: Number(event.target.value) } : item))} />
          </label>
          <label className={fieldLabel}>ISP / service
            <input maxLength={100} className={fieldClass} value={vlan.isp}
              onChange={event => setVlans(items => items.map((item, i) => i === index ? { ...item, isp: event.target.value } : item))} />
          </label>
          {(['a', 'b'] as const).map(side => (
            <label key={side} className={fieldLabel}>Endpoint {side.toUpperCase()}
              <select className={fieldClass} value={vlan[side]}
                onChange={event => setVlans(items => items.map((item, i) => i === index ? { ...item, [side]: event.target.value as Tagging } : item))}>
                <option value="tagged">Tagged</option><option value="untagged">Untagged</option>
              </select>
            </label>
          ))}
          <button type="button" className="col-span-2 text-left text-xs text-rose-400"
            onClick={() => setVlans(items => items.filter((_, i) => i !== index))}>Remove VLAN</button>
        </fieldset>
      ))}
      <button type="button" className={buttonClass} disabled={vlans.length >= 128}
        onClick={() => setVlans(items => [...items, { id: 0, isp: '', a: 'tagged', b: 'tagged' }])}>Add VLAN</button>
      {error && <p role="alert" className="text-sm text-rose-400">{error}</p>}
      <div className="flex gap-2">
        <button type="submit" className={primaryClass}>Apply link</button>
        <button type="button" className={buttonClass} onClick={onCancel}>Cancel</button>
      </div>
    </form>
  )
}
