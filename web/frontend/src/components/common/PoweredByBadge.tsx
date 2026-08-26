import { Sparkles } from 'lucide-react'
import { Badge } from '@astryxdesign/core/Badge'
import { Tooltip } from '@astryxdesign/core/Tooltip'

interface Props {
  provider: string
  deepModel: string
  quickModel: string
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

export default function PoweredByBadge({
  provider,
  deepModel,
  quickModel,
  variant = 'chip',
}: Props) {
  const providerLabel = PROVIDER_LABEL[provider] ?? provider
  const deep = prettyModel(deepModel)
  const quick = prettyModel(quickModel)
  const fullTooltip = `Deep: ${deepModel} · Quick: ${quickModel}`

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
