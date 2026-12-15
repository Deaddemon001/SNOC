import { useRef, useState } from 'react'
import { Check, ChevronDown, MapPin, Plus, Search } from 'lucide-react'
import { fieldClass } from './model'

interface SitePickerProps {
  sites: string[]
  value: string
  onSelect: (site: string) => void
  onCreate: (site: string) => void
}

export function SitePicker({ sites, value, onSelect, onCreate }: SitePickerProps) {
  const [query, setQuery] = useState('')
  const details = useRef<HTMLDetailsElement>(null)
  const trigger = useRef<HTMLElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const name = query.trim()
  const needle = name.toLowerCase()
  const matches = sites.filter(site => site.toLowerCase().includes(needle))
  const existing = sites.find(site => site.toLowerCase() === needle)

  function close() {
    if (details.current) details.current.open = false
    setQuery('')
    trigger.current?.focus()
  }

  function select(site: string) {
    onSelect(site)
    close()
  }

  function create() {
    onCreate(name)
    select(name)
  }

  return (
    <div className="space-y-1 text-xs font-medium text-slate-300">
      <div>Site</div>
      <details ref={details} onToggle={() => {
        if (details.current?.open) input.current?.focus()
      }} onKeyDown={event => {
        if (event.key === 'Escape' && details.current?.open) {
          event.preventDefault()
          close()
        }
      }}>
        <summary ref={trigger} aria-label={`Site: ${value}`}
          className={`${fieldClass} flex cursor-pointer list-none items-center gap-2`}>
          <MapPin className="h-4 w-4 shrink-0 text-cyan-400" />
          <span className="flex-1 truncate">{value}</span>
          <ChevronDown className="h-4 w-4 shrink-0 text-slate-400" />
        </summary>
        <div className="mt-1 space-y-1 rounded-lg border border-slate-700 bg-slate-950 p-2 shadow-lg">
          <div className="relative">
            <Search aria-hidden="true" className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
            <input ref={input} aria-label="Search or create a site" placeholder="Search or create a site" maxLength={100}
              className={`${fieldClass} pl-8`} value={query} onChange={event => setQuery(event.target.value)}
              onKeyDown={event => {
                if (event.key !== 'Enter') return
                event.preventDefault()
                if (existing) select(existing)
                else if (name) create()
              }} />
          </div>
          <div className="max-h-36 space-y-1 overflow-y-auto">
            {matches.map(site => (
              <button key={site} type="button" aria-pressed={site === value}
                className="flex w-full items-center justify-between gap-2 rounded-md px-2 py-1.5 text-left text-slate-200 hover:bg-slate-800 aria-pressed:bg-cyan-500/15"
                onClick={() => select(site)}>
                <span className="min-w-0 break-words">{site}</span>
                {site === value && <Check className="h-3.5 w-3.5 shrink-0 text-cyan-400" />}
              </button>
            ))}
          </div>
          {name && !existing && (
            <button type="button" className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-cyan-300 hover:bg-cyan-500/15"
              onClick={create}>
              <Plus className="h-4 w-4 shrink-0" /><span className="min-w-0 break-words">Create site “{name}”</span>
            </button>
          )}
        </div>
      </details>
    </div>
  )
}
