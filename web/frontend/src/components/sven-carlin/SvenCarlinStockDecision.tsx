import type { LucideIcon } from 'lucide-react'
import {
  AlertTriangle,
  Building2,
  Quote,
  ShieldAlert,
  TrendingUp,
} from 'lucide-react'
import { Heading } from '@astryxdesign/core/Heading'
import { Text } from '@astryxdesign/core/Text'
import type { StockDetail, StockStory } from './svenCarlinTypes'

function StoryPanel({
  icon: Icon,
  label,
  text,
  accent = false,
}: {
  icon: LucideIcon
  label: string
  text: string
  accent?: boolean
}) {
  return (
    <article
      className={`min-h-full p-5 md:p-6 ${accent ? 'bg-accent/10' : 'bg-surface'}`}
    >
      <Icon className="mb-4 h-5 w-5 text-accent" aria-hidden="true" />
      <Text type="label" weight="semibold" display="block">{label}</Text>
      <Text type="body" as="p" color="secondary">{text}</Text>
    </article>
  )
}

function DecisionBrief({ story }: { story: StockStory }) {
  const panels = [
    story.what && {
      icon: Building2,
      label: 'The business',
      text: story.what,
    },
    story.why && {
      icon: TrendingUp,
      label: 'Why it may work',
      text: story.why,
      accent: true,
    },
    story.catch && {
      icon: ShieldAlert,
      label: 'What can go wrong',
      text: story.catch,
    },
  ].filter(Boolean) as {
    icon: LucideIcon
    label: string
    text: string
    accent?: boolean
  }[]

  if (panels.length === 0) return null

  return (
    <section className="space-y-3" aria-labelledby="decision-brief-heading">
      <header id="decision-brief-heading">
        <Heading level={5}>Decision brief</Heading>
        <Text type="supporting" color="secondary" as="p">
          The investment case in three questions before the detailed source note.
        </Text>
      </header>
      <div
        className="grid overflow-hidden rounded-xl border border-border divide-y divide-border md:grid-cols-3 md:divide-x md:divide-y-0"
        data-testid="stock-decision-brief"
      >
        {panels.map((panel) => <StoryPanel key={panel.label} {...panel} />)}
      </div>
    </section>
  )
}

function RiskRegister({ risks }: { risks: NonNullable<StockDetail['risks']> }) {
  return (
    <section className="rounded-xl border border-border bg-surface p-5 md:p-6">
      <header className="mb-4 flex items-start gap-3">
        <AlertTriangle className="mt-1 h-5 w-5 shrink-0 text-warning" aria-hidden="true" />
        <span>
          <Heading level={5}>Risk register</Heading>
          <Text type="supporting" color="secondary" as="p">
            The conditions that could impair the thesis or delay the return.
          </Text>
        </span>
      </header>
      <ol className="grid gap-4 sm:grid-cols-2" data-testid="stock-risk-register">
        {risks.map((risk, index) => (
          <li key={`${risk.title}-${index}`} className="border-t border-border pt-3">
            <Text type="supporting" color="secondary" display="block">
              Risk {String(index + 1).padStart(2, '0')}
            </Text>
            <Text type="label" weight="semibold" display="block">{risk.title}</Text>
            {risk.plain && (
              <Text type="supporting" as="p" color="secondary">{risk.plain}</Text>
            )}
          </li>
        ))}
      </ol>
    </section>
  )
}

function ResearchTrail({ detail }: { detail: StockDetail }) {
  const history = [...(detail.ratingHistory ?? [])].sort(
    (a, b) => b.date.localeCompare(a.date),
  )
  if (!detail.verdictQuote && history.length === 0) return null

  return (
    <aside className="space-y-4" aria-label="Research trail">
      {detail.verdictQuote && (
        <section className="rounded-xl border border-accent/30 bg-accent/10 p-5">
          <Quote className="mb-3 h-5 w-5 text-accent" aria-hidden="true" />
          <Text type="label" weight="semibold" display="block">Sven’s verdict</Text>
          <blockquote className="mt-2">
            <Text type="body" as="p">“{detail.verdictQuote}”</Text>
          </blockquote>
        </section>
      )}

      {history.length > 0 && (
        <section className="rounded-xl border border-border bg-surface p-5">
          <Heading level={5}>How the view changed</Heading>
          <Text type="supporting" color="secondary" as="p">
            Latest documented view first.
          </Text>
          <ol className="mt-4 space-y-4 border-l border-border pl-4" data-testid="stock-rating-history">
            {history.map((entry, index) => (
              <li key={`${entry.date}-${index}`} className="relative">
                <span
                  className="absolute -left-[1.25rem] top-1.5 h-2 w-2 rounded-full bg-accent"
                  aria-hidden="true"
                />
                <Text type="supporting" color="secondary" display="block">{entry.date}</Text>
                <Text type="body" as="p">{entry.rating}</Text>
              </li>
            ))}
          </ol>
        </section>
      )}
    </aside>
  )
}

export function SvenCarlinStockDecision({ detail }: { detail: StockDetail }) {
  return (
    <>
      {detail.story && <DecisionBrief story={detail.story} />}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.35fr)_minmax(20rem,0.65fr)]">
        {Array.isArray(detail.risks) && detail.risks.length > 0 && (
          <RiskRegister risks={detail.risks} />
        )}
        <ResearchTrail detail={detail} />
      </div>
    </>
  )
}
