import React, { useState, useEffect, useRef } from 'react'
import { Search, X, Radio, Activity, Compass, Gauge, AlertCircle, Zap, RefreshCw, Wifi, WifiOff, Layers, Cpu, User, Phone, FileText, History } from 'lucide-react'
import { Line } from 'react-chartjs-2'
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Filler,
  Tooltip
} from 'chart.js'
import { apiFetch, apiPost } from '../api'
import { useTheme } from '../context/ThemeContext'
import { StatusMessage } from '../components/shared/StatusMessage'
import { managementUrl } from '../managementUrl'

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Filler, Tooltip)

type RecentSearch =
  | { mode: 'serial' | 'pppoe'; query: string }
  | { mode: 'vlan'; query: string; oltId: string; oltLabel: string }

const recentSearchLimit = 10

interface SerialMatch {
  id: number
  serial_no: string
  olt_ip: string | null
  olt_name: string | null
  pon_port: string | null
  onu_id: string | null
  rx_power: number | null
  poll_time: string
  website: string | null
}

const oltMatchKey = (match: SerialMatch) => JSON.stringify([match.olt_ip ?? '', match.olt_name ?? ''])

function recentSearchId(search: RecentSearch) {
  const query = search.mode === 'vlan' ? search.query : search.query.toLowerCase()
  return JSON.stringify([search.mode, query, search.mode === 'vlan' ? search.oltId : ''])
}

function readRecentSearches(key: string): RecentSearch[] | undefined {
  try {
    const entries: unknown = JSON.parse(window.localStorage.getItem(key) ?? '[]')
    if (!Array.isArray(entries)) return []
    return entries.filter((entry): entry is RecentSearch =>
      typeof entry?.query === 'string' && Boolean(entry.query.trim()) && (
        entry.mode === 'serial' || entry.mode === 'pppoe' || (
          entry.mode === 'vlan' && typeof entry.oltId === 'string' && Boolean(entry.oltId) &&
          typeof entry.oltLabel === 'string'
        )
      )
    ).slice(0, recentSearchLimit)
  } catch {
    return undefined
  }
}

interface LiveResult {
  success: boolean
  online?: number
  phase_state?: string
  admin_state?: string
  omcc_state?: string
  rx_power?: number | null
  distance_m?: number | null
  poll_time?: string
  method?: string
  duration?: number
  olt_name?: string
  olt_ip?: string
  pon_port?: string
  onu_id?: string
  error?: string
}

