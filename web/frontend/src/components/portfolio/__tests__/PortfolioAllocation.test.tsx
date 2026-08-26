/// <reference types="@testing-library/jest-dom" />
import { render, screen, within } from '@testing-library/react'
import { ThemeProvider } from '../../../context/ThemeContext'
import {
  formatAllocationTooltip,
  PortfolioAllocation,
  type AllocationDatum,
} from '../PortfolioAllocation'
import type { PieSlice } from '../portfolioTypes'

vi.mock('../../common/EChart', () => ({
  EChart: ({
    option,
    testId,
  }: {
    option: { series?: Array<{ data?: AllocationDatum[] }> }
    testId: string
  }) => (
    <div
      data-testid={testId}
      data-chart-engine="echarts"
      data-series-count={String(option.series?.length ?? 0)}
    >
      {(option.series?.[0]?.data ?? []).map((datum) => (
        <span key={datum.name}>{datum.name}</span>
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
  { name: 'Global Core Equity', value: 7000, color_hex: '#3366cc' },
  { name: 'Satellites', value: 2000, color_hex: '#cc9933' },
  { name: 'Cash', value: 1000, color_hex: '#999999' },
]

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

  it('renders one native ECharts donut with no drilldown controls', () => {
    renderAllocation()

    const chart = screen.getByTestId('portfolio-allocation-echart')
    expect(chart).toHaveAttribute('data-chart-engine', 'echarts')
    expect(chart).toHaveAttribute('data-series-count', '1')
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
    expect(screen.queryByText(/select a sleeve/i)).not.toBeInTheDocument()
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
