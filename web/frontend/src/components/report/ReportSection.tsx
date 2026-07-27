import { Section } from '@astryxdesign/core/Section'
import type { ReportSection as ReportSectionType } from '../../types'
import MarkdownRenderer from '../common/MarkdownRenderer'

interface Props {
  section: ReportSectionType
}

export default function ReportSection({ section }: Props) {
  return (
    <Section padding={4} variant="transparent" height="100%" className="overflow-y-auto">
      <MarkdownRenderer content={section.content} />
    </Section>
  )
}
