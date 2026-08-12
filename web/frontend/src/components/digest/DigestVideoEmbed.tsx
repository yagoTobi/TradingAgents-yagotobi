import { useState } from 'react'
import { Link } from '@astryxdesign/core/Link'
import type { VideoItem } from './digestTypes'

type Props = { video: Pick<VideoItem, 'video_id' | 'url' | 'title'> }

export function DigestVideoEmbed({ video }: Props) {
  const [playing, setPlaying] = useState(false)

  if (!video.video_id) {
    if (!video.url) return null
    return (
      <Link href={video.url} target="_blank" rel="noopener noreferrer" data-testid="video-embed">
        Watch on YouTube ↗
      </Link>
    )
  }

  if (playing) {
    return (
      <div className="aspect-video w-full rounded overflow-hidden" data-testid="video-embed">
        <iframe
          src={`https://www.youtube-nocookie.com/embed/${video.video_id}?autoplay=1`}
          title={video.title ?? video.video_id}
          className="w-full h-full"
          allowFullScreen
          allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
        />
      </div>
    )
  }

  return (
    <div
      className="relative aspect-video w-full rounded overflow-hidden"
      data-testid="video-embed"
    >
      <img
        src={`https://img.youtube.com/vi/${video.video_id}/hqdefault.jpg`}
        alt=""
        className="w-full h-full object-cover"
        loading="lazy"
      />
      <button
        type="button"
        className="absolute inset-0 w-full h-full flex items-center justify-center bg-black/30 hover:bg-black/40 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        onClick={() => setPlaying(true)}
        aria-label={`Play: ${video.title ?? video.video_id}`}
      >
        <div className="w-12 h-12 rounded-full bg-white/90 flex items-center justify-center">
          <svg
            className="w-5 h-5 text-neutral-900 ml-0.5"
            viewBox="0 0 24 24"
            fill="currentColor"
            aria-hidden="true"
          >
            <path d="M8 5v14l11-7z" />
          </svg>
        </div>
      </button>
    </div>
  )
}
