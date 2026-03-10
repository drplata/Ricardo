/**
 * Tests for ScreenReaderAnnouncer and useAnnounce.
 */
import React from "react";
import { render, screen, act } from "@testing-library/react";
import { renderHook } from "@testing-library/react";
import { ScreenReaderAnnouncer, useAnnounce } from "../ScreenReaderAnnouncer";

function Wrapper({ children }: { children: React.ReactNode }) {
  return <ScreenReaderAnnouncer>{children}</ScreenReaderAnnouncer>;
}

describe("ScreenReaderAnnouncer", () => {
  beforeEach(() => {
    jest.useFakeTimers();
  });

  afterEach(() => {
    jest.useRealTimers();
  });

  it("renders children", () => {
    render(
      <ScreenReaderAnnouncer>
        <p>Content</p>
      </ScreenReaderAnnouncer>,
    );
    expect(screen.getByText("Content")).toBeInTheDocument();
  });

  it("renders aria-live region", () => {
    render(
      <ScreenReaderAnnouncer>
        <p>Content</p>
      </ScreenReaderAnnouncer>,
    );
    expect(screen.getByRole("status")).toBeInTheDocument();
  });

  it("announce shows message in live region", () => {
    function TestComponent() {
      const announce = useAnnounce();
      return (
        <button onClick={() => announce("3 results found")}>Announce</button>
      );
    }

    render(
      <ScreenReaderAnnouncer>
        <TestComponent />
      </ScreenReaderAnnouncer>,
    );

    act(() => {
      screen.getByText("Announce").click();
      // requestAnimationFrame is called, so advance timers
      jest.runAllTimers();
    });

    expect(screen.getByRole("status")).toHaveTextContent("3 results found");
  });

  it("auto-clears message after 5 seconds", () => {
    function TestComponent() {
      const announce = useAnnounce();
      return (
        <button onClick={() => announce("Temporary message")}>
          Announce
        </button>
      );
    }

    render(
      <ScreenReaderAnnouncer>
        <TestComponent />
      </ScreenReaderAnnouncer>,
    );

    act(() => {
      screen.getByText("Announce").click();
      jest.runAllTimers();
    });

    expect(screen.getByRole("status")).toHaveTextContent("Temporary message");

    act(() => {
      jest.advanceTimersByTime(5000);
    });

    expect(screen.getByRole("status")).toHaveTextContent("");
  });
});

describe("useAnnounce outside provider", () => {
  it("returns a no-op function", () => {
    const { result } = renderHook(() => useAnnounce());
    // Should not throw
    expect(() => result.current("test")).not.toThrow();
  });
});
