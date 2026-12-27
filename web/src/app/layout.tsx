import type { Metadata, Viewport } from 'next'
import { Inter } from 'next/font/google'
import { CommandPalette } from '@/components/CommandPalette'
import { FafWindow } from '@/components/faf/FafWindow'
import { MyPicksSync } from '@/components/MyPicksSync'
import { OfflinePage } from '@/components/OfflinePage'
import { SessionWrapper } from '@/components/SessionWrapper'
import { SiteNav } from '@/components/SiteNav'
import './globals.css'

const inter = Inter({ subsets: ['latin'] })

export const metadata: Metadata = {
  title: 'MOSEE - Stock Investment Intelligence',
  description: 'Margin of Safety & Earnings to Equity Analyzer - Weekly stock picks powered by investment book wisdom',
  applicationName: 'MOSEE',
  appleWebApp: { capable: true, title: 'MOSEE', statusBarStyle: 'default' },
  // Phones otherwise turn long figures into telephone links.
  formatDetection: { telephone: false },
}

export const viewport: Viewport = {
  themeColor: '#ffffff',
  viewportFit: 'cover',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en">
      <body className={`${inter.className} bg-gray-50 min-h-screen pb-[calc(4rem+env(safe-area-inset-bottom))] xl:pb-0`}>
        <SessionWrapper>
          <SiteNav />
          <OfflinePage />
          <MyPicksSync />

          {/* Command Palette (Cmd+K search) */}
          <CommandPalette />

          <FafWindow />

          {/* Main Content */}
          <main>{children}</main>

          {/* Footer */}
          <footer className="bg-white border-t border-gray-200 mt-auto">
            <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
              <div className="text-center text-gray-500 text-sm">
                <p>MOSEE - Margin of Safety & Earnings to Equity Analyzer</p>
                <p className="mt-1">
                  Investment Intelligence from Graham, Buffett, Lynch, Fisher & Greenblatt
                </p>
                <p className="mt-4 text-xs text-gray-400">
                  Disclaimer: This tool is for educational purposes only. Always do your own research before making investment decisions.
                </p>
              </div>
            </div>
          </footer>
        </SessionWrapper>
      </body>
    </html>
  )
}
