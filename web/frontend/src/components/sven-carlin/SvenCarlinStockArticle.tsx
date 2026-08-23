import { Children, type ReactNode } from 'react'
import type { Components } from 'react-markdown'
import { BookOpen } from 'lucide-react'
import { Heading } from '@astryxdesign/core/Heading'
import { Text } from '@astryxdesign/core/Text'
import MarkdownRenderer from '../common/MarkdownRenderer'

interface ResearchSection {
  id: string
  label: string
}

function slugify(value: string): string {
  return value
    .toLowerCase()
    .replace(/['’]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
}

function headingText(children: ReactNode): string {
  return Children.toArray(children).join('').trim()
}

export function extractResearchSections(content: string): ResearchSection[] {
  return Array.from(content.matchAll(/^##\s+(.+)$/gm), (match) => ({
    label: match[1].trim(),
    id: slugify(match[1].trim()),
  }))
}

export function SvenCarlinStockArticle({ content }: { content: string }) {
  const sections = extractResearchSections(content)
  const components: Components = {
    h2: ({ children }) => {
      const label = headingText(children)
      return (
        <h2
          id={slugify(label)}
          className="scroll-mt-24 border-t border-border pt-8 text-2xl font-semibold text-fg first:border-t-0 first:pt-0"
        >
          {children}
        </h2>
      )
    },
    blockquote: ({ children }) => (
      <blockquote className="rounded-r-lg border-l-4 border-accent bg-accent/10 px-5 py-3 text-fg not-italic">
        {children}
      </blockquote>
    ),
  }

  return (
    <section className="border-t border-border pt-8" data-testid="stock-research-note">
      <header className="mb-6 flex items-start gap-3">
        <BookOpen className="mt-1 h-5 w-5 shrink-0 text-accent" aria-hidden="true" />
        <span>
          <Heading level={4}>Full research note</Heading>
          <Text type="supporting" color="secondary" as="p">
            Source-grounded long-form analysis. Use the section guide to move through the case.
          </Text>
        </span>
      </header>

      <div className="grid gap-10 xl:grid-cols-[minmax(0,1fr)_15rem]">
        <article className="max-w-3xl" data-testid="stock-research-article">
          <MarkdownRenderer
            content={content}
            components={components}
            className="prose-base prose-p:leading-7 prose-li:leading-7 prose-headings:tracking-tight"
          />
        </article>

        {sections.length > 0 && (
          <aside className="hidden xl:block">
            <nav
              aria-label="Research note sections"
              className="sticky top-6 rounded-xl border border-border bg-surface p-4"
              data-testid="stock-research-outline"
            >
              <Text type="label" weight="semibold" display="block">In this note</Text>
              <ol className="mt-3 space-y-1 border-l border-border">
                {sections.map((section, index) => (
                  <li key={section.id}>
                    <a
                      href={`#${section.id}`}
                      className="flex gap-2 border-l-2 border-transparent py-1.5 pl-3 text-sm text-muted transition-colors hover:border-accent hover:text-fg"
                    >
                      <span className="tabular-nums text-xs text-muted">
                        {String(index + 1).padStart(2, '0')}
                      </span>
                      <span>{section.label}</span>
                    </a>
                  </li>
                ))}
              </ol>
            </nav>
          </aside>
        )}
      </div>
    </section>
  )
}
