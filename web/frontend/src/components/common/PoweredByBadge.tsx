import { useEffect, useState } from 'react'
import { Sparkles } from 'lucide-react'
import { Badge } from '@astryxdesign/core/Badge'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Tooltip } from '@astryxdesign/core/Tooltip'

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
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    fetch(`${API_BASE}/api/config/defaults`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        setDefaults(d)
        setLoaded(true)
      })
      .catch(() => {
        setDefaults(null)
        setLoaded(true)
      })
  }, [])

  if (!loaded) return <Spinner size="sm" aria-label="Loading model information" />
  if (!defaults) return null

  const providerLabel = PROVIDER_LABEL[defaults.provider] ?? defaults.provider
  const deep = prettyModel(defaults.deep_think_llm)
  const quick = prettyModel(defaults.quick_think_llm)
  const fullTooltip = `Deep: ${defaults.deep_think_llm} · Quick: ${defaults.quick_think_llm}`

  if (variant === 'hero') {
    return (
      <Tooltip content={fullTooltip}>
        <Badge
          variant="info"
          icon={<Sparkles size={12} />}
          label={`Powered by ${providerLabel} · ${deep} + ${quick}`}
        />
      </Tooltip>
    )
  }

  return (
    <Tooltip content={fullTooltip}>
      <Badge variant="neutral" label={`Powered by ${providerLabel} · ${deep}`} />
    </Tooltip>
  )
}
