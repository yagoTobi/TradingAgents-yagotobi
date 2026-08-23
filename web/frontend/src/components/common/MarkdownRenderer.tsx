import ReactMarkdown from 'react-markdown'
import type { Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import 'highlight.js/styles/github-dark.css'

interface Props {
  content: string
  className?: string
  components?: Components
}

export default function MarkdownRenderer({
  content,
  className = '',
  components,
}: Props) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      rehypePlugins={[rehypeHighlight]}
      components={components}
      className={`prose prose-sm max-w-none${className ? ` ${className}` : ''}`}
    >
      {content}
    </ReactMarkdown>
  )
}
