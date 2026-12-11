import React, { useState, useEffect, useRef } from 'react'
import { Users, Plus, Shield, Download, Upload, Trash2, Edit2, CheckSquare } from 'lucide-react'
import { apiFetch, apiPost } from '../api'
import { useAuth, ALL_TABS, roleLabel } from '../context/AuthContext'
import { StatusMessage } from '../components/shared/StatusMessage'

export const UsersView: React.FC = () => {
  const { isAdmin, username: currentUsername } = useAuth()

  const [users, setUsers] = useState<any[]>([])
  const [profiles, setProfiles] = useState<any[]>([])
  const [pingTargets, setPingTargets] = useState<any[]>([])

  // Add User Form
  const [newUser, setNewUser] = useState({
    username: '',
    password: '',
    role: 'viewer',
    visible_tabs: ALL_TABS.map(t => t.id),
    assigned_olts: [] as string[],
    assigned_ping: [] as string[]
  })

  // Edit User Modal
  const [editModal, setEditModal] = useState<any | null>(null)

  // Status messages
  const [addMsg, setAddMsg] = useState({ text: '', ok: false })
  const [editMsg, setEditMsg] = useState({ text: '', ok: false })
  const [bakMsg, setBakMsg] = useState({ text: '', ok: false })

  const fileInputRef = useRef<HTMLInputElement>(null)

  const loadData = async () => {
    try {
      const u = await apiFetch('/api/auth/users')
      setUsers(Array.isArray(u) ? u : [])
    } catch (_) {}
    try {
      const p = await apiFetch('/api/olt/profiles')
      setProfiles(Array.isArray(p) ? p : [])
    } catch (_) {}
    try {
      const t = await apiFetch('/api/ping/targets')
      setPingTargets(Array.isArray(t) ? t : [])
    } catch (_) {}
  }

  useEffect(() => {
    loadData()
  }, [])

  const handleAddUser = async () => {
    if (!newUser.username.trim() || !newUser.password) {
      setAddMsg({ text: 'Username and password are required.', ok: false })
      return
    }
    if (newUser.password.length < 6) {
      setAddMsg({ text: 'Password must be at least 6 characters.', ok: false })
      return
    }
    try {
      const r = await apiPost('/api/auth/users/add', newUser)
      if (r.success !== false) {
        setAddMsg({ text: 'User account created.', ok: true })
        setNewUser({
          username: '',
          password: '',
          role: 'viewer',
          visible_tabs: ALL_TABS.map(t => t.id),
          assigned_olts: [],
          assigned_ping: []
        })
        loadData()
      } else {
        setAddMsg({ text: r.error || 'Failed', ok: false })
      }
    } catch (e: any) {
      setAddMsg({ text: e.message, ok: false })
    }
  }

  const handleDeleteUser = async (u: any) => {
    if (u.username === currentUsername) {
      alert('You cannot delete your own account.')
      return
    }
    if (!confirm(`Delete user "${u.username}"?`)) return
    try {
      await apiPost('/api/auth/users/delete', { username: u.username })
      loadData()
    } catch (e: any) {
      alert(e.message)
    }
  }

  const handleSaveEdit = async () => {
    try {
      const r = await apiPost('/api/auth/users/edit', editModal)
      if (r.success !== false) {
        setEditModal(null)
        loadData()
      } else {
        setEditMsg({ text: r.error || 'Failed', ok: false })
      }
    } catch (e: any) {
      setEditMsg({ text: e.message, ok: false })
    }
  }

  const [backupCredentials, setBackupCredentials] = useState({ currentPassword: '', passphrase: '' })
  const [backupBusy, setBackupBusy] = useState(false)
  const [adminPwCheck, setAdminPwCheck] = useState<{
    status: 'idle' | 'checking' | 'valid' | 'invalid'
    message: string
    checkedValue: string
  }>({ status: 'idle', message: '', checkedValue: '' })

  const verifyAdminPassword = async (pwd: string) => {
    if (!pwd) {
      setAdminPwCheck({ status: 'idle', message: '', checkedValue: '' })
      return true
    }
    if (adminPwCheck.checkedValue === pwd && (adminPwCheck.status === 'valid' || adminPwCheck.status === 'invalid')) {
      return adminPwCheck.status === 'valid'
    }
    setAdminPwCheck({ status: 'checking', message: 'Verifying administrator password...', checkedValue: pwd })
    try {
      const res = await apiPost('/api/auth/verify_password', { password: pwd })
      if (res.valid) {
        setAdminPwCheck({ status: 'valid', message: 'Administrator password is valid.', checkedValue: pwd })
        return true
      }
      setAdminPwCheck({
        status: 'invalid',
        message: res.error || 'Administrator password is incorrect.',
        checkedValue: pwd
      })
      return false
    } catch (e: any) {
      setAdminPwCheck({
        status: 'invalid',
        message: e?.message || 'Unable to verify administrator password.',
        checkedValue: pwd
      })
      return false
    }
  }

  const handleDownloadBackup = async () => {
    if (!backupCredentials.currentPassword) {
      setBakMsg({ text: 'Enter your administrator password first.', ok: false })
      return
    }
    if (backupCredentials.passphrase.length < 12) {
      setBakMsg({
        text: `Backup passphrase must be at least 12 characters (${backupCredentials.passphrase.length}/12 entered).`,
        ok: false
      })
      return
    }
    if (backupCredentials.passphrase === backupCredentials.currentPassword) {
      setBakMsg({ text: 'Backup passphrase must be different from your administrator password.', ok: false })
      return
    }
    setBackupBusy(true)
    setBakMsg({ text: 'Generating encrypted backup...', ok: true })
    try {
      const backup = await apiPost('/api/backup/download', {
        current_password: backupCredentials.currentPassword,
        passphrase: backupCredentials.passphrase
      })
      const url = URL.createObjectURL(new Blob([JSON.stringify(backup)], { type: 'application/json' }))
      const link = document.createElement('a')
      link.href = url
      link.download = `SmartNOC_backup_${new Date().toISOString().slice(0, 10)}.json`
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
      setTimeout(() => URL.revokeObjectURL(url), 10000)
      setBakMsg({
        text: 'Encrypted backup downloaded (includes users, settings, alert rules, ping targets, TFTP config, and OLT profiles/jobs).',
        ok: true
      })
      setBackupCredentials({ currentPassword: '', passphrase: '' })
      setAdminPwCheck({ status: 'idle', message: '', checkedValue: '' })
    } catch (error: any) {
      setBakMsg({ text: error.message || 'Backup download failed.', ok: false })
    } finally {
      setBackupBusy(false)
    }
  }

  const handleRestoreClick = () => {
    if (!backupCredentials.currentPassword) {
      setBakMsg({ text: 'Enter your administrator password first before selecting a backup file.', ok: false })
      return
    }
    fileInputRef.current?.click()
  }

  const handleRestoreFile = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file || !confirm(`Restore configuration from ${file.name}? Included settings will be replaced.`)) return
    if (file.size > 19 * 1024 * 1024) {
      setBakMsg({ text: 'Backup file is too large.', ok: false })
      return
    }
    setBackupBusy(true)
    setBakMsg({ text: 'Restoring backup...', ok: true })
    try {
      const backup = JSON.parse(await file.text())
      await apiPost('/api/backup/restore', {
        current_password: backupCredentials.currentPassword,
        passphrase: backupCredentials.passphrase,
        backup
      })
      window.location.assign('/login')
    } catch (error: any) {
      setBakMsg({ text: error.message, ok: false })
    } finally {
      setBackupBusy(false)
    }
  }

  const toggleTab = (arr: string[], id: string) => {
    return arr.includes(id) ? arr.filter(t => t !== id) : [...arr, id]
  }

  return (
    <div className="space-y-6">
      {/* ── USER ACCOUNTS TABLE ──────────────────────────────────────── */}
      <div className="rounded-2xl bg-slate-900/80 border border-slate-800 overflow-hidden">
        <div className="p-4 sm:p-5 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold tracking-wide text-slate-100 flex items-center gap-2">
              <Users className="w-4 h-4 text-cyan-400" />
              User Accounts &amp; Access Permissions
            </h3>
            <p className="text-xs font-mono text-slate-400">Role-based privileges and per-user module visibility</p>
          </div>
          <span className="text-xs font-mono text-slate-400">{users.length} accounts</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-slate-950/60 border-b border-slate-800 text-[10px] uppercase text-slate-400">
              <tr>
                <th className="py-3 px-4">Username</th>
                <th className="py-3 px-4">Role</th>
                <th className="py-3 px-4">Visible Tabs</th>
                <th className="py-3 px-4">Assigned OLTs</th>
                <th className="py-3 px-4">Assigned Targets</th>
                <th className="py-3 px-4">Last Login</th>
                {isAdmin && <th className="py-3 px-4 text-center">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {users.map(u => (
                <tr key={u.username} className="hover:bg-slate-800/30">
                  <td className="py-3 px-4 font-sans font-bold text-slate-100 flex items-center gap-2">
                    <div className="w-6 h-6 rounded bg-slate-800 flex items-center justify-center text-xs font-mono text-cyan-400">
                      {u.username[0].toUpperCase()}
                    </div>
                    <span>{u.username}</span>
                  </td>
                  <td className="py-3 px-4">
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                      u.role === 'admin' ? 'bg-rose-500/10 text-rose-400 border-rose-500/30' : 'bg-cyan-500/10 text-cyan-400 border-cyan-500/30'
                    }`}>
                      {roleLabel(u.role)}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-slate-300">
                    {u.role === 'admin' ? 'All Modules (Admin)' : (u.visible_tabs?.join(', ') || 'Default')}
                  </td>
                  <td className="py-3 px-4 text-slate-400">{u.assigned_olts?.length ? u.assigned_olts.join(', ') : 'All OLTs'}</td>
                  <td className="py-3 px-4 text-slate-400">{u.assigned_ping?.length ? u.assigned_ping.join(', ') : 'All Sites'}</td>
                  <td className="py-3 px-4 text-slate-400">{u.last_login ? new Date(u.last_login).toLocaleTimeString() : 'Never'}</td>
                  {isAdmin && (
                    <td className="py-3 px-4 text-center">
                      <div className="flex items-center justify-center gap-1.5">
                        <button
                          onClick={() => setEditModal({ ...u, new_password: '' })}
                          className="p-1 rounded text-slate-400 hover:text-cyan-400 hover:bg-slate-800"
                        >
                          <Edit2 className="w-3.5 h-3.5" />
                        </button>
                        {u.username !== currentUsername && (
                          <button
                            onClick={() => handleDeleteUser(u)}
                            className="p-1 rounded text-slate-400 hover:text-rose-400 hover:bg-slate-800"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* ── ADD USER & CHANGE PASSWORD GRID ──────────────────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Add User */}
        {isAdmin && (
          <div className="p-5 rounded-2xl bg-slate-900/80 border border-slate-800 space-y-4">
            <h3 className="text-sm font-bold tracking-wide text-slate-100 flex items-center gap-2">
              <Plus className="w-4 h-4 text-cyan-400" />
              Create Operator Account
            </h3>
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="block text-[10px] font-mono uppercase text-slate-400 mb-1">Username</label>
                  <input
                    type="text"
                    value={newUser.username}
                    onChange={e => setNewUser({ ...newUser, username: e.target.value })}
                    placeholder="operator_1"
                    className="w-full px-3 py-1.5 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:outline-none focus:border-cyan-500"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-mono uppercase text-slate-400 mb-1">Password</label>
                  <input
                    type="password"
                    value={newUser.password}
                    onChange={e => setNewUser({ ...newUser, password: e.target.value })}
                    placeholder="••••••••"
                    className="w-full px-3 py-1.5 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:outline-none focus:border-cyan-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-[10px] font-mono uppercase text-slate-400 mb-1">Account Role</label>
                <select
                  value={newUser.role}
                  onChange={e => setNewUser({ ...newUser, role: e.target.value })}
                  className="w-full px-3 py-1.5 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-cyan-300 focus:outline-none focus:border-cyan-500"
                >
                  <option value="viewer">Viewer (Read-Only Restricted)</option>
                  <option value="admin">Administrator (Full Privileges)</option>
                </select>
              </div>

              {newUser.role !== 'admin' && (
                <div>
                  <label className="block text-[10px] font-mono uppercase text-slate-400 mb-1">Allowed Modules</label>
                  <div className="grid grid-cols-3 gap-1.5">
                    {ALL_TABS.map(t => (
                      <label key={t.id} className="flex items-center gap-1.5 text-[11px] font-mono text-slate-300 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={newUser.visible_tabs.includes(t.id)}
                          onChange={() => setNewUser({ ...newUser, visible_tabs: toggleTab(newUser.visible_tabs, t.id) })}
                          className="rounded border-slate-700 text-cyan-500"
                        />
                        <span className="truncate">{t.label}</span>
                      </label>
                    ))}
                  </div>
                </div>
              )}

              <StatusMessage msg={addMsg.text} ok={addMsg.ok} />

              <button
                onClick={handleAddUser}
                className="px-4 py-2 rounded-xl text-xs font-bold bg-cyan-500 hover:bg-cyan-400 text-slate-950 uppercase tracking-wider transition-all"
              >
                + Create User
              </button>
            </div>
          </div>
        )}

      </div>

      {/* ── BACKUP & RESTORE PANEL ───────────────────────────────────── */}
      {isAdmin && (
        <div className="p-5 rounded-2xl bg-slate-900/80 border border-slate-800 space-y-4">
          <h3 className="text-sm font-bold tracking-wide text-slate-100 flex items-center gap-2">
            <Shield className="w-4 h-4 text-cyan-400" />
            System Encrypted Backup &amp; Disaster Recovery
          </h3>
          <p className="text-xs font-mono text-slate-400">
            Includes users, settings, alert rules, ping targets, TFTP config, and OLT profiles/jobs. Enter your administrator password and a separate backup passphrase.
          </p>

          <div className="grid gap-3 sm:grid-cols-2">
            <label className="space-y-1 text-xs text-slate-300">
              <span>Administrator password</span>
              <input
                type="password"
                autoComplete="current-password"
                value={backupCredentials.currentPassword}
                onChange={e => {
                  const val = e.target.value
                  setBackupCredentials({ ...backupCredentials, currentPassword: val })
                  if (adminPwCheck.checkedValue !== val) {
                    setAdminPwCheck({ status: 'idle', message: '', checkedValue: '' })
                  }
                }}
                onBlur={() => void verifyAdminPassword(backupCredentials.currentPassword)}
                placeholder="Enter your current admin password"
                className="block w-full rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-slate-100"
              />
              {adminPwCheck.status !== 'idle' ? (
                <div className={`text-[11px] font-mono ${
                  adminPwCheck.status === 'valid'
                    ? 'text-emerald-400'
                    : adminPwCheck.status === 'checking'
                    ? 'text-cyan-400'
                    : 'text-rose-400'
                }`}>
                  {adminPwCheck.message}
                </div>
              ) : (
                <div className="text-[11px] font-mono text-slate-500">
                  Verified on blur or when downloading/restoring
                </div>
              )}
            </label>
            <label className="space-y-1 text-xs text-slate-300">
              <div className="flex items-center justify-between gap-2">
                <span>Backup passphrase</span>
                <span className={`text-[10px] font-mono ${
                  backupCredentials.passphrase.length >= 12 && backupCredentials.passphrase !== backupCredentials.currentPassword
                    ? 'text-emerald-400'
                    : 'text-slate-500'
                }`}>
                  {backupCredentials.passphrase.length}/12+ chars
                </span>
              </div>
              <input
                type="password"
                autoComplete="off"
                value={backupCredentials.passphrase}
                onChange={e => setBackupCredentials({ ...backupCredentials, passphrase: e.target.value })}
                placeholder="At least 12 characters, different from login password"
                className="block w-full rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-slate-100"
              />
              {backupCredentials.passphrase.length === 0 ? (
                <div className="text-[11px] font-mono text-slate-500">
                  Required: 12+ characters, different from admin password
                </div>
              ) : backupCredentials.passphrase.length < 12 ? (
                <div className="text-[11px] font-mono text-amber-400">
                  Too short ({backupCredentials.passphrase.length}/12 characters minimum)
                </div>
              ) : backupCredentials.passphrase === backupCredentials.currentPassword ? (
                <div className="text-[11px] font-mono text-rose-400">
                  Must be different from your administrator password
                </div>
              ) : (
                <div className="text-[11px] font-mono text-emerald-400">
                  Passphrase valid
                </div>
              )}
            </label>
          </div>
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              disabled={backupBusy}
              onClick={handleDownloadBackup}
              className="px-4 py-2 rounded-xl text-xs font-bold bg-cyan-500/10 border border-cyan-500/30 text-cyan-300 hover:bg-cyan-500/20 disabled:opacity-40 disabled:cursor-not-allowed transition-all flex items-center gap-2"
            >
              <Download className="w-3.5 h-3.5" /> {backupBusy ? 'Creating Backup...' : 'Download System Backup'}
            </button>
            <button
              type="button"
              disabled={backupBusy}
              onClick={handleRestoreClick}
              className="px-4 py-2 rounded-xl text-xs font-bold bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 disabled:opacity-40 disabled:cursor-not-allowed transition-all flex items-center gap-2"
            >
              <Upload className="w-3.5 h-3.5" /> Restore Backup File
            </button>
            <input
              type="file"
              ref={fileInputRef}
              onChange={handleRestoreFile}
              className="hidden"
              accept=".snoc,.bak,.json,.enc"
            />
          </div>

          <StatusMessage msg={bakMsg.text} ok={bakMsg.ok} loading={backupBusy} />
        </div>
      )}

      {/* Edit User Modal */}
      {editModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm">
          <div className="relative w-full max-w-lg rounded-2xl bg-slate-900 border border-slate-700 p-6 shadow-2xl space-y-4">
            <h3 className="text-base font-bold text-slate-100">Edit User: {editModal.username}</h3>
            <div className="space-y-3">
              <div>
                <label className="block text-[10px] font-mono uppercase text-slate-400 mb-1">Reset Password (leave empty to keep)</label>
                <input
                  type="password"
                  value={editModal.new_password || ''}
                  onChange={e => setEditModal({ ...editModal, new_password: e.target.value })}
                  placeholder="New password..."
                  className="w-full px-3 py-1.5 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-slate-100"
                />
              </div>
              <div>
                <label className="block text-[10px] font-mono uppercase text-slate-400 mb-1">Role</label>
                <select
                  value={editModal.role}
                  onChange={e => setEditModal({ ...editModal, role: e.target.value })}
                  className="w-full px-3 py-1.5 text-xs font-mono bg-slate-950 border border-slate-800 rounded-lg text-cyan-300"
                >
                  <option value="viewer">Viewer (Read-Only)</option>
                  <option value="admin">Administrator</option>
                </select>
              </div>

              {editModal.role !== 'admin' && (
                <div>
                  <label className="block text-[10px] font-mono uppercase text-slate-400 mb-1">Visible Modules</label>
                  <div className="grid grid-cols-3 gap-1.5">
                    {ALL_TABS.map(t => (
                      <label key={t.id} className="flex items-center gap-1.5 text-[11px] font-mono text-slate-300 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={editModal.visible_tabs?.includes(t.id)}
                          onChange={() =>
                            setEditModal({
                              ...editModal,
                              visible_tabs: toggleTab(editModal.visible_tabs || [], t.id)
                            })
                          }
                          className="rounded border-slate-700 text-cyan-500"
                        />
                        <span className="truncate">{t.label}</span>
                      </label>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <StatusMessage msg={editMsg.text} ok={editMsg.ok} />

            <div className="flex justify-end gap-2 pt-2">
              <button
                onClick={() => setEditModal(null)}
                className="px-4 py-2 rounded-xl text-xs font-bold bg-slate-800 hover:bg-slate-700 text-slate-300"
              >
                Cancel
              </button>
              <button
                onClick={handleSaveEdit}
                className="px-4 py-2 rounded-xl text-xs font-bold bg-cyan-500 hover:bg-cyan-400 text-slate-950 uppercase"
              >
                Save User
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
