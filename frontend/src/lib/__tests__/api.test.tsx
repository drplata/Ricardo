/**
 * Tests for the auth store (Zustand) in api.ts.
 */

// We need to test the actual zustand store, so don't mock it
// But we DO need to mock axios
jest.mock("axios", () => {
  const mockAxiosInstance = {
    get: jest.fn(),
    post: jest.fn(),
    patch: jest.fn(),
    delete: jest.fn(),
    interceptors: {
      request: { use: jest.fn() },
      response: { use: jest.fn() },
    },
    defaults: { headers: { common: {} } },
  };
  return {
    __esModule: true,
    default: {
      create: jest.fn(() => mockAxiosInstance),
    },
  };
});

jest.mock("zustand/middleware", () => ({
  persist: (fn: any) => fn,
}));

// We need the actual zustand create
import { useAuthStore } from "@/lib/api";

describe("useAuthStore", () => {
  beforeEach(() => {
    // Reset the store between tests
    useAuthStore.getState().logout();
  });

  it("starts with unauthenticated state", () => {
    const state = useAuthStore.getState();
    expect(state.token).toBeNull();
    expect(state.user).toBeNull();
    expect(state.isAuthenticated).toBe(false);
  });

  it("login() sets token, user, and isAuthenticated", () => {
    const user = {
      id: "1",
      email: "test@test.com",
      name: "Test User",
      subscription_tier: "pro",
      is_admin: false,
      is_super_admin: false,
    };

    useAuthStore.getState().login("jwt-token", "refresh-token", user);

    const state = useAuthStore.getState();
    expect(state.token).toBe("jwt-token");
    expect(state.refreshToken).toBe("refresh-token");
    expect(state.user).toEqual(user);
    expect(state.isAuthenticated).toBe(true);
  });

  it("logout() clears all auth data", () => {
    const user = {
      id: "1",
      email: "test@test.com",
      name: "Test",
      subscription_tier: "free",
      is_admin: false,
      is_super_admin: false,
    };

    useAuthStore.getState().login("token", "refresh", user);
    expect(useAuthStore.getState().isAuthenticated).toBe(true);

    useAuthStore.getState().logout();

    const state = useAuthStore.getState();
    expect(state.token).toBeNull();
    expect(state.refreshToken).toBeNull();
    expect(state.user).toBeNull();
    expect(state.isAuthenticated).toBe(false);
  });

  it("setUser() updates only the user", () => {
    const user = {
      id: "1",
      email: "test@test.com",
      name: "Test",
      subscription_tier: "free",
      is_admin: false,
      is_super_admin: false,
    };

    useAuthStore.getState().login("token", "refresh", user);

    const updatedUser = { ...user, name: "Updated Name", subscription_tier: "pro" };
    useAuthStore.getState().setUser(updatedUser);

    const state = useAuthStore.getState();
    expect(state.user?.name).toBe("Updated Name");
    expect(state.user?.subscription_tier).toBe("pro");
    expect(state.token).toBe("token"); // token unchanged
  });
});
