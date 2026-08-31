/// <reference types="@testing-library/jest-dom" />
import { render, screen, within } from '@testing-library/react'
import { fireEvent } from '@testing-library/react'
import { ThemeProvider } from '../../../context/ThemeContext'
import type { ChartColors } from '../../../hooks/useChartColors'
import {
  buildAllocationOption,
  formatAllocationTooltip,
  PortfolioAllocation,
  type AllocationDatum,
} from '../PortfolioAllocation'
import type { PieSlice } from '../portfolioTypes'

vi.mock('../../common/EChart', () => ({
  EChart: ({
    option,
    onChartClick,
    testId,
  }: {
    option: { series?: Array<{ data?: AllocationDatum[] }> }
    onChartClick?: (event: { data: AllocationDatum }) => void
    testId: string
  }) => (
    <div
      data-testid={testId}
      data-chart-engine="echarts"
      data-series-count={String(option.series?.length ?? 0)}
    >
      {(option.series ?? []).map((series, seriesIndex) => (
        <div key={seriesIndex} data-testid={`${testId}-series-${seriesIndex}`}>
          {(series.data ?? []).map((datum) => (
            <button
              type="button"
              key={datum.name}
              data-testid={`${testId}-series-${seriesIndex}-${datum.name}`}
              onClick={() => onChartClick?.({ data: datum })}
            >
              {datum.name}
            </button>
          ))}
        </div>
      ))}
    </div>
  ),
}))

beforeEach(() => {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: (query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }),
  })
})

const ALLOCATION: PieSlice[] = [
  {
    name: 'Global Core Equity',
    value: 7000,
    color_hex: '#3366cc',
    children: [
      { name: 'MSFT', value: 5000 },
      { name: 'AAPL', value: 2000 },
    ],
  },
  { name: 'Satellites', value: 2000, color_hex: '#cc9933' },
  { name: 'Cash', value: 1000, color_hex: '#999999' },
]

const COLORS: ChartColors = {
  positive: '#15803d',
  positiveMuted: '#dcfce7',
  positiveText: '#ffffff',
  negative: '#dc2626',
  negativeMuted: '#fee2e2',
  negativeText: '#ffffff',
  warning: '#a16207',
  info: '#2563eb',
  allocationStroke: '#ffffff',
  tooltipBackground: '#ffffff',
  tooltipBorder: '#d1d5db',
  tooltipText: '#111827',
  labelDark: '#111827',
  labelLight: '#ffffff',
  axisTick: '#4b5563',
  referenceLine: '#a16207',
  unassignedCategory: '#6b7280',
  categoricalPalette: ['#3366cc', '#cc9933', '#7c3aed'],
}

function renderAllocation(data = ALLOCATION) {
  return render(
    <ThemeProvider>
      <PortfolioAllocation
        data={data}
        heading="Allocation by subcategory"
      />
    </ThemeProvider>,
  )
}

