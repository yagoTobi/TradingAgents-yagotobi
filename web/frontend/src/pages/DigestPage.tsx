import { BookOpen } from 'lucide-react'

export default function DigestPage() {
  return (
    <div className="flex flex-col items-center justify-center h-full text-center px-6" data-testid="digest-page">
      <div className="max-w-md">
        <div className="w-16 h-16 mx-auto mb-6 rounded-2xl bg-neutral-100 dark:bg-neutral-800 flex items-center justify-center">
          <BookOpen className="w-8 h-8 text-neutral-400" />
        </div>
        <h1 className="text-2xl font-semibold text-fg mb-2">
          Information &amp; Analyst Digest
        </h1>
        <p className="text-muted text-sm">
          Arriving in M3–M4. Curated market intelligence, analyst summaries, and signal digests — all in one feed.
        </p>
      </div>
    </div>
  )
}