export const OntLookupView: React.FC<{ username: string }> = ({ username }) => {
  const { theme } = useTheme()
  const historyKey = `snoc_ont_recent_searches:${username}`
  const [recentSearches, setRecentSearches] = useState(() => readRecentSearches(historyKey) ?? [])

  // Search mode state: 'serial' | 'vlan' | 'pppoe'
  const [searchMode, setSearchMode] = useState<'serial' | 'vlan' | 'pppoe'>('serial')
  
  // Serial search states
  const [serial, setSerial] = useState('')
  const [matches, setMatches] = useState<SerialMatch[]>([])
  const [oltFilter, setOltFilter] = useState('')
  const [serialMatch, setSerialMatch] = useState<SerialMatch | null>(null)
  const [historyLoading, setHistoryLoading] = useState(false)
  const lookupRequest = useRef(0)
  
  // PPPoE / Phone search states
  const [pppoeQuery, setPppoeQuery] = useState('')
  const [pollConfigOltId, setPollConfigOltId] = useState('')
  const [pollConfigLoading, setPollConfigLoading] = useState(false)
  const [pollConfigMsg, setPollConfigMsg] = useState('')

  // VLAN search states
  const [oltProfiles, setOltProfiles] = useState<any[]>([])
  const [selectedOltId, setSelectedOltId] = useState<string>('')
  const [vlanId, setVlanId] = useState('')

  const [rows, setRows] = useState<any[]>([])
  const [loading, setLoading] = useState(false)
  const [statusMsg, setStatusMsg] = useState({ text: '', ok: false })

  // Live status state
  const [liveResult, setLiveResult] = useState<LiveResult | null>(null)
  const [liveLoading, setLiveLoading] = useState(false)
  const [liveError, setLiveError] = useState('')

  // Load OLT profiles for VLAN search mode dropdown
  const loadOltProfiles = async () => {
    try {
      const data = await apiFetch('/api/olt/profiles')
      const list = Array.isArray(data) ? data : []
      setOltProfiles(list)
      if (list.length > 0) {
        setSelectedOltId(current => current || String(list[0].id))
      }
    } catch (_) {}
  }

  useEffect(() => {
    loadOltProfiles()
  }, [])

  useEffect(() => {
    function syncHistory(event: StorageEvent) {
      if (event.key === historyKey || event.key === null) {
        setRecentSearches(readRecentSearches(historyKey) ?? [])
      }
    }
    window.addEventListener('storage', syncHistory)
    return () => window.removeEventListener('storage', syncHistory)
  }, [historyKey])

  const rememberSearch = (search: RecentSearch) => {
    const id = recentSearchId(search)
    const previous = readRecentSearches(historyKey) ?? recentSearches
    const next = [search, ...previous.filter(entry => recentSearchId(entry) !== id)].slice(0, recentSearchLimit)
    setRecentSearches(next)
    try {
      window.localStorage.setItem(historyKey, JSON.stringify(next))
    } catch {
      // Keep history available in this view when browser storage is unavailable.
    }
  }

  const clearHistory = () => {
    setRecentSearches([])
    try {
      window.localStorage.removeItem(historyKey)
    } catch {
      // The in-memory history has already been cleared.
    }
  }

  const selectSerialMatch = async (match: SerialMatch) => {
    const request = ++lookupRequest.current
    setSerialMatch(match)
    setRows([])
    setLiveResult(null)
    setLiveError('')
    setStatusMsg({ text: '', ok: false })
    setHistoryLoading(true)
    try {
      const query = new URLSearchParams({
        exact: '1', serial_no: match.serial_no,
        olt_ip: match.olt_ip || '', olt_name: match.olt_name || '',
      })
      const history = await apiFetch<any[]>(`/api/onu/history?${query}`)
      if (request === lookupRequest.current) setRows(history)
    } catch (err: any) {
      if (request === lookupRequest.current) setStatusMsg({ text: err.message || 'History unavailable', ok: false })
    } finally {
      if (request === lookupRequest.current) setHistoryLoading(false)
    }
  }

  const handleSerialSearch = async (query: string) => {
    const sn = query.trim()
    if (!sn) {
      setStatusMsg({ text: 'Please enter an ONT serial number.', ok: false })
      return
    }
    const request = ++lookupRequest.current
    setMatches([])
    setSerialMatch(null)
    setOltFilter('')
    setRows([])
    setHistoryLoading(false)
    setLoading(true)
    setStatusMsg({ text: '', ok: false })
    setLiveResult(null)
    setLiveError('')
    try {
      const { matches: list, truncated } = await apiFetch<{ matches: SerialMatch[]; truncated: boolean }>(
        `/api/onu/serial_matches?serial_no=${encodeURIComponent(sn)}`
      )
      if (request !== lookupRequest.current) return
      rememberSearch({ mode: 'serial', query: sn })
      setMatches(list)
      setLoading(false)
      if (!list.length) {
        setStatusMsg({ text: `No polling history found for serial "${sn}".`, ok: false })
      } else if (list.length === 1) {
        void selectSerialMatch(list[0])
      } else {
        setStatusMsg({ text: truncated ? 'Showing the first 200 matches. Refine the serial to narrow the search.' : 'Select an ONT to view its optical history.', ok: true })
      }
    } catch (err: any) {
      if (request === lookupRequest.current) setStatusMsg({ text: err.message || 'Lookup failed', ok: false })
    } finally {
      if (request === lookupRequest.current) setLoading(false)
    }
  }

  const handleVlanSearch = async (query: string, oltId: string, fromHistory = false) => {
    const vlan = query.trim()
    if (!vlan) {
      setStatusMsg({ text: 'Please enter a VLAN number.', ok: false })
      return
    }
    if (!oltId) {
      setStatusMsg({ text: 'Please select an OLT profile.', ok: false })
      return
    }

    const request = ++lookupRequest.current
    setLoading(true)
    setStatusMsg({ text: '', ok: false })
    setLiveResult(null)
    setLiveError('')

    try {
      const profiles = fromHistory ? await apiFetch('/api/olt/profiles') : oltProfiles
      if (request !== lookupRequest.current) return
      const availableProfiles = Array.isArray(profiles) ? profiles : []
      const olt = availableProfiles.find(p => String(p.id) === oltId)
      if (fromHistory) {
        setOltProfiles(availableProfiles)
        if (!olt) {
          setSelectedOltId('')
          setStatusMsg({ text: 'The saved OLT profile is no longer available. Select an OLT to search this VLAN.', ok: false })
          return
        }
      }

      const res = await apiPost('/api/onu/vlan_lookup', fromHistory ? { olt_id: oltId, vlan_id: vlan } : {
        olt_id: oltId,
        olt_name: olt?.name || '',
        olt_ip: olt?.ip || '',
        vlan_id: vlan,
      })
      if (request !== lookupRequest.current) return

      if (res.success) {
        rememberSearch({ mode: 'vlan', query: vlan, oltId, oltLabel: olt?.name || olt?.ip || `OLT ${oltId}` })
        const list = Array.isArray(res.onus) ? res.onus : []
        setRows(list)
        if (!list.length) {
          setStatusMsg({ text: `No connected ONUs found on VLAN ${vlan} for OLT ${olt?.name || olt?.ip}.`, ok: false })
        } else {
          setStatusMsg({ text: `Found ${list.length} ONUs connected to VLAN ${vlan} on ${olt?.name || olt?.ip} via ${res.method || 'CLI'}.`, ok: true })
        }
      } else {
        setStatusMsg({ text: res.error || 'VLAN lookup failed', ok: false })
      }
    } catch (err: any) {
      if (request === lookupRequest.current) setStatusMsg({ text: err.backendError || err.message || 'VLAN lookup failed', ok: false })
    } finally {
      if (request === lookupRequest.current) setLoading(false)
    }
  }

  const handlePppoeSearch = async (query: string) => {
    const q = query.trim()
    if (!q) {
      setStatusMsg({ text: 'Please enter a PPPoE username or subscriber phone number.', ok: false })
      return
    }
    const request = ++lookupRequest.current
    setLoading(true)
    setStatusMsg({ text: '', ok: false })
    setLiveResult(null)
    try {
      const res = await apiPost('/api/onu/pppoe_lookup', { pppoe: q })
      if (request !== lookupRequest.current) return
      if (res.success) rememberSearch({ mode: 'pppoe', query: q })
      const list = Array.isArray(res.results) ? res.results : []
      setRows(list)
      if (!list.length) {
        setStatusMsg({
          text: `No ONT found for subscriber query "${q}". (If this is a newly provisioned ONT, click "Poll Config Now" below to refresh the database).`,
          ok: false
        })
      } else {
        setStatusMsg({
          text: `Found ${list.length} matching ONT configuration${list.length > 1 ? 's' : ''} for "${q}"`,
          ok: true
        })
      }
    } catch (err: any) {
      if (request === lookupRequest.current) setStatusMsg({ text: err.message || 'Lookup failed', ok: false })
    } finally {
      if (request === lookupRequest.current) setLoading(false)
    }
  }

  const handleDirectPollConfig = async (oltId: string) => {
    if (!oltId) {
      setPollConfigMsg('Select an OLT profile from the dropdown first to poll its running config.')
      return
    }
    setPollConfigLoading(true)
    setPollConfigMsg('Connecting to OLT and reading running-configs...')

    const progressTimer = setInterval(async () => {
      try {
        const prog = await apiFetch(`/api/olt/poll_progress?id=${oltId}`)
        if (prog && prog.stage && prog.stage !== 'Idle') {
          setPollConfigMsg(`${prog.stage}${prog.detail ? `: ${prog.detail}` : ''}`)
        }
      } catch (_) {}
    }, 1000)

    try {
      const res = await apiPost('/api/onu/poll_config', { id: oltId })
      clearInterval(progressTimer)
      if (res.success) {
        setPollConfigMsg(`Config poll complete! ${res.saved ?? 0} ONT configs saved to database.`)
        if (pppoeQuery.trim()) {
          handlePppoeSearch(pppoeQuery)
        }
      } else {
        setPollConfigMsg(`Config poll failed: ${res.error || 'Unknown error'}`)
      }
    } catch (e: any) {
      clearInterval(progressTimer)
      setPollConfigMsg(`Poll error: ${e.message}`)
    } finally {
      setPollConfigLoading(false)
    }
  }

  const handleClear = () => {
    setLoading(false)
    ++lookupRequest.current
    setHistoryLoading(false)
    setMatches([])
    setSerialMatch(null)
    setOltFilter('')
    setSerial('')
    setVlanId('')
    setPppoeQuery('')
    setPollConfigMsg('')
    setRows([])
    setStatusMsg({ text: '', ok: false })
    setLiveResult(null)
    setLiveError('')
  }

  const replaySearch = (search: RecentSearch) => {
    handleClear()
    setSearchMode(search.mode)
    if (search.mode === 'vlan') {
      setVlanId(search.query)
      setSelectedOltId(search.oltId)
      void handleVlanSearch(search.query, search.oltId, true)
    } else if (search.mode === 'serial') {
      setSerial(search.query)
      void handleSerialSearch(search.query)
    } else {
      setPppoeQuery(search.query)
      void handlePppoeSearch(search.query)
    }
  }

  const handleGetLiveStatus = async () => {
    const latest = rows[0]
    if (!latest) return
    const request = lookupRequest.current

    setLiveLoading(true)
    setLiveError('')
    setLiveResult(null)

    try {
      const onuStr = String(latest.onu_id ?? '')
      const cleanOnuId = onuStr.includes(':') ? onuStr.split(':')[1] : onuStr
      const payload = {
        olt_name:  latest.olt_name  || '',
        olt_ip:    latest.olt_ip    || '',
        pon_port:  String(latest.pon_port  ?? ''),
        onu_id:    cleanOnuId,
        serial_no: latest.serial_no || serial.trim(),
        strict_olt: searchMode === 'serial',
      }
      const result: LiveResult = await apiFetch('/api/onu/live_status', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (request !== lookupRequest.current) return
      setLiveResult(result)
      if (result.success) {
        const freshRow = {
          poll_time:   result.poll_time,
          online:      result.online,
          phase_state: result.phase_state,
          admin_state: result.admin_state,
          omcc_state:  result.omcc_state,
          rx_power:    result.rx_power,
          distance_m:  result.distance_m,
          olt_name:    result.olt_name  ?? latest.olt_name,
          olt_ip:      result.olt_ip    ?? latest.olt_ip,
          pon_port:    result.pon_port  ?? latest.pon_port,
          onu_id:      result.onu_id    ?? latest.onu_id,
          serial_no:   latest.serial_no || serial.trim(),
          _live: true,
        }
        setRows(prev => [freshRow, ...prev])
      } else {
        setLiveError(result.error || 'Live query failed')
      }
    } catch (err: any) {
      if (request === lookupRequest.current) setLiveError(err.message || 'Network error')
    } finally {
      setLiveLoading(false)
    }
  }

  const latest = rows.length ? rows[0] : null
  const matchedOlts = new Map(matches.map(match => [
    oltMatchKey(match), [match.olt_name, match.olt_ip].filter(Boolean).join(' · ') || 'Unknown OLT',
  ]))
  const visibleMatches = matches.filter(match => !oltFilter || oltMatchKey(match) === oltFilter)

  const isOnline = (r: any) => {
    if (!r) return false
    if (r.online === 1 || r.online === '1' || r.online === true) return true
    if (r.phase_state && String(r.phase_state).toLowerCase() === 'working') return true
    return false
  }

  const formatDistance = (dist: any) => {
    if (dist == null || dist === undefined || dist === '') return '—'
    const num = Number(dist)
    if (isNaN(num) || num < 0) return '—'
    if (num >= 1000) {
      const km = (num / 1000).toFixed(2)
      return `${num.toLocaleString()} m (${km} km)`
    }
    return `${num.toLocaleString()} m`
  }

  const rxColor = (rx: any) => {
    if (rx == null) return 'text-slate-400'
    const n = Number(rx)
    if (n > -25) return 'text-emerald-400'
    if (n > -28) return 'text-amber-400'
    return 'text-rose-400'
  }

  const isDark = theme === 'dark'
  const tickColor = isDark ? '#64748b' : '#475569'
  const gridColor = isDark ? 'rgba(255, 255, 255, 0.05)' : 'rgba(0, 0, 0, 0.06)'

  const chartData = {
    labels: [...rows].reverse().map(r =>
      r.poll_time ? new Date(r.poll_time).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : 'Live'
    ),
    datasets: [
      {
        label: 'Rx Power (dBm)',
        data: [...rows].reverse().map(r => r.rx_power),
        borderColor: '#00e5ff',
        backgroundColor: 'rgba(0, 229, 255, 0.08)',
        borderWidth: 2,
        pointRadius: 2,
        tension: 0.3,
        fill: true
      }
    ]
  }

  const chartOpts = {
    responsive: true,
    maintainAspectRatio: false,
    animation: false as const,
    plugins: { legend: { display: false } },
    scales: {
      x: { grid: { color: gridColor }, ticks: { color: tickColor, maxTicksLimit: 10, font: { size: 9, family: 'Share Tech Mono' } } },
      y: { grid: { color: gridColor }, ticks: { color: tickColor, font: { size: 9, family: 'Share Tech Mono' } } }
    }
  }

  const canLive = !!latest && !!(latest.olt_name || latest.olt_ip) && latest.pon_port != null && latest.onu_id != null

  return (
    <div className="space-y-6">
      {/* Search Bar Panel */}
      <div className="p-5 rounded-2xl bg-slate-900/80 border border-slate-800 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-slate-100 flex items-center gap-2">
              <Search className="w-4 h-4 text-cyan-400" />
              ONT Telemetry &amp; Inventory Lookup
            </h2>
            <p className="text-xs font-mono text-slate-400">Search by GPON Serial Number, PPPoE / Subscriber ID, or correlate MAC addresses by OLT VLAN</p>
          </div>

          {/* Mode Switcher Buttons */}
          <div className="flex items-center gap-1.5 p-1 bg-slate-950 border border-slate-800 rounded-xl">
            <button
              type="button"
              onClick={() => {
                setSearchMode('serial')
                handleClear()
              }}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-mono font-bold transition-all ${searchMode === 'serial' ? 'bg-cyan-500 text-slate-950 shadow-md shadow-cyan-500/20' : 'text-slate-400 hover:text-slate-200'}`}
            >
              <Cpu className="w-3.5 h-3.5" />
              <span>By Serial Number</span>
            </button>
            <button
              type="button"
              onClick={() => {
                setSearchMode('pppoe')
                handleClear()
              }}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-mono font-bold transition-all ${searchMode === 'pppoe' ? 'bg-cyan-500 text-slate-950 shadow-md shadow-cyan-500/20' : 'text-slate-400 hover:text-slate-200'}`}
            >
              <User className="w-3.5 h-3.5" />
              <span>By PPPoE / Phone</span>
            </button>
            <button
              type="button"
              onClick={() => {
                setSearchMode('vlan')
                handleClear()
              }}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-mono font-bold transition-all ${searchMode === 'vlan' ? 'bg-cyan-500 text-slate-950 shadow-md shadow-cyan-500/20' : 'text-slate-400 hover:text-slate-200'}`}
            >
              <Layers className="w-3.5 h-3.5" />
              <span>By OLT VLAN</span>
            </button>
          </div>
        </div>

        {/* Search Mode Forms */}
        {searchMode === 'serial' ? (
          <form onSubmit={event => {
            event.preventDefault()
            void handleSerialSearch(serial)
          }} className="flex flex-col sm:flex-row gap-3">
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={serial}
                onChange={e => setSerial(e.target.value)}
                placeholder="Enter a full or partial ONT serial"
                className="w-full bg-slate-950/80 border border-slate-800 rounded-xl pl-10 pr-4 py-2.5 text-sm text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-cyan-500 font-mono"
              />
            </div>
            <div className="flex gap-2">
              <button
                type="submit"
                disabled={loading}
                className="px-5 py-2.5 rounded-xl font-bold text-xs bg-cyan-500 hover:bg-cyan-400 text-slate-950 tracking-wider uppercase transition-all shadow-md shadow-cyan-500/20"
              >
                {loading ? 'Searching...' : 'Search Serial'}
              </button>
              <button
                type="button"
                onClick={handleClear}
                className="px-4 py-2.5 rounded-xl font-bold text-xs bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 transition-all"
              >
                Clear
              </button>
            </div>
          </form>
        ) : searchMode === 'pppoe' ? (
          <div className="space-y-3">
            <form onSubmit={event => {
              event.preventDefault()
              void handlePppoeSearch(pppoeQuery)
            }} className="flex flex-col sm:flex-row gap-3">
              <div className="relative flex-1">
                <Search className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={pppoeQuery}
                  onChange={e => setPppoeQuery(e.target.value)}
                  placeholder="Enter {ppoe_username} or service number"
                  className="w-full bg-slate-950/80 border border-slate-800 rounded-xl pl-10 pr-4 py-2.5 text-sm text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-cyan-500 font-mono"
                />
              </div>
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={loading}
                  className="px-5 py-2.5 rounded-xl font-bold text-xs bg-cyan-500 hover:bg-cyan-400 text-slate-950 tracking-wider uppercase transition-all shadow-md shadow-cyan-500/20"
                >
                  {loading ? 'Searching DB...' : 'Search PPPoE'}
                </button>
                <button
                  type="button"
                  onClick={handleClear}
                  className="px-4 py-2.5 rounded-xl font-bold text-xs bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 transition-all"
                >
                  Clear
                </button>
              </div>
            </form>

            <div className="flex flex-wrap items-center justify-between gap-2 p-3 bg-slate-950/60 border border-slate-800/80 rounded-xl text-xs font-mono text-slate-400">
              <div className="flex items-center gap-2">
                <span className="text-amber-400 font-bold">⚡ Database-First:</span>
                <span>Fast search from local running-config database (zero live OLT CLI overhead).</span>
              </div>
              <div className="flex items-center gap-2">
                <select
                  value={pollConfigOltId}
                  onChange={e => setPollConfigOltId(e.target.value)}
                  className="bg-slate-900 border border-slate-700 text-cyan-300 text-xs rounded-lg px-2 py-1 focus:outline-none"
                >
                  <option value="">- Refresh OLT Config -</option>
                  {oltProfiles.map(p => (
                    <option key={p.id} value={p.id}>{p.name || p.ip}</option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => handleDirectPollConfig(pollConfigOltId)}
                  disabled={pollConfigLoading}
                  className="px-3 py-1 bg-amber-500/20 hover:bg-amber-500/30 text-amber-300 border border-amber-500/30 rounded-lg font-bold text-xs flex items-center gap-1 disabled:opacity-40 transition-all"
                >
                  <RefreshCw className={`w-3 h-3 ${pollConfigLoading ? 'animate-spin' : ''}`} />
                  <span>{pollConfigLoading ? 'Polling...' : 'Poll Config Now'}</span>
                </button>
              </div>
            </div>
            {pollConfigMsg && (
              <div className="text-xs font-mono text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-1.5">
                {pollConfigMsg}
              </div>
            )}
          </div>
        ) : (
          <form onSubmit={event => {
            event.preventDefault()
            void handleVlanSearch(vlanId, selectedOltId)
          }} className="flex flex-col sm:flex-row gap-3">
            {/* Select OLT */}
            <div className="min-w-[200px]">
              <select
                value={selectedOltId}
                onChange={e => setSelectedOltId(e.target.value)}
                className="w-full bg-slate-950/80 border border-slate-800 rounded-xl px-3.5 py-2.5 text-sm text-cyan-300 focus:outline-none focus:border-cyan-500 font-mono"
              >
                {(!selectedOltId || oltProfiles.length === 0) && <option value="">Select an OLT</option>}
                {oltProfiles.map(p => (
                  <option key={p.id} value={p.id}>
                    {p.name || p.ip} ({p.ip})
                  </option>
                ))}
              </select>
            </div>

            {/* VLAN Input */}
            <div className="relative flex-1">
              <Layers className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={vlanId}
                onChange={e => setVlanId(e.target.value)}
                placeholder="Enter VLAN ID (e.g. 100, 1001, 20...)"
                className="w-full bg-slate-950/80 border border-slate-800 rounded-xl pl-10 pr-4 py-2.5 text-sm text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-cyan-500 font-mono"
              />
            </div>

            <div className="flex gap-2">
              <button
                type="submit"
                disabled={loading}
                className="px-5 py-2.5 rounded-xl font-bold text-xs bg-cyan-500 hover:bg-cyan-400 text-slate-950 tracking-wider uppercase transition-all shadow-md shadow-cyan-500/20"
              >
                {loading ? 'Polling VLAN...' : 'Search VLAN'}
              </button>
              <button
                type="button"
                onClick={handleClear}
                className="px-4 py-2.5 rounded-xl font-bold text-xs bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 transition-all"
              >
                Clear
              </button>
            </div>
          </form>
        )}

        <StatusMessage msg={statusMsg.text} ok={statusMsg.ok} />

        {recentSearches.length > 0 && (
          <section aria-labelledby="ont-recent-searches" className="space-y-2 border-t border-slate-800 pt-3">
            <div className="flex items-center justify-between gap-3">
              <h3 id="ont-recent-searches" className="flex items-center gap-2 text-xs font-bold text-slate-300">
                <History aria-hidden="true" className="h-4 w-4 text-cyan-400" />
                Recent searches
              </h3>
              <button
                type="button"
                onClick={clearHistory}
                disabled={loading || pollConfigLoading}
                className="rounded px-2 py-1 text-xs text-slate-400 hover:text-slate-100 focus-visible:outline focus-visible:outline-cyan-400 disabled:opacity-50"
              >
                Clear history
              </button>
            </div>
            <ul className="flex flex-wrap gap-2">
              {recentSearches.map(search => {
                const modeLabel = search.mode === 'serial' ? 'Serial' : search.mode === 'pppoe' ? 'PPPoE / Phone' : 'VLAN'
                const detail = search.mode === 'vlan' ? `${search.query} · ${search.oltLabel}` : search.query
                return (
                  <li key={recentSearchId(search)} className="max-w-full">
                    <button
                      type="button"
                      onClick={() => replaySearch(search)}
                      disabled={loading || liveLoading || pollConfigLoading}
                      title={`${modeLabel} ${detail}`}
                      className="flex max-w-full items-center gap-2 rounded-lg border border-slate-800 bg-slate-950/60 px-2.5 py-1.5 text-xs text-slate-100 hover:border-cyan-500 focus-visible:outline focus-visible:outline-cyan-400 disabled:opacity-50"
                    >
                      <span className="shrink-0 text-slate-400">{modeLabel}</span>
                      <span className="truncate font-mono">{detail}</span>
                    </button>
                  </li>
                )
              })}
            </ul>
          </section>
        )}
      </div>

      {/* KPI Cards + Live Status */}
      {searchMode === 'serial' && matches.length > 0 && (
        <section className="rounded-2xl border border-slate-800 bg-slate-900/80 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-bold text-slate-100">Matching ONTs</h3>
            <label className="text-sm text-slate-300">
              Filter by OLT
              <select
                value={oltFilter}
                className="ml-2 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1"
                onChange={event => {
                  const filter = event.target.value
                  setOltFilter(filter)
                  if (serialMatch && filter && oltMatchKey(serialMatch) !== filter) {
                    ++lookupRequest.current
                    setSerialMatch(null)
                    setRows([])
                    setHistoryLoading(false)
                    setLiveResult(null)
                    setLiveError('')
                  }
                  const candidates = matches.filter(match => !filter || oltMatchKey(match) === filter)
                  if (candidates.length === 1 && candidates[0].id !== serialMatch?.id) void selectSerialMatch(candidates[0])
                }}
              >
                <option value="">All OLTs</option>
                {[...matchedOlts].map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
            </label>
          </div>
          <div className="max-h-60 overflow-auto divide-y divide-slate-800">
            {visibleMatches.map(match => (
              <button key={match.id} type="button" aria-pressed={serialMatch?.id === match.id}
                onClick={() => void selectSerialMatch(match)}
                className="flex w-full flex-wrap items-center justify-between gap-2 p-2 text-left text-sm hover:bg-slate-800 aria-pressed:bg-cyan-500/15">
                <span className="font-mono text-cyan-300">{match.serial_no}</span>
                <span className="text-slate-200">{matchedOlts.get(oltMatchKey(match))} · PON {match.pon_port ?? '—'} / ONU {match.onu_id ?? '—'}</span>
                <span className="text-slate-300">
                  {match.rx_power == null ? 'No Rx reading' : `${match.rx_power} dBm`} · {new Date(match.poll_time).toLocaleString()}
                </span>
              </button>
            ))}
          </div>
        </section>
      )}

      {latest && (
        <div className="space-y-4 animate-in fade-in duration-200">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            {/* Status */}
            <div className={`p-4 rounded-2xl border space-y-1 ${isOnline(latest) ? 'bg-emerald-950/20 border-emerald-500/30' : 'bg-rose-950/20 border-rose-500/30'}`}>
              <div className="text-[10px] font-mono uppercase text-slate-400">Latest Status</div>
              <div className="text-xl font-bold font-mono flex items-center gap-2">
                <span className={`w-2.5 h-2.5 rounded-full ${isOnline(latest) ? 'bg-emerald-400' : 'bg-rose-400'} animate-pulse`} />
                <span className={isOnline(latest) ? 'text-emerald-400' : 'text-rose-400'}>
                  {isOnline(latest) ? 'ONLINE' : 'OFFLINE'}
                </span>
              </div>
              <div className="text-xs font-mono text-slate-400 truncate flex items-center gap-1">
                {latest.phase_state || (isOnline(latest) ? 'working' : 'offline')}
                {latest._live && (
                  <span className="px-1 py-0.5 text-[9px] bg-violet-500/20 text-violet-300 border border-violet-500/30 rounded font-bold">LIVE</span>
                )}
              </div>
            </div>

            {/* Hardware Serial or PPPoE Info */}
            <div className="p-4 rounded-2xl bg-slate-900/80 border border-slate-800 space-y-1">
              <div className="text-[10px] font-mono uppercase text-slate-400 flex items-center gap-1">
                {searchMode === 'pppoe' ? <User className="w-3.5 h-3.5 text-cyan-400" /> : <Cpu className="w-3.5 h-3.5 text-cyan-400" />}
                <span>{searchMode === 'pppoe' ? 'Subscriber / PPPoE' : 'GPON Serial Number'}</span>
              </div>
              <div className="text-base font-bold font-mono text-cyan-300 truncate" title={searchMode === 'pppoe' ? (latest.pppoe_id || latest.landline) : (latest.serial_no || serial.trim())}>
                {searchMode === 'pppoe' ? (latest.pppoe_id || latest.landline || '—') : (latest.serial_no || serial.trim() || '—')}
              </div>
              <div className="text-xs font-mono text-slate-500">
                {searchMode === 'pppoe' ? (latest.landline ? `Phone: ${latest.landline} · VLAN ${latest.wan_vlan || '—'}` : `VLAN: ${latest.wan_vlan || '—'}`) : 'Full Hardware Serial'}
              </div>
            </div>

            {/* Distance */}
            <div className="p-4 rounded-2xl bg-slate-900/80 border border-slate-800 space-y-1">
              <div className="text-[10px] font-mono uppercase text-slate-400 flex items-center gap-1">
                <Compass className="w-3.5 h-3.5 text-amber-400" /><span>Optical Distance</span>
              </div>
              <div className="text-xl font-bold font-mono text-amber-400">{formatDistance(latest.distance_m ?? latest.distance)}</div>
              <div className="text-xs font-mono text-slate-500">last optical measurement</div>
            </div>

            {/* Optical Rx Power */}
            <div className="p-4 rounded-2xl bg-slate-900/80 border border-slate-800 space-y-1">
              <div className="text-[10px] font-mono uppercase text-slate-400 flex items-center gap-1">
                <Gauge className="w-3.5 h-3.5 text-cyan-400" /><span>Optical Rx Power</span>
              </div>
              <div className={`text-xl font-bold font-mono ${rxColor(latest.rx_power)}`}>
                {latest.rx_power != null ? `${Number(latest.rx_power).toFixed(2)} dBm` : '—'}
              </div>
              <div className="text-xs font-mono text-slate-500">Rx sensitivity level</div>
            </div>

            {/* OLT & Port */}
            <div className="p-4 rounded-2xl bg-slate-900/80 border border-slate-800 space-y-1">
              <div className="text-[10px] font-mono uppercase text-slate-400 flex items-center gap-1">
                <Radio className="w-3.5 h-3.5 text-emerald-400" /><span>OLT &amp; Port</span>
              </div>
              <div className="text-base font-bold font-mono text-slate-100 truncate">{latest.olt_name || latest.olt_ip || '—'}</div>
              <div className="text-xs font-mono text-cyan-400">
                {latest.pon_port != null ? `PON ${latest.pon_port}` : `ONU #${latest.onu_id || '?'}`}
              </div>
              {serialMatch?.olt_ip && (
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="font-mono text-slate-300">{serialMatch.olt_ip}</span>
                  {managementUrl(serialMatch.website) ? (
                    <a className="text-cyan-400 underline" href={managementUrl(serialMatch.website)}
                      target="_blank" rel="noopener noreferrer">Open OLT</a>
                  ) : (
                    <button type="button" className="text-cyan-400 underline" onClick={async () => {
                      try {
                        await navigator.clipboard.writeText(serialMatch.olt_ip!)
                        setStatusMsg({ text: 'OLT IP copied.', ok: true })
                      } catch {
                        setStatusMsg({ text: 'Could not copy the OLT IP.', ok: false })
                      }
                    }}>Copy IP</button>
                  )}
                </div>
              )}
            </div>
          </div>

          {/* Live Status Panel */}
          {canLive && (
            <div className="rounded-2xl bg-slate-900/80 border border-violet-500/30 overflow-hidden">
              <div className="px-5 py-4 flex items-center justify-between border-b border-slate-800">
                <div className="flex items-center gap-2">
                  <Zap className="w-4 h-4 text-violet-400" />
                  <span className="text-sm font-bold text-slate-100">Live ONT Status</span>
                  <span className="text-[10px] font-mono text-slate-500">— real-time OLT query</span>
                </div>
                <button
                  id="btn-get-live-status"
                  onClick={handleGetLiveStatus}
                  disabled={liveLoading}
                  className={`flex items-center gap-2 px-4 py-2 rounded-xl font-bold text-xs tracking-wider uppercase transition-all ${liveLoading ? 'bg-violet-900/40 text-violet-400 border border-violet-500/30 cursor-not-allowed' : 'bg-violet-600 hover:bg-violet-500 text-white shadow-md shadow-violet-500/25'}`}
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${liveLoading ? 'animate-spin' : ''}`} />
                  {liveLoading ? 'Querying OLT…' : 'Get Live Status'}
                </button>
              </div>

              {liveError && (
                <div className="px-5 py-3 flex items-center gap-2 text-rose-400 text-xs font-mono bg-rose-950/20">
                  <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                  <span>{liveError}</span>
                </div>
              )}

              {liveLoading && (
                <div className="px-5 py-6 flex items-center justify-center gap-3 text-xs font-mono text-violet-400">
                  <span className="w-2 h-2 rounded-full bg-violet-400 animate-bounce" style={{ animationDelay: '0ms' }} />
                  <span className="w-2 h-2 rounded-full bg-violet-400 animate-bounce" style={{ animationDelay: '150ms' }} />
                  <span className="w-2 h-2 rounded-full bg-violet-400 animate-bounce" style={{ animationDelay: '300ms' }} />
                  <span className="ml-1">Connecting to OLT…</span>
                </div>
              )}

              {liveResult && liveResult.success && !liveLoading && (
                <div className="p-5 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
                  <div className={`col-span-2 sm:col-span-1 flex flex-col items-center justify-center p-4 rounded-xl border ${liveResult.online ? 'bg-emerald-950/30 border-emerald-500/40' : 'bg-rose-950/30 border-rose-500/40'}`}>
                    {liveResult.online ? <Wifi className="w-7 h-7 text-emerald-400 mb-2" /> : <WifiOff className="w-7 h-7 text-rose-400 mb-2" />}
                    <span className={`text-sm font-bold font-mono ${liveResult.online ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {liveResult.online ? 'ONLINE' : 'OFFLINE'}
                    </span>
                    <span className="text-[10px] font-mono text-slate-500 mt-0.5">{liveResult.phase_state || '—'}</span>
                  </div>

                  <div className="flex flex-col gap-0.5 p-3 rounded-xl bg-slate-950/50 border border-slate-800">
                    <div className="text-[10px] font-mono uppercase text-slate-500 flex items-center gap-1">
                      <Gauge className="w-3 h-3 text-cyan-400" />Rx Power
                    </div>
                    <div className={`text-lg font-bold font-mono ${rxColor(liveResult.rx_power)}`}>
                      {liveResult.rx_power != null ? `${Number(liveResult.rx_power).toFixed(2)}` : '—'}
                    </div>
                    <div className="text-[10px] font-mono text-slate-500">dBm</div>
                  </div>

                  <div className="flex flex-col gap-0.5 p-3 rounded-xl bg-slate-950/50 border border-slate-800">
                    <div className="text-[10px] font-mono uppercase text-slate-500 flex items-center gap-1">
                      <Compass className="w-3 h-3 text-amber-400" />Distance
                    </div>
                    <div className="text-lg font-bold font-mono text-amber-400">
                      {liveResult.distance_m != null ? liveResult.distance_m.toLocaleString() : '—'}
                    </div>
                    <div className="text-[10px] font-mono text-slate-500">meters</div>
                  </div>

                  <div className="flex flex-col gap-0.5 p-3 rounded-xl bg-slate-950/50 border border-slate-800">
                    <div className="text-[10px] font-mono uppercase text-slate-500">Admin</div>
                    <div className="text-sm font-bold font-mono text-slate-200 truncate">{liveResult.admin_state || '—'}</div>
                    <div className="text-[10px] font-mono text-slate-500">admin state</div>
                  </div>

                  <div className="flex flex-col gap-0.5 p-3 rounded-xl bg-slate-950/50 border border-slate-800">
                    <div className="text-[10px] font-mono uppercase text-slate-500">OMCC</div>
                    <div className="text-sm font-bold font-mono text-slate-200 truncate">{liveResult.omcc_state || '—'}</div>
                    <div className="text-[10px] font-mono text-slate-500">omcc state</div>
                  </div>

                  <div className="flex flex-col gap-0.5 p-3 rounded-xl bg-slate-950/50 border border-slate-800">
                    <div className="text-[10px] font-mono uppercase text-slate-500 flex items-center gap-1">
                      <Activity className="w-3 h-3 text-violet-400" />Meta
                    </div>
                    <div className="text-xs font-bold font-mono text-violet-300">{liveResult.method || '—'}</div>
                    <div className="text-[10px] font-mono text-slate-500">
                      {liveResult.duration != null ? `${liveResult.duration}s` : ''} · {liveResult.poll_time ? new Date(liveResult.poll_time).toLocaleTimeString() : ''}
                    </div>
                  </div>
                </div>
              )}

              {!liveResult && !liveLoading && !liveError && (
                <div className="px-5 py-4 text-xs font-mono text-slate-500">
                  Click <span className="text-violet-400 font-bold">Get Live Status</span> to connect to{' '}
                  <span className="text-slate-300">{latest.olt_name || latest.olt_ip}</span> (PON {latest.pon_port}, ONU {latest.onu_id}) and fetch real-time telemetry.
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Rx Power Chart */}
      <div className="p-5 rounded-2xl bg-slate-900/80 border border-slate-800 flex flex-col min-h-[300px]">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-xs font-mono font-bold uppercase tracking-wider text-cyan-400">Optical Level (Rx Power Trend)</h3>
          <span className="text-[10px] font-mono text-slate-500">
            {historyLoading ? 'Loading selected ONT…' : rows.length ? `${rows.length} poll measurements` : 'Search to populate'}
          </span>
        </div>
        <div className="flex-1 min-h-[220px]">
          {rows.length ? (
            <Line data={chartData} options={chartOpts} />
          ) : (
            <div className="h-full flex items-center justify-center text-xs font-mono text-slate-500">
              No data yet. Search by ONT serial or OLT VLAN above.
            </div>
          )}
        </div>
      </div>

      {/* History & Results Table */}
      <div className="rounded-2xl bg-slate-900/80 border border-slate-800 overflow-hidden">
        <div className="p-4 sm:p-5 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold tracking-wide text-slate-100">
              {searchMode === 'vlan' ? 'VLAN Discovered ONUs & Telemetry' : (searchMode === 'pppoe' ? 'PPPoE / Subscriber Database Results' : 'Measurement History')}
            </h3>
            <p className="text-xs font-mono text-slate-400">
              {searchMode === 'vlan' ? 'Matched ONUs on OLT MAC address table' : (searchMode === 'pppoe' ? 'Matched ONT running-configurations and optical status' : 'Full audit log of optical measurements')}
            </p>
          </div>
          <span className="text-xs font-mono text-slate-400">{rows.length} records</span>
        </div>
        <div className="overflow-x-auto max-h-[400px]">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-slate-950 border-b border-slate-800 text-[10px] font-mono uppercase tracking-wider text-slate-400">
              {searchMode === 'pppoe' ? (
                <tr>
                  <th className="py-3 px-4">Subscriber / PPPoE</th>
                  <th className="py-3 px-4">Description</th>
                  <th className="py-3 px-4">WAN VLAN</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Optical Rx</th>
                  <th className="py-3 px-4">Distance</th>
                  <th className="py-3 px-4">OLT Name</th>
                  <th className="py-3 px-4">OLT IP</th>
                  <th className="py-3 px-4">PON / ONU</th>
                  <th className="py-3 px-4">Serial Number</th>
                  <th className="py-3 px-4">Profiles</th>
                </tr>
              ) : (
                <tr>
                  <th className="py-3 px-4">Poll Time</th>
                  <th className="py-3 px-4">GPON Serial Number</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Optical Rx</th>
                  <th className="py-3 px-4">Distance</th>
                  <th className="py-3 px-4">OLT Name</th>
                  <th className="py-3 px-4">OLT IP</th>
                  <th className="py-3 px-4">PON Port</th>
                  <th className="py-3 px-4">ONU ID</th>
                  {searchMode === 'vlan' && <th className="py-3 px-4">Learned MAC</th>}
                </tr>
              )}
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono">
              {!rows.length ? (
                <tr><td colSpan={searchMode === 'pppoe' ? 11 : 10} className="py-8 text-center text-slate-500">No records found.</td></tr>
              ) : (
                rows.slice(0, 300).map((r, i) => (
                  searchMode === 'pppoe' ? (
                    <tr key={i} className={`hover:bg-slate-800/30 transition-colors ${r._live ? 'bg-violet-950/10' : ''}`}>
                      <td className="py-2.5 px-4 font-bold text-cyan-300">
                        <div>{r.pppoe_id || '—'}</div>
                        {r.landline && <div className="text-[10px] text-amber-400 font-mono">Tel: {r.landline}</div>}
                      </td>
                      <td className="py-2.5 px-4 text-slate-200">
                        {r.description || '—'}
                      </td>
                      <td className="py-2.5 px-4 text-violet-300 font-bold">
                        {r.wan_vlan ? `VLAN ${r.wan_vlan}` : '—'}
                      </td>
                      <td className="py-2.5 px-4">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border inline-flex items-center gap-1.5 ${isOnline(r) ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30' : 'bg-rose-500/10 text-rose-400 border-rose-500/30'}`}>
                          <span className={`w-1.5 h-1.5 rounded-full ${isOnline(r) ? 'bg-emerald-400' : 'bg-rose-400'}`} />
                          {isOnline(r) ? 'ONLINE' : 'OFFLINE'}
                        </span>
                      </td>
                      <td className={`py-2.5 px-4 font-bold ${rxColor(r.rx_power)}`}>
                        {r.rx_power != null ? `${Number(r.rx_power).toFixed(2)} dBm` : '—'}
                      </td>
                      <td className="py-2.5 px-4 text-amber-400">{formatDistance(r.distance_m ?? r.distance)}</td>
                      <td className="py-2.5 px-4 text-slate-200">{r.olt_name || '—'}</td>
                      <td className="py-2.5 px-4 text-cyan-400">{r.olt_ip || '—'}</td>
                      <td className="py-2.5 px-4 text-slate-300">
                        {r.pon_port != null ? `PON ${r.pon_port} / #${r.onu_id}` : (r.onu_id ?? '—')}
                      </td>
                      <td className="py-2.5 px-4 text-slate-300 font-mono">
                        {r.serial_no || r.serial_number || '—'}
                      </td>
                      <td className="py-2.5 px-4 text-[11px] text-slate-400 font-mono">
                        {r.line_profile && <div>Line: {r.line_profile}</div>}
                        {r.srv_profile && <div>Srv: {r.srv_profile}</div>}
                        {!r.line_profile && !r.srv_profile && '—'}
                      </td>
                    </tr>
                  ) : (
                    <tr key={i} className={`hover:bg-slate-800/30 transition-colors ${r._live ? 'bg-violet-950/10' : ''}`}>
                      <td className="py-2.5 px-4 text-slate-300">
                        <span className="flex items-center gap-1.5">
                          {r.poll_time ? new Date(r.poll_time).toLocaleString([], { dateStyle: 'short', timeStyle: 'medium' }) : 'Live'}
                          {r._live && (
                            <span className="px-1 py-0.5 text-[9px] bg-violet-500/20 text-violet-300 border border-violet-500/30 rounded font-bold leading-none">LIVE</span>
                          )}
                        </span>
                      </td>
                      {/* FULL GPON SERIAL COLUMN (Bug 4 Fix) */}
                      <td className="py-2.5 px-4 font-bold text-cyan-300">
                        {r.serial_no || serial.trim() || '—'}
                      </td>
                      <td className="py-2.5 px-4">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border inline-flex items-center gap-1.5 ${isOnline(r) ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30' : 'bg-rose-500/10 text-rose-400 border-rose-500/30'}`}>
                          <span className={`w-1.5 h-1.5 rounded-full ${isOnline(r) ? 'bg-emerald-400' : 'bg-rose-400'}`} />
                          {isOnline(r) ? 'ONLINE' : 'OFFLINE'}
                        </span>
                      </td>
                      <td className={`py-2.5 px-4 font-bold ${rxColor(r.rx_power)}`}>
                        {r.rx_power != null ? `${Number(r.rx_power).toFixed(2)} dBm` : '—'}
                      </td>
                      <td className="py-2.5 px-4 text-amber-400">{formatDistance(r.distance_m ?? r.distance)}</td>
                      <td className="py-2.5 px-4 text-slate-200">{r.olt_name || '—'}</td>
                      <td className="py-2.5 px-4 text-cyan-400">{r.olt_ip || '—'}</td>
                      <td className="py-2.5 px-4 text-slate-300">{r.pon_port != null ? `PON ${r.pon_port}` : '—'}</td>
                      <td className="py-2.5 px-4 text-slate-400">{r.onu_id ?? '—'}</td>
                      {searchMode === 'vlan' && (
                        <td className="py-2.5 px-4 font-mono text-violet-300 text-[11px]">
                          {r.learned_mac || '—'}
                        </td>
                      )}
                    </tr>
                  )
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
