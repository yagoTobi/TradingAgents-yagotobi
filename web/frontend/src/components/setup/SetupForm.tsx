import { useState, useEffect, useMemo } from 'react'
import { ArrowLeft, ArrowRight, LoaderCircle, Play, TriangleAlert } from 'lucide-react'
import type { AnalysisFormData } from '../../types'
import PoweredByBadge from '../common/PoweredByBadge'
import RecentReports from './RecentReports'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

const LANGUAGES = ['English', 'Spanish', 'French', 'German', 'Chinese', 'Japanese', 'Korean', 'Portuguese']
const ANALYSTS_OPTIONS = [
  { key: 'market', label: 'Market Analyst', desc: 'Technical analysis & price action' },
  { key: 'social', label: 'Social Analyst', desc: 'Reddit & social media sentiment' },
  { key: 'news', label: 'News Analyst', desc: 'News & insider transactions' },
  { key: 'fundamentals', label: 'Fundamentals Analyst', desc: 'Financial statements & ratios' },
]
const PROVIDERS_ALL = [
  'openai', 'anthropic', 'google', 'bedrock', 'xai', 'deepseek', 'qwen', 'glm', 'ollama', 'openrouter', 'azure',
]
const DEPTH_OPTIONS = [
  { label: 'Shallow (1 round)', value: 1 },
  { label: 'Medium (3 rounds)', value: 3 },
  { label: 'Deep (5 rounds)', value: 5 },
]

interface ModelOption { label: string; value: string }
interface ProviderModels {
  quick: ModelOption[]
  deep: ModelOption[]
  configured?: boolean
  reason?: string | null
}
type ModelCatalog = Record<string, ProviderModels>
interface ModelDefaults {
  provider: string
  deep_think_llm: string
  quick_think_llm: string
}
type StepKey = 'ticker' | 'date' | 'language' | 'analysts' | 'depth' | 'provider' | 'models'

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

interface Props {
  onSubmit: (data: AnalysisFormData) => void
  loading: boolean
  initialTicker?: string
}

