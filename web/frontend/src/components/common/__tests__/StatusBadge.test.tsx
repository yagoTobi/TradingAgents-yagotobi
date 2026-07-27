import { render } from '@testing-library/react'
import StatusBadge from '../StatusBadge'

describe('StatusBadge', () => {
  it('renders role="status" with aria-label="pending" for pending', () => {
    const { container } = render(<StatusBadge status="pending" />)
    const el = container.querySelector('[role="status"]')
    expect(el).toBeInTheDocument()
    expect(el).toHaveAttribute('aria-label', 'pending')
  })

  it('renders role="status" with aria-label="in_progress" for in_progress', () => {
    const { container } = render(<StatusBadge status="in_progress" />)
    const el = container.querySelector('[role="status"]')
    expect(el).toBeInTheDocument()
    expect(el).toHaveAttribute('aria-label', 'in_progress')
  })

  it('renders role="status" with aria-label="completed" for completed', () => {
    const { container } = render(<StatusBadge status="completed" />)
    const el = container.querySelector('[role="status"]')
    expect(el).toBeInTheDocument()
    expect(el).toHaveAttribute('aria-label', 'completed')
  })

  it('renders role="status" with aria-label="error" for error', () => {
    const { container } = render(<StatusBadge status="error" />)
    const el = container.querySelector('[role="status"]')
    expect(el).toBeInTheDocument()
    expect(el).toHaveAttribute('aria-label', 'error')
  })

  it('all four status indicators are distinguishable by aria-label', () => {
    const statuses = ['pending', 'in_progress', 'completed', 'error'] as const
    const labels: string[] = []
    for (const status of statuses) {
      const { unmount, container } = render(<StatusBadge status={status} />)
      labels.push(container.querySelector('[role="status"]')?.getAttribute('aria-label') ?? '')
      unmount()
    }
    expect(new Set(labels).size).toBe(4)
  })

  it('respects prefers-reduced-motion: in_progress does not use animate-spin', () => {
    const { container } = render(<StatusBadge status="in_progress" />)
    expect(container.querySelector('.animate-spin')).not.toBeInTheDocument()
  })
})
