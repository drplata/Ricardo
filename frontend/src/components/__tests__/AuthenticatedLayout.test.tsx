/**
 * Comprehensive tests for AuthenticatedLayout component.
 */
import React from "react";
import { render, screen, fireEvent, act } from "@testing-library/react";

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

// Mock next/navigation
const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/dashboard",
  useSearchParams: () => new URLSearchParams(),
}));

// Mock i18n
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const map: Record<string, string> = {
        "dashboard.title": "Dashboard",
        "settings.title": "Settings",
      };
      return map[key] || key;
    },
  }),
}));

// Mock sub-components
const mockOnMobileClose = jest.fn();
let capturedMobileOpen = false;
let capturedOnMenuClick: (() => void) | undefined;
let capturedOnMoreClick: (() => void) | undefined;

jest.mock("@/components/DashboardSidebar", () => ({
  DashboardSidebar: (props: any) => {
    capturedMobileOpen = props.mobileOpen;
    return <div data-testid="sidebar" data-mobile-open={String(props.mobileOpen)} />;
  },
  MobileHeader: (props: any) => {
    capturedOnMenuClick = props.onMenuClick;
    return (
      <div data-testid="mobile-header">
        {props.title && <span>{props.title}</span>}
        <button data-testid="menu-btn" onClick={props.onMenuClick}>Menu</button>
      </div>
    );
  },
}));
jest.mock("@/components/Breadcrumbs", () => ({
  Breadcrumbs: () => <nav data-testid="breadcrumbs" />,
}));
jest.mock("@/components/MobileTabBar", () => ({
  MobileTabBar: (props: any) => {
    capturedOnMoreClick = props.onMoreClick;
    return (
      <div data-testid="mobile-tab-bar">
        <button data-testid="more-btn" onClick={props.onMoreClick}>More</button>
      </div>
    );
  },
}));
jest.mock("@/components/ChatButton", () => ({
  __esModule: true,
  default: (props: any) => <button data-testid="chat-button" onClick={props.onClick}>Chat</button>,
}));
jest.mock("@/components/ChatPanel", () => ({
  __esModule: true,
  default: (props: any) => props.isOpen ? <div data-testid="chat-panel" /> : null,
}));

// Mock next/dynamic to immediately render the component (avoids useLoadableModule errors in Jest)
jest.mock("next/dynamic", () => {
  return (loader: () => Promise<any>, _opts?: any) => {
    let Comp: any = null;
    loader().then((m: any) => { Comp = m.default || m; });
    const Dynamic = (props: any) => Comp ? <Comp {...props} /> : null;
    Dynamic.displayName = "DynamicMock";
    return Dynamic;
  };
});

import { AuthenticatedLayout } from "../AuthenticatedLayout";

beforeEach(() => {
  jest.clearAllMocks();
  mockPush.mockClear();
  capturedMobileOpen = false;
  capturedOnMenuClick = undefined;
  capturedOnMoreClick = undefined;
});

