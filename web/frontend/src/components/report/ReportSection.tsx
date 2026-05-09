import type { ReportSection as ReportSectionType } from '../../types'
import MarkdownRenderer from '../common/MarkdownRenderer'

interface Props {
  section: ReportSectionType
}

export default function ReportSection({ section }: Props) {
  return (
    <div className="h-full overflow-y-auto p-4">
      <MarkdownRenderer content={section.content} />
    </div>
  )
}
