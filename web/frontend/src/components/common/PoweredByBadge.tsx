import { useEffect, useState } from 'react'
import { Sparkles } from 'lucide-react'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

interface Defaults {
  provider: string
  deep_think_llm: string
  quick_think_llm: string
}

interface Props {
  variant?: 'chip' | 'hero'
}

const PROVIDER_LABEL: Record<string, string> = {
  bedrock: 'AWS Bedrock',
  anthropic: 'Anthropic',
  openai: 'OpenAI',
  google: 'Google',
  xai: 'xAI',
  deepseek: 'DeepSeek',
  qwen: 'Qwen',
  glm: 'GLM',
  ollama: 'Ollama',
  openrouter: 'OpenRouter',
  azure: 'Azure',
}

function prettyModel(id: string): string {
  // Strip Bedrock prefixes (global.anthropic., us.amazon., etc.) for display.
  return id.replace(/^(global|us|eu|apac)\.[a-z]+\./, '')
}

export default function PoweredByBadge({ variant = 'chip' }: Props) {
  const [defaults, setDefaults] = useState<Defaults | null>(null)

  useEffect(() => {
    fetch(`${API_BASE}/api/config/defaults`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => setDefaults(d))
      .catch(() => setDefaults(null))
  }, [])

  if (!defaults) return null

  const providerLabel = PROVIDER_LABEL[defaults.provider] ?? defaults.provider
  const deep = prettyModel(defaults.deep_think_llm)
  const quick = prettyModel(defaults.quick_think_llm)

  if (variant === 'hero') {
    return (
      <div className="inline-flex items-center gap-2 text-[11px] font-mono text-muted border border-border-neutral rounded px-3 py-1.5 bg-surface/60">
        <Sparkles size={12} className="shrink-0 text-info" />
        <span>Powered by</span>
        <span className="text-info font-bold">{providerLabel}</span>
        <span className="text-muted/60">·</span>
        <span className="text-fg">{deep}</span>
        <span className="text-muted/60">+</span>
        <span className="text-fg/80">{quick}</span>
      </div>
    )
  }

  return (
    <span
      className="inline-flex items-center gap-1.5 text-[10px] font-mono text-muted"
      title={`Deep: ${defaults.deep_think_llm} · Quick: ${defaults.quick_think_llm}`}
    >
      <span>Powered by</span>
      <span className="text-info font-bold">{providerLabel}</span>
      <span className="text-muted/60">·</span>
      <span className="text-fg/80">{deep}</span>
    </span>
  )
}
