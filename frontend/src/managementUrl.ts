export function managementUrl(value: string | null | undefined): string {
  const url = value?.trim()
  if (!url) return ''
  try {
    const parsed = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(url) ? url : `http://${url}`)
    return ['http:', 'https:'].includes(parsed.protocol) && !parsed.username && !parsed.password
      ? parsed.href
      : ''
  } catch {
    return ''
  }
}
