import { CircleCheck } from 'lucide-react'
import type { ResearchDebate, RiskDebate, ResearchSpeaker, RiskSpeaker } from '../../types'
import MarkdownRenderer from '../common/MarkdownRenderer'

interface ColumnSpec {
  id: string
  label: string
  content: string
  accent: string  // Tailwind color name fragment, e.g. 'green', 'red'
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

const ACCENTS: Record<string, { border: string; text: string; bg: string; dot: string }> = {
  green: {
    border: 'border-green-300 dark:border-green-800',
    text: 'text-green-700 dark:text-green-300',
    bg: 'bg-green-50/60 dark:bg-green-950/40',
    dot: 'bg-green-500 dark:bg-green-400',
  },
  red: {
    border: 'border-red-300 dark:border-red-800',
    text: 'text-red-700 dark:text-red-300',
    bg: 'bg-red-50/60 dark:bg-red-950/40',
    dot: 'bg-red-500 dark:bg-red-400',
  },
  orange: {
    border: 'border-orange-300 dark:border-orange-800',
    text: 'text-orange-700 dark:text-orange-300',
    bg: 'bg-orange-50/60 dark:bg-orange-950/40',
    dot: 'bg-orange-500 dark:bg-orange-400',
  },
  cyan: {
    border: 'border-cyan-300 dark:border-cyan-800',
    text: 'text-cyan-700 dark:text-cyan-300',
    bg: 'bg-cyan-50/60 dark:bg-cyan-950/40',
    dot: 'bg-cyan-500 dark:bg-cyan-400',
  },
  slate: {
    border: 'border-neutral-300 dark:border-neutral-700',
    text: 'text-neutral-600 dark:text-neutral-300',
    bg: 'bg-neutral-100/60 dark:bg-neutral-900/60',
    dot: 'bg-neutral-400',
  },
  yellow: {
    border: 'border-yellow-300 dark:border-yellow-800',
    text: 'text-yellow-700 dark:text-yellow-300',
    bg: 'bg-yellow-50/60 dark:bg-yellow-950/40',
    dot: 'bg-yellow-500 dark:bg-yellow-400',
  },
  emerald: {
    border: 'border-emerald-300 dark:border-emerald-800',
    text: 'text-emerald-700 dark:text-emerald-300',
    bg: 'bg-emerald-50/60 dark:bg-emerald-950/40',
    dot: 'bg-emerald-500 dark:bg-emerald-400',
  },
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
      <div className={`flex items-center justify-between px-3 py-1.5 border-b ${a.border} bg-surface/90 sticky top-0 z-10`}>
        <span className={`text-xs font-mono font-bold uppercase tracking-wider ${a.text}`}>
          {spec.label}
        </span>
        {isLive && (
          <span className={`w-1.5 h-1.5 rounded-full ${a.dot} animate-pulse motion-reduce:animate-none`} title="Currently speaking" />
        )}
      </div>
      <div className="flex-1 overflow-y-auto p-3 text-sm">
        {empty ? (
          <div className="text-muted font-mono text-xs italic">Waiting for response…</div>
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
      <div className="h-full flex items-center justify-center text-muted text-sm font-mono">
        {props.emptyMessage ?? `Waiting for ${team} debate to begin…`}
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
      { id: 'bull', label: 'Bull Researcher', content: d.bull, accent: 'green' },
      { id: 'bear', label: 'Bear Researcher', content: d.bear, accent: 'red' },
    ]
    judgeContent = d.manager
    judgeLabel = 'Research Manager Decision'
  } else {
    const d = debate as RiskDebate
    columns = [
      { id: 'aggressive',   label: 'Aggressive Analyst',   content: d.aggressive,   accent: 'orange' },
      { id: 'conservative', label: 'Conservative Analyst', content: d.conservative, accent: 'cyan' },
      { id: 'neutral',      label: 'Neutral Analyst',      content: d.neutral,      accent: 'slate' },
    ]
    judgeContent = d.judge
    judgeLabel = 'Portfolio Manager Decision'
  }

  const totalLabel = debate.total_rounds > 0 ? ` of ${debate.total_rounds}` : ''

  return (
    <div className="h-full flex flex-col gap-2 p-2 animate-fade-in motion-reduce:animate-none">
      <div className="flex items-center justify-between px-1 shrink-0">
        <div className="flex items-center gap-3 text-xs font-mono">
          <span className="text-info font-bold uppercase tracking-wider">
            Round {debate.round}{totalLabel}
          </span>
          <span className="text-muted">·</span>
          <span className="text-fg">{speakerLabel}</span>
          {liveSpeaker && (
            <span className="inline-flex items-center gap-1.5 text-info">
              <span className="w-1.5 h-1.5 rounded-full bg-info animate-pulse motion-reduce:animate-none" />
              LIVE
            </span>
          )}
          {debate.is_final && (
            <span className="inline-flex items-center gap-1 text-positive">
              <CircleCheck size={12} className="shrink-0" />
              FINAL
            </span>
          )}
        </div>
      </div>

      <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-[repeat(var(--cols),minmax(0,1fr))] gap-2"
           style={{ ['--cols' as string]: columns.length }}>
        {columns.map((c) => (
          <DebaterColumn
            key={c.id}
            spec={c}
            isLive={liveSpeaker === c.id}
          />
        ))}
      </div>

      {(judgeContent || streamDone) && (
        <div className={`shrink-0 max-h-[40%] overflow-y-auto border ${ACCENTS.yellow.border} ${ACCENTS.yellow.bg} rounded`}>
          <div className={`flex items-center justify-between px-3 py-1.5 border-b ${ACCENTS.yellow.border} bg-surface/90 sticky top-0`}>
            <span className={`text-xs font-mono font-bold uppercase tracking-wider ${ACCENTS.yellow.text}`}>
              {judgeLabel}
            </span>
            {liveSpeaker === 'manager' || liveSpeaker === 'judge' ? (
              <span className={`w-1.5 h-1.5 rounded-full ${ACCENTS.yellow.dot} animate-pulse motion-reduce:animate-none`} />
            ) : null}
          </div>
          <div className="p-3 text-sm">
            {judgeContent ? (
              <MarkdownRenderer content={judgeContent} />
            ) : (
              <div className="text-muted font-mono text-xs italic">Awaiting decision…</div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
