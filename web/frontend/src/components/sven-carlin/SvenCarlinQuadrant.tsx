// Responsive, source-grounded risk/reward decision matrix.

import { Tooltip } from '@astryxdesign/core/Tooltip'
import { useChartColors } from '../../hooks/useChartColors'
import type { QuadrantPoint } from './svenCarlinTypes'

const LEVEL_MAP: Record<string, number> = { low: 0, medium: 1, high: 2 }
const LEVEL_LABELS = ['Lower', 'Moderate', 'Higher'] as const

function toLevel(value: string | number | null | undefined): number {
  if (typeof value === 'number') return Math.max(0, Math.min(2, Math.round(value)))
  if (typeof value === 'string') return LEVEL_MAP[value.toLowerCase()] ?? 1
  return 1
}

interface MatrixPoint extends QuadrantPoint {
  riskLevel: number
  rewardLevel: number
}

function conciseSentence(value: string | null | undefined): string | null {
  const normalized = value?.replace(/\s+/g, ' ').trim()
  if (!normalized) return null

  const sentenceMatch = normalized.match(/^.*?[.!?](?:\s|$)/)
  let sentence = sentenceMatch?.[0]?.trim() ?? normalized
  if (sentence.length > 190) {
    const shortened = sentence.slice(0, 187)
    const finalSpace = shortened.lastIndexOf(' ')
    sentence = `${shortened.slice(0, finalSpace > 0 ? finalSpace : 187)}…`
  } else if (!/[.!?…]$/.test(sentence)) {
    sentence = `${sentence}.`
  }
  return sentence.charAt(0).toUpperCase() + sentence.slice(1)
}

function pointColor(
  point: MatrixPoint,
  colors: ReturnType<typeof useChartColors>,
): string {
  if (point.rewardLevel === 2 && point.riskLevel === 0) return colors.positive
  if (point.rewardLevel === 0 && point.riskLevel === 2) return colors.negative
  if (point.riskLevel === 2) return colors.warning
  return colors.info
}

function QuadrantPointExplanation({ point }: { point: MatrixPoint }) {
  const rewardReason = conciseSentence(point.rewardReason ?? point.rating)
  const riskReason = conciseSentence(point.riskReason)

  return (
    <div
      className="box-border w-72 max-w-[calc(100vw-3rem)] space-y-2 overflow-hidden whitespace-normal break-words text-left leading-snug"
      style={{ color: 'var(--color-background-surface)' }}
      data-testid={`quadrant-explanation-${point.ticker}`}
    >
      <div>
        <span className="block font-semibold">{point.ticker}</span>
        <span className="text-xs opacity-75">{point.name ?? point.ticker}</span>
      </div>
      <div className="text-xs font-medium">
        {LEVEL_LABELS[point.riskLevel]} risk · {LEVEL_LABELS[point.rewardLevel]} reward
      </div>
      {rewardReason && (
        <div className="text-xs">
          <span className="font-semibold">Reward case:</span> {rewardReason}
        </div>
      )}
      {riskReason && (
        <div className="text-xs">
          <span className="font-semibold">Risk case:</span> {riskReason}
        </div>
      )}
    </div>
  )
}

const ZONES = [
  {
    label: 'Weak trade-off',
    description: 'Higher risk · lower reward',
    row: 0,
    column: 0,
    color: 'negative' as const,
    isGolden: false,
  },
  {
    label: 'Speculative',
    description: 'Higher risk · higher reward',
    row: 0,
    column: 2,
    color: 'warning' as const,
    isGolden: false,
  },
  {
    label: 'Defensive',
    description: 'Lower risk · lower reward',
    row: 2,
    column: 0,
    color: 'info' as const,
    isGolden: false,
  },
  {
    label: 'Golden quadrant',
    description: 'Lower risk · higher reward',
    row: 2,
    column: 2,
    color: 'positive' as const,
    isGolden: true,
  },
] as const

