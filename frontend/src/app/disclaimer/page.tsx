"use client";

import { PublicLayout } from "@/components/PublicLayout";
import { GlassCard, PageHeader } from "@/components/ui/GlassCard";
import { Warning } from "@phosphor-icons/react";

export default function DisclaimerPage() {
  return (
    <PublicLayout>
      <div className="container mx-auto px-4 py-16 max-w-4xl">
        <PageHeader
          title="Investment Disclaimer"
          subtitle="Last updated: February 1, 2026 · Effective: February 1, 2026"
        />

        {/* Prominent Risk Warning */}
        <div className="rounded-xl border-2 border-destructive/30 bg-destructive/5 p-6 mb-10">
          <div className="flex items-start gap-4">
            <Warning size={32} weight="fill" className="text-destructive shrink-0 mt-1" />
            <div>
              <h2 className="text-xl font-heading font-bold text-destructive mb-3">
                IMPORTANT RISK WARNING
              </h2>
              <p className="font-semibold mb-2">
                Investing in financial markets involves substantial risk of loss and is not suitable
                for every investor. You should carefully consider your investment objectives, level of
                experience, and risk appetite before using this platform.
              </p>
              <p className="text-muted-foreground">
                The possibility exists that you could sustain a loss of some or all of your
                investment. Therefore, you should not invest money that you cannot afford to lose.
              </p>
            </div>
          </div>
        </div>

        <GlassCard className="p-8" hoverGlow={false}>
          <div className="prose prose-neutral dark:prose-invert max-w-none">
          <section>
            <h2>1. Not a Registered Investment Advisor</h2>
            <p>
              Strategy Investor is <strong>not</strong> a registered investment adviser,
              broker-dealer, or financial planner with the U.S. Securities and Exchange Commission
              (SEC), the Financial Industry Regulatory Authority (FINRA), or any other federal,
              state, or international regulatory body.
            </p>
            <p>
              The platform does not provide personalized investment advice. All information,
              analysis, strategies, and AI-generated content are for{" "}
              <strong>educational and informational purposes only</strong> and should not be
              construed as professional financial advice.
            </p>
          </section>

          <section>
            <h2>2. No Guarantee of Results</h2>
            <p>
              Strategy Investor does not guarantee any specific outcome or profit. No representation
              is being made that any account will or is likely to achieve profits or losses similar
              to those discussed, shown, or modeled on the platform.
            </p>
            <ul>
              <li>
                <strong>Past performance is not indicative of future results.</strong> Historical
                returns, expected returns, and probability projections are provided for informational
                purposes and may not reflect actual future performance.
              </li>
              <li>
                Backtested strategies are hypothetical, have inherent limitations, and do not
                represent actual trading. Backtested results do not account for the impact of
                trading fees, slippage, liquidity, or real-world market conditions.
              </li>
              <li>
                Paper trading and simulated results may differ materially from real trading outcomes.
              </li>
            </ul>
          </section>

          <section>
            <h2>3. AI &amp; Algorithm Limitations</h2>
            <p>
              The Service utilizes artificial intelligence models and quantitative algorithms for
              analysis. These models have inherent limitations:
            </p>
            <ul>
              <li>
                AI models are trained on historical data and may not anticipate unprecedented market
                events (e.g., &quot;black swan&quot; events, regulatory changes, pandemics)
              </li>
              <li>
                Models may produce inaccurate, incomplete, or conflicting recommendations
              </li>
              <li>
                Quantitative metrics (Sharpe ratio, VaR, Monte Carlo simulations) are estimates
                based on assumptions that may not hold in all market conditions
              </li>
              <li>
                Options pricing models (Black-Scholes, Greeks) rely on theoretical assumptions
                including continuous trading and log-normal price distributions
              </li>
              <li>
                Sentiment analysis and news interpretation are probabilistic and may not accurately
                reflect market direction
              </li>
            </ul>
          </section>

          <section>
            <h2>4. Specific Asset Class Risks</h2>

            <h3>4.1 Equities</h3>
            <p>
              Stock investments carry the risk of significant capital loss. Share prices can fluctuate
              widely due to company performance, market conditions, economic factors, or geopolitical
              events.
            </p>

            <h3>4.2 Options</h3>
            <p>
              Options trading involves substantial risk and is not appropriate for all investors.
              Options can expire worthless, resulting in a total loss of the premium paid. Complex
              strategies (spreads, iron condors, straddles) involve multiple legs and can result in
              significant losses. You should fully understand the risks before trading options.
            </p>

            <h3>4.3 Cryptocurrencies</h3>
            <p>
              Cryptocurrency markets are highly volatile, largely unregulated, and subject to extreme
              price swings. Cryptocurrencies may lose all value. Regulatory changes in any
              jurisdiction may adversely affect the use, transfer, exchange, and value of
              cryptocurrencies.
            </p>

            <h3>4.4 Tax-Loss Harvesting</h3>
            <p>
              Tax-related features are for informational purposes only and do not constitute tax
              advice. Tax laws vary by jurisdiction and change frequently. The platform&apos;s wash
              sale tracking and harvesting suggestions are based on general rules and may not apply
              to your specific tax situation. Consult a qualified tax professional.
            </p>
          </section>

          <section>
            <h2>5. Third-Party Data &amp; Accuracy</h2>
            <p>
              Market data, financial statements, analyst ratings, news feeds, and other information
              displayed on the platform are sourced from third-party providers. While we strive to
              use reliable sources, we:
            </p>
            <ul>
              <li>Do not guarantee the accuracy, completeness, or timeliness of third-party data</li>
              <li>Are not responsible for errors or omissions in data provided by third parties</li>
              <li>
                May experience delays in data feeds that could impact analysis or trading decisions
              </li>
            </ul>
            <p>
              Always verify critical financial information through official sources (SEC filings,
              exchange data) before making investment decisions.
            </p>
          </section>

          <section>
            <h2>6. Broker Integration Risks</h2>
            <p>
              When executing trades through integrated brokers, you acknowledge that:
            </p>
            <ul>
              <li>
                Order execution is performed by the third-party broker, not by Strategy Investor
              </li>
              <li>
                There may be delays between analysis/signal and execution
              </li>
              <li>
                Market orders may be filled at prices different from those displayed
              </li>
              <li>
                System outages, network failures, or technical issues may prevent trade execution
              </li>
              <li>
                Strategy Investor is not liable for any losses resulting from trade execution or
                broker-related issues
              </li>
            </ul>
          </section>

          <section>
            <h2>7. Your Responsibility</h2>
            <p>
              <strong>
                You are solely responsible for your own investment decisions.
              </strong>{" "}
              Before making any investment:
            </p>
            <ul>
              <li>Conduct your own due diligence and independent research</li>
              <li>Consider your personal financial situation, risk tolerance, and investment goals</li>
              <li>Consult with a qualified financial advisor, tax advisor, and/or legal counsel</li>
              <li>Only invest money you can afford to lose</li>
              <li>Understand the specific risks associated with each asset class and strategy</li>
            </ul>
          </section>

          <section>
            <h2>8. Regulatory Compliance</h2>
            <p>
              Users are responsible for complying with all applicable securities laws, regulations,
              and tax obligations in their jurisdiction. The availability of certain features
              (options trading, cryptocurrency trading, broker integration) may be restricted in
              certain jurisdictions.
            </p>
          </section>

          <section>
            <h2>9. Contact</h2>
            <p>
              For questions about this disclaimer or the risks associated with using the platform:
            </p>
            <ul>
              <li>
                Email:{" "}
                <a href="mailto:legal@strategy-investor.com">legal@strategy-investor.com</a>
              </li>
              <li>
                Support: <a href="/support">strategy-investor.com/support</a>
              </li>
            </ul>
          </section>
          </div>
        </GlassCard>
      </div>
    </PublicLayout>
  );
}
