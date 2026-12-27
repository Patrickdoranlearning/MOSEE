'use client'

import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { hasPreviousPage } from '@/lib/page-views'

/** An installed app has no browser back button. Falls back to `href` on a direct visit. */
export function BackLink({ href, className }: { href: string; className?: string }) {
  const router = useRouter()
  return (
    <Link
      href={href}
      className={className}
      onClick={event => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || !hasPreviousPage()) return
        event.preventDefault()
        router.back()
      }}
    >
      &larr; Back
    </Link>
  )
}
