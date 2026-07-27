import { CircleCheck } from 'lucide-react'
import type { ResearchDebate, RiskDebate, ResearchSpeaker, RiskSpeaker } from '../../types'
import MarkdownRenderer from '../common/MarkdownRenderer'
import { StatusDot } from '@astryxdesign/core/StatusDot'
import { Text } from '@astryxdesign/core/Text'

interface ColumnSpec {
  id: string
  label: string
  content: string
  accent: string
}

interface CommonProps {
  streamDone: boolean
  emptyMessage?: string
}

interface ResearchProps extends CommonProps {
  team: 'research'
  debate: ResearchDebate | null
}

interface RiskProps extends CommonProps {
  team: 'risk'
  debate: RiskDebate | null
}

type Props = ResearchProps | RiskProps

const SPEAKER_LABELS: Record<ResearchSpeaker | RiskSpeaker, string> = {
  bull: 'Bull leading',
  bear: 'Bear responding',
  manager: 'Manager deciding',
  aggressive: 'Aggressive arguing',
  conservative: 'Conservative arguing',
  neutral: 'Neutral arguing',
  judge: 'Portfolio Manager deciding',
}

// Token-backed colour utilities — astryx resolves per data-theme (no manual theme variants)
const ACCENTS: Record<string, { border: string; text: string; bg: string }> = {
  green:   { border: 'border-green-ring',  text: 'text-green-vivid',  bg: 'bg-green-subtle'  },
  red:     { border: 'border-red-ring',    text: 'text-red-vivid',    bg: 'bg-red-subtle'    },
  orange:  { border: 'border-orange-ring', text: 'text-orange-vivid', bg: 'bg-orange-subtle' },
  cyan:    { border: 'border-cyan-ring',   text: 'text-cyan-vivid',   bg: 'bg-cyan-subtle'   },
  slate:   { border: 'border-gray-ring',   text: 'text-gray-vivid',   bg: 'bg-gray-subtle'   },
  yellow:  { border: 'border-warning',     text: 'text-warning',      bg: 'bg-warning-muted' },
  emerald: { border: 'border-green-ring',  text: 'text-green-vivid',  bg: 'bg-green-subtle'  },
}

function DebaterColumn({
  spec,
  isLive,
  isFlex = true,
}: {
  spec: ColumnSpec
  isLive: boolean
  isFlex?: boolean
}) {
  const a = ACCENTS[spec.accent] ?? ACCENTS.slate
  const empty = !spec.content.trim()
  return (
    <div
      className={`${isFlex ? 'flex-1 min-w-0' : ''} flex flex-col border ${a.border} ${a.bg} rounded overflow-hidden`}
    >
      <div className={`flex items-center justify-between px-3 py-1.5 border-b ${a.border} bg-surface sticky top-0 z-10`}>
        <Text
          type="code"
          size="2xs"
          weight="bold"
          className={`uppercase tracking-wider ${a.text}`}
        >
          {spec.label}
        </Text>
        {isLive && <StatusDot variant="accent" isPulsing label="Speaking" />}
      </div>
      <div className="flex-1 overflow-y-auto p-3 text-sm">
        {empty ? (
          <Text type="code" size="2xs" color="secondary">Waiting for response…</Text>
        ) : (
          <MarkdownRenderer content={spec.content} />
        )}
      </div>
    </div>
  )
}

export default function DebateView(props: Props) {
  const { streamDone, team, debate } = props

  if (!debate) {
    return (
      <div className="h-full flex items-center justify-center">
        <Text type="code" size="sm" color="secondary">
          {props.emptyMessage ?? `Waiting for ${team} debate to begin…`}
        </Text>
      </div>
    )
  }

  const liveSpeaker = streamDone || debate.is_final ? null : debate.latest_speaker
  const speakerLabel = SPEAKER_LABELS[debate.latest_speaker] ?? debate.latest_speaker

  let columns: ColumnSpec[]
  let judgeContent: string | null
  let judgeLabel: string

  if (team === 'research') {
    const d = debate as ResearchDebate
    columns = [
      { id: 'bull',  label: 'Bull Researcher', content: d.bull, accent: 'green' },
      { id: 'bear',  label: 'Bear Researcher', content: d.bear, accent: 'red'   },
    ]
    judgeContent = d.manager
    judgeLabel = 'Research Manager Decision'
  } else {
    const d = debate as RiskDebate
    columns = [
      { id: 'aggressive',   label: 'Aggressive Analyst',   content: d.aggressive,   accent: 'orange' },
      { id: 'conservative', label: 'Conservative Analyst', content: d.conservative, accent: 'cyan'   },
      { id: 'neutral',      label: 'Neutral Analyst',      content: d.neutral,      accent: 'slate'  },
    ]
    judgeContent = d.judge
    judgeLabel = 'Portfolio Manager Decision'
  }

  const totalLabel = debate.total_rounds > 0 ? ` of ${debate.total_rounds}` : ''

  return (
    <div className="h-full flex flex-col gap-2 p-2">
      <div className="flex items-center justify-between px-1 shrink-0">
        <div className="flex items-center gap-3">
          <Text type="code" size="2xs" color="accent" weight="bold">
            Round {debate.round}{totalLabel}
          </Text>
          <Text type="code" size="2xs" color="secondary">·</Text>
          <Text type="code" size="2xs">{speakerLabel}</Text>
          {liveSpeaker && (
            <div className="inline-flex items-center gap-1.5">
              <StatusDot variant="accent" isPulsing label="Live" />
              <Text type="code" size="2xs" color="accent">LIVE</Text>
            </div>
          )}
          {debate.is_final && (
            <div className="inline-flex items-center gap-1 text-success">
              <CircleCheck size={12} className="shrink-0" />
              <Text type="code" size="2xs" color="secondary">FINAL</Text>
            </div>
          )}
        </div>
      </div>

      <div
        className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-[repeat(var(--cols),minmax(0,1fr))] gap-2"
        style={{ ['--cols' as string]: columns.length }}
      >
        {columns.map((c) => (
          <DebaterColumn key={c.id} spec={c} isLive={liveSpeaker === c.id} />
        ))}
      </div>

      {(judgeContent || streamDone) && (
        <div
          className={`shrink-0 max-h-[40%] overflow-y-auto border ${ACCENTS.yellow.border} ${ACCENTS.yellow.bg} rounded`}
        >
          <div
            className={`flex items-center justify-between px-3 py-1.5 border-b ${ACCENTS.yellow.border} bg-surface sticky top-0`}
          >
            <Text
              type="code"
              size="2xs"
              weight="bold"
              className={`uppercase tracking-wider ${ACCENTS.yellow.text}`}
            >
              {judgeLabel}
            </Text>
            {(liveSpeaker === 'manager' || liveSpeaker === 'judge') && (
              <StatusDot variant="accent" isPulsing label="Speaking" />
            )}
          </div>
          <div className="p-3 text-sm">
            {judgeContent ? (
              <MarkdownRenderer content={judgeContent} />
            ) : (
              <Text type="code" size="2xs" color="secondary">Awaiting decision…</Text>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
