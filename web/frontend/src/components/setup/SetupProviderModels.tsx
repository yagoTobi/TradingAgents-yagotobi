import { Badge } from '@astryxdesign/core/Badge'
import { Selector } from '@astryxdesign/core/Selector'
import { Skeleton } from '@astryxdesign/core/Skeleton'
import { TextInput } from '@astryxdesign/core/TextInput'
import { VStack } from '@astryxdesign/core/VStack'
import { SegmentedControl, SegmentedControlItem } from '@astryxdesign/core/SegmentedControl'
import type { AnalysisFormData } from '../../types'

export const PROVIDERS_ALL = [
  'openai', 'anthropic', 'google', 'bedrock', 'xai',
  'deepseek', 'qwen', 'glm', 'ollama', 'openrouter', 'azure',
]

interface ModelOption { label: string; value: string }
export interface ProviderModels {
  quick: ModelOption[]
  deep: ModelOption[]
  configured?: boolean
  reason?: string | null
}
export type ModelCatalog = Record<string, ProviderModels>
export interface ModelDefaults {
  provider: string
  deep_think_llm: string
  quick_think_llm: string
}

export type ProviderStep = 'depth' | 'provider' | 'models'

interface Props {
  step: ProviderStep
  form: AnalysisFormData
  update: (patch: Partial<AnalysisFormData>) => void
  catalog: ModelCatalog
  defaults: ModelDefaults | null
  showProviderStep: boolean
  catalogLoading: boolean
  showErrors: boolean
}

export default function SetupProviderModels({
  step,
  form,
  update,
  catalog,
  defaults,
  showProviderStep,
  catalogLoading,
  showErrors,
}: Props) {
  const providerModels = catalog[form.llm_provider] ?? { quick: [], deep: [] }
  const quickEmpty = form.quick_think_llm.trim().length === 0
  const deepEmpty = form.deep_think_llm.trim().length === 0

  if (step === 'depth') {
    return (
      <SegmentedControl
        label="Research Depth"
        value={String(form.research_depth)}
        onChange={(v) => update({ research_depth: Number(v) })}
        layout="fill"
      >
        <SegmentedControlItem value="1" label="Shallow (1 round)" />
        <SegmentedControlItem value="3" label="Medium (3 rounds)" />
        <SegmentedControlItem value="5" label="Deep (5 rounds)" />
      </SegmentedControl>
    )
  }

  if (step === 'provider') {
    if (catalogLoading) return <Skeleton width="100%" height={200} />
    return (
      <Selector
        label="LLM Provider"
        value={form.llm_provider}
        onChange={(v) => {
          update({
            llm_provider: v,
            deep_think_llm: v === defaults?.provider ? defaults.deep_think_llm : '',
            quick_think_llm: v === defaults?.provider ? defaults.quick_think_llm : '',
          })
        }}
        options={PROVIDERS_ALL.map((p) => ({
          value: p,
          label: catalog[p]?.configured
            ? p
            : `${p} (${catalog[p]?.reason ?? 'not configured'})`,
          disabled: !catalog[p]?.configured,
        }))}
        isRequired
      />
    )
  }

  if (step === 'models') {
    return (
      <VStack gap={4}>
        {!showProviderStep && (
          <Badge variant="info" label={`Provider: ${form.llm_provider}`} />
        )}
        {catalogLoading ? (
          <Skeleton width="100%" height={180} />
        ) : (
          <>
            {providerModels.quick.length > 0 ? (
              <Selector
                label="Quick Thinking Model"
                description="Used for analysts and debaters"
                value={form.quick_think_llm}
                onChange={(v) => update({ quick_think_llm: v })}
                options={[
                  { value: '', label: '-- Select model --', disabled: true },
                  ...providerModels.quick,
                ]}
                isRequired
                status={
                  showErrors && quickEmpty
                    ? { type: 'error', message: 'Quick model is required' }
                    : undefined
                }
              />
            ) : (
              <TextInput
                label="Quick Thinking Model"
                description="Used for analysts and debaters"
                value={form.quick_think_llm}
                onChange={(v) => update({ quick_think_llm: v })}
                placeholder="Enter model ID"
                isRequired
                status={
                  showErrors && quickEmpty
                    ? { type: 'error', message: 'Quick model is required' }
                    : undefined
                }
              />
            )}
            {providerModels.deep.length > 0 ? (
              <Selector
                label="Deep Thinking Model"
                description="Used for Research Manager & Portfolio Manager"
                value={form.deep_think_llm}
                onChange={(v) => update({ deep_think_llm: v })}
                options={[
                  { value: '', label: '-- Select model --', disabled: true },
                  ...providerModels.deep,
                ]}
                isRequired
                status={
                  showErrors && deepEmpty
                    ? { type: 'error', message: 'Deep model is required' }
                    : undefined
                }
              />
            ) : (
              <TextInput
                label="Deep Thinking Model"
                description="Used for Research Manager & Portfolio Manager"
                value={form.deep_think_llm}
                onChange={(v) => update({ deep_think_llm: v })}
                placeholder="Enter model ID"
                isRequired
                status={
                  showErrors && deepEmpty
                    ? { type: 'error', message: 'Deep model is required' }
                    : undefined
                }
              />
            )}
            <TextInput
              label="Backend URL"
              value={form.backend_url}
              onChange={(v) => update({ backend_url: v })}
              placeholder="e.g. http://localhost:11434 for Ollama"
              isOptional
            />
          </>
        )}
      </VStack>
    )
  }

  return null
}
