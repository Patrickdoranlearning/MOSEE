/** Page layout for the PDF report: one cursor that flows down the page, and the shared styles. */

import { readFileSync } from 'node:fs'
import path from 'node:path'
import { jsPDF } from 'jspdf'
import autoTable, { type CellHookData, type UserOptions } from 'jspdf-autotable'
import { printable, type Result } from './facts.ts'

export type Colour = [number, number, number]

export const INK: Colour = [25, 25, 25]
export const GREY: Colour = [102, 102, 102]
export const LINE: Colour = [218, 222, 228]
export const WASH: Colour = [245, 247, 250]
export const NAVY: Colour = [26, 58, 92]
export const GOOD: Colour = [0, 108, 16]
export const BAD: Colour = [185, 28, 28]
export const WARN: Colour = [146, 84, 0]
const LINK: Colour = [29, 78, 216]
/** Chart series, in fixed order. */
export const SERIES: Colour[] = [[37, 125, 224], [244, 114, 48], [0, 184, 148]]

const RESULT: Record<Result, { word: string; colour: Colour }> = {
  pass: { word: 'Pass', colour: GOOD }, fail: { word: 'Fail', colour: BAD }, unknown: { word: 'Not known', colour: WARN },
}

const TOP = 22
const BOTTOM = 16

/**
 * The report carries its own font. With the PDF's built-in one, Apple's Preview draws the next
 * letter on top of "€", and names with letters such as "ł" cannot be written at all.
 */
const FONT = 'LiberationSans'
const readFont = (file: string) => readFileSync(path.join(process.cwd(), 'fonts', file)).toString('base64')
let fontFiles: { regular: string; bold: string } | null = null

function addFonts(pdf: jsPDF) {
  fontFiles ??= { regular: readFont('LiberationSans-Regular.ttf'), bold: readFont('LiberationSans-Bold.ttf') }
  for (const [style, data] of [['normal', fontFiles.regular], ['bold', fontFiles.bold]]) {
    pdf.addFileToVFS(`${FONT}-${style}.ttf`, data)
    pdf.addFont(`${FONT}-${style}.ttf`, FONT, style)
  }
}

export class Page {
  readonly pdf = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4', compress: true, putOnlyUsedFonts: true })
  constructor() { addFonts(this.pdf) }

  readonly left = 15
  readonly width = 180
  y = 16

  get bottom() { return this.pdf.internal.pageSize.getHeight() - BOTTOM }

  /** Start a new page unless `height` still fits on this one. */
  need(height: number) {
    if (this.y + height > this.bottom) this.newPage()
  }

  newPage() {
    this.pdf.addPage()
    this.y = TOP
  }

  font(size: number, colour: Colour = INK, style: 'normal' | 'bold' = 'normal') {
    this.pdf.setFont(FONT, style)
    this.pdf.setFontSize(size)
    this.pdf.setTextColor(...colour)
  }

  /** Text at a fixed place, in the font last set. */
  put(text: string, x: number, y: number, align: 'left' | 'center' | 'right' = 'left') {
    this.pdf.text(printable(text), x, y, { align })
  }

  wrap(text: string, width: number): string[] {
    return this.pdf.splitTextToSize(printable(text), width)
  }

  textWidth(text: string) { return this.pdf.getTextWidth(printable(text)) }

  /** Text cut to fit, with "…" where something was left out. */
  fit(text: string, width: number): string {
    if (this.textWidth(text) <= width) return text
    let cut = text
    while (cut && this.textWidth(`${cut}…`) > width) cut = cut.slice(0, -1)
    return `${cut.trimEnd()}…`
  }

  fill(colour: Colour) { this.pdf.setFillColor(...colour) }

  rule(x1: number, y1: number, x2: number, y2: number, colour: Colour = LINE, weight = 0.2) {
    this.pdf.setDrawColor(...colour)
    this.pdf.setLineWidth(weight)
    this.pdf.line(x1, y1, x2, y2)
  }

  /** A main heading. `keep` is the height of what follows that must stay with it. */
  title(text: string, keep = 45) {
    if (this.y > TOP) this.y += 4
    this.need(keep + 10)
    this.font(15, NAVY, 'bold')
    this.put(text, this.left, this.y + 4)
    this.rule(this.left, this.y + 7, this.left + this.width, this.y + 7, NAVY, 0.4)
    this.y += 13
  }

