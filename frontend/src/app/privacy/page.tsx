import { PublicLayout } from "@/components/PublicLayout";
import { GlassCard, PageHeader } from "@/components/ui/GlassCard";

export default function PrivacyPolicyPage() {
  return (
    <PublicLayout>
      <div className="container mx-auto px-4 py-16 max-w-4xl">
        <PageHeader
          title="Privacy Policy"
          subtitle="Last updated: February 1, 2026 · Effective: February 1, 2026"
        />
        <GlassCard className="p-8" hoverGlow={false}>
          <div className="prose prose-neutral dark:prose-invert max-w-none">

        <section>
          <h2>1. Introduction</h2>
          <p>
            Strategy Investor (&quot;we,&quot; &quot;our,&quot; or &quot;us&quot;) operates the
            platform at <strong>strategy-investor.com</strong>. This Privacy Policy explains how we
            collect, use, disclose, and safeguard your information when you use our Service. We are
            committed to protecting your privacy and handling your data in an open and transparent
            manner.
          </p>
          <p>
            By using the Service, you consent to the practices described in this Privacy Policy. If
            you do not agree, please do not use the Service.
          </p>
        </section>

        <section>
          <h2>2. Information We Collect</h2>

          <h3>2.1 Information You Provide</h3>
          <ul>
            <li>
              <strong>Account Data:</strong> Name, email address, and password when you register
            </li>
            <li>
              <strong>Profile Information:</strong> Investment preferences, risk tolerance, and
              financial goals you optionally provide
            </li>
            <li>
              <strong>Portfolio Data:</strong> Portfolios, positions, watchlists, and custom
              strategies you create within the Service
            </li>
            <li>
              <strong>Billing Information:</strong> Payment method details are processed securely by
              Stripe, Inc. We store only a tokenized reference — never your full card number
            </li>
            <li>
              <strong>Communications:</strong> Support inquiries and feedback you send us
            </li>
          </ul>

          <h3>2.2 Information Collected Automatically</h3>
          <ul>
            <li>
              <strong>Usage Data:</strong> Pages visited, features used, time spent, interaction
              patterns, and search queries
            </li>
            <li>
              <strong>Device Data:</strong> Browser type, operating system, screen resolution, and
              device identifiers
            </li>
            <li>
              <strong>Log Data:</strong> IP address, access times, referring URLs, and error logs
            </li>
            <li>
              <strong>Cookies &amp; Local Storage:</strong> Authentication tokens, theme preferences,
              and session identifiers (see Section 6)
            </li>
          </ul>

          <h3>2.3 Information from Third Parties</h3>
          <ul>
            <li>
              <strong>Market Data Providers:</strong> We receive financial data (stock prices,
              fundamentals, news) from providers like Financial Modeling Prep (FMP) to power the
              Service
            </li>
            <li>
              <strong>Brokerage Services:</strong> If you connect a broker (e.g., via SnapTrade), we
              receive portfolio positions and account status to display within the Service
            </li>
          </ul>
        </section>

        <section>
          <h2>3. How We Use Your Information</h2>
          <p>We use the information we collect to:</p>
          <ul>
            <li>Provide, operate, and maintain the Service</li>
            <li>Process transactions and manage subscriptions</li>
            <li>Generate personalized investment analysis and portfolio recommendations</li>
            <li>Send transactional emails (account verification, password resets, billing receipts)</li>
            <li>Provide customer support and respond to inquiries</li>
            <li>Monitor and analyze usage trends to improve the Service</li>
            <li>Detect, prevent, and address technical issues and security threats</li>
            <li>Comply with legal obligations</li>
          </ul>
          <p>
            We do <strong>not</strong> sell your personal information to third parties for marketing
            purposes.
          </p>
        </section>

        <section>
          <h2>4. Data Sharing &amp; Disclosure</h2>
          <p>We may share your information with the following categories of recipients:</p>

          <h3>4.1 Service Providers</h3>
          <ul>
            <li>
              <strong>Stripe, Inc.</strong> — payment processing (PCI DSS Level 1 compliant)
            </li>
            <li>
              <strong>SnapTrade</strong> — brokerage integration (when you opt in)
            </li>
            <li>
              <strong>Sentry</strong> — error monitoring and application performance (anonymized
              technical data only)
            </li>
            <li>
              <strong>Hosting Provider</strong> — server infrastructure (data encrypted at rest and
              in transit)
            </li>
          </ul>

          <h3>4.2 Legal Requirements</h3>
          <p>
            We may disclose your information if required to do so by law or in response to valid
            requests by public authorities (e.g., a court order or government agency).
          </p>

          <h3>4.3 Business Transfers</h3>
          <p>
            In the event of a merger, acquisition, or sale of assets, your information may be
            transferred. We will notify you before your data is subject to a different privacy
            policy.
          </p>
        </section>

        <section>
          <h2>5. Data Security</h2>
          <p>
            We implement industry-standard security measures to protect your information:
          </p>
          <ul>
            <li>All data transmitted between your browser and our servers is encrypted via TLS/SSL</li>
            <li>Passwords are hashed using Argon2id (winner of the Password Hashing Competition)</li>
            <li>Database access is restricted and credentials are rotated regularly</li>
            <li>Authentication uses JWT tokens with expiration and refresh mechanisms</li>
            <li>API rate limiting protects against abuse</li>
            <li>Regular security audits and dependency vulnerability scanning</li>
          </ul>
          <p>
            However, no method of electronic transmission or storage is 100% secure. While we strive
            to use commercially acceptable means to protect your data, we cannot guarantee absolute
            security.
          </p>
        </section>

        <section>
          <h2>6. Cookies &amp; Tracking Technologies</h2>
          <p>We use the following cookies and local storage:</p>
          <div className="overflow-x-auto -mx-2 px-2">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Purpose</th>
                  <th>Type</th>
                  <th>Duration</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>auth-storage</td>
                  <td>Authentication state and JWT tokens</td>
                  <td>Essential</td>
                  <td>Session / 7 days</td>
                </tr>
                <tr>
                  <td>theme</td>
                  <td>Dark/light mode preference</td>
                  <td>Functional</td>
                  <td>1 year</td>
                </tr>
                <tr>
                  <td>locale</td>
                  <td>Language preference</td>
                  <td>Functional</td>
                  <td>1 year</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p>
            We do not use third-party advertising cookies or cross-site tracking. You can disable
            cookies in your browser settings, but some features may not function correctly.
          </p>
        </section>

        <section>
          <h2>7. Data Retention</h2>
          <p>We retain your data as follows:</p>
          <ul>
            <li>
              <strong>Account data:</strong> Retained for the duration of your account and 30 days
              after deletion request
            </li>
            <li>
              <strong>Portfolio &amp; investment data:</strong> Retained while your account is active;
              deleted within 90 days of account closure
            </li>
            <li>
              <strong>Usage logs:</strong> Retained for up to 12 months, then anonymized or deleted
            </li>
            <li>
              <strong>Billing records:</strong> Retained for 7 years as required by financial
              regulations
            </li>
          </ul>
        </section>

        <section>
          <h2>8. Your Rights</h2>

          <h3>8.1 General Rights (All Users)</h3>
          <ul>
            <li>
              <strong>Access:</strong> Request a copy of the personal data we hold about you
            </li>
            <li>
              <strong>Correction:</strong> Request correction of inaccurate or incomplete data
            </li>
            <li>
              <strong>Deletion:</strong> Request deletion of your account and associated data
            </li>
            <li>
              <strong>Export:</strong> Request a machine-readable copy of your data (data
              portability)
            </li>
          </ul>

          <h3>8.2 GDPR Rights (EEA/UK Residents)</h3>
          <p>
            If you are located in the European Economic Area or the United Kingdom, you have
            additional rights under the General Data Protection Regulation (GDPR):
          </p>
          <ul>
            <li>Right to restrict processing of your personal data</li>
            <li>Right to object to processing based on legitimate interests</li>
            <li>Right to withdraw consent at any time (where processing is based on consent)</li>
            <li>Right to lodge a complaint with your local data protection authority</li>
          </ul>
          <p>
            Our legal bases for processing include: performance of a contract (providing the
            Service), legitimate interests (improving the Service, security), and consent (optional
            features).
          </p>

          <h3>8.3 CCPA Rights (California Residents)</h3>
          <p>
            Under the California Consumer Privacy Act (CCPA), California residents have the right
            to:
          </p>
          <ul>
            <li>Know what personal information is collected and how it is used</li>
            <li>Request deletion of personal information</li>
            <li>Opt out of the sale of personal information (we do not sell personal information)</li>
            <li>Non-discrimination for exercising your privacy rights</li>
          </ul>
        </section>

        <section>
          <h2>9. International Data Transfers</h2>
          <p>
            Your data may be processed on servers located outside your country of residence. We
            ensure that any international data transfers comply with applicable data protection laws
            through appropriate safeguards, such as Standard Contractual Clauses (SCCs) or
            equivalent mechanisms.
          </p>
        </section>

        <section>
          <h2>10. Children&apos;s Privacy</h2>
          <p>
            The Service is not intended for individuals under 18 years of age. We do not knowingly
            collect personal information from children. If you believe we have collected data from a
            child, please contact us immediately and we will promptly delete such information.
          </p>
        </section>

        <section>
          <h2>11. Changes to This Policy</h2>
          <p>
            We may update this Privacy Policy from time to time. We will notify you of material
            changes by posting the new Privacy Policy on this page with an updated &quot;Last
            updated&quot; date. For significant changes, we will provide notice via email or a
            prominent notice on the Service.
          </p>
        </section>

        <section>
          <h2>12. Contact Us</h2>
          <p>For privacy-related inquiries or to exercise your data rights:</p>
          <ul>
            <li>
              Email: <a href="mailto:privacy@strategy-investor.com">privacy@strategy-investor.com</a>
            </li>
            <li>
              Support: <a href="/support">strategy-investor.com/support</a>
            </li>
          </ul>
          <p>
            We will respond to your request within 30 days (or sooner as required by applicable
            law).
          </p>
        </section>
          </div>
        </GlassCard>
      </div>
    </PublicLayout>
  );
}
