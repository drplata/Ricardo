import { PublicLayout } from "@/components/PublicLayout";
import { GlassCard, PageHeader } from "@/components/ui/GlassCard";

export default function AccessibilityPage() {
  return (
    <PublicLayout>
      <div className="container mx-auto px-4 py-16 max-w-4xl">
        <PageHeader
          title="Accessibility Statement"
          subtitle="Last updated: March 8, 2026"
        />
        <GlassCard className="p-8" hoverGlow={false}>
          <div className="prose prose-neutral dark:prose-invert max-w-none">
            <section>
              <h2>Our Commitment</h2>
              <p>
                Strategy Investor is committed to ensuring digital accessibility
                for people with disabilities. We are continually improving the
                user experience for everyone and applying the relevant
                accessibility standards.
              </p>
            </section>

            <section>
              <h2>Conformance Status</h2>
              <p>
                We aim to conform to the{" "}
                <strong>
                  Web Content Accessibility Guidelines (WCAG) 2.2 Level AA
                </strong>
                . These guidelines explain how to make web content more
                accessible for people with disabilities and more user-friendly
                for everyone.
              </p>
            </section>

            <section>
              <h2>Measures Taken</h2>
              <ul>
                <li>
                  Semantic HTML throughout the application for proper screen
                  reader support
                </li>
                <li>
                  Keyboard navigation support across all interactive elements
                </li>
                <li>ARIA labels and roles on custom components</li>
                <li>
                  Focus management for modals, dialogs, and dynamic content
                </li>
                <li>
                  Color contrast ratios meeting WCAG AA standards in both light
                  and dark themes
                </li>
                <li>
                  Skip navigation link for keyboard users to bypass repetitive
                  content
                </li>
                <li>
                  Form inputs with proper labels and autocomplete attributes
                </li>
                <li>
                  Responsive design supporting text zoom up to 200% without loss
                  of content
                </li>
              </ul>
            </section>

            <section>
              <h2>Known Limitations</h2>
              <p>
                Despite our best efforts, some areas of the application may not
                yet be fully accessible:
              </p>
              <ul>
                <li>
                  Complex financial charts may not be fully interpretable by
                  screen readers. We provide data tables as an alternative where
                  possible.
                </li>
                <li>
                  Some third-party integrations may not fully conform to
                  accessibility standards.
                </li>
              </ul>
              <p>
                We are actively working to address these limitations and improve
                accessibility across the platform.
              </p>
            </section>

            <section>
              <h2>Feedback</h2>
              <p>
                We welcome your feedback on the accessibility of Strategy
                Investor. If you encounter accessibility barriers, please
                contact us:
              </p>
              <ul>
                <li>
                  Email:{" "}
                  <a href="mailto:accessibility@strategy-investor.com">
                    accessibility@strategy-investor.com
                  </a>
                </li>
              </ul>
              <p>
                We try to respond to accessibility feedback within 5 business
                days.
              </p>
            </section>

            <section>
              <h2>Compatibility</h2>
              <p>
                Strategy Investor is designed to be compatible with the
                following assistive technologies:
              </p>
              <ul>
                <li>Screen readers (NVDA, JAWS, VoiceOver)</li>
                <li>Voice recognition software</li>
                <li>Screen magnification tools</li>
                <li>Alternative keyboard input devices</li>
              </ul>
            </section>
          </div>
        </GlassCard>
      </div>
    </PublicLayout>
  );
}
