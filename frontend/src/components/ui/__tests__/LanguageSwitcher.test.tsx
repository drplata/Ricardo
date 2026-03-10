/**
 * Tests for LanguageSwitcher component.
 */
import React from "react";
import { render, screen, fireEvent } from "@/test-utils";

// Mock phosphor icons
jest.mock("@phosphor-icons/react", () => ({
  GlobeHemisphereWest: ({ className }: any) => <span data-testid="globe" className={className} />,
}));

import { LanguageSwitcher } from "../LanguageSwitcher";

describe("LanguageSwitcher", () => {
  it("renders the globe icon", () => {
    render(<LanguageSwitcher />);
    expect(screen.getByTestId("globe")).toBeInTheDocument();
  });

  it("shows locale code when not compact", () => {
    render(<LanguageSwitcher />);
    expect(screen.getByText("EN")).toBeInTheDocument();
  });

  it("hides locale code when compact", () => {
    render(<LanguageSwitcher compact />);
    expect(screen.queryByText("EN")).not.toBeInTheDocument();
  });

  it("has change language aria-label", () => {
    render(<LanguageSwitcher />);
    expect(screen.getByLabelText("Change language")).toBeInTheDocument();
  });

  it("opens dropdown when clicked", () => {
    render(<LanguageSwitcher />);
    fireEvent.click(screen.getByLabelText("Change language"));
    expect(screen.getByText("English")).toBeInTheDocument();
    expect(screen.getByText("Español")).toBeInTheDocument();
    expect(screen.getByText("Français")).toBeInTheDocument();
    expect(screen.getByText("Deutsch")).toBeInTheDocument();
    expect(screen.getByText("Português")).toBeInTheDocument();
  });

  it("shows checkmark for current locale", () => {
    render(<LanguageSwitcher />);
    fireEvent.click(screen.getByLabelText("Change language"));
    // The English option should have the checkmark
    const englishButton = screen.getByText("English").closest("button");
    expect(englishButton?.textContent).toContain("✓");
  });

  it("closes dropdown on second click", () => {
    render(<LanguageSwitcher />);
    const button = screen.getByLabelText("Change language");
    fireEvent.click(button);
    expect(screen.getByText("English")).toBeInTheDocument();
    fireEvent.click(button);
    expect(screen.queryByText("Español")).not.toBeInTheDocument();
  });

  it("selects a new locale and closes dropdown", () => {
    render(<LanguageSwitcher />);
    fireEvent.click(screen.getByLabelText("Change language"));
    fireEvent.click(screen.getByText("Español"));
    // Dropdown should close
    expect(screen.queryByText("English")).not.toBeInTheDocument();
    // Locale code should update
    expect(screen.getByText("ES")).toBeInTheDocument();
  });
});
