import React, { useState, useEffect } from 'react'
import {
  Server,
  Plus,
  Play,
  Eye,
  TrendingUp,
  Edit2,
  Trash2,
  Calendar,
  ChevronDown,
  ChevronUp,
  ChevronLeft,
  ChevronRight,
  Clock,
  RotateCw,
  Layers,
  FileText
} from 'lucide-react'
import { apiFetch, apiPost } from '../api'
import { useAuth } from '../context/AuthContext'
import { usePolling } from '../hooks/usePolling'
import { StatusMessage } from '../components/shared/StatusMessage'
import { OnuModal } from '../components/olt/OnuModal'

export const OltConnectView: React.FC = () => {
  const { isAdmin } = useAuth()

  const [profiles, setProfiles] = useState<any[]>([])
  const [jobs, setJobs] = useState<any[]>([])
  const [sessions, setSessions] = useState<any[]>([])

  const [configOpen, setConfigOpen] = useState(true)
  const [editId, setEditId] = useState<string>('')
  const [pollingId, setPollingId] = useState<number | null>(null)
  const [configPollingId, setConfigPollingId] = useState<number | null>(null)
  const [uplinkPollingId, setUplinkPollingId] = useState<number | null>(null)

  // Profile Form
  const emptyForm = {
    name: '',
    ip: '',
    olt_model: 'V1600G1',
    conn_type: 'auto',
    ssh_port: '22',
    telnet_port: '23',
    username: '',
    password: '',
    enable_pass: '',
    uplink_ports: 'gigabitethernet 0/10'
  }
  const [form, setForm] = useState(emptyForm)

  // Job Form
  const emptyJob = {
    profile_id: '',
    poll_type: 'onu',
    run_mode: 'repeat',
    start_at: '',
    interval_min: '60',
    selected_ports: ''
  }
  const [job, setJob] = useState(emptyJob)
  const [editJobId, setEditJobId] = useState<string>('')

  // Modals & Messages
  const [profileMsg, setProfileMsg] = useState({ text: '', ok: false })
  const [actionMsg, setActionMsg] = useState({ text: '', ok: false, loading: false })
  const [jobMsg, setJobMsg] = useState({ text: '', ok: false })

  const [onuModal, setOnuModal] = useState<{ open: boolean; ip: string; name: string; onus: any[]; pollTime: string | null }>({
    open: false,
    ip: '',
    name: '',
    onus: [],
    pollTime: null
  })

  const [sessionPage, setSessionPage] = useState(0)
  const sessionPageSize = 15

  const loadData = async () => {
    try {
      const p = await apiFetch('/api/olt/profiles')
      setProfiles(Array.isArray(p) ? p : [])
    } catch (_) {}
    try {
      const s = await apiFetch('/api/olt/sessions')
      setSessions(Array.isArray(s) ? s : [])
    } catch (_) {}
  }

  usePolling(loadData, 15000)

  const loadJobs = async () => {
    try {
      const j = await apiFetch('/api/olt/jobs')
      setJobs(Array.isArray(j) ? j : [])
    } catch (_) {}
  }

  useEffect(() => {
    loadJobs()
  }, [])

  const isSessionFailed = (s: any) =>
    s?.success === false ||
    (s?.status != null && String(s.status).toLowerCase() !== 'ok') ||
    Boolean(s?.error && String(s.error).trim())

  // KPI Calculations
  const lastPollTime = sessions.length ? new Date(sessions[0].poll_time).toLocaleTimeString() : '—'
  const latestSnapshot = (() => {
    for (const s of sessions) {
      if (!isSessionFailed(s) && s.onu_count != null) {
        const total = Number(s.onu_count)
        const online = s.online_count != null ? Number(s.online_count) : null
        const offline = s.offline_count ?? (online != null ? Math.max(0, total - online) : '—')
        return { total, online: online ?? '—', offline }
      }
    }
    return { total: '—', online: '—', offline: '—' }
  })()

  // Save Profile
  const handleSaveProfile = async () => {
    if (!form.ip.trim() || !form.username.trim()) {
      setProfileMsg({ text: 'IP address and Username are required.', ok: false })
      return
    }
    if (!editId && !form.password) {
      setProfileMsg({ text: 'Password is required for new OLT profiles.', ok: false })
      return
    }
    const sshPort = Number(form.ssh_port || '22')
    const telnetPort = Number(form.telnet_port || '23')
    if (!Number.isInteger(sshPort) || sshPort < 1 || sshPort > 65535) {
      setProfileMsg({ text: 'SSH Port must be a number between 1 and 65535.', ok: false })
      return
    }
    if (!Number.isInteger(telnetPort) || telnetPort < 1 || telnetPort > 65535) {
      setProfileMsg({ text: 'Telnet Port must be a number between 1 and 65535.', ok: false })
      return
    }
    const payload = {
      ...form,
      ssh_port: form.ssh_port || '22',
      telnet_port: form.telnet_port || '23',
      id: editId
    }
    if (!payload.enable_pass && payload.password) payload.enable_pass = payload.password

    try {
      const res = await apiPost(editId ? '/api/olt/profiles/update' : '/api/olt/profiles/add', payload)
      if (res.success) {
        setProfileMsg({ text: editId ? 'OLT profile updated.' : 'OLT profile created.', ok: true })
        setEditId('')
        setForm(emptyForm)
        loadData()
      } else {
        setProfileMsg({ text: res.error || 'Operation failed', ok: false })
      }
    } catch (e: any) {
      setProfileMsg({ text: e.message || 'Request failed', ok: false })
    }
  }

  const handleStartEditProfile = (p: any) => {
    setEditId(String(p.id))
    setForm({
      name: p.name || '',
      ip: p.ip || '',
      olt_model: p.olt_model || 'V1600G1',
      conn_type: p.conn_type || 'auto',
      ssh_port: String(p.ssh_port || '22'),
      telnet_port: String(p.telnet_port || '23'),
      username: p.username || '',
      password: '',
      enable_pass: '',
      uplink_ports: p.uplink_ports || 'gigabitethernet 0/10'
    })
    setProfileMsg({
      text: `Editing "${p.name || p.ip}". Leave password blank to keep current password, or enter new credentials.`,
      ok: true
    })
    setConfigOpen(true)
  }

  const handleDeleteProfile = async (p: any) => {
    if (!confirm(`Delete OLT profile "${p.name || p.ip}"?`)) return
    try {
      await apiPost('/api/olt/profiles/delete', { id: p.id })
      loadData()
    } catch (e: any) {
      alert('Delete failed: ' + e.message)
    }
  }

  // Poll ONU
  const handlePollOnu = async (p: any) => {
    setPollingId(p.id)
    setActionMsg({ text: `Connecting to ${p.name || p.ip}... Fetching ONU list & optical telemetry`, ok: true, loading: true })
    try {
      const res = await apiPost('/api/olt/poll_onu', { id: p.id })
      setPollingId(null)
      if (res.success) {
        setActionMsg({
          text: `Success: ${res.onu_count} ONUs (${res.online_count} online) fetched via ${(res.method || '?').toUpperCase()} in ${res.duration}s`,
          ok: true,
          loading: false
        })
        setOnuModal({
          open: true,
          ip: p.ip,
          name: p.name || p.ip,
          onus: res.onus || [],
          pollTime: res.poll_time || null
        })
        loadData()
      } else {
        setActionMsg({ text: `ONU fetch failed: ${res.error || 'Unknown error'}`, ok: false, loading: false })
      }
    } catch (e: any) {
      setPollingId(null)
      setActionMsg({ text: `Request failed: ${e.message}`, ok: false, loading: false })
    }
  }

  // View ONUs from Database
  const handleViewOnus = async (p: any) => {
    setOnuModal({ open: true, ip: p.ip, name: p.name || p.ip, onus: [], pollTime: null })
    try {
      const res = await apiFetch(`/api/olt/onus?ip=${encodeURIComponent(p.ip)}`)
      const list = Array.isArray(res) ? res : []
      const pollTime = list.length > 0 ? list[0].poll_time : null
      setOnuModal({ open: true, ip: p.ip, name: p.name || p.ip, onus: list, pollTime })
    } catch (_) {}
  }

  // Poll Running Config (PPPoE / Landline)
  const handlePollConfig = async (p: any) => {
    setConfigPollingId(p.id)
    setActionMsg({ text: `Connecting to ${p.name || p.ip}... Polling running-config for all ONUs (PPPoE/Landline)`, ok: true, loading: true })

    const progressTimer = setInterval(async () => {
      try {
        const prog = await apiFetch(`/api/olt/poll_progress?id=${p.id}`)
        if (prog && prog.stage && prog.stage !== 'Idle') {
          setActionMsg({
            text: `${p.name || p.ip}: ${prog.stage}${prog.detail ? ` - ${prog.detail}` : ''}`,
            ok: !prog.error,
            loading: !prog.done
          })
        }
      } catch (_) {}
    }, 1000)

    try {
      const res = await apiPost('/api/onu/poll_config', { id: p.id })
      clearInterval(progressTimer)
      setConfigPollingId(null)
      if (res.success) {
        setActionMsg({
          text: `Config poll success: ${res.saved ?? 0} ONU configs saved to database for ${p.name || p.ip}`,
          ok: true,
          loading: false
        })
        loadData()
      } else {
        setActionMsg({ text: `Config poll failed: ${res.error || 'Unknown error'}`, ok: false, loading: false })
      }
    } catch (e: any) {
      clearInterval(progressTimer)
      setConfigPollingId(null)
      setActionMsg({ text: `Request failed: ${e.message}`, ok: false, loading: false })
    }
  }

  // Poll Uplink
  const handlePollUplink = async (p: any) => {
    setUplinkPollingId(p.id)
    setActionMsg({ text: `Fetching uplink statistics from ${p.name || p.ip}...`, ok: true, loading: true })
    try {
      const savedPorts = (p.uplink_ports || '').split(',').map((s: string) => s.trim()).filter(Boolean)
      const res = await apiPost('/api/olt/poll_uplink', { id: p.id, interfaces: savedPorts })
      setUplinkPollingId(null)
      if (res.success !== false) {
        setActionMsg({ text: 'Uplink statistics polled successfully. See Uplink Traffic tab.', ok: true, loading: false })
      } else {
        setActionMsg({ text: `Uplink poll failed: ${res.error || 'Failed'}`, ok: false, loading: false })
      }
    } catch (e: any) {
      setUplinkPollingId(null)
      setActionMsg({ text: `Request failed: ${e.message}`, ok: false, loading: false })
    }
  }

  // Schedule Jobs
  const handleStartJobEdit = (j: any) => {
    setEditJobId(String(j.id))
    setJob({
      profile_id: String(j.profile_id),
      poll_type: j.poll_type || 'onu',
      run_mode: j.run_mode || 'repeat',
      start_at: j.start_at ? j.start_at.slice(0, 16) : '',
      interval_min: String(j.interval_min || 60),
      selected_ports: j.selected_ports || ''
    })
  }

  const handleSaveJob = async () => {
    if (!job.profile_id) {
      setJobMsg({ text: 'Select an OLT profile first.', ok: false })
      return
    }
    const body: any = { ...job }
    if (!body.start_at) {
      const dt = new Date(Date.now() + 5 * 60000)
      body.start_at = new Date(dt.getTime() - dt.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
    }
    try {
      const url = editJobId ? '/api/olt/jobs/update' : '/api/olt/jobs/add'
      const payload = editJobId ? { ...body, id: editJobId } : body
      const res = await apiPost(url, payload)
      if (res.success) {
        setJobMsg({ text: editJobId ? 'Automatic poll schedule updated.' : 'Automatic poll saved.', ok: true })
        setEditJobId('')
        setJob(emptyJob)
        loadJobs()
      } else {
        setJobMsg({ text: res.error || 'Failed to save job', ok: false })
      }
    } catch (e: any) {
      setJobMsg({ text: e.message || 'Request failed', ok: false })
    }
  }

  const handleToggleJob = async (j: any) => {
    try {
      await apiPost('/api/olt/jobs/toggle', { id: j.id })
      loadJobs()
    } catch (_) {}
  }

  const handleDeleteJob = async (j: any) => {
    if (!confirm('Delete this automated polling schedule?')) return
    try {
      await apiPost('/api/olt/jobs/delete', { id: j.id })
      loadJobs()
    } catch (_) {}
  }

  const jobOltName = (j: any) => {
    const p = profiles.find(x => String(x.id) === String(j.profile_id))
    return p ? (p.name || p.ip) : `Profile #${j.profile_id}`
  }

  const pagedSessions = sessions.slice(sessionPage * sessionPageSize, (sessionPage + 1) * sessionPageSize)

  return (
    <div className="space-y-6">
      {/* ── 5 KPI CARDS ──────────────────────────────────────────────── */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
        <div className="p-4 rounded-xl bg-slate-900/80 border border-slate-800 space-y-1">
          <div className="text-[10px] font-mono uppercase text-slate-500">OLT Profiles</div>
          <div className="text-xl font-bold font-mono text-cyan-400">{profiles.length}</div>
          <div className="text-[10px] text-slate-500">configured</div>
        </div>
        <div className="p-4 rounded-xl bg-slate-900/80 border border-slate-800 space-y-1">
          <div className="text-[10px] font-mono uppercase text-slate-500">Last Poll</div>
          <div className="text-base font-bold font-mono text-slate-200 truncate">{lastPollTime}</div>
          <div className="text-[10px] text-slate-500">most recent session</div>
        </div>
        <div className="p-4 rounded-xl bg-slate-900/80 border border-slate-800 space-y-1">
          <div className="text-[10px] font-mono uppercase text-slate-500">Total ONUs</div>
          <div className="text-xl font-bold font-mono text-amber-400">{latestSnapshot.total}</div>
          <div className="text-[10px] text-slate-500">last snapshot</div>
        </div>
        <div className="p-4 rounded-xl bg-slate-900/80 border border-slate-800 space-y-1">
          <div className="text-[10px] font-mono uppercase text-slate-500">Online ONUs</div>
          <div className="text-xl font-bold font-mono text-emerald-400">{latestSnapshot.online}</div>
          <div className="text-[10px] text-slate-500">working state</div>
        </div>
        <div className="p-4 rounded-xl bg-slate-900/80 border border-slate-800 space-y-1">
          <div className="text-[10px] font-mono uppercase text-slate-500">Offline ONUs</div>
          <div className="text-xl font-bold font-mono text-rose-400">{latestSnapshot.offline}</div>
          <div className="text-[10px] text-slate-500">unreachable</div>
        </div>
      </div>

      {/* ── PROFILE CONFIGURATION FORM ──────────────────────────────── */}
      {isAdmin && (
        <div className="rounded-2xl bg-slate-900/80 border border-slate-800 overflow-hidden">
          <div
            onClick={() => setConfigOpen(!configOpen)}
            className="p-4 sm:p-5 border-b border-slate-800 flex items-center justify-between cursor-pointer hover:bg-slate-900 transition-colors"
          >
            <div>
              <h3 className="text-sm font-bold tracking-wide text-slate-100 flex items-center gap-2">
                <Server className="w-4 h-4 text-cyan-400" />
                OLT Connection Profiles
              </h3>
              <p className="text-xs font-mono text-slate-400">SSH / Telnet credentials &amp; target OLT parameters</p>
            </div>
            <button className="p-1 rounded-lg text-slate-400">
              {configOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
            </button>
          </div>

          {configOpen && (
            <div className="p-5 space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                <div>
                  <label className="block text-[10px] font-mono uppercase tracking-wider text-slate-400 mb-1">OLT Name</label>
                  <input
                    type="text"
                    value={form.name}
                    onChange={e => setForm({ ...form, name: e.target.value })}
                    placeholder="e.g. BSNL_OLAPATI"
                    className="w-full px-3 py-2 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:outline-none focus:border-cyan-500"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-mono uppercase tracking-wider text-slate-400 mb-1">IP Address</label>
                  <input
                    type="text"
                    value={form.ip}
                    onChange={e => setForm({ ...form, ip: e.target.value })}
                    placeholder="103.x.x.x"
                    className="w-full px-3 py-2 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:outline-none focus:border-cyan-500"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-mono uppercase tracking-wider text-slate-400 mb-1">OLT Model</label>
                  <select
                    value={form.olt_model}
                    onChange={e => setForm({ ...form, olt_model: e.target.value })}
                    className="w-full px-3 py-2 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-cyan-300 focus:outline-none focus:border-cyan-500 cursor-pointer"
                  >
                    <option value="V1600G1">V1600G1</option>
                    <option value="V1600G1B">V1600G1B</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[10px] font-mono uppercase tracking-wider text-slate-400 mb-1">Connection Protocol</label>
                  <select
                    value={form.conn_type}
                    onChange={e => setForm({ ...form, conn_type: e.target.value })}
                    className="w-full px-3 py-2 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-cyan-300 focus:outline-none focus:border-cyan-500 cursor-pointer"
                  >
                    <option value="auto">Auto (SSH then Telnet)</option>
                    <option value="ssh">SSH only</option>
                    <option value="telnet">Telnet only</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                <div>
                  <label className="block text-[10px] font-mono uppercase tracking-wider text-slate-400 mb-1">SSH Port</label>
                  <input
                    type="number"
                    value={form.ssh_port}
                    onChange={e => setForm({ ...form, ssh_port: e.target.value })}
                    placeholder="22"
                    className="w-full px-3 py-2 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:outline-none focus:border-cyan-500"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-mono uppercase tracking-wider text-slate-400 mb-1">Telnet Port</label>
                  <input
                    type="number"
                    value={form.telnet_port}
                    onChange={e => setForm({ ...form, telnet_port: e.target.value })}
                    placeholder="23"
                    className="w-full px-3 py-2 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:outline-none focus:border-cyan-500"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-mono uppercase tracking-wider text-slate-400 mb-1">Username</label>
                  <input
                    type="text"
                    value={form.username}
                    onChange={e => setForm({ ...form, username: e.target.value })}
                    placeholder="admin"
                    className="w-full px-3 py-2 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:outline-none focus:border-cyan-500"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-mono uppercase tracking-wider text-slate-400 mb-1">Uplink Port(s)</label>
                  <input
                    type="text"
                    value={form.uplink_ports}
                    onChange={e => setForm({ ...form, uplink_ports: e.target.value })}
                    placeholder="gigabitethernet 0/10"
                    className="w-full px-3 py-2 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:outline-none focus:border-cyan-500"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-[10px] font-mono uppercase tracking-wider text-slate-400 mb-1">
                    Password {editId && <span className="text-slate-500 font-normal lowercase">(leave blank to keep current)</span>}
                  </label>
                  <input
                    type="password"
                    value={form.password}
                    onChange={e => setForm({ ...form, password: e.target.value })}
                    placeholder={editId ? "•••••••• (leave blank to keep current)" : "login password"}
                    className="w-full px-3 py-2 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:outline-none focus:border-cyan-500"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-mono uppercase tracking-wider text-slate-400 mb-1">
                    Enable Password {editId && <span className="text-slate-500 font-normal lowercase">(leave blank to keep current)</span>}
                  </label>
                  <input
                    type="password"
                    value={form.enable_pass}
                    onChange={e => setForm({ ...form, enable_pass: e.target.value })}
                    placeholder={editId ? "•••••••• (leave blank to keep current)" : "same as password"}
                    className="w-full px-3 py-2 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:outline-none focus:border-cyan-500"
                  />
                </div>
              </div>

              <StatusMessage msg={profileMsg.text} ok={profileMsg.ok} />

              <div className="flex gap-2">
                <button
                  onClick={handleSaveProfile}
                  className="px-4 py-2 rounded-xl text-xs font-bold bg-cyan-500 hover:bg-cyan-400 text-slate-950 uppercase tracking-wider transition-all shadow-md shadow-cyan-500/20"
                >
                  {editId ? 'Update OLT Profile' : '+ Add OLT Profile'}
                </button>
                {editId && (
                  <button
                    onClick={() => {
                      setEditId('')
                      setForm(emptyForm)
                    }}
                    className="px-4 py-2 rounded-xl text-xs font-bold bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700"
                  >
                    Cancel Edit
                  </button>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── REGISTERED OLTS TABLE ───────────────────────────────────── */}
      <div className="rounded-2xl bg-slate-900/80 border border-slate-800 overflow-hidden">
        <div className="p-4 sm:p-5 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold tracking-wide text-slate-100">Registered OLTs</h3>
            <p className="text-xs font-mono text-slate-400">Perform manual ONU or uplink telemetry polls</p>
          </div>
          <span className="text-xs font-mono text-slate-400">{profiles.length} profiles</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950/60 border-b border-slate-800 text-[10px] font-mono uppercase tracking-wider text-slate-400">
              <tr>
                <th className="py-3 px-4">Name</th>
                <th className="py-3 px-4">IP Address</th>
                <th className="py-3 px-4">Protocol</th>
                <th className="py-3 px-4">Model</th>
                <th className="py-3 px-4">Username</th>
                <th className="py-3 px-4">Uplink Ports</th>
                <th className="py-3 px-4">Last Poll</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4 text-center">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono">
              {!profiles.length ? (
                <tr>
                  <td colSpan={9} className="py-8 text-center text-slate-500">No OLT profiles configured yet.</td>
                </tr>
              ) : (
                profiles.map(p => (
                  <tr key={p.id} className="hover:bg-slate-800/30 transition-colors">
                    <td className="py-3 px-4 font-sans font-bold text-slate-100">{p.name || p.ip}</td>
                    <td className="py-3 px-4 text-cyan-400">{p.ip}</td>
                    <td className="py-3 px-4">
                      <span className="px-1.5 py-0.5 rounded bg-cyan-500/10 text-cyan-400 text-[10px] uppercase font-bold">
                        {p.conn_type || 'auto'}
                      </span>
                      <div className="text-[10px] text-slate-400 font-mono mt-0.5 whitespace-nowrap">
                        SSH: {p.ssh_port || '22'} • Tel: {p.telnet_port || '23'}
                      </div>
                    </td>
                    <td className="py-3 px-4 text-slate-300">{p.olt_model || 'V1600G1'}</td>
                    <td className="py-3 px-4 text-slate-400">{p.username || '-'}</td>
                    <td className="py-3 px-4 text-slate-400 max-w-[160px] truncate" title={p.uplink_ports || 'gigabitethernet 0/10'}>
                      {p.uplink_ports || 'gigabitethernet 0/10'}
                    </td>
                    <td className="py-3 px-4 text-slate-300 whitespace-nowrap">
                      {p.last_poll ? new Date(p.last_poll).toLocaleTimeString() : 'Never'}
                    </td>
                    <td className="py-3 px-4">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border whitespace-nowrap ${
                        p.last_status === 'ok'
                          ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
                          : p.last_status === 'never'
                          ? 'bg-slate-800 text-slate-400 border-slate-700'
                          : 'bg-rose-500/10 text-rose-400 border-rose-500/30'
                      }`}>
                        {(p.last_status || 'never').toUpperCase()}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center justify-center gap-2">
                        <div className="grid grid-cols-2 gap-1.5 min-w-[232px]">
                          <button
                            onClick={() => handlePollOnu(p)}
                            disabled={pollingId === p.id || configPollingId === p.id || uplinkPollingId === p.id}
                            className="px-2.5 py-1.5 rounded-lg text-[11px] font-semibold bg-cyan-500/10 border border-cyan-500/30 text-cyan-300 hover:bg-cyan-500/20 disabled:opacity-40 transition-all inline-flex items-center justify-center gap-1.5 whitespace-nowrap"
                          >
                            {pollingId === p.id ? <RotateCw className="w-3 h-3 animate-spin shrink-0" /> : <Play className="w-3 h-3 shrink-0" />}
                            <span>{pollingId === p.id ? 'Polling...' : 'Get ONU Info'}</span>
                          </button>
                          <button
                            onClick={() => handleViewOnus(p)}
                            className="px-2.5 py-1.5 rounded-lg text-[11px] font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition-all inline-flex items-center justify-center gap-1.5 whitespace-nowrap"
                          >
                            <Eye className="w-3 h-3 text-cyan-400 shrink-0" />
                            <span>View ONUs</span>
                          </button>
                          <button
                            onClick={() => handlePollConfig(p)}
                            disabled={pollingId === p.id || configPollingId === p.id || uplinkPollingId === p.id}
                            className="px-2.5 py-1.5 rounded-lg text-[11px] font-semibold bg-amber-500/10 hover:bg-amber-500/20 text-amber-300 border border-amber-500/30 inline-flex items-center justify-center gap-1.5 transition-all disabled:opacity-40 whitespace-nowrap"
                            title="Poll running-config (PPPoE / Landline) and save to database"
                          >
                            {configPollingId === p.id ? <RotateCw className="w-3 h-3 animate-spin shrink-0" /> : <FileText className="w-3 h-3 shrink-0" />}
                            <span>{configPollingId === p.id ? 'Polling...' : 'Poll Config'}</span>
                          </button>
                          <button
                            onClick={() => handlePollUplink(p)}
                            disabled={pollingId === p.id || configPollingId === p.id || uplinkPollingId === p.id}
                            className="px-2.5 py-1.5 rounded-lg text-[11px] font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 inline-flex items-center justify-center gap-1.5 transition-all disabled:opacity-40 whitespace-nowrap"
                            title="Poll uplink interface traffic counters"
                          >
                            {uplinkPollingId === p.id ? <RotateCw className="w-3 h-3 animate-spin shrink-0" /> : <TrendingUp className="w-3 h-3 text-emerald-400 shrink-0" />}
                            <span>{uplinkPollingId === p.id ? 'Polling...' : 'Uplink'}</span>
                          </button>
                        </div>
                        {isAdmin && (
                          <div className="flex flex-col gap-1 pl-2 border-l border-slate-800/80">
                            <button
                              onClick={() => handleStartEditProfile(p)}
                              title="Edit OLT Profile"
                              className="p-1.5 rounded-lg text-slate-400 hover:text-cyan-400 hover:bg-slate-800 transition-colors"
                            >
                              <Edit2 className="w-3.5 h-3.5" />
                            </button>
                            <button
                              onClick={() => handleDeleteProfile(p)}
                              title="Delete OLT Profile"
                              className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-slate-800 transition-colors"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="p-4 border-t border-slate-800">
          <StatusMessage msg={actionMsg.text} ok={actionMsg.ok} loading={actionMsg.loading} />
        </div>
      </div>

      {/* ── AUTOMATIC POLL SCHEDULER ─────────────────────────────────── */}
      {isAdmin && (
        <div className="rounded-2xl bg-slate-900/80 border border-slate-800 p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-sm font-bold tracking-wide text-slate-100 flex items-center gap-2">
                <Calendar className="w-4 h-4 text-cyan-400" />
                Automatic Poll Scheduler
              </h3>
              <p className="text-xs font-mono text-slate-400">Scheduled background ONU and uplink collectors</p>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
            <div>
              <label className="block text-[10px] font-mono uppercase tracking-wider text-slate-400 mb-1">Target OLT</label>
              <select
                value={job.profile_id}
                onChange={e => setJob({ ...job, profile_id: e.target.value })}
                className="w-full px-3 py-2 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-cyan-300 focus:outline-none focus:border-cyan-500"
              >
                <option value="">- select OLT -</option>
                {profiles.map(p => (
                  <option key={p.id} value={String(p.id)}>{p.name || p.ip}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[10px] font-mono uppercase tracking-wider text-slate-400 mb-1">Poll Type</label>
              <select
                value={job.poll_type}
                onChange={e => {
                  const pt = e.target.value
                  const newInterval = pt === 'config' && job.interval_min === '60' ? '1440' : job.interval_min
                  setJob({ ...job, poll_type: pt, interval_min: newInterval })
                }}
                className="w-full px-3 py-2 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-cyan-300 focus:outline-none focus:border-cyan-500"
              >
                <option value="onu">ONU List</option>
                <option value="uplink">Uplink Traffic</option>
                <option value="config">Running Config (PPPoE/Landline)</option>
                <option value="full">Full Poll</option>
              </select>
            </div>
            <div>
              <label className="block text-[10px] font-mono uppercase tracking-wider text-slate-400 mb-1">Schedule Mode</label>
              <select
                value={job.run_mode}
                onChange={e => setJob({ ...job, run_mode: e.target.value })}
                className="w-full px-3 py-2 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-cyan-300 focus:outline-none focus:border-cyan-500"
              >
                <option value="repeat">Repeated</option>
                <option value="once">One Time</option>
              </select>
            </div>
            <div>
              <label className="block text-[10px] font-mono uppercase tracking-wider text-slate-400 mb-1">Interval (Min)</label>
              <select
                value={job.interval_min}
                onChange={e => setJob({ ...job, interval_min: e.target.value })}
                className="w-full px-3 py-2 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-cyan-300 focus:outline-none focus:border-cyan-500"
              >
                {[
                  { val: '5', label: '5 min' },
                  { val: '10', label: '10 min' },
                  { val: '15', label: '15 min' },
                  { val: '30', label: '30 min' },
                  { val: '60', label: '60 min' },
                  { val: '120', label: '120 min' },
                  { val: '240', label: '240 min' },
                  { val: '1440', label: '24 hrs (Daily)' }
                ].map(opt => (
                  <option key={opt.val} value={opt.val}>{opt.label}</option>
                ))}
              </select>
            </div>
            <div className="flex gap-2">
              <button
                onClick={handleSaveJob}
                className="flex-1 py-2 rounded-xl text-xs font-bold bg-cyan-500 hover:bg-cyan-400 text-slate-950 uppercase tracking-wider transition-all shadow-md shadow-cyan-500/20"
              >
                {editJobId ? 'Update Schedule' : '+ Save Schedule'}
              </button>
              {editJobId && (
                <button
                  onClick={() => {
                    setEditJobId('')
                    setJob(emptyJob)
                  }}
                  className="px-3 py-2 rounded-xl text-xs font-bold bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700"
                >
                  Cancel
                </button>
              )}
            </div>
          </div>

          <StatusMessage msg={jobMsg.text} ok={jobMsg.ok} />

          {/* Jobs Table */}
          <div className="overflow-x-auto border border-slate-800 rounded-xl">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-slate-950 border-b border-slate-800 text-[10px] uppercase text-slate-400">
                <tr>
                  <th className="py-2.5 px-3">Target OLT</th>
                  <th className="py-2.5 px-3">Poll Type</th>
                  <th className="py-2.5 px-3">Mode</th>
                  <th className="py-2.5 px-3">Interval</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-3">Last Run</th>
                  <th className="py-2.5 px-3 text-center">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {!jobs.length ? (
                  <tr>
                    <td colSpan={7} className="py-6 text-center text-slate-500">No scheduled polls configured.</td>
                  </tr>
                ) : (
                  jobs.map(j => (
                    <tr key={j.id} className="hover:bg-slate-800/30">
                      <td className="py-2 px-3 text-slate-200 font-sans font-bold">{jobOltName(j)}</td>
                      <td className="py-2 px-3 text-cyan-400 uppercase">{j.poll_type}</td>
                      <td className="py-2 px-3 text-slate-400">{j.run_mode === 'once' ? 'One Time' : 'Repeated'}</td>
                      <td className="py-2 px-3 text-slate-300">{j.interval_min ? `${j.interval_min} min` : '-'}</td>
                      <td className="py-2 px-3">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                          j.enabled ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30' : 'bg-slate-800 text-slate-400 border-slate-700'
                        }`}>
                          {j.enabled ? 'ACTIVE' : 'PAUSED'}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-slate-400">{j.last_run ? new Date(j.last_run).toLocaleTimeString() : 'Never'}</td>
                      <td className="py-2 px-3 text-center">
                        <div className="flex items-center justify-center gap-1.5">
                          <button
                            onClick={() => handleStartJobEdit(j)}
                            className="px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-cyan-300 text-[10px] border border-slate-700"
                          >
                            Edit
                          </button>
                          <button
                            onClick={() => handleToggleJob(j)}
                            className="px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 text-[10px] border border-slate-700"
                          >
                            {j.enabled ? 'Pause' : 'Resume'}
                          </button>
                          <button
                            onClick={() => handleDeleteJob(j)}
                            className="px-2 py-0.5 rounded bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 text-[10px] border border-rose-500/30"
                          >
                            Del
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ── POLL SESSIONS HISTORY ────────────────────────────────────── */}
      <div className="rounded-2xl bg-slate-900/80 border border-slate-800 overflow-hidden">
        <div className="p-4 sm:p-5 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold tracking-wide text-slate-100">Poll Sessions History</h3>
            <p className="text-xs font-mono text-slate-400">Execution log of manual and automated poll runs</p>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-xs font-mono text-slate-400">Page {sessionPage + 1}</span>
            <button
              onClick={() => setSessionPage(prev => Math.max(0, prev - 1))}
              disabled={sessionPage === 0}
              className="p-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 disabled:opacity-30"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <button
              onClick={() => setSessionPage(prev => prev + 1)}
              disabled={(sessionPage + 1) * sessionPageSize >= sessions.length}
              className="p-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 disabled:opacity-30"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-slate-950/60 border-b border-slate-800 text-[10px] uppercase text-slate-400">
              <tr>
                <th className="py-3 px-4">Poll Time</th>
                <th className="py-3 px-4">Target OLT</th>
                <th className="py-3 px-4">Duration</th>
                <th className="py-3 px-4">Total ONUs</th>
                <th className="py-3 px-4">Online</th>
                <th className="py-3 px-4">Offline</th>
                <th className="py-3 px-4">Method</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4">Error / Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {!pagedSessions.length ? (
                <tr>
                  <td colSpan={9} className="py-8 text-center text-slate-500">No poll sessions recorded.</td>
                </tr>
              ) : (
                pagedSessions.map((s, idx) => {
                  const failed = isSessionFailed(s)
                  const durationVal = s.duration_s ?? s.duration
                  const totalVal = failed ? '—' : (s.onu_count ?? '—')
                  const onlineVal = failed ? '—' : (s.online_count ?? '—')
                  const offlineVal = failed
                    ? '—'
                    : (s.offline_count ?? (s.onu_count != null && s.online_count != null ? Math.max(0, Number(s.onu_count) - Number(s.online_count)) : '—'))

                  return (
                    <tr key={idx} className="hover:bg-slate-800/30">
                      <td className="py-2.5 px-4 text-slate-300 whitespace-nowrap">{new Date(s.poll_time).toLocaleString()}</td>
                      <td className="py-2.5 px-4 text-cyan-400 font-bold">{s.olt_name || s.olt_ip || '—'}</td>
                      <td className="py-2.5 px-4 text-slate-400">{durationVal != null ? `${durationVal}s` : '—'}</td>
                      <td className="py-2.5 px-4 text-slate-200">{totalVal}</td>
                      <td className="py-2.5 px-4 text-emerald-400">{onlineVal}</td>
                      <td className="py-2.5 px-4 text-rose-400">{offlineVal}</td>
                      <td className="py-2.5 px-4 text-amber-400 uppercase">{s.method || '—'}</td>
                      <td className="py-2.5 px-4">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border whitespace-nowrap ${
                          failed
                            ? 'bg-rose-500/10 text-rose-400 border-rose-500/30'
                            : 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
                        }`}>
                          {failed ? 'FAILED' : 'OK'}
                        </span>
                      </td>
                      <td className="py-2.5 px-4 max-w-[260px]">
                        {failed ? (
                          <span className="text-rose-400 text-[11px] break-words" title={s.error || 'Poll failed'}>
                            {s.error || 'Poll failed — no data received from OLT'}
                          </span>
                        ) : (
                          <span className="text-slate-500 text-[11px]">—</span>
                        )}
                      </td>
                    </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Onu Modal */}
      {onuModal.open && (
        <OnuModal
          name={onuModal.name}
          ip={onuModal.ip}
          onus={onuModal.onus}
          pollTime={onuModal.pollTime}
          onClose={() => setOnuModal({ ...onuModal, open: false })}
        />
      )}
    </div>
  )
}
