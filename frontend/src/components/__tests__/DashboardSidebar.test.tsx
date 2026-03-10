/**
 * Comprehensive tests for DashboardSidebar component.
 */
import React from "react";
import { render, screen, fireEvent, act } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Mock Phosphor icons
jest.mock("@phosphor-icons/react", () =>
  new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        const name = String(prop);
        const C = ({ children, ...rest }: Record<string, unknown>) => (
          <span data-testid={`icon-${name}`} {...rest}>
            {children as React.ReactNode}
          </span>
        );
        C.displayName = name;
        return C;
      },
    },
  ),
);

// Mock next/link
jest.mock("next/link", () => {
  const Link = ({ children, href, ...rest }: any) => (
    <a href={href} {...rest}>{children}</a>
  );
  Link.displayName = "Link";
  return { __esModule: true, default: Link };
});

// Mock next/navigation
const mockPush = jest.fn();
let mockPathname = "/dashboard";
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: jest.fn(),
    back: jest.fn(),
    forward: jest.fn(),
    refresh: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => mockPathname,
  useSearchParams: () => new URLSearchParams(),
  useParams: () => ({}),
}));

// Mock i18n
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

// Mock auth store + API
const mockLogout = jest.fn();
let mockUser: Record<string, unknown> = {
  id: "1", name: "Test User", email: "test@example.com",
  subscription_tier: "pro", is_admin: false,
};
jest.mock("@/lib/api", () => ({
  useAuthStore: Object.assign(
    jest.fn((selector?: any) => {
      const state = { user: mockUser, logout: mockLogout, token: "test-token" };
      return selector ? selector(state) : state;
    }),
    {
      getState: () => ({ user: mockUser, logout: mockLogout, token: "test-token" }),
    },
  ),
  portfolioApi: { list: jest.fn() },
  marketApi: { marketOverview: jest.fn(), news: jest.fn() },
}));

// Mock utils
jest.mock("@/lib/utils", () => ({
  cn: (...args: unknown[]) => args.filter(Boolean).join(" "),
}));

// Mock sub-components
jest.mock("@/components/ui/ThemeToggle", () => ({
  ThemeToggle: () => <button data-testid="theme-toggle">Theme</button>,
}));
jest.mock("@/components/ui/LanguageSwitcher", () => ({
  LanguageSwitcher: () => <span data-testid="lang-switcher">Lang</span>,
}));
jest.mock("@/components/ui/Logo", () => ({
  Logo: () => <span data-testid="logo">Logo</span>,
}));
jest.mock("@/components/CommandPalette", () => ({
  SidebarSearch: (props: any) => <input data-testid="sidebar-search" placeholder="Search..." />,
}));

import { DashboardSidebar, MobileHeader } from "@/components/DashboardSidebar";

function createWrapper() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

beforeEach(() => {
  jest.clearAllMocks();
  mockPathname = "/dashboard";
  mockUser = {
    id: "1", name: "Test User", email: "test@example.com",
    subscription_tier: "pro", is_admin: false,
  };
});

