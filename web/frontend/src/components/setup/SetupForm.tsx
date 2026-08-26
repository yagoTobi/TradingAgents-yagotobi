import { useState, useEffect, useMemo } from 'react'
import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { Card } from '@astryxdesign/core/Card'
import { FormLayout } from '@astryxdesign/core/FormLayout'
import { Grid } from '@astryxdesign/core/Grid'
import { HStack } from '@astryxdesign/core/HStack'
import { ProgressBar } from '@astryxdesign/core/ProgressBar'
import { Section } from '@astryxdesign/core/Section'
import { Text } from '@astryxdesign/core/Text'
import { VStack } from '@astryxdesign/core/VStack'
import PoweredByBadge from '../common/PoweredByBadge'
import RecentReports from './RecentReports'
import SetupFields, { type FieldStep } from './SetupFields'
import SetupProviderModels, {
  type ModelCatalog,
  type ModelDefaults,
  type ProviderStep,
  PROVIDERS_ALL,
} from './SetupProviderModels'
import type { AnalysisFormData } from '../../types'
import { requestJson } from '../../api/client'

const DEFAULTS: AnalysisFormData = {
  ticker: '',
  analysis_date: new Date().toISOString().slice(0, 10),
  output_language: 'English',
  analysts: ['market', 'social', 'news', 'fundamentals'],
  research_depth: 1,
  llm_provider: 'bedrock',
  deep_think_llm: '',
  quick_think_llm: '',
  backend_url: '',
}

type StepKey = FieldStep | ProviderStep

interface Props {
  onSubmit: (data: AnalysisFormData) => void
  loading: boolean
  initialTicker?: string
  submitError?: string | null
}

