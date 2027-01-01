import type { StockAnalysis } from '@/types/mosee'
import { money } from '@/lib/report/facts'
import { cheapNote, isFinancial, lastYearProfit, newestOf, priceToProfit, quickAnswers, wholeCompany } from '@/lib/quick-answers'
import { WhatIfCalculator } from './WhatIfCalculator'

const question = 'text-sm font-semibold text-gray-900'

/** The questions readers asked FAF most, answered from saved figures. */
export function QuickAnswersCard({ stock }: { stock: StockAnalysis }) {
  const metrics = stock.all_metrics ?? {}
  const { does, employees, answers } = quickAnswers(stock)
  const rows = priceToProfit(stock)
  const note = cheapNote(rows)
  const whole = wholeCompany(stock)
  const usual = [newestOf(metrics)?.profit_12m, lastYearProfit(metrics), metrics.normal_earnings]
    .find((profit): profit is number => typeof profit === 'number' && profit > 0) ?? null

  return (
    <section className="mb-6 rounded-xl border border-gray-100 bg-white p-4 shadow-sm sm:p-6">
      <h2 className="text-xl font-bold text-gray-900">Quick answers</h2>
      <div className="mt-4 grid grid-cols-1 gap-x-8 gap-y-6 lg:grid-cols-2">
        {does && (
          <div className="lg:col-span-2">
            <h3 className={question}>What does it do?</h3>
            <details className="group mt-1 text-sm text-gray-600">
              <summary className="cursor-pointer list-none [&::-webkit-details-marker]:hidden">
                <span className="line-clamp-3 group-open:line-clamp-none">{does}</span>
                <span className="inline-block py-1 font-medium text-blue-600 group-open:hidden">Read all</span>
              </summary>
            </details>
            {employees && <p className="mt-1 text-sm text-gray-600">{employees.toLocaleString('en-US')} employees.</p>}
          </div>
        )}
        {answers.map(answer => (
          <div key={answer.question}>
            <h3 className={question}>{answer.question}</h3>
            <ul className="mt-1 space-y-1 text-sm text-gray-600">
              {answer.lines.map(line => <li key={line}>{line}</li>)}
            </ul>
          </div>
        ))}
        {rows.length > 0 && (
          <div>
            <h3 className={question}>Is it as cheap as it looks?</h3>
            <table className="mt-1 w-full text-sm text-gray-600">
              <thead>
                <tr className="text-xs text-gray-500">
                  <th scope="col" className="py-1 text-left font-normal">Price compared with</th>
                  <th scope="col" className="py-1 text-right font-normal">Profit</th>
                  <th scope="col" className="py-1 text-right font-normal">Price to earnings</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(row => (
                  <tr key={row.name} className="border-t border-gray-100">
                    <th scope="row" className="py-1.5 pr-2 text-left font-normal">{row.name}</th>
                    <td className="py-1.5 text-right tabular-nums">{money(row.profit)}</td>
                    <td className="py-1.5 text-right font-medium tabular-nums text-gray-900">{row.times === null ? 'None' : row.times.toFixed(1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {note && <p className="mt-2 text-sm text-amber-800">{note}</p>}
          </div>
        )}
        {whole && stock.current_price && !isFinancial(stock) && (
          <WhatIfCalculator cap={whole.price} price={stock.current_price} profit={usual} />
        )}
      </div>
      <p className="mt-5 text-xs text-gray-500">
        The newest results and the description come from Yahoo, and the description can be out of date. They do not change the rating or the value.
        Anything after the results date, such as a takeover, a buyback or a profit warning, is not in here.
      </p>
    </section>
  )
}