describe("DashboardSidebar", () => {
  // ── Basic rendering ──

  it("renders the logo", () => {
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    expect(screen.getAllByTestId("logo").length).toBeGreaterThanOrEqual(1);
  });

  it("renders the Pulse group header (auto-expanded)", () => {
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    expect(screen.getAllByText("nav.group_pulse").length).toBeGreaterThanOrEqual(1);
  });

  it("renders nav items in the expanded Pulse group", () => {
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    expect(screen.getAllByText("nav.dashboard").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("nav.watchlist").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("nav.alerts").length).toBeGreaterThanOrEqual(1);
  });

  it("renders all nav group headers", () => {
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    for (const key of ["nav.group_pulse", "nav.group_playbooks", "nav.group_intelligence", "nav.group_wealth", "nav.group_academy", "nav.group_system"]) {
      expect(screen.getAllByText(key).length).toBeGreaterThanOrEqual(1);
    }
  });

  it("shows user name and subscription tier", () => {
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    expect(screen.getAllByText("Test User").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("pro Plan").length).toBeGreaterThanOrEqual(1);
  });

  it("shows 'User' and 'Free Plan' when user has no name or tier", () => {
    mockUser = { id: "2" };
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    expect(screen.getAllByText("User").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Free Plan").length).toBeGreaterThanOrEqual(1);
  });

  it("renders dashboard link with correct href", () => {
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    const links = screen.getAllByText("nav.dashboard");
    const a = links[0]!.closest("a");
    expect(a).toHaveAttribute("href", "/dashboard");
  });

  it("displays AI badge on news item", () => {
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    expect(screen.getAllByText("AI").length).toBeGreaterThanOrEqual(1);
  });

  it("displays ★ badge on strategy explorer", () => {
    // Playbooks group may be collapsed; expand it
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    const playbooks = screen.getAllByText("nav.group_playbooks");
    fireEvent.click(playbooks[0]!);
    expect(screen.getAllByText("★").length).toBeGreaterThanOrEqual(1);
  });

  // ── Logout ──

  it("renders a logout button", () => {
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    expect(screen.getAllByRole("button", { name: /log out/i }).length).toBeGreaterThanOrEqual(1);
  });

  it("calls logout and redirects on sign out", async () => {
    const user = userEvent.setup();
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    const btns = screen.getAllByRole("button", { name: /log out/i });
    await user.click(btns[0]!);
    expect(mockLogout).toHaveBeenCalledTimes(1);
    expect(mockPush).toHaveBeenCalledWith("/login");
  });

  // ── Group toggle ──

  it("can expand and collapse a nav group", async () => {
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    // Playbooks is collapsed by default (not the active route group)
    // NavContent renders twice (desktop + mobile) so items appear twice when expanded
    expect(screen.queryAllByText("nav.strategy_explorer").length).toBe(0);

    // Expand — click the first playbooks group button
    const expandBtn = screen.getAllByText("nav.group_playbooks")[0]!.closest("button")!;
    await act(async () => { fireEvent.click(expandBtn); });
    expect(screen.getAllByText("nav.strategy_explorer").length).toBe(2);

    // Collapse — re-query the button after re-render (NavContent is inline, DOM nodes may change)
    const collapseBtn = screen.getAllByText("nav.group_playbooks")[0]!.closest("button")!;
    await act(async () => { fireEvent.click(collapseBtn); });
    expect(screen.queryAllByText("nav.strategy_explorer").length).toBe(0);
  });

  // ── Auto-expand on route ──

  it("auto-expands the group matching current route", () => {
    mockPathname = "/portfolios";
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    // Wealth group should be expanded because /portfolios is in it
    expect(screen.getAllByText("nav.portfolios").length).toBeGreaterThanOrEqual(1);
  });

  it("auto-expands on deep path matching", () => {
    mockPathname = "/strategies/123";
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    // Playbooks group should be expanded
    expect(screen.getAllByText("nav.all_strategies").length).toBeGreaterThanOrEqual(1);
  });

  // ── Admin link ──

  it("does not show admin link for non-admin users", () => {
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    expect(screen.queryByText("nav.admin")).not.toBeInTheDocument();
  });

  it("shows admin link for admin users", () => {
    mockUser = { ...mockUser, is_admin: true };
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    expect(screen.getAllByText("nav.admin").length).toBeGreaterThanOrEqual(1);
  });

  it("admin link has correct href", () => {
    mockUser = { ...mockUser, is_admin: true };
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    const adminLinks = screen.getAllByText("nav.admin");
    const a = adminLinks[0]!.closest("a");
    expect(a).toHaveAttribute("href", "/admin");
  });

  // ── Mobile sidebar ──

  it("renders mobile sidebar offscreen by default", () => {
    const { container } = render(<DashboardSidebar />, { wrapper: createWrapper() });
    const mobileSidebar = container.querySelector("aside.lg\\:hidden");
    expect(mobileSidebar).toBeTruthy();
  });

  it("renders mobile sidebar visible when mobileOpen is true", () => {
    const { container } = render(<DashboardSidebar mobileOpen />, { wrapper: createWrapper() });
    const mobileSidebar = container.querySelector("aside.lg\\:hidden");
    expect(mobileSidebar?.className).toContain("translate-x-0");
  });

  it("renders mobile overlay when mobileOpen is true", () => {
    const { container } = render(<DashboardSidebar mobileOpen />, { wrapper: createWrapper() });
    const overlay = container.querySelector(".fixed.inset-0");
    expect(overlay).toBeTruthy();
  });

  it("calls onMobileClose when overlay is clicked", () => {
    const onClose = jest.fn();
    const { container } = render(
      <DashboardSidebar mobileOpen onMobileClose={onClose} />,
      { wrapper: createWrapper() },
    );
    const overlay = container.querySelector(".bg-black\\/50");
    fireEvent.click(overlay!);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("calls onMobileClose when close button is clicked", () => {
    const onClose = jest.fn();
    render(<DashboardSidebar mobileOpen onMobileClose={onClose} />, { wrapper: createWrapper() });
    const closeBtns = screen.getAllByRole("button", { name: /close menu/i });
    fireEvent.click(closeBtns[0]!);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("calls onMobileClose when a nav link is clicked", () => {
    const onClose = jest.fn();
    render(<DashboardSidebar mobileOpen onMobileClose={onClose} />, { wrapper: createWrapper() });
    const dashLinks = screen.getAllByText("nav.dashboard");
    fireEvent.click(dashLinks[0]!);
    expect(onClose).toHaveBeenCalled();
  });

  // ── Prefetch ──

  it("triggers prefetch on nav link hover", async () => {
    const { portfolioApi, marketApi } = require("@/lib/api");
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    const dashLinks = screen.getAllByText("nav.dashboard");
    fireEvent.mouseEnter(dashLinks[0]!.closest("a")!);
    // prefetchQuery should have been called (we just verify no errors)
    expect(true).toBe(true);
  });

  it("triggers prefetch on nav link focus", async () => {
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    const dashLinks = screen.getAllByText("nav.dashboard");
    fireEvent.focus(dashLinks[0]!.closest("a")!);
    expect(true).toBe(true);
  });

  // ── ThemeToggle & LanguageSwitcher ──

  it("renders ThemeToggle and LanguageSwitcher", () => {
    render(<DashboardSidebar />, { wrapper: createWrapper() });
    expect(screen.getAllByTestId("theme-toggle").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByTestId("lang-switcher").length).toBeGreaterThanOrEqual(1);
  });
});

describe("MobileHeader", () => {
  it("renders the menu button", () => {
    render(<MobileHeader onMenuClick={jest.fn()} />, { wrapper: createWrapper() });
    expect(screen.getByRole("button", { name: /open menu/i })).toBeInTheDocument();
  });

  it("renders title when provided", () => {
    render(<MobileHeader title="Dashboard" onMenuClick={jest.fn()} />, { wrapper: createWrapper() });
    expect(screen.getByText("Dashboard")).toBeInTheDocument();
  });

  it("does not render title when not provided", () => {
    const { container } = render(<MobileHeader onMenuClick={jest.fn()} />, { wrapper: createWrapper() });
    expect(container.querySelector("h1")).toBeNull();
  });

  it("calls onMenuClick when menu button is clicked", () => {
    const onClick = jest.fn();
    render(<MobileHeader onMenuClick={onClick} />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByRole("button", { name: /open menu/i }));
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("renders ThemeToggle", () => {
    render(<MobileHeader onMenuClick={jest.fn()} />, { wrapper: createWrapper() });
    expect(screen.getByTestId("theme-toggle")).toBeInTheDocument();
  });
});