export function QuadrantScatter({
  points,
  onSelectPoint,
}: {
  points: QuadrantPoint[]
  onSelectPoint?: (point: QuadrantPoint) => void
}) {
  const chartColors = useChartColors()
  const matrixPoints: MatrixPoint[] = points.map((point) => ({
    ...point,
    riskLevel: toLevel(point.risk),
    rewardLevel: toLevel(point.reward),
  }))

  if (matrixPoints.length === 0) return null

  return (
    <div
      className="mt-3 min-w-0"
      data-testid="quadrant-scatter"
      aria-label="Risk and reward decision matrix"
    >
      <div className="grid min-w-0 grid-cols-[3.75rem_minmax(0,1fr)] gap-x-2">
        <div
          className="flex min-h-72 flex-col justify-around pr-1 text-right text-[10px] text-muted sm:text-xs"
          aria-hidden="true"
        >
          <span>Higher risk</span>
          <span>Moderate</span>
          <span>Lower risk</span>
        </div>

        <div
          className="grid min-h-72 min-w-0 grid-cols-3 grid-rows-3 overflow-hidden rounded-md border border-border"
          data-testid="quadrant-matrix"
        >
          {Array.from({ length: 9 }, (_, index) => {
            const row = Math.floor(index / 3)
            const column = index % 3
            const riskLevel = 2 - row
            const zone = ZONES.find((item) => item.row === row && item.column === column)
            const zoneColor = zone ? chartColors[zone.color] : null
            const cellPoints = matrixPoints.filter(
              (point) => point.riskLevel === riskLevel && point.rewardLevel === column,
            )
            const showLabels = cellPoints.length <= 5

            return (
              <div
                key={index}
                className="relative flex min-h-24 min-w-0 flex-wrap content-center items-center justify-center gap-1 border-b border-r border-border p-2 pt-5 last:border-r-0 [&:nth-child(3n)]:border-r-0 [&:nth-child(n+7)]:border-b-0"
                data-testid={zone?.isGolden ? 'golden-quadrant' : undefined}
                data-golden-quadrant={zone?.isGolden ? 'true' : undefined}
                style={zone && zoneColor
                  ? {
                      backgroundColor: `color-mix(in srgb, ${zoneColor} 8%, transparent)`,
                    }
                  : undefined}
              >
                {zone && (
                  <span
                    className="absolute left-1.5 top-1 text-[9px] font-medium text-muted"
                    aria-hidden="true"
                  >
                    {zone.label}
                  </span>
                )}

                {cellPoints.map((point) => {
                  const opensResearch = Boolean(point.stockKey && onSelectPoint)
                  const positionLabel =
                    `${LEVEL_LABELS[point.riskLevel]} risk, ${LEVEL_LABELS[point.rewardLevel]} reward`
                  return (
                    <Tooltip
                      key={point.ticker}
                      content={<QuadrantPointExplanation point={point} />}
                      placement="above"
                      alignment="center"
                      delay={80}
                    >
                      <button
                        type="button"
                        className={[
                          'group flex min-w-0 items-center gap-1 rounded-sm px-1 py-0.5 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent',
                          opensResearch ? 'cursor-pointer' : 'cursor-default',
                        ].join(' ')}
                        aria-label={opensResearch
                          ? `Open ${point.ticker} research: ${positionLabel}`
                          : `${point.ticker}: ${positionLabel}`}
                        data-testid={`quadrant-point-${point.ticker}`}
                        data-research-linked={opensResearch ? 'true' : 'false'}
                        onClick={opensResearch ? () => onSelectPoint?.(point) : undefined}
                      >
                        <span
                          className="size-2.5 shrink-0 rounded-full border-2 border-surface shadow-sm transition-transform group-hover:scale-125 group-focus-visible:scale-125"
                          style={{ backgroundColor: pointColor(point, chartColors) }}
                          aria-hidden="true"
                        />
                        {showLabels && (
                          <span
                            className="max-w-16 truncate text-[9px] font-medium text-muted"
                            aria-hidden="true"
                          >
                            {point.ticker}
                          </span>
                        )}
                      </button>
                    </Tooltip>
                  )
                })}
              </div>
            )
          })}
        </div>

        <div aria-hidden="true" />
        <div className="grid grid-cols-3 pt-1 text-center text-[10px] text-muted sm:text-xs" aria-hidden="true">
          <span>Lower upside</span>
          <span>Balanced</span>
          <span>Higher upside</span>
        </div>
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2 text-[10px] text-muted sm:grid-cols-4 sm:text-xs">
        {ZONES.map((zone) => (
          <div className="flex min-w-0 items-start gap-1.5" key={zone.label}>
            <span
              className="mt-1 size-2 shrink-0 rounded-full"
              style={{ backgroundColor: chartColors[zone.color] }}
              aria-hidden="true"
            />
            <span>
              <strong className="block text-fg">{zone.label}</strong>
              {zone.description}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}
