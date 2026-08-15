import { useCallback, useEffect, useRef, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { Icon } from '@astryxdesign/core/Icon'
import { Section } from '@astryxdesign/core/Section'
import { Spinner } from '@astryxdesign/core/Spinner'
import { HStack, StackItem, VStack } from '@astryxdesign/core/Stack'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { Text } from '@astryxdesign/core/Text'
import { ApiError, requestJson } from '../api/client'
import { pollUntil } from '../api/polling'
import {
  SuperinvestorView,
  type SuperinvestorViewName,
} from '../components/superinvestors/SuperinvestorViews'
import type {
  DigestRefreshCreatedResponse,
  DigestRefreshStatusResponse,
  LocalOnlyUnavailable,
  SuperinvestorOverviewResponse,
} from '../generated/digest'

const POLL_INTERVAL_MS = 2000
const POLL_TIMEOUT_MS = 10 * 60 * 1000

function isUnavailable(value: object): value is LocalOnlyUnavailable {
  return 'available' in value && value.available === false
}

export default function SuperinvestorPage() {
  const [view, setView] = useState<SuperinvestorViewName>('overview')
  const [data, setData] = useState<SuperinvestorOverviewResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [localOnly, setLocalOnly] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [pulling, setPulling] = useState(false)
  const [pullResult, setPullResult] = useState<DigestRefreshStatusResponse | null>(null)
  const [pullError, setPullError] = useState<string | null>(null)
  const controllerRef = useRef<AbortController | null>(null)

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoadError(null)
    try {
      const response = await requestJson<SuperinvestorOverviewResponse | LocalOnlyUnavailable>(
        '/api/superinvestors/overview',
        { signal },
      )
      if (isUnavailable(response)) {
        setLocalOnly(true)
        return
      }
      setData(response)
    } catch (error) {
      if (error instanceof Error && error.name === 'AbortError') return
      setLoadError(error instanceof Error ? error.message : 'Superinvestor data could not be loaded')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    return () => {
      controller.abort()
      controllerRef.current?.abort()
    }
  }, [load])

  async function handleRefresh() {
    if (pulling) return
    setPulling(true)
    setPullError(null)
    setPullResult(null)
    const controller = new AbortController()
    controllerRef.current?.abort()
    controllerRef.current = controller
    try {
      const created = await requestJson<DigestRefreshCreatedResponse | LocalOnlyUnavailable>(
        '/api/superinvestors/refresh',
        { method: 'POST', signal: controller.signal },
      )
      if (isUnavailable(created)) {
        setPullError('Superinvestor refresh is local-only')
        return
      }
      const result = await pollUntil({
        load: (signal) => requestJson<DigestRefreshStatusResponse>(
          `/api/digest/refresh/${encodeURIComponent(created.job_id)}`,
          { signal },
        ),
        isTerminal: (value) => value.status === 'done' || value.status === 'error',
        intervalMs: POLL_INTERVAL_MS,
        timeoutMs: POLL_TIMEOUT_MS,
        signal: controller.signal,
      })
      setPullResult(result)
      if (result.status === 'done') await load(controller.signal)
      else setPullError('The Superinvestor refresh could not complete')
    } catch (error) {
      if (error instanceof Error && error.name === 'AbortError') return
      setPullError(
        error instanceof ApiError && error.status === 409
          ? 'A Superinvestor refresh is already running'
          : error instanceof Error ? error.message : 'Refresh failed',
      )
    } finally {
      if (controllerRef.current === controller) controllerRef.current = null
      setPulling(false)
    }
  }

  if (!loading && localOnly) {
    return <EmptyState title="Superinvestor Signals is available in local mode." />
  }

  return (
    <VStack height="100%" gap={0} data-testid="superinvestor-page">
      <Section dividers={['bottom']} padding={4}>
        <HStack hAlign="between" vAlign="center" gap={4} wrap="wrap">
          <VStack gap={0.5}>
            <Heading level={3}>Superinvestor Signals</Heading>
            <Text type="supporting" color="secondary">
              Recent buying disclosed by tracked professional investors, with SEC checks where available
            </Text>
          </VStack>
          <Button
            label="Refresh Superinvestor sources"
            variant="ghost"
            icon={<Icon icon={RefreshCw} size="sm" />}
            isDisabled={pulling}
            isLoading={pulling}
            onClick={handleRefresh}
            data-testid="superinvestor-refresh"
          >
            {pulling ? 'Refreshing' : 'Refresh'}
          </Button>
        </HStack>
      </Section>

      <Section padding={0}>
        <TabList value={view} onChange={(value) => setView(value as SuperinvestorViewName)} size="sm" hasDivider>
          <Tab value="overview" label="Overview" />
          <Tab value="opportunities" label="Opportunities" />
          <Tab value="portfolio" label="My Portfolio" />
          <Tab value="activity" label="Activity" />
          <Tab value="managers" label="Managers" />
        </TabList>
      </Section>

      <StackItem size="fill" isScrollable>
        <Section width="100%" padding={4} data-testid="superinvestor-content">
          <VStack gap={4}>
            {loadError && (
              <Banner
                status="error"
                title="Superinvestor data could not be loaded"
                description={loadError}
                container="section"
              />
            )}
            {pullError && <Banner status="error" title={pullError} container="section" />}
            {pullResult?.status === 'done' && (
              <Banner
                status="success"
                title="Superinvestor sources refreshed"
                description="Dataroma RSS and configured SEC 13F managers were checked independently of YouTube."
                container="section"
              />
            )}
            {data && (
              <Banner
                status="info"
                title="Quarterly filing context"
                description={data.lag_note}
                container="section"
              />
            )}
            {loading ? (
              <HStack gap={2} vAlign="center">
                <Spinner />
                <Text color="secondary">Loading Superinvestor signals</Text>
              </HStack>
            ) : data ? (
              <SuperinvestorView view={view} data={data} />
            ) : null}
          </VStack>
        </Section>
      </StackItem>
    </VStack>
  )
}
