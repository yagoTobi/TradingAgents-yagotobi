import { useState } from 'react'
import { Heading } from '@astryxdesign/core/Heading'
import { Section } from '@astryxdesign/core/Section'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { SvenCarlinCoverage } from '../components/sven-carlin/SvenCarlinCoverage'
import { SvenCarlinPhilosophy } from '../components/sven-carlin/SvenCarlinPhilosophy'
import { SvenCarlinPortfolios } from '../components/sven-carlin/SvenCarlinPortfolios'
import { SvenCarlinStocks } from '../components/sven-carlin/SvenCarlinStocks'
import { SvenCarlinTimeline } from '../components/sven-carlin/SvenCarlinTimeline'
import { PageContainer } from '../components/layout/PageContainer'

type TabId = 'coverage' | 'stocks' | 'portfolios' | 'timeline' | 'philosophy'

const TABS: { id: TabId; label: string }[] = [
  { id: 'coverage', label: 'Coverage' },
  { id: 'stocks', label: 'Stocks' },
  { id: 'portfolios', label: 'Portfolios' },
  { id: 'timeline', label: 'Timeline' },
  { id: 'philosophy', label: 'Philosophy' },
]

export default function SvenCarlinPage() {
  const [activeTab, setActiveTab] = useState<TabId>('coverage')

  return (
    <div className="flex flex-col h-full" data-testid="sven-carlin-page">
      <Section dividers={['bottom']} padding={4}>
        <div className="flex flex-col gap-2">
          <Heading level={3}>Sven Carlin Research</Heading>
          <TabList
            value={activeTab}
            onChange={(v) => setActiveTab(v as TabId)}
            hasDivider={false}
          >
            {TABS.map((tab) => (
              <Tab key={tab.id} value={tab.id} label={tab.label} />
            ))}
          </TabList>
        </div>
      </Section>
      <div className="flex-1 overflow-auto px-6 py-4">
        <PageContainer>
          {activeTab === 'coverage' && <SvenCarlinCoverage />}
          {activeTab === 'stocks' && <SvenCarlinStocks />}
          {activeTab === 'portfolios' && <SvenCarlinPortfolios />}
          {activeTab === 'timeline' && <SvenCarlinTimeline />}
          {activeTab === 'philosophy' && <SvenCarlinPhilosophy />}
        </PageContainer>
      </div>
    </div>
  )
}
