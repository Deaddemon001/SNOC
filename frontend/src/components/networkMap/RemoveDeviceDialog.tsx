import { useEffect, useRef } from 'react'
import { Trash2 } from 'lucide-react'
import { buttonClass } from './model'

interface RemoveDeviceDialogProps {
  device: string
  cables: { id: string; label: string }[]
  onCancel: () => void
  onConfirm: () => void
}

export function RemoveDeviceDialog({ device, cables, onCancel, onConfirm }: RemoveDeviceDialogProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const element = dialog.current
    element?.showModal()
    return () => element?.close()
  }, [])

  return (
    <dialog ref={dialog} aria-labelledby="remove-map-device-title" aria-describedby="remove-map-device-description"
      onCancel={event => { event.preventDefault(); onCancel() }}
      className="w-full max-w-md rounded-2xl border border-rose-500/30 bg-slate-900 p-5 text-slate-100 shadow-2xl backdrop:bg-black/75 backdrop:backdrop-blur-sm">
      <h3 id="remove-map-device-title" className="flex items-center gap-2 text-base font-semibold">
        <Trash2 className="h-5 w-5 shrink-0 text-rose-400" /> Remove {device}?
      </h3>
      <p id="remove-map-device-description" className="mt-2 text-sm text-slate-300">
        {cables.length
          ? `Saving the map will remove this device and ${cables.length} connected ${cables.length === 1 ? 'cable' : 'cables'}.`
          : 'Saving the map will remove this device.'}
      </p>
      {cables.length > 0 && (
        <ul className="mt-3 max-h-44 space-y-2 overflow-y-auto rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs text-slate-300">
          {cables.map(cable => <li key={cable.id}>{cable.label}</li>)}
        </ul>
      )}
      <div className="mt-5 flex justify-end gap-2">
        <button type="button" className={buttonClass} onClick={onCancel}>Cancel</button>
        <button type="button" className="rounded-lg bg-rose-600 px-3 py-2 text-sm font-semibold text-white hover:bg-rose-500"
          onClick={onConfirm}>Remove from map</button>
      </div>
    </dialog>
  )
}
