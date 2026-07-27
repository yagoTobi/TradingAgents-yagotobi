import { Banner } from '@astryxdesign/core/Banner'
import { DateInput } from '@astryxdesign/core/DateInput'
import type { ISODateString } from '@astryxdesign/core/Calendar'
import { MultiSelector } from '@astryxdesign/core/MultiSelector'
import { Selector } from '@astryxdesign/core/Selector'
import { TextInput } from '@astryxdesign/core/TextInput'
import { VStack } from '@astryxdesign/core/VStack'
import type { AnalysisFormData } from '../../types'

export const LANGUAGES = [
  'English', 'Spanish', 'French', 'German',
  'Chinese', 'Japanese', 'Korean', 'Portuguese',
]

export const ANALYST_OPTIONS = [
  { key: 'market', label: 'Market Analyst', desc: 'Technical analysis & price action' },
  { key: 'social', label: 'Social Analyst', desc: 'Reddit & social media sentiment' },
  { key: 'news', label: 'News Analyst', desc: 'News & insider transactions' },
  { key: 'fundamentals', label: 'Fundamentals Analyst', desc: 'Financial statements & ratios' },
]

export type FieldStep = 'ticker' | 'date' | 'language' | 'analysts'

interface SetupFieldsProps {
  step: FieldStep
  form: AnalysisFormData
  update: (patch: Partial<AnalysisFormData>) => void
  today: string
  initialTicker: string
  showErrors: boolean
}

export default function SetupFields({
  step,
  form,
  update,
  today,
  initialTicker,
  showErrors,
}: SetupFieldsProps) {
  if (step === 'ticker') {
    const isEmpty = form.ticker.trim().length === 0
    return (
      <VStack gap={3}>
        <TextInput
          label="Stock Ticker Symbol"
          value={form.ticker}
          onChange={(v) => update({ ticker: v.toUpperCase().trim() })}
          placeholder="e.g. NVDA, AAPL, SPY"
          hasAutoFocus
          isRequired
          status={
            showErrors && isEmpty
              ? { type: 'error', message: 'Ticker is required' }
              : undefined
          }
        />
        {initialTicker && (
          <Banner
            status="warning"
            title="Prefilled ticker"
            description={`Ticker pre-filled from your portfolio (${initialTicker}). Please verify this is the correct Yahoo Finance symbol before running.`}
          />
        )}
      </VStack>
    )
  }

  if (step === 'date') {
    return (
      <DateInput
        label="Analysis Date"
        value={form.analysis_date as ISODateString}
        onChange={(v) => { if (v) update({ analysis_date: v as string }) }}
        max={today as ISODateString}
        isRequired
        description="Date must be today or earlier."
      />
    )
  }

  if (step === 'language') {
    return (
      <Selector
        label="Output Language"
        value={form.output_language}
        onChange={(v) => update({ output_language: v })}
        options={LANGUAGES.map((l) => ({ value: l, label: l }))}
        isRequired
      />
    )
  }

  if (step === 'analysts') {
    const isEmpty = form.analysts.length === 0
    return (
      <MultiSelector
        label="Select Analysts (min 1)"
        value={form.analysts}
        onChange={(vals) => { if (vals.length > 0) update({ analysts: vals }) }}
        options={ANALYST_OPTIONS.map(({ key, label, desc }) => ({
          value: key,
          label: `${label} — ${desc}`,
        }))}
        status={
          showErrors && isEmpty
            ? { type: 'error', message: 'At least one analyst is required' }
            : undefined
        }
      />
    )
  }

  return null
}
