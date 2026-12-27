/**
 * FAF's chat answers, read into pieces the page can show. FAF writes plain text with "- "
 * lists, **bold** and [links](https://...). Anything else stays as the text it is, so
 * nothing FAF writes can become part of the page's own code.
 */
export type Piece = { text: string; bold?: boolean; url?: string }
export type Block = { list: boolean; lines: Piece[][] }

const MARKS = /\*\*(.+?)\*\*|\[([^\]\n]+)\]\((https?:\/\/[^\s()]*(?:\([^\s()]*\)[^\s()]*)*)\)/g

function pieces(line: string, bold = false): Piece[] {
  const found: Piece[] = []
  const add = (text: string, url?: string) => {
    if (text) found.push({ text, ...(bold && { bold }), ...(url && { url }) })
  }
  let from = 0
  for (const match of line.matchAll(MARKS)) {
    add(line.slice(from, match.index))
    if (match[1] !== undefined) found.push(...pieces(match[1], true))
    else add(match[2].replaceAll('**', ''), match[3])
    from = match.index + match[0].length
  }
  add(line.slice(from))
  return found
}

export function replyBlocks(text: string): Block[] {
  const blocks: Block[] = []
  let gap = true
  for (const raw of text.split('\n')) {
    const line = raw.trim()
    if (!line) {
      gap = true
      continue
    }
    const item = /^(?:[-*•]|\d+[.)])\s+(.*)$/.exec(line)
    const list = item !== null
    const last = blocks.at(-1)
    // A blank line between two list items is only spacing.
    const goesOn = last && last.list === list && (list || !gap)
    const read = pieces(item ? item[1] : line.replace(/^#+\s*/, ''))
    if (goesOn) last.lines.push(read)
    else blocks.push({ list, lines: [read] })
    gap = false
  }
  return blocks
}

/** The same page, however its address is written. */
const samePage = (address: string) => {
  try {
    const url = new URL(address)
    for (const key of [...url.searchParams.keys()]) if (key.startsWith('utm_')) url.searchParams.delete(key)
    // `host` is in lower case already. The rest is not the same page in another case.
    return `${url.protocol}//${url.host.replace(/^www\./, '')}${url.pathname.replace(/\/$/, '')}${url.search}`
  } catch {
    return address
  }
}

/** Links in an answer to pages FAF never saw. It may have made them up. */
export function unseenLinks(text: string, seen: string[]): string[] {
  const known = new Set(seen.map(samePage))
  const links = replyBlocks(text).flatMap(block => block.lines.flat()).flatMap(piece => piece.url ?? [])
  return [...new Set(links)].filter(url => !known.has(samePage(url)))
}