  heading(text: string, note = '', keep = 22) {
    const lines = note ? (this.font(8.5), this.wrap(note, this.width)) : []
    this.need(keep + 6 + lines.length * 3.8)
    this.font(10.5, INK, 'bold')
    this.put(text, this.left, this.y + 2)
    this.y += 4.5
    if (lines.length) {
      this.font(8.5, GREY)
      for (const line of lines) { this.pdf.text(line, this.left, this.y + 2); this.y += 3.8 }
    }
    this.y += 1.5
  }

  paragraph(text: string, { size = 9, colour = INK, after = 3, bold = false }: { size?: number; colour?: Colour; after?: number; bold?: boolean } = {}) {
    const style = bold ? 'bold' : 'normal'
    this.font(size, colour, style)
    const step = size * 0.44
    for (const line of this.wrap(text, this.width)) {
      this.need(step)
      this.font(size, colour, style)
      this.pdf.text(line, this.left, this.y + 2)
      this.y += step
    }
    this.y += after
  }

  /** One line that opens a web page when it is tapped. */
  link(text: string, url: string) {
    this.need(4)
    this.font(8, LINK)
    const line = this.fit(text, this.width)
    this.put(line, this.left, this.y + 2)
    this.pdf.link(this.left, this.y - 0.8, this.textWidth(line), 3.6, { url })
    this.y += 3.6
  }

  /** Bulleted notes in one column. Returns the height used, so two can sit side by side. */
  bullets(notes: string[], x: number, y: number, width: number, colour: Colour, draw = true): number {
    this.font(8.8)
    let used = 0
    for (const note of notes) {
      const lines = this.wrap(note, width - 4)
      if (draw) {
        this.fill(colour)
        this.pdf.circle(x + 1, y + used + 1, 0.7, 'F')
        this.pdf.text(lines, x + 4, y + used + 2, { lineHeightFactor: 1.2 })
      }
      used += lines.length * 3.75 + 1.3
    }
    return used
  }

  table(options: UserOptions & { size?: number; after?: number }) {
    const { size = 8.5, after = 6, ...rest } = options
    const clean = (rows: unknown) => Array.isArray(rows)
      ? rows.map(row => Array.isArray(row) ? row.map(cell => typeof cell === 'string' ? printable(cell) : cell) : row) : rows
    autoTable(this.pdf, {
      startY: this.y,
      margin: { left: this.left, right: this.left, top: TOP, bottom: BOTTOM },
      theme: 'plain',
      rowPageBreak: 'avoid',
      ...rest,
      head: clean(rest.head) as UserOptions['head'],
      body: clean(rest.body) as UserOptions['body'],
      styles: {
        font: FONT, fontSize: size, textColor: INK, valign: 'middle',
        cellPadding: { top: 1.35, bottom: 1.35, left: 1.5, right: 1.5 },
        lineColor: LINE, lineWidth: { bottom: 0.15 }, ...rest.styles,
      },
      headStyles: { textColor: GREY, fontStyle: 'bold', fontSize: size - 0.8, fillColor: WASH, ...rest.headStyles },
    })
    this.y = (this.pdf as jsPDF & { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + after
  }

  /** For a table column that holds results: the word, in its colour. */
  static result(result: Result) {
    return { content: RESULT[result].word, styles: { textColor: RESULT[result].colour, fontStyle: 'bold' as const } }
  }

  /** Every page but the first gets the name at the top; all get a number at the bottom. */
  finish(running: string, foot: string) {
    const pages = this.pdf.getNumberOfPages()
    const height = this.pdf.internal.pageSize.getHeight()
    for (let page = 1; page <= pages; page++) {
      this.pdf.setPage(page)
      if (page > 1) {
        this.font(8, GREY)
        this.put(this.fit(running, 130), this.left, 12)
        this.put('MOSEE stock report', this.left + this.width, 12, 'right')
        this.rule(this.left, 14.5, this.left + this.width, 14.5)
      }
      this.font(7.5, GREY)
      this.put(foot, this.left, height - 8)
      this.put(`Page ${page} of ${pages}`, this.left + this.width, height - 8, 'right')
    }
  }
}

export type { CellHookData }
