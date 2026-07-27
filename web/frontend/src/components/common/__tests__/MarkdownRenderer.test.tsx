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

const markdownWithFullGfmFixture = [
  '| Analyst | Verdict |',
  '| --- | --- |',
  '| Bull | Buy |',
  '',
  '- [x] Reviewed table output',
  '- [ ] Verify renderer fallback',
  '',
  '~~obsolete thesis~~',
  '',
  'Visit https://example.com/reports for source material.',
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

  it('preserves the full GFM fixture required by task 21', () => {
    const { container } = render(<MarkdownRenderer content={markdownWithFullGfmFixture} />)
    const table = container.querySelector('table')

    expect(table).toBeInTheDocument()
    expect(container.querySelector('input[type="checkbox"]')).toBeInTheDocument()
    expect(container.querySelector('del')).toBeInTheDocument()
    expect(container.querySelector('a[href="https://example.com/reports"]')).toBeInTheDocument()
    expect(container.querySelector('[class*="hljs"]')).toBeInTheDocument()
    expect(table?.closest('.prose')).toBeInTheDocument()
  })
})