export default function SetupForm({ onSubmit, loading, initialTicker = '' }: Props) {
  const [step, setStep] = useState(1)
  const [form, setForm] = useState<AnalysisFormData>(() => ({
    ...DEFAULTS,
    ticker: initialTicker || DEFAULTS.ticker,
  }))
  const [catalog, setCatalog] = useState<ModelCatalog>({})
  const [defaults, setDefaults] = useState<ModelDefaults | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([
      fetch(`${API_BASE}/api/config/models`).then((r) => r.json()),
      fetch(`${API_BASE}/api/config/defaults`).then((r) => r.json()),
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
          deep_think_llm:
            provider === defaultsData.provider
              ? defaultsData.deep_think_llm
              : '',
          quick_think_llm:
            provider === defaultsData.provider
              ? defaultsData.quick_think_llm
              : '',
        }))
      })
      .catch(() => setError(`Cannot reach backend at ${API_BASE || 'this origin'}`))
  }, [])

  const providerModels = catalog[form.llm_provider] ?? { quick: [], deep: [] }
  const configuredProviders = useMemo(
    () => PROVIDERS_ALL.filter((p) => catalog[p]?.configured),
    [catalog],
  )
  const showProviderStep = configuredProviders.length > 1

  const update = (patch: Partial<AnalysisFormData>) => setForm((f) => ({ ...f, ...patch }))

  const today = new Date().toISOString().slice(0, 10)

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
  const currentStep = steps[step - 1]?.key ?? 'ticker'

  useEffect(() => {
    if (step > steps.length) setStep(steps.length)
  }, [step, steps.length])

  const canNext = () => {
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

  const totalSteps = steps.length

  function handleSubmit() {
    onSubmit(form)
  }

  const inputCls = 'w-full bg-surface border border-border-neutral text-fg rounded px-3 py-2 text-sm focus:outline-none focus:border-accent focus:ring-2 focus:ring-accent/20 transition-colors'
  const btnCls = 'px-4 py-2 text-sm rounded border transition-colors'

  return (
    <div className="h-full bg-surface flex items-center justify-center p-4 overflow-y-auto">
      <div className="w-full max-w-xl">
        {/* Header */}
        <div className="text-center mb-8">
          <div className="text-accent font-bold text-2xl mb-1">TradingAgents</div>
          <div className="text-muted text-sm mb-3">Multi-Agent LLM Financial Analysis</div>
          <PoweredByBadge variant="hero" />
        </div>

        {error && (
          <div className="mb-4 p-3 bg-negative/10 border border-negative/40 text-negative text-sm rounded">
            {error}
          </div>
        )}

        {/* Progress bar */}
        <div className="flex gap-1 mb-6">
          {steps.map((s, i) => (
            <div
              key={s.label}
              className={`h-1 flex-1 rounded-full transition-colors duration-300 ${i + 1 <= step ? 'bg-accent' : 'bg-border-neutral'}`}
            />
          ))}
        </div>

        {/* Step label */}
        <div className="text-xs text-muted mb-4 uppercase tracking-wider">
          Step {step}/{totalSteps} — {steps[step - 1].label}
        </div>

        {/* Step content */}
        <div className="bg-bg border border-border-neutral rounded-lg p-6 mb-4">
          <div key={currentStep} className="animate-slide-up-fade motion-reduce:animate-none">

          {currentStep === 'ticker' && (
            <div>
              <label className="block text-sm text-fg mb-2">Stock Ticker Symbol</label>
              <input
                type="text"
                className={inputCls}
                placeholder="e.g. NVDA, AAPL, SPY"
                value={form.ticker}
                onChange={(e) => update({ ticker: e.target.value.toUpperCase().trim() })}
                onKeyDown={(e) => e.key === 'Enter' && canNext() && setStep((s) => Math.min(totalSteps, s + 1))}
                autoFocus
              />
              {initialTicker && (
                <p className="mt-2 flex items-start gap-1.5 text-xs bg-warning/10 text-warning rounded px-2 py-1.5">
                  <TriangleAlert size={13} className="shrink-0 mt-0.5" />
                  <span>Ticker pre-filled from your portfolio ({initialTicker}). Please verify this is the correct Yahoo Finance symbol before running.</span>
                </p>
              )}
            </div>
          )}

          {currentStep === 'date' && (
            <div>
              <label className="block text-sm text-fg mb-2">Analysis Date</label>
              <input
                type="date"
                className={inputCls}
                max={today}
                value={form.analysis_date}
                onChange={(e) => update({ analysis_date: e.target.value })}
              />
              <p className="text-xs text-muted mt-2">Date must be today or earlier.</p>
            </div>
          )}

          {currentStep === 'language' && (
            <div>
              <label className="block text-sm text-fg mb-2">Output Language</label>
              <select
                className={inputCls}
                value={form.output_language}
                onChange={(e) => update({ output_language: e.target.value })}
              >
                {LANGUAGES.map((l) => <option key={l} value={l}>{l}</option>)}
              </select>
            </div>
          )}

          {currentStep === 'analysts' && (
            <div>
              <label className="block text-sm text-fg mb-3">Select Analysts (min 1)</label>
              <div className="space-y-2">
                {ANALYSTS_OPTIONS.map(({ key, label, desc }) => (
                  <label key={key} className="flex items-start gap-3 cursor-pointer p-2 rounded hover:bg-fg/5 transition-colors">
                    <input
                      type="checkbox"
                      className="mt-0.5"
                      checked={form.analysts.includes(key)}
                      onChange={(e) => {
                        if (e.target.checked) {
                          update({ analysts: [...form.analysts, key] })
                        } else if (form.analysts.length > 1) {
                          update({ analysts: form.analysts.filter((a) => a !== key) })
                        }
                      }}
                    />
                    <div>
                      <div className="text-sm text-fg">{label}</div>
                      <div className="text-xs text-muted">{desc}</div>
                    </div>
                  </label>
                ))}
              </div>
            </div>
          )}

          {currentStep === 'depth' && (
            <div>
              <label className="block text-sm text-fg mb-3">Research Depth</label>
              <div className="space-y-2">
                {DEPTH_OPTIONS.map(({ label, value }) => (
                  <label key={value} className="flex items-center gap-3 cursor-pointer p-2 rounded hover:bg-fg/5 transition-colors">
                    <input
                      type="radio"
                      name="depth"
                      checked={form.research_depth === value}
                      onChange={() => update({ research_depth: value })}
                    />
                    <span className="text-sm text-fg">{label}</span>
                  </label>
                ))}
              </div>
            </div>
          )}

          {currentStep === 'provider' && (
            <div>
              <label className="block text-sm text-fg mb-2">LLM Provider</label>
              <div className="grid grid-cols-2 gap-2">
                {PROVIDERS_ALL.map((p) => {
                  const provider = catalog[p]
                  const configured = Boolean(provider?.configured)
                  return (
                    <button
                      key={p}
                      type="button"
                      disabled={!configured}
                      title={configured ? p : provider?.reason ?? 'Not configured'}
                      onClick={() => {
                        if (!configured) return
                        update({
                          llm_provider: p,
                          deep_think_llm: p === defaults?.provider ? defaults.deep_think_llm : '',
                          quick_think_llm: p === defaults?.provider ? defaults.quick_think_llm : '',
                        })
                      }}
                      className={`px-3 py-2 text-sm rounded border transition-colors text-left ${
                        form.llm_provider === p
                          ? 'border-accent bg-accent/10 text-accent'
                          : configured
                            ? 'border-border-neutral bg-bg text-fg hover:border-accent/50'
                            : 'border-border-neutral/60 bg-surface text-muted/60 cursor-not-allowed'
                      }`}
                    >
                      <span>{p}</span>
                      {!configured && (
                        <span className="block text-[10px] text-muted/60 truncate">
                          not configured
                        </span>
                      )}
                    </button>
                  )
                })}
              </div>
            </div>
          )}

          {currentStep === 'models' && (
            <div className="space-y-4">
              {!showProviderStep && (
                <div className="text-xs text-accent border border-accent/30 bg-accent/10 rounded px-3 py-2">
                  Provider: {form.llm_provider}
                </div>
              )}
              <div>
                <label className="block text-sm text-fg mb-1">Quick Thinking Model</label>
                <p className="text-xs text-muted mb-2">Used for analysts and debaters</p>
                {providerModels.quick.length > 0 ? (
                  <select
                    className={inputCls}
                    value={form.quick_think_llm}
                    onChange={(e) => update({ quick_think_llm: e.target.value })}
                  >
                    <option value="">-- Select model --</option>
                    {providerModels.quick.map((m) => (
                      <option key={m.value} value={m.value}>{m.label}</option>
                    ))}
                  </select>
                ) : (
                  <input
                    type="text"
                    className={inputCls}
                    placeholder="Enter model ID"
                    value={form.quick_think_llm}
                    onChange={(e) => update({ quick_think_llm: e.target.value })}
                  />
                )}
              </div>
              <div>
                <label className="block text-sm text-fg mb-1">Deep Thinking Model</label>
                <p className="text-xs text-muted mb-2">Used for Research Manager &amp; Portfolio Manager</p>
                {providerModels.deep.length > 0 ? (
                  <select
                    className={inputCls}
                    value={form.deep_think_llm}
                    onChange={(e) => update({ deep_think_llm: e.target.value })}
                  >
                    <option value="">-- Select model --</option>
                    {providerModels.deep.map((m) => (
                      <option key={m.value} value={m.value}>{m.label}</option>
                    ))}
                  </select>
                ) : (
                  <input
                    type="text"
                    className={inputCls}
                    placeholder="Enter model ID"
                    value={form.deep_think_llm}
                    onChange={(e) => update({ deep_think_llm: e.target.value })}
                  />
                )}
              </div>
              <div>
                <label className="block text-sm text-fg mb-1">Backend URL <span className="text-muted">(optional)</span></label>
                <input
                  type="text"
                  className={inputCls}
                  placeholder="e.g. http://localhost:11434 for Ollama"
                  value={form.backend_url}
                  onChange={(e) => update({ backend_url: e.target.value })}
                />
              </div>
            </div>
          )}
          </div>
        </div>

        {/* Navigation */}
        <div className="flex justify-between">
          <button
            onClick={() => setStep((s) => Math.max(1, s - 1))}
            disabled={step === 1}
            className={`${btnCls} border-border-neutral text-muted hover:text-fg disabled:opacity-30 disabled:cursor-not-allowed inline-flex items-center gap-1.5`}
          >
            <ArrowLeft size={14} className="shrink-0" />
            Back
          </button>

          {step < totalSteps ? (
            <button
              onClick={() => setStep((s) => s + 1)}
              disabled={!canNext()}
              className={`${btnCls} border-accent text-accent hover:bg-accent/10 disabled:opacity-30 disabled:cursor-not-allowed inline-flex items-center gap-1.5`}
            >
              Next
              <ArrowRight size={14} className="shrink-0" />
            </button>
          ) : (
            <button
              onClick={handleSubmit}
              disabled={!canNext() || loading}
              className={`${btnCls} bg-accent border-accent text-white hover:opacity-90 disabled:opacity-30 disabled:cursor-not-allowed inline-flex items-center gap-1.5`}
            >
              {loading ? (
                <LoaderCircle size={14} className="shrink-0 animate-spin motion-reduce:animate-none" />
              ) : (
                <Play size={14} className="shrink-0 fill-current" />
              )}
              {loading ? 'Starting...' : 'Run Analysis'}
            </button>
          )}
        </div>

        <RecentReports />
      </div>
    </div>
  )
}
