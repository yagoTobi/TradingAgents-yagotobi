import { render } from '@testing-library/react'
import MarkdownRenderer from '../MarkdownRenderer'

const markdownWithTableAndPython = [
  '| Analyst | Verdict |',
  '| --- | --- |',
  '| Bull | Buy |',
  '',
  '```python',
  'def score(value):',
  '    return value + 1',
  '```',
].join('\n')

describe('MarkdownRenderer', () => {
  it('renders GFM tables, syntax-highlighted code, and the prose wrapper', () => {
    const { container } = render(<MarkdownRenderer content={markdownWithTableAndPython} />)
    const table = container.querySelector('table')

    expect(table).toBeInTheDocument()
    expect(container.querySelector('th')).toBeInTheDocument()
    expect(container.querySelector('[class*="hljs"]')).toBeInTheDocument()
    expect(table?.closest('.prose')).toBeInTheDocument()
  })
})
