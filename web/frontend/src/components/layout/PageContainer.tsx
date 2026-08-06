import type { ReactNode } from 'react'

const MAX_WIDTH = 1100

interface PageContainerProps {
  children: ReactNode
  className?: string
}

export function PageContainer({ children, className }: PageContainerProps) {
  return (
    <div
      className={`w-full mx-auto${className ? ` ${className}` : ''}`}
      style={{ maxWidth: MAX_WIDTH }}
    >
      {children}
    </div>
  )
}
