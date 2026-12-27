export default function AboutPage() {
  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
      <h1 className="text-4xl font-bold text-gray-900 mb-8">About MOSEE</h1>
      
      {/* Introduction */}
      <section className="mb-12">
        <p className="text-lg text-gray-600 leading-relaxed">
          MOSEE (Margin of Safety & Earnings to Equity) is a stock analysis tool that combines 
          timeless investment wisdom from the greatest investors with modern data analysis. 
          Our goal is to help individual investors make more informed decisions by providing 
          comprehensive, multi-perspective analysis of stocks.
        </p>
      </section>
      
      {/* Investment Philosophy */}
      <section className="mb-12">
        <h2 className="text-2xl font-bold text-gray-900 mb-4">Investment Philosophy</h2>
        <div className="bg-blue-50 rounded-xl p-6 mb-6">
          <p className="text-blue-900 italic text-lg">
            &ldquo;Price is what you pay. Value is what you get.&rdquo;
          </p>
          <p className="text-blue-700 text-sm mt-2">— Warren Buffett</p>
        </div>
        <p className="text-gray-600 leading-relaxed">
          MOSEE is built on the principle that successful investing requires understanding 
          the intrinsic value of a business, not just following market trends. We believe 
          in margin of safety — buying at prices that provide a cushion against errors in 
          analysis or unforeseen events.
        </p>
      </section>
      
      {/* The score */}
      <section className="mb-12">
        <h2 className="text-2xl font-bold text-gray-900 mb-4">The MOSEE Score</h2>
        <p className="text-gray-600 leading-relaxed mb-4">
          One number for how much you get for each €1 you pay.
        </p>
        <ul className="space-y-1 text-gray-600 mb-4">
          <li><strong className="text-gray-900">0</strong> is the most overvalued</li>
          <li><strong className="text-gray-900">1</strong> is priced correctly</li>
          <li><strong className="text-gray-900">2</strong> is €2 for every €1 you pay</li>
          <li><strong className="text-gray-900">10</strong> is €10 for every €1 you pay</li>
        </ul>
        <p className="text-gray-600 leading-relaxed mb-4">
          It joins two halves, each set so that 1 is fair. <strong>Margin of safety</strong> is what the
          company is worth divided by what it costs. <strong>Earnings to equity</strong> is what it earns
          for each €1 you pay, against a fair 6.7c (a price of 15 times earnings). The score is the square
          root of the two multiplied together, so half the price means double the score.
        </p>
        <p className="text-gray-600 leading-relaxed">
          Companies that lose money on average, insurers, and stocks with too little data get no score.
          Check the quality grade too: a high score on a weak company is often a trap.
        </p>
      </section>

      {/* The Masters */}
      <section className="mb-12">
        <h2 className="text-2xl font-bold text-gray-900 mb-6">The Investment Masters</h2>
        
        <div className="grid gap-6">
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <h3 className="text-lg font-bold text-gray-900 mb-2">Benjamin Graham</h3>
            <p className="text-gray-600 text-sm mb-3">
              The father of value investing. Graham taught us to view stocks as ownership 
              in real businesses, not just ticker symbols. His emphasis on margin of safety 
              remains the cornerstone of intelligent investing.
            </p>
            <div className="text-xs text-gray-500">
              Key metrics: Graham Number, Defensive Criteria Score, P/E & P/B ratios
            </div>
          </div>
          
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <h3 className="text-lg font-bold text-gray-900 mb-2">Warren Buffett</h3>
            <p className="text-gray-600 text-sm mb-3">
              Graham&apos;s most famous student evolved value investing to focus on quality businesses 
              with durable competitive advantages. Buffett looks for companies that can compound 
              earnings for decades.
            </p>
            <div className="text-xs text-gray-500">
              Key metrics: ROE, ROIC, Owner Earnings, Economic Moat indicators
            </div>
          </div>
          
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <h3 className="text-lg font-bold text-gray-900 mb-2">Peter Lynch</h3>
            <p className="text-gray-600 text-sm mb-3">
              The legendary Fidelity fund manager who achieved 29% annual returns. Lynch 
              categorized stocks into types and emphasized buying what you know. His PEG 
              ratio balances growth against valuation.
            </p>
            <div className="text-xs text-gray-500">
              Key metrics: PEG Ratio, Earnings Growth, Stock Category (Stalwart, Fast Grower, etc.)
            </div>
          </div>
          
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <h3 className="text-lg font-bold text-gray-900 mb-2">Philip Fisher</h3>
            <p className="text-gray-600 text-sm mb-3">
              Pioneer of growth investing. Fisher looked for companies with outstanding management, 
              sustainable competitive advantages, and the ability to grow sales and margins over 
              long periods.
            </p>
            <div className="text-xs text-gray-500">
              Key metrics: Sales CAGR, Margin Trends, R&D investment, Management quality
            </div>
          </div>
          
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <h3 className="text-lg font-bold text-gray-900 mb-2">Joel Greenblatt</h3>
            <p className="text-gray-600 text-sm mb-3">
              Creator of the Magic Formula, which ranks companies by earnings yield and 
              return on capital. This systematic approach identifies quality companies 
              trading at attractive prices.
            </p>
            <div className="text-xs text-gray-500">
              Key metrics: Earnings Yield, Return on Capital, Magic Formula Rank
            </div>
          </div>
        </div>
      </section>
      
      {/* Key Concepts */}
      <section className="mb-12">
        <h2 className="text-2xl font-bold text-gray-900 mb-6">Key Concepts</h2>
        
        <div className="space-y-6">
          <div>
            <h3 className="text-lg font-bold text-gray-900 mb-2">Margin of Safety</h3>
            <p className="text-gray-600">
              The difference between a stock&apos;s market price and its estimated intrinsic value. 
              The buy price is half the middle value: pay at most 50c for each €1 a company is worth.
              It is never more than 1.5 times the cautious value.
              A buy also needs quality grade C or better, enough earnings for the price, and a pass
              on every debt, cash and accounts check.
              This protects against both analytical errors and unexpected business challenges.
            </p>
          </div>
          
          <div>
            <h3 className="text-lg font-bold text-gray-900 mb-2">Range-Based Valuation</h3>
            <p className="text-gray-600">
              Rather than providing a single &ldquo;fair value,&rdquo; MOSEE calculates conservative, 
              base, and optimistic valuations. This acknowledges the uncertainty inherent in 
              any valuation exercise and helps you understand the range of possible outcomes.
            </p>
          </div>
          
          <div>
            <h3 className="text-lg font-bold text-gray-900 mb-2">Quality Score</h3>
            <p className="text-gray-600">
              A composite score that evaluates business quality across multiple dimensions: 
              profitability, financial strength, growth, and capital allocation. Higher quality 
              businesses deserve higher valuations and narrower valuation ranges.
            </p>
          </div>
          
          <div>
            <h3 className="text-lg font-bold text-gray-900 mb-2">Multi-Lens Analysis</h3>
            <p className="text-gray-600">
              Every stock is analyzed through the lens of multiple investment philosophies. 
              This helps you understand how different investing approaches would view the 
              same company, revealing both opportunities and risks you might otherwise miss.
            </p>
          </div>
        </div>
      </section>
      
      {/* Verdicts */}
      <section className="mb-12">
        <h2 className="text-2xl font-bold text-gray-900 mb-2">Understanding Verdicts</h2>
        <p className="mb-6 text-sm text-gray-600">
          These are today&apos;s rules. A stock keeps its earlier rating until it is next refreshed.
        </p>
        
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-gray-200">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Verdict</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Meaning</th>
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-200">
              <tr>
                <td className="px-4 py-3">
                  <span className="px-2 py-1 bg-green-600 text-white rounded text-xs font-medium">STRONG BUY</span>
                </td>
                <td className="px-4 py-3 text-sm text-gray-600">
                  Quality score 65 or more, at 35c or less for each €1 of middle value
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3">
                  <span className="px-2 py-1 bg-green-500 text-white rounded text-xs font-medium">BUY</span>
                </td>
                <td className="px-4 py-3 text-sm text-gray-600">
                  Quality score 65 or more at over 35c and up to 50c, or score 60 to 64 at 35c or less
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3">
                  <span className="px-2 py-1 bg-blue-500 text-white rounded text-xs font-medium">ACCUMULATE</span>
                </td>
                <td className="px-4 py-3 text-sm text-gray-600">
                  Quality score 60 to 64, at over 35c and up to 50c for each €1 of middle value
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3">
                  <span className="px-2 py-1 bg-yellow-500 text-white rounded text-xs font-medium">HOLD</span>
                </td>
                <td className="px-4 py-3 text-sm text-gray-600">
                  Not cheap enough to buy, or held back by a check, and no reason to sell
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3">
                  <span className="px-2 py-1 bg-blue-400 text-white rounded text-xs font-medium">WATCHLIST</span>
                </td>
                <td className="px-4 py-3 text-sm text-gray-600">
                  A good company to wait for, or a cheap one held back by a check
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3">
                  <span className="px-2 py-1 bg-orange-500 text-white rounded text-xs font-medium">REDUCE</span>
                </td>
                <td className="px-4 py-3 text-sm text-gray-600">
                  Quality score 65 or more and priced over 1.5 times the middle value. Also any company that fails a debt or cash check and costs more than its middle value, or that loses money and costs more than its cautious value
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3">
                  <span className="px-2 py-1 bg-red-500 text-white rounded text-xs font-medium">SELL</span>
                </td>
                <td className="px-4 py-3 text-sm text-gray-600">
                  Quality score under 65 and priced over 1.5 times the middle value. Also one that loses money, priced over 1.5 times its cautious value
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3">
                  <span className="px-2 py-1 bg-red-700 text-white rounded text-xs font-medium">AVOID</span>
                </td>
                <td className="px-4 py-3 text-sm text-gray-600">
                  Poor quality, excessive risk, or serious concerns
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
      
      {/* Disclaimer */}
      <section className="bg-yellow-50 rounded-xl p-6 border border-yellow-200">
        <h2 className="text-lg font-bold text-yellow-800 mb-2">Important Disclaimer</h2>
        <p className="text-yellow-700 text-sm leading-relaxed">
          MOSEE is a tool for educational and research purposes only. It is not financial advice 
          and should not be used as the sole basis for investment decisions. Past performance 
          does not guarantee future results. Stock investing involves risk, including the 
          potential loss of principal. Always do your own research and consider consulting 
          with a qualified financial advisor before making investment decisions.
        </p>
      </section>
    </div>
  )
}
