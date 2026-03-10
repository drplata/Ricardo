import { PublicLayout } from "@/components/PublicLayout";
import { GlassCard, PageHeader } from "@/components/ui/GlassCard";

export default function TermsOfServicePage() {
  return (
    <PublicLayout>
      <div className="container mx-auto px-4 py-16 max-w-4xl">
        <PageHeader
          title="Terms of Service"
          subtitle="Last updated: February 1, 2026 · Effective: February 1, 2026"
        />
        <GlassCard className="p-8" hoverGlow={false}>
          <div className="prose prose-neutral dark:prose-invert max-w-none">

        <section>
          <h2>1. Agreement to Terms</h2>
          <p>
            By accessing or using the Strategy Investor platform (&quot;Service&quot;), operated at{" "}
            <strong>strategy-investor.com</strong>, you agree to be bound by these Terms of Service
            (&quot;Terms&quot;). If you do not agree to these Terms, do not use the Service.
          </p>
          <p>
            We may update these Terms from time to time. We will notify you of material changes by
            posting a notice on the Service or by email. Continued use of the Service after changes
            constitutes acceptance of the revised Terms.
          </p>
        </section>

        <section>
          <h2>2. Service Description</h2>
          <p>
            Strategy Investor is an AI-powered investment research and portfolio management platform.
            The Service provides:
          </p>
          <ul>
            <li>AI-driven stock analysis (fundamental, technical, and sentiment)</li>
            <li>Investment strategy exploration and comparison</li>
            <li>Portfolio tracking, management, and rebalancing tools</li>
            <li>Options pricing and strategies modeling (Black-Scholes, Greeks)</li>
            <li>Cryptocurrency portfolio tracking and analytics</li>
            <li>Tax-loss harvesting identification and tracking</li>
            <li>Market data, news aggregation, and educational resources</li>
            <li>Broker integration for order execution via third-party providers</li>
          </ul>
        </section>

        <section>
          <h2>3. Eligibility</h2>
          <p>
            You must be at least <strong>18 years old</strong> (or the age of majority in your
            jurisdiction) to use the Service. By registering, you represent and warrant that you meet
            this requirement and that the information you provide is accurate and complete.
          </p>
          <p>
            The Service is not available in jurisdictions where its use would be prohibited by law.
            You are solely responsible for ensuring that your use complies with applicable laws in
            your jurisdiction.
          </p>
        </section>

        <section>
          <h2>4. Account Registration &amp; Security</h2>
          <p>
            To access most features, you must create an account with a valid email address and
            password. You are responsible for:
          </p>
          <ul>
            <li>Maintaining the confidentiality of your login credentials</li>
            <li>All activities that occur under your account</li>
            <li>Promptly notifying us of any unauthorized access</li>
          </ul>
          <p>
            We reserve the right to suspend or terminate accounts that violate these Terms or are
            used for fraudulent activity.
          </p>
        </section>

        <section>
          <h2>5. NOT INVESTMENT ADVICE — IMPORTANT DISCLAIMER</h2>
          <p className="text-destructive font-semibold">
            THE SERVICE IS NOT A REGISTERED INVESTMENT ADVISER, BROKER-DEALER, OR FINANCIAL PLANNER.
            NOTHING ON THE SERVICE CONSTITUTES INVESTMENT ADVICE, FINANCIAL ADVICE, TRADING ADVICE,
            OR ANY OTHER SORT OF ADVICE.
          </p>
          <p>
            All content provided through the Service, including AI-generated analysis, strategy
            recommendations, portfolio suggestions, options pricing models, and educational
            materials, is for <strong>informational and educational purposes only</strong>. No
            content should be construed as a recommendation or solicitation to buy, sell, or hold any
            security, cryptocurrency, or financial instrument.
          </p>
          <p>
            You acknowledge that:
          </p>
          <ul>
            <li>
              All investment decisions are made solely by you and at your own risk
            </li>
            <li>
              Past performance of any strategy, security, or market indicator is not indicative of
              future results
            </li>
            <li>
              AI-generated content may contain errors, inaccuracies, or outdated information
            </li>
            <li>
              You should consult a qualified financial advisor before making investment decisions
            </li>
          </ul>
        </section>

        <section>
          <h2>6. AI-Generated Content</h2>
          <p>
            The Service uses artificial intelligence models (including large language models and
            financial analysis algorithms) to generate analysis, insights, and recommendations. You
            acknowledge and agree that:
          </p>
          <ul>
            <li>
              AI outputs are probabilistic in nature and may not be accurate, complete, or current
            </li>
            <li>AI models may produce different results for the same inputs at different times</li>
            <li>
              AI analysis does not replace professional financial advice or independent research
            </li>
            <li>
              We do not guarantee the accuracy, reliability, or completeness of any AI-generated
              content
            </li>
            <li>
              Model training data has a knowledge cutoff and may not reflect recent events
            </li>
          </ul>
        </section>

        <section>
          <h2>7. Subscription &amp; Billing</h2>
          <p>
            Certain features require a paid subscription. By subscribing, you agree to:
          </p>
          <ul>
            <li>
              Pay the fees associated with your chosen plan as displayed at the time of purchase
            </li>
            <li>
              Automatic renewal at the end of each billing period unless cancelled before renewal
            </li>
            <li>
              Price changes taking effect at the next billing cycle, with advance notice provided
            </li>
          </ul>
          <p>
            Payments are processed securely through <strong>Stripe, Inc.</strong> We do not store
            your credit card information on our servers. Refund requests are evaluated on a
            case-by-case basis within 30 days of the charge.
          </p>
        </section>

        <section>
          <h2>8. Broker Integration</h2>
          <p>
            The Service may offer integration with third-party brokerage services (currently
            SnapTrade). By connecting a brokerage account:
          </p>
          <ul>
            <li>
              You authorize the Service to transmit orders on your behalf as you direct
            </li>
            <li>
              You acknowledge that order execution is performed by the third-party broker, not by
              Strategy Investor
            </li>
            <li>
              You are responsible for understanding the risks of trading and the terms of service
              of the connected broker
            </li>
            <li>
              Strategy Investor is not liable for execution quality, delays, or losses arising from
              broker-related activities
            </li>
          </ul>
        </section>

        <section>
          <h2>9. User Responsibilities &amp; Prohibited Activities</h2>
          <p>You agree not to:</p>
          <ul>
            <li>Use the Service for any unlawful purpose or to violate any regulations</li>
            <li>Attempt to reverse-engineer, decompile, or extract source code from the Service</li>
            <li>Scrape, crawl, or harvest data from the Service by automated means</li>
            <li>Share your account credentials with others or operate multiple accounts</li>
            <li>Resell, redistribute, or sublicense access to the Service</li>
            <li>Upload malicious code, interfere with infrastructure, or exploit vulnerabilities</li>
            <li>Use the Service for market manipulation or any form of financial fraud</li>
          </ul>
        </section>

        <section>
          <h2>10. Intellectual Property</h2>
          <p>
            All content, features, functionality, software, algorithms, designs, and trademarks of
            the Service are owned by Strategy Investor and are protected by international copyright,
            trademark, and other intellectual property laws. You may not copy, modify, distribute, or
            create derivative works from any part of the Service without prior written consent.
          </p>
          <p>
            You retain ownership of any data you provide (portfolio data, watchlists, custom
            strategies). By using the Service, you grant us a limited license to process your data
            solely to provide and improve the Service.
          </p>
        </section>

        <section>
          <h2>11. Third-Party Services &amp; Data</h2>
          <p>
            The Service relies on third-party data providers and services, including but not limited
            to:
          </p>
          <ul>
            <li>
              <strong>Financial Modeling Prep (FMP)</strong> — market data, fundamentals, and
              financial statements
            </li>
            <li>
              <strong>SnapTrade</strong> — brokerage services and order execution
            </li>
            <li>
              <strong>Stripe, Inc.</strong> — payment processing
            </li>
            <li>
              <strong>Sentry</strong> — error monitoring and performance tracking
            </li>
          </ul>
          <p>
            We do not guarantee the accuracy, availability, or completeness of third-party data. Use
            of third-party services is subject to their respective terms and privacy policies.
          </p>
        </section>

        <section>
          <h2>12. Limitation of Liability</h2>
          <p>
            TO THE MAXIMUM EXTENT PERMITTED BY LAW, STRATEGY INVESTOR AND ITS OFFICERS, DIRECTORS,
            EMPLOYEES, AND AGENTS SHALL NOT BE LIABLE FOR:
          </p>
          <ul>
            <li>Any investment losses, trading losses, or financial damages of any kind</li>
            <li>
              Indirect, incidental, special, consequential, or punitive damages arising from your
              use of the Service
            </li>
            <li>Losses due to technical failures, data inaccuracies, or service interruptions</li>
            <li>Losses arising from unauthorized access to your account</li>
            <li>Any action taken or decision made based on information provided by the Service</li>
          </ul>
          <p>
            Our total aggregate liability for any claim arising from or related to the Service shall
            not exceed the amount you paid to us in the twelve (12) months preceding the claim.
          </p>
        </section>

        <section>
          <h2>13. Indemnification</h2>
          <p>
            You agree to indemnify, defend, and hold harmless Strategy Investor and its affiliates,
            officers, directors, employees, and agents from any claims, damages, losses, liabilities,
            and expenses (including reasonable attorney fees) arising from your use of the Service,
            your violation of these Terms, or your violation of any rights of a third party.
          </p>
        </section>

        <section>
          <h2>14. Termination</h2>
          <p>
            You may terminate your account at any time by contacting us or through the Settings page.
            We may terminate or suspend your account immediately, without prior notice, if you breach
            these Terms or engage in prohibited activities.
          </p>
          <p>
            Upon termination, your right to use the Service ceases immediately. Provisions that by
            their nature should survive termination (including limitation of liability,
            indemnification, and dispute resolution) shall survive.
          </p>
        </section>

        <section>
          <h2>15. Governing Law &amp; Dispute Resolution</h2>
          <p>
            These Terms shall be governed by and construed in accordance with the laws of the
            European Union and the applicable laws of the jurisdiction in which Strategy Investor
            operates, without regard to conflict of law provisions.
          </p>
          <p>
            Any disputes arising from these Terms or the Service shall first be attempted to be
            resolved through informal negotiation. If unresolved within 30 days, disputes shall be
            submitted to binding arbitration under the rules of the applicable arbitration
            institution.
          </p>
        </section>

        <section>
          <h2>16. Severability</h2>
          <p>
            If any provision of these Terms is held to be unenforceable or invalid, that provision
            will be modified to the minimum extent necessary and the remaining provisions will
            continue in full force and effect.
          </p>
        </section>

        <section>
          <h2>17. Contact</h2>
          <p>
            For questions about these Terms, please contact us at:
          </p>
          <ul>
            <li>
              Email: <a href="mailto:legal@strategy-investor.com">legal@strategy-investor.com</a>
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
