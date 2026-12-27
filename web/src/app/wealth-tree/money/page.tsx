import type { Metadata } from 'next'
import { MyMoneyPage } from './MyMoneyPage'

export const metadata: Metadata = { title: 'My Money' }

export default function Page() {
  return <MyMoneyPage />
}
