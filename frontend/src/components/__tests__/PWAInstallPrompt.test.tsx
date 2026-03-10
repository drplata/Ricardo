import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";

// ── Mocks ────────────────────────────────────────────────
const mockInstallApp = jest.fn();
const mockDismissInstall = jest.fn();
let mockCanInstall = false;

jest.mock("@/hooks/usePWA", () => ({
  usePWA: () => ({
    canInstall: mockCanInstall,
    isInstalled: false,
    updateAvailable: false,
    installApp: mockInstallApp,
    applyUpdate: jest.fn(),
    dismissInstall: mockDismissInstall,
  }),
}));

// ── Import after mocks ──────────────────────────────────
import { PWAInstallPrompt } from "../PWAInstallPrompt";

describe("PWAInstallPrompt", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockCanInstall = false;
  });

  it("renders nothing when canInstall is false", () => {
    const { container } = render(<PWAInstallPrompt />);
    expect(container.firstChild).toBeNull();
  });

  it("renders install banner when canInstall is true", () => {
    mockCanInstall = true;
    render(<PWAInstallPrompt />);

    expect(screen.getByText("Install Strategy Investor")).toBeInTheDocument();
    expect(
      screen.getByText(/Add to your home screen/)
    ).toBeInTheDocument();
    expect(screen.getByText("Install")).toBeInTheDocument();
    expect(screen.getByText("Not now")).toBeInTheDocument();
  });

  it("calls installApp when Install button clicked", () => {
    mockCanInstall = true;
    render(<PWAInstallPrompt />);

    fireEvent.click(screen.getByText("Install"));
    expect(mockInstallApp).toHaveBeenCalledTimes(1);
  });

  it("calls dismissInstall when Not now clicked", () => {
    mockCanInstall = true;
    render(<PWAInstallPrompt />);

    fireEvent.click(screen.getByText("Not now"));
    expect(mockDismissInstall).toHaveBeenCalledTimes(1);
  });
});