describe('PortfolioAllocation', () => {
  it('escapes source-derived names and reports value and portfolio weight', () => {
    const tooltip = formatAllocationTooltip({
      name: '<Core & Growth>',
      value: 7000,
      color_hex: '#3366cc',
      itemStyle: { color: '#3366cc' },
    }, 10000)

    expect(tooltip).toContain('&lt;Core &amp; Growth&gt;')
    expect(tooltip).toContain('€7,000')
    expect(tooltip).toContain('70.0%')
    expect(tooltip).not.toContain('<Core & Growth>')
  })

  it('renders one native ECharts donut until a subcategory is selected', () => {
    renderAllocation()

    const chart = screen.getByTestId('portfolio-allocation-echart')
    expect(chart).toHaveAttribute('data-chart-engine', 'echarts')
    expect(chart).toHaveAttribute('data-series-count', '1')
    expect(screen.getByTestId('portfolio-allocation-echart-series-0')).toBeInTheDocument()
    expect(screen.queryByTestId('portfolio-allocation-echart-series-1')).not.toBeInTheDocument()
  })

  it('shows a selected subcategory’s constituent instruments in the inner pie', () => {
    renderAllocation()

    fireEvent.click(
      screen.getByTestId('portfolio-allocation-echart-series-0-Global Core Equity'),
    )

    expect(screen.getByTestId('portfolio-allocation-chart')).toHaveAttribute(
      'data-selected-slice',
      'Global Core Equity',
    )
    const inner = screen.getByTestId('portfolio-allocation-echart-series-1')
    expect(inner).toHaveTextContent('MSFT')
    expect(inner).toHaveTextContent('AAPL')
    expect(screen.queryByText('€10k')).not.toBeInTheDocument()
  })

  it('visually selects and names the outer subcategory while labeling inner tickers', () => {
    const option = buildAllocationOption({
      slices: [{
        ...ALLOCATION[0],
        itemStyle: { color: '#3366cc' },
      }],
      constituentSlices: [
        {
          ...ALLOCATION[0].children![0],
          itemStyle: { color: '#3366cc' },
          label: {
            color: '#ffffff',
            textBorderColor: '#111827',
            textBorderWidth: 2,
          },
        },
        {
          ...ALLOCATION[0].children![1],
          itemStyle: { color: '#cc9933' },
          label: {
            color: '#111827',
            textBorderColor: '#ffffff',
            textBorderWidth: 2,
          },
        },
      ],
      chartColors: COLORS,
      total: 10_000,
      selectedSliceName: 'Global Core Equity',
    }) as {
      series: Array<{
        selectedMode?: string
        selectedOffset?: number
        select?: {
          label?: {
            show?: boolean
            formatter?: (params: { data?: AllocationDatum }) => string
          }
          itemStyle?: { borderWidth?: number }
        }
        label?: { show?: boolean; formatter?: string }
        data: AllocationDatum[]
      }>
    }

    const [outer, inner] = option.series
    expect(outer.selectedMode).toBe('single')
    expect(outer.selectedOffset).toBe(12)
    expect(outer.select?.itemStyle?.borderWidth).toBe(3)
    expect(outer.select?.label).toMatchObject({
      show: true,
    })
    expect(outer.select?.label?.formatter?.({
      data: outer.data[0],
    })).toBe('GCE')
    expect(outer.data).toEqual([
      expect.objectContaining({
        name: 'Global Core Equity',
        selected: true,
      }),
    ])
    expect(inner.label).toMatchObject({
      show: true,
      formatter: '{b}',
    })
    expect(inner.data.map((slice) => slice.name)).toEqual(['MSFT', 'AAPL'])
  })

  it('returns to the total when the selected subcategory is clicked again', () => {
    renderAllocation()
    const outerSlice = screen.getByTestId(
      'portfolio-allocation-echart-series-0-Global Core Equity',
    )

    fireEvent.click(outerSlice)
    fireEvent.click(outerSlice)

    expect(screen.getByTestId('portfolio-allocation-chart')).toHaveAttribute(
      'data-selected-slice',
      '',
    )
    expect(screen.queryByTestId('portfolio-allocation-echart-series-1')).not.toBeInTheDocument()
    expect(screen.getByText('€10k')).toBeInTheDocument()
  })

  it('keeps a sorted legend with percentages and the portfolio total', () => {
    renderAllocation([
      ALLOCATION[2],
      ALLOCATION[1],
      ALLOCATION[0],
    ])

    const rows = within(screen.getByRole('table', {
      name: 'Allocation by subcategory',
    })).getAllByRole('row').slice(1)
    expect(rows.map((row) => row.textContent)).toEqual([
      'Global Core Equity70.0%',
      'Satellites20.0%',
      'Cash10.0%',
    ])
    expect(screen.getByText('€10k')).toBeInTheDocument()
    expect(screen.getByText('Total')).toBeInTheDocument()
  })

  it('preserves explicit slice colors in the legend', () => {
    renderAllocation()

    const legend = screen.getByRole('table', {
      name: 'Allocation by subcategory',
    })
    const coreCell = within(legend).getByText('Global Core Equity').closest('td')
    const marker = coreCell?.querySelector('[aria-hidden="true"]')
    expect(marker).toHaveStyle({ background: '#3366cc' })
  })

  it('renders nothing for an empty allocation', () => {
    const { container } = renderAllocation([])
    expect(container).toBeEmptyDOMElement()
  })
})
