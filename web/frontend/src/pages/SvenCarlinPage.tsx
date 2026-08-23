import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { Heading } from '@astryxdesign/core/Heading'
import { Section } from '@astryxdesign/core/Section'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { SvenCarlinResearch } from '../components/sven-carlin/SvenCarlinCoverage'
import { SvenCarlinPhilosophy } from '../components/sven-carlin/SvenCarlinPhilosophy'
import { SvenCarlinPortfolios } from '../components/sven-carlin/SvenCarlinPortfolios'
import { SvenCarlinTimeline } from '../components/sven-carlin/SvenCarlinTimeline'

type TabId = 'research' | 'portfolios' | 'timeline' | 'philosophy'

const TABS: { id: TabId; label: string }[] = [
  { id: 'research', label: 'Research' },
  { id: 'portfolios', label: 'Portfolios' },
  { id: 'timeline', label: 'Timeline' },
  { id: 'philosophy', label: 'Philosophy' },
]

function activeTabFromPath(pathname: string): TabId {
  const section = pathname.split('/')[2]
  return TABS.some((tab) => tab.id === section)
    ? section as TabId
    : 'research'
}

export default function SvenCarlinPage() {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const activeTab = activeTabFromPath(pathname)

  return (
    <div className="flex min-h-full flex-col" data-testid="sven-carlin-page">
      <Section dividers={['bottom']} padding={4}>
        <div className="flex flex-col gap-2">
          <Heading level={3}>Sven Carlin Research</Heading>
          <TabList
            value={activeTab}
            onChange={(value) => navigate(`/sven-carlin/${value}`)}
            hasDivider={false}
          >
            {TABS.map((tab) => (
              <Tab key={tab.id} value={tab.id} label={tab.label} />
            ))}
          </TabList>
        </div>
      </Section>
      <div
        className="w-full flex-1 px-6 py-4"
        data-testid="sven-carlin-content"
      >
        <Routes>
          <Route index element={<Navigate to="/sven-carlin/research" replace />} />
          <Route path="research" element={<SvenCarlinResearch />} />
          <Route path="research/:stockKey" element={<SvenCarlinResearch />} />
          <Route path="portfolios" element={<SvenCarlinPortfolios />} />
          <Route path="portfolios/:portfolioId" element={<SvenCarlinPortfolios />} />
          <Route path="timeline" element={<SvenCarlinTimeline />} />
          <Route path="philosophy" element={<SvenCarlinPhilosophy />} />
          <Route path="*" element={<Navigate to="/sven-carlin/research" replace />} />
        </Routes>
      </div>
    </div>
  )
}
