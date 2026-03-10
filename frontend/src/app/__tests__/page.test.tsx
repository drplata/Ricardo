/**
 * Tests for the landing / home page.
 */
import { render, screen } from "@/test-utils";

// Mock Phosphor icons
jest.mock("@phosphor-icons/react", () => {
  return new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        return (props: any) => <span data-testid={`icon-${String(prop)}`} {...props} />;
      },
    }
  );
});

jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
  useI18n: () => ({ locale: "en" as const, setLocale: jest.fn() }),
  I18nProvider: ({ children }: any) => <>{children}</>,
  SUPPORTED_LOCALES: ["en"],
  LOCALE_LABELS: { en: "English" },
}));

// Mock the market API
jest.mock("@/lib/api", () => ({
  marketApi: {
    platformStats: jest.fn().mockResolvedValue({
      tradable_assets: 8000,
      strategies_count: 83,
      options_strategies: 15,
      valuation_models: 10,
    }),
  },
  contentApi: {
    getFeatures: jest.fn().mockResolvedValue({ landing_features: [] }),
  },
  useAuthStore: jest.fn((selector?: any) => {
    const state = { token: null, user: null };
    return selector ? selector(state) : state;
  }),
}));

// Mock framer-motion (avoids animation complexity in tests)
jest.mock("framer-motion", () => ({
  motion: new Proxy(
    {},
    {
      get: (_target, prop) => {
        return ({ children, ...rest }: any) => {
          const Tag = typeof prop === "string" ? prop : "div";
          return <Tag {...rest}>{children}</Tag>;
        };
      },
    }
  ),
  AnimatePresence: ({ children }: any) => <>{children}</>,
  useInView: () => true,
}));

import HomePage from "@/app/page";

describe("HomePage", () => {
  it("renders the hero headline", () => {
    render(<HomePage />);
    expect(screen.getByText("landing.hero_title_1")).toBeInTheDocument();
    expect(screen.getByText("landing.hero_title_2")).toBeInTheDocument();
  });

  it("has a Start Free Trial CTA link", () => {
    render(<HomePage />);
    const ctaLinks = screen.getAllByText("landing.start_free_trial");
    expect(ctaLinks.length).toBeGreaterThanOrEqual(1);
    const link = ctaLinks[0]!.closest("a");
    expect(link).toHaveAttribute("href", "/register");
  });

  it("has a Start Free Trial button in the nav", () => {
    render(<HomePage />);
    const btns = screen.getAllByText("landing.start_free_trial");
    expect(btns[0]!.closest("a")).toHaveAttribute("href", "/register");
  });

  it("shows the navigation bar with links", () => {
    render(<HomePage />);
    const featuresLinks = screen.getAllByText("nav.features");
    expect(featuresLinks.length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("nav.pricing").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("nav.docs").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("common.sign_in").length).toBeGreaterThanOrEqual(1);
  });

  it("renders the Logo", () => {
    render(<HomePage />);
    const logos = screen.getAllByAltText("Strategy Investor");
    expect(logos.length).toBeGreaterThanOrEqual(1);
  });

  it("shows the provider logos section", () => {
    render(<HomePage />);
    // Provider names appear in both the logo bar and the footer badges
    expect(screen.getAllByText("FMP").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Polygon.io").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Tiingo").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Google Gemini").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Anthropic Claude").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("xAI Grok").length).toBeGreaterThanOrEqual(1);
  });

  it("shows social proof label", () => {
    render(<HomePage />);
    expect(
      screen.getByText(/powered by leading data/i)
    ).toBeInTheDocument();
  });

  it("contains the sub-headline", () => {
    render(<HomePage />);
    expect(
      screen.getByText("landing.hero_subtitle")
    ).toBeInTheDocument();
  });

  it("has navigation links", () => {
    render(<HomePage />);
    const links = screen.getAllByRole("link");
    expect(links.length).toBeGreaterThan(0);
  });

  it("shows free trial tagline", () => {
    render(<HomePage />);
    expect(screen.getByText("landing.no_credit_card")).toBeInTheDocument();
  });

  it("renders the stats section", () => {
    render(<HomePage />);
    expect(screen.getByText("8,000+")).toBeInTheDocument();
    expect(screen.getByText("87+")).toBeInTheDocument();
    expect(screen.getByText("Tradable Assets")).toBeInTheDocument();
    expect(screen.getByText("Investment Strategies")).toBeInTheDocument();
  });

  it("renders the hero badge", () => {
    render(<HomePage />);
    expect(screen.getByText("landing.hero_badge")).toBeInTheDocument();
  });

  it("has a View Pricing link", () => {
    render(<HomePage />);
    const pricingLinks = screen.getAllByText("View Pricing");
    expect(pricingLinks.length).toBeGreaterThanOrEqual(1);
    expect(pricingLinks[0]!.closest("a")).toHaveAttribute("href", "/pricing");
  });
});
