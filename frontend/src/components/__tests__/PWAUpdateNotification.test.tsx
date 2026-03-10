import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";

// ── Mocks ────────────────────────────────────────────────
const mockApplyUpdate = jest.fn();
let mockUpdateAvailable = false;

jest.mock("@/hooks/usePWA", () => ({
  usePWA: () => ({
    canInstall: false,
    isInstalled: false,
    updateAvailable: mockUpdateAvailable,
    installApp: jest.fn(),
    applyUpdate: mockApplyUpdate,
    dismissInstall: jest.fn(),
  }),
}));

// ── Import after mocks ──────────────────────────────────
import { PWAUpdateNotification } from "../PWAUpdateNotification";

describe("PWAUpdateNotification", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockUpdateAvailable = false;
  });

  it("renders nothing when no update available", () => {
    const { container } = render(<PWAUpdateNotification />);
    expect(container.firstChild).toBeNull();
  });

  it("renders update banner when update available", () => {
    mockUpdateAvailable = true;
    render(<PWAUpdateNotification />);

    expect(
      screen.getByText("A new version is available.")
    ).toBeInTheDocument();
    expect(screen.getByText("Update")).toBeInTheDocument();
  });

  it("calls applyUpdate when Update button clicked", () => {
    mockUpdateAvailable = true;
    render(<PWAUpdateNotification />);

    fireEvent.click(screen.getByText("Update"));
    expect(mockApplyUpdate).toHaveBeenCalledTimes(1);
  });
});
