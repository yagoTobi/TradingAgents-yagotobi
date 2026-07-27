import { useState } from 'react'
import { Heading } from '@astryxdesign/core/Heading'
import { Section } from '@astryxdesign/core/Section'
import { TabList, Tab } from '@astryxdesign/core/TabList'
import { CoverageTab } from '../components/sven-carlin/CoverageTab'
import { StocksTab } from '../components/sven-carlin/StocksTab'
import { PortfoliosTab } from '../components/sven-carlin/PortfoliosTab'
import { TimelineTab } from '../components/sven-carlin/TimelineTab'
import { PhilosophyTab } from '../components/sven-carlin/PhilosophyTab'

const TABS = ['coverage', 'stocks', 'portfolios', 'timeline', 'philosophy'] as const
type TabId = (typeof TABS)[number]

const TAB_LABELS: Record<TabId, string> = {
  coverage: 'Coverage',
  stocks: 'Stocks',
  portfolios: 'Portfolios',
  timeline: 'Timeline',
  philosophy: 'Philosophy',
}

export default function SvenCarlinPage() {
  const [activeTab, setActiveTab] = useState<TabId>('coverage')
  // Track which tabs have ever been activated — lazy-mount on first activation
  const [activatedTabs, setActivatedTabs] = useState<Set<TabId>>(
    () => new Set<TabId>(['coverage']),
  )

  function handleTabChange(tab: string) {
    const t = tab as TabId
    setActiveTab(t)
    setActivatedTabs((prev) => {
      if (prev.has(t)) return prev
      const next = new Set(prev)
      next.add(t)
      return next
    })
  }

  return (
    <div className="flex flex-col h-full" data-testid="sven-carlin-page">
      {/* Page header */}
      <Section dividers={['bottom']} padding={4}>
        <Heading level={3}>Sven Carlin Research</Heading>
      </Section>

      {/* Tab strip */}
      <div className="px-6">
        <TabList
          value={activeTab}
          onChange={handleTabChange}
          hasDivider
          data-testid="sven-carlin-tabs"
        >
          {TABS.map((id) => (
            <Tab key={id} value={id} label={TAB_LABELS[id]} />
          ))}
        </TabList>
      </div>

      {/* Tab content — lazy-mounted, hidden when not active */}
      <div className="flex-1 overflow-auto px-6 py-4">
        {activatedTabs.has('coverage') && (
          <div className={activeTab !== 'coverage' ? 'hidden' : ''} data-testid="tab-coverage">
            <CoverageTab />
          </div>
        )}
        {activatedTabs.has('stocks') && (
          <div className={activeTab !== 'stocks' ? 'hidden' : ''} data-testid="tab-stocks">
            <StocksTab />
          </div>
        )}
        {activatedTabs.has('portfolios') && (
          <div
            className={activeTab !== 'portfolios' ? 'hidden' : ''}
            data-testid="tab-portfolios"
          >
            <PortfoliosTab />
          </div>
        )}
        {activatedTabs.has('timeline') && (
          <div
            className={activeTab !== 'timeline' ? 'hidden' : ''}
            data-testid="tab-timeline"
          >
            <TimelineTab />
          </div>
        )}
        {activatedTabs.has('philosophy') && (
          <div
            className={activeTab !== 'philosophy' ? 'hidden' : ''}
            data-testid="tab-philosophy"
          >
            <PhilosophyTab />
          </div>
        )}
      </div>
    </div>
  )
}
