import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import SetupForm from '../components/setup/SetupForm'
import type { AnalysisFormData } from '../types'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

export default function SetupPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const initialTicker = searchParams.get('ticker') ?? ''
  const [loading, setLoading] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)

  async function handleSubmit(data: AnalysisFormData) {
    setLoading(true)
    setSubmitError(null)
    try {
      const res = await fetch(`${API_BASE}/api/analysis`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ticker: data.ticker,
          analysis_date: data.analysis_date,
          analysts: data.analysts,
          llm_provider: data.llm_provider,
          deep_think_llm: data.deep_think_llm,
          quick_think_llm: data.quick_think_llm,
          max_debate_rounds: data.research_depth,
          max_risk_discuss_rounds: data.research_depth,
          output_language: data.output_language,
          checkpoint_enabled: false,
          backend_url: data.backend_url || null,
        }),
      })
      if (!res.ok) {
        const body = await res.json().catch(() => ({}))
        throw new Error(body.detail ?? `Server error ${res.status}`)
      }
      const { job_id } = await res.json()
      navigate(`/tradingagents/dashboard/${job_id}`, {
        state: {
          ticker: data.ticker,
          analysisDate: data.analysis_date,
          analysts: data.analysts,
        },
      })
    } catch (e) {
      setSubmitError(e instanceof Error ? e.message : 'Unknown error')
      setLoading(false)
    }
  }

  return (
    <SetupForm
      onSubmit={handleSubmit}
      loading={loading}
      initialTicker={initialTicker}
      submitError={submitError}
    />
  )
}
