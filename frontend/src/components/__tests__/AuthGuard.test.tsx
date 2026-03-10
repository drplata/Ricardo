/**
 * Tests for AuthGuard component.
 */
import React from "react";
import { render, screen } from "@testing-library/react";

// Mock next/navigation
const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
}));

// Mock phosphor icons
jest.mock("@phosphor-icons/react", () => ({
  CircleNotch: ({ className }: { className?: string }) => (
    <span data-testid="spinner" className={className} />
  ),
}));

// Mock auth store with controllable state
let mockAuthState = {
  user: null as any,
  isAuthenticated: false,
  _hasHydrated: true,
};

jest.mock("@/lib/api", () => ({
  useAuthStore: (selector?: any) => {
    return selector ? selector(mockAuthState) : mockAuthState;
  },
}));

import { AuthGuard } from "../AuthGuard";

describe("AuthGuard", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockAuthState = {
      user: null,
      isAuthenticated: false,
      _hasHydrated: true,
    };
  });

  it("shows spinner when not hydrated", () => {
    mockAuthState._hasHydrated = false;
    render(<AuthGuard><p>Protected</p></AuthGuard>);
    expect(screen.getByTestId("spinner")).toBeInTheDocument();
    expect(screen.queryByText("Protected")).not.toBeInTheDocument();
  });

  it("redirects to /login when not authenticated", () => {
    mockAuthState._hasHydrated = true;
    mockAuthState.isAuthenticated = false;
    render(<AuthGuard><p>Protected</p></AuthGuard>);
    expect(mockPush).toHaveBeenCalledWith("/login");
  });

  it("renders children when authenticated", () => {
    mockAuthState._hasHydrated = true;
    mockAuthState.isAuthenticated = true;
    mockAuthState.user = { id: "1", is_admin: false };
    render(<AuthGuard><p>Protected</p></AuthGuard>);
    expect(screen.getByText("Protected")).toBeInTheDocument();
  });

  it("redirects non-admin to /dashboard when requireAdmin=true", () => {
    mockAuthState._hasHydrated = true;
    mockAuthState.isAuthenticated = true;
    mockAuthState.user = { id: "1", is_admin: false };
    render(<AuthGuard requireAdmin><p>Admin Content</p></AuthGuard>);
    expect(mockPush).toHaveBeenCalledWith("/dashboard");
  });

  it("renders children for admin when requireAdmin=true", () => {
    mockAuthState._hasHydrated = true;
    mockAuthState.isAuthenticated = true;
    mockAuthState.user = { id: "1", is_admin: true };
    render(<AuthGuard requireAdmin><p>Admin Content</p></AuthGuard>);
    expect(screen.getByText("Admin Content")).toBeInTheDocument();
  });

  it("renders null for unauthenticated (after hydration)", () => {
    mockAuthState._hasHydrated = true;
    mockAuthState.isAuthenticated = false;
    const { container } = render(<AuthGuard><p>Protected</p></AuthGuard>);
    expect(container.innerHTML).toBe("");
  });
});
