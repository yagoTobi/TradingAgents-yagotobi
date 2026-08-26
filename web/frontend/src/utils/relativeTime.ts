type RelativeTimeStyle = 'compact' | 'calendar'

interface RelativeTimeOptions {
  now?: number
  style?: RelativeTimeStyle
}

export function formatRelativeTime(
  value?: string | null,
  {
    now = Date.now(),
    style = 'compact',
  }: RelativeTimeOptions = {},
): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value

  const elapsedMs = Math.max(0, now - date.getTime())
  const minutes = Math.floor(elapsedMs / 60_000)
  const hours = Math.floor(elapsedMs / 3_600_000)
  const days = Math.floor(elapsedMs / 86_400_000)

  if (style === 'compact') {
    if (minutes < 1) return 'just now'
    if (minutes < 60) return `${minutes} min ago`
    if (hours < 24) return `${hours} hr ago`
    return `${days} d ago`
  }

  if (days === 0) return 'Today'
  if (days === 1) return 'Yesterday'
  if (days < 60) return `${days} days ago`
  return date.toLocaleDateString()
}
