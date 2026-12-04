import React, { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { apiFetch } from '../../api'

type Notification = {
  id: number
  timestamp: string | null
  kind: 'alert' | 'login_failed' | 'password_changed'
  subject: string | null
  host: string | null
  message: string | null
  delivery: 'sent' | 'failed' | 'in_app_only' | null
}

const deliveryLabels = { sent: 'Sent', failed: 'Delivery failed', in_app_only: 'In-app only' }

export function NotificationsModal({ onClose }: { onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [items, setItems] = useState<Notification[] | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    const element = dialog.current
    if (element && !element.open) element.showModal()
    const controller = new AbortController()
    apiFetch<Notification[]>('/api/notifications', { signal: controller.signal })
      .then(result => {
        if (!controller.signal.aborted) setItems(result)
      })
      .catch(() => {
        if (!controller.signal.aborted) setError(true)
      })
    return () => controller.abort()
  }, [])

  return (
    <dialog
      ref={dialog}
      aria-labelledby="notifications-title"
      onClose={onClose}
      onClick={event => { if (event.target === event.currentTarget) dialog.current?.close() }}
      className="m-auto w-[calc(100%-2rem)] max-w-lg rounded-2xl border border-slate-700 bg-slate-900 p-0 text-slate-100 shadow-2xl backdrop:bg-black/60"
    >
      <div>
        <header className="flex items-center justify-between gap-4 border-b border-slate-800 px-5 py-3">
          <h2 id="notifications-title" className="text-base font-bold">Recent notifications</h2>
          <button type="button" aria-label="Close notifications" onClick={() => dialog.current?.close()}
            className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-slate-100 focus-visible:outline focus-visible:outline-cyan-400">
            <X aria-hidden="true" className="h-4 w-4" />
          </button>
        </header>
        {error ? (
          <p role="alert" className="px-5 py-6 text-sm text-rose-400">Notifications are temporarily unavailable.</p>
        ) : !items || items.length === 0 ? (
          <p role="status" className="px-5 py-6 text-sm text-slate-400">{items ? 'No recent notifications.' : 'Loading notifications…'}</p>
        ) : (
          <ul className="max-h-[65vh] divide-y divide-slate-800 overflow-y-auto">
            {items.map(item => (
              <li key={`${item.kind}-${item.id}`} className="space-y-1 px-5 py-3">
                <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                  <p className="break-words text-sm font-semibold">
                    {item.kind === 'login_failed' ? 'Failed login' : item.kind === 'password_changed' ? 'Password changed' : item.subject || 'Network alert'}
                  </p>
                  {item.timestamp && (
                    <time dateTime={item.timestamp} className="text-xs text-slate-400">{new Date(item.timestamp).toLocaleString()}</time>
                  )}
                </div>
                <p className="break-words text-sm text-slate-400">
                  {item.kind === 'alert' ? [item.host, item.message].filter(Boolean).join(' · ') : item.subject}
                </p>
                {item.delivery && <p className="text-xs font-medium text-cyan-400">{deliveryLabels[item.delivery]}</p>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </dialog>
  )
}
