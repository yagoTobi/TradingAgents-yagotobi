import { useState, useEffect, useMemo } from 'react'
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
}

export default function SetupForm({ onSubmit, loading }: Props) {
  const [step, setStep] = useState(1)
  const [form, setForm] = useState<AnalysisFormData>(DEFAULTS)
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

  const inputCls = 'w-full bg-gray-800 border border-gray-600 text-gray-100 rounded px-3 py-2 text-sm font-mono focus:outline-none focus:border-cyan-500'
  const btnCls = 'px-4 py-2 text-sm font-mono rounded border transition-colors'

  return (
    <div className="min-h-screen bg-gray-950 flex items-center justify-center p-4">
      <div className="w-full max-w-xl">
        {/* Header */}
        <div className="text-center mb-8">
          <div className="text-green-400 font-bold font-mono text-2xl mb-1">TradingAgents</div>
          <div className="text-gray-400 text-sm font-mono mb-3">Multi-Agent LLM Financial Analysis</div>
          <PoweredByBadge variant="hero" />
        </div>

        {error && (
          <div className="mb-4 p-3 bg-red-900 border border-red-700 text-red-200 text-sm rounded font-mono">
            {error}
          </div>
        )}

        {/* Progress bar */}
        <div className="flex gap-1 mb-6">
          {steps.map((s, i) => (
            <div
              key={s.label}
              className={`h-1 flex-1 rounded-full transition-colors ${i + 1 <= step ? 'bg-green-500' : 'bg-gray-700'}`}
            />
          ))}
        </div>

        {/* Step label */}
        <div className="text-xs text-gray-500 font-mono mb-4 uppercase tracking-wider">
          Step {step}/{totalSteps} — {steps[step - 1].label}
        </div>

        {/* Step content */}
        <div className="bg-gray-900 border border-gray-700 rounded-lg p-6 mb-4">

          {currentStep === 'ticker' && (
            <div>
              <label className="block text-sm text-gray-300 mb-2">Stock Ticker Symbol</label>
              <input
                type="text"
                className={inputCls}
                placeholder="e.g. NVDA, AAPL, SPY"
                value={form.ticker}
                onChange={(e) => update({ ticker: e.target.value.toUpperCase().trim() })}
                onKeyDown={(e) => e.key === 'Enter' && canNext() && setStep((s) => Math.min(totalSteps, s + 1))}
                autoFocus
              />
            </div>
          )}

          {currentStep === 'date' && (
            <div>
              <label className="block text-sm text-gray-300 mb-2">Analysis Date</label>
              <input
                type="date"
                className={inputCls}
                max={today}
                value={form.analysis_date}
                onChange={(e) => update({ analysis_date: e.target.value })}
              />
              <p className="text-xs text-gray-500 mt-2">Date must be today or earlier.</p>
            </div>
          )}

          {currentStep === 'language' && (
            <div>
              <label className="block text-sm text-gray-300 mb-2">Output Language</label>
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
              <label className="block text-sm text-gray-300 mb-3">Select Analysts (min 1)</label>
              <div className="space-y-2">
                {ANALYSTS_OPTIONS.map(({ key, label, desc }) => (
                  <label key={key} className="flex items-start gap-3 cursor-pointer p-2 rounded hover:bg-gray-800">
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
                      <div className="text-sm text-gray-200">{label}</div>
                      <div className="text-xs text-gray-500">{desc}</div>
                    </div>
                  </label>
                ))}
              </div>
            </div>
          )}

          {currentStep === 'depth' && (
            <div>
              <label className="block text-sm text-gray-300 mb-3">Research Depth</label>
              <div className="space-y-2">
                {DEPTH_OPTIONS.map(({ label, value }) => (
                  <label key={value} className="flex items-center gap-3 cursor-pointer p-2 rounded hover:bg-gray-800">
                    <input
                      type="radio"
                      name="depth"
                      checked={form.research_depth === value}
                      onChange={() => update({ research_depth: value })}
                    />
                    <span className="text-sm text-gray-200">{label}</span>
                  </label>
                ))}
              </div>
            </div>
          )}

          {currentStep === 'provider' && (
            <div>
              <label className="block text-sm text-gray-300 mb-2">LLM Provider</label>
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
                      className={`px-3 py-2 text-sm font-mono rounded border transition-colors text-left ${
                        form.llm_provider === p
                          ? 'border-cyan-500 bg-cyan-900 text-cyan-100'
                          : configured
                            ? 'border-gray-600 bg-gray-800 text-gray-300 hover:border-gray-400'
                            : 'border-gray-800 bg-gray-900 text-gray-600 cursor-not-allowed'
                      }`}
                    >
                      <span>{p}</span>
                      {!configured && (
                        <span className="block text-[10px] text-gray-600 truncate">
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
                <div className="text-xs text-cyan-300 font-mono border border-cyan-900 bg-cyan-950/40 rounded px-3 py-2">
                  Provider: {form.llm_provider}
                </div>
              )}
              <div>
                <label className="block text-sm text-gray-300 mb-1">Quick Thinking Model</label>
                <p className="text-xs text-gray-500 mb-2">Used for analysts and debaters</p>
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
                <label className="block text-sm text-gray-300 mb-1">Deep Thinking Model</label>
                <p className="text-xs text-gray-500 mb-2">Used for Research Manager & Portfolio Manager</p>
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
                <label className="block text-sm text-gray-300 mb-1">Backend URL <span className="text-gray-500">(optional)</span></label>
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

        {/* Navigation */}
        <div className="flex justify-between">
          <button
            onClick={() => setStep((s) => Math.max(1, s - 1))}
            disabled={step === 1}
            className={`${btnCls} border-gray-600 text-gray-400 hover:border-gray-400 disabled:opacity-30 disabled:cursor-not-allowed`}
          >
            ← Back
          </button>

          {step < totalSteps ? (
            <button
              onClick={() => setStep((s) => s + 1)}
              disabled={!canNext()}
              className={`${btnCls} border-cyan-600 text-cyan-300 hover:bg-cyan-900 disabled:opacity-30 disabled:cursor-not-allowed`}
            >
              Next →
            </button>
          ) : (
            <button
              onClick={handleSubmit}
              disabled={!canNext() || loading}
              className={`${btnCls} border-green-500 bg-green-900 text-green-200 hover:bg-green-800 disabled:opacity-30 disabled:cursor-not-allowed`}
            >
              {loading ? 'Starting...' : '▶ Run Analysis'}
            </button>
          )}
        </div>

        <RecentReports />
      </div>
    </div>
  )
}