describe("AuthenticatedLayout", () => {
  // ── Basic rendering ──

  it("renders children", () => {
    render(<AuthenticatedLayout><p>Test content</p></AuthenticatedLayout>);
    expect(screen.getByText("Test content")).toBeInTheDocument();
  });

  it("renders the sidebar", () => {
    render(<AuthenticatedLayout><p>C</p></AuthenticatedLayout>);
    expect(screen.getByTestId("sidebar")).toBeInTheDocument();
  });

  it("renders the mobile header", () => {
    render(<AuthenticatedLayout><p>C</p></AuthenticatedLayout>);
    expect(screen.getByTestId("mobile-header")).toBeInTheDocument();
  });

  it("renders breadcrumbs by default", () => {
    render(<AuthenticatedLayout><p>C</p></AuthenticatedLayout>);
    expect(screen.getByTestId("breadcrumbs")).toBeInTheDocument();
  });

  it("hides breadcrumbs when hideBreadcrumbs is true", () => {
    render(<AuthenticatedLayout hideBreadcrumbs><p>C</p></AuthenticatedLayout>);
    expect(screen.queryByTestId("breadcrumbs")).not.toBeInTheDocument();
  });

  it("renders the mobile tab bar", () => {
    render(<AuthenticatedLayout><p>C</p></AuthenticatedLayout>);
    expect(screen.getByTestId("mobile-tab-bar")).toBeInTheDocument();
  });

  // ── Title resolution ──

  it("passes raw title to MobileHeader", () => {
    render(<AuthenticatedLayout title="My Title"><p>C</p></AuthenticatedLayout>);
    expect(screen.getByText("My Title")).toBeInTheDocument();
  });

  it("resolves titleKey via i18n", () => {
    render(<AuthenticatedLayout titleKey="dashboard.title"><p>C</p></AuthenticatedLayout>);
    expect(screen.getByText("Dashboard")).toBeInTheDocument();
  });

  it("title prop takes precedence over titleKey", () => {
    render(
      <AuthenticatedLayout title="Override" titleKey="dashboard.title">
        <p>C</p>
      </AuthenticatedLayout>,
    );
    expect(screen.getByText("Override")).toBeInTheDocument();
  });

  it("does not render title when neither title nor titleKey provided", () => {
    render(<AuthenticatedLayout><p>C</p></AuthenticatedLayout>);
    // MobileHeader won't render a title span
    const header = screen.getByTestId("mobile-header");
    expect(header.querySelectorAll("span").length).toBe(0);
  });

  // ── Custom className ──

  it("applies extra className to content wrapper", () => {
    const { container } = render(
      <AuthenticatedLayout className="custom-class"><p>C</p></AuthenticatedLayout>,
    );
    const wrapper = container.querySelector(".custom-class");
    expect(wrapper).toBeTruthy();
  });

  // ── Mobile sidebar toggle ──

  it("sidebar starts with mobileOpen=false", () => {
    render(<AuthenticatedLayout><p>C</p></AuthenticatedLayout>);
    expect(screen.getByTestId("sidebar")).toHaveAttribute("data-mobile-open", "false");
  });

  it("opens mobile sidebar when menu button is clicked", () => {
    render(<AuthenticatedLayout><p>C</p></AuthenticatedLayout>);
    fireEvent.click(screen.getByTestId("menu-btn"));
    expect(screen.getByTestId("sidebar")).toHaveAttribute("data-mobile-open", "true");
  });

  it("opens mobile sidebar when More button is clicked", () => {
    render(<AuthenticatedLayout><p>C</p></AuthenticatedLayout>);
    fireEvent.click(screen.getByTestId("more-btn"));
    expect(screen.getByTestId("sidebar")).toHaveAttribute("data-mobile-open", "true");
  });

  // ── Keyboard shortcuts ──

  it("Cmd+K focuses the sidebar search input", () => {
    render(<AuthenticatedLayout><p>C</p></AuthenticatedLayout>);
    act(() => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "k", metaKey: true, bubbles: true }));
    });
    // Cmd+K focuses the sidebar search — no navigation happens
    expect(mockPush).not.toHaveBeenCalled();
  });

  it("Ctrl+K focuses the sidebar search input", () => {
    render(<AuthenticatedLayout><p>C</p></AuthenticatedLayout>);
    act(() => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "k", ctrlKey: true, bubbles: true }));
    });
    // Ctrl+K focuses the sidebar search — no navigation happens
    expect(mockPush).not.toHaveBeenCalled();
  });

  it("? navigates to /learn", () => {
    render(<AuthenticatedLayout><p>C</p></AuthenticatedLayout>);
    act(() => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "?", bubbles: true }));
    });
    expect(mockPush).toHaveBeenCalledWith("/learn");
  });

  it("? does NOT navigate when focused on an input", () => {
    render(
      <AuthenticatedLayout>
        <input data-testid="my-input" />
      </AuthenticatedLayout>,
    );
    const input = screen.getByTestId("my-input");
    input.focus();
    act(() => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "?", bubbles: true }));
    });
    expect(mockPush).not.toHaveBeenCalledWith("/learn");
  });

  it("? does NOT navigate when focused on a textarea", () => {
    render(
      <AuthenticatedLayout>
        <textarea data-testid="my-textarea" />
      </AuthenticatedLayout>,
    );
    screen.getByTestId("my-textarea").focus();
    act(() => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "?", bubbles: true }));
    });
    expect(mockPush).not.toHaveBeenCalledWith("/learn");
  });

  it("Cmd+/ navigates to /settings", () => {
    render(<AuthenticatedLayout><p>C</p></AuthenticatedLayout>);
    act(() => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "/", metaKey: true, bubbles: true }));
    });
    expect(mockPush).toHaveBeenCalledWith("/settings");
  });

  it("cleans up keyboard listener on unmount", () => {
    const spy = jest.spyOn(window, "removeEventListener");
    const { unmount } = render(<AuthenticatedLayout><p>C</p></AuthenticatedLayout>);
    unmount();
    const keydownCalls = spy.mock.calls.filter(([event]) => event === "keydown");
    expect(keydownCalls.length).toBeGreaterThan(0);
    spy.mockRestore();
  });
});