export default function SetupForm({ onSubmit, loading, initialTicker = '', submitError }: Props) {
  const [step, setStep] = useState(1)
  const [form, setForm] = useState<AnalysisFormData>(() => ({
    ...DEFAULTS,
    ticker: initialTicker || DEFAULTS.ticker,
  }))
  const [catalog, setCatalog] = useState<ModelCatalog>({})
  const [defaults, setDefaults] = useState<ModelDefaults | null>(null)
  const [catalogLoading, setCatalogLoading] = useState(true)
  const [catalogError, setCatalogError] = useState<string | null>(null)
  const [isStepTouched, setIsStepTouched] = useState(false)

  useEffect(() => {
    Promise.all([
      requestJson<{ providers?: ModelCatalog }>('/api/config/models'),
      requestJson<ModelDefaults>('/api/config/defaults'),
    ])
      .then(([modelsData, defaultsData]) => {
        const providers = (modelsData.providers ?? {}) as ModelCatalog
        const configuredProviders = PROVIDERS_ALL.filter((p) => providers[p]?.configured)
        const provider =
          providers[defaultsData.provider]?.configured
            ? defaultsData.provider
            : configuredProviders[0] ?? defaultsData.provider ?? DEFAULTS.llm_provider
        setCatalog(providers)
        setDefaults(defaultsData)
        setForm((f) => ({
          ...f,
          llm_provider: provider,
          deep_think_llm: provider === defaultsData.provider ? defaultsData.deep_think_llm : '',
          quick_think_llm: provider === defaultsData.provider ? defaultsData.quick_think_llm : '',
        }))
      })
      .catch((e) => setCatalogError(e instanceof Error ? e.message : 'Cannot reach backend'))
      .finally(() => setCatalogLoading(false))
  }, [])

  const configuredProviders = useMemo(
    () => PROVIDERS_ALL.filter((p) => catalog[p]?.configured),
    [catalog],
  )
  const showProviderStep = configuredProviders.length > 1

  const today = new Date().toISOString().slice(0, 10)
  const update = (patch: Partial<AnalysisFormData>) => setForm((f) => ({ ...f, ...patch }))

  const steps = useMemo(
    () => [
      { key: 'ticker' as StepKey, label: 'Ticker' },
      { key: 'date' as StepKey, label: 'Date' },
      { key: 'language' as StepKey, label: 'Language' },
      { key: 'analysts' as StepKey, label: 'Analysts' },
      { key: 'depth' as StepKey, label: 'Depth' },
      ...(showProviderStep ? [{ key: 'provider' as StepKey, label: 'Provider' }] : []),
      { key: 'models' as StepKey, label: 'Models' },
    ],
    [showProviderStep],
  )

  const totalSteps = steps.length
  const currentStep = steps[step - 1]?.key ?? 'ticker'

  useEffect(() => {
    if (step > totalSteps) setStep(totalSteps)
  }, [step, totalSteps])

  function canNext(): boolean {
    switch (currentStep) {
      case 'ticker': return form.ticker.trim().length > 0
      case 'date': return form.analysis_date.length === 10 && form.analysis_date <= today
      case 'language': return true
      case 'analysts': return form.analysts.length > 0
      case 'depth': return true
      case 'provider': return Boolean(catalog[form.llm_provider]?.configured)
      case 'models': return form.deep_think_llm.length > 0 && form.quick_think_llm.length > 0
      default: return true
    }
  }

  function handleNext() {
    if (!canNext()) { setIsStepTouched(true); return }
    setIsStepTouched(false)
    if (step === totalSteps) { onSubmit(form); return }
    setStep((s) => Math.min(totalSteps, s + 1))
  }

  function handleBack() {
    setIsStepTouched(false)
    setStep((s) => Math.max(1, s - 1))
  }

  const isFieldStep = (k: StepKey): k is FieldStep =>
    ['ticker', 'date', 'language', 'analysts'].includes(k)
  const isProviderStep = (k: StepKey): k is ProviderStep =>
    ['depth', 'provider', 'models'].includes(k)

  return (
    <Section padding={4} variant="transparent" height="100%">
      <Grid gap={6} columns={{ minWidth: 420 }} maxWidth={1100}>
        <Card padding={6}>
          <VStack gap={6}>
            <VStack gap={1}>
              <Text type="display-2" color="accent" weight="bold">TradingAgents</Text>
              <Text type="supporting" color="secondary">Multi-Agent LLM Financial Analysis</Text>
              {defaults && (
                <PoweredByBadge
                  provider={defaults.provider}
                  deepModel={defaults.deep_think_llm}
                  quickModel={defaults.quick_think_llm}
                  variant="hero"
                />
              )}
            </VStack>
            {catalogError && (
              <Banner status="error" title="Backend unreachable" description={catalogError} />
            )}
            {submitError && (
              <Banner status="error" title="Submit failed" description={submitError} />
            )}
            <ProgressBar
              label={`Step ${step} of ${totalSteps}`}
              isLabelHidden
              value={step}
              max={totalSteps}
            />
            <Text type="label" color="secondary">
              Step {step}/{totalSteps} — {steps[step - 1]?.label}
            </Text>
            <form onSubmit={(e) => { e.preventDefault(); handleNext() }}>
              <FormLayout direction="vertical">
                {isFieldStep(currentStep) && (
                  <SetupFields
                    step={currentStep}
                    form={form}
                    update={update}
                    today={today}
                    initialTicker={initialTicker}
                    showErrors={isStepTouched}
                  />
                )}
                {isProviderStep(currentStep) && (
                  <SetupProviderModels
                    step={currentStep}
                    form={form}
                    update={update}
                    catalog={catalog}
                    defaults={defaults}
                    showProviderStep={showProviderStep}
                    catalogLoading={catalogLoading}
                    showErrors={isStepTouched}
                  />
                )}
                <HStack gap={2}>
                  <Button
                    label="Back"
                    type="button"
                    variant="ghost"
                    isDisabled={step === 1}
                    onClick={handleBack}
                  />
                  <Button
                    label={step < totalSteps ? 'Next' : (loading ? 'Starting…' : 'Run Analysis')}
                    type="submit"
                    variant={step === totalSteps ? 'primary' : 'secondary'}
                    isDisabled={loading}
                    isLoading={loading && step === totalSteps}
                  />
                </HStack>
              </FormLayout>
            </form>
          </VStack>
        </Card>
        <RecentReports />
      </Grid>
    </Section>
  )
}
