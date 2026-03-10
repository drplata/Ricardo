/**
 * Comprehensive tests for useModalAccessibility and useClickOutside hooks.
 */
import { renderHook, act } from "@testing-library/react";
import { useModalAccessibility, useClickOutside } from "../useModalAccessibility";

// ---- Helpers ----

/** Fire a keydown event on document. */
function fireKeyDown(key: string, opts: Partial<KeyboardEvent> = {}) {
  const event = new KeyboardEvent("keydown", {
    key,
    bubbles: true,
    cancelable: true,
    ...opts,
  });
  document.dispatchEvent(event);
  return event;
}

/** Create a mock container with focusable elements. */
function createModalContainer(...elements: HTMLElement[]): HTMLDivElement {
  const container = document.createElement("div");
  container.setAttribute("tabindex", "-1"); // container itself is not in focusable list
  for (const el of elements) {
    container.appendChild(el);
  }
  document.body.appendChild(container);
  return container;
}

function createButton(label: string): HTMLButtonElement {
  const btn = document.createElement("button");
  btn.textContent = label;
  // Make offsetParent non-null by ensuring visibility
  Object.defineProperty(btn, "offsetParent", { get: () => document.body });
  return btn;
}

function createInput(): HTMLInputElement {
  const input = document.createElement("input");
  Object.defineProperty(input, "offsetParent", { get: () => document.body });
  return input;
}

function createLink(): HTMLAnchorElement {
  const a = document.createElement("a");
  a.href = "#";
  Object.defineProperty(a, "offsetParent", { get: () => document.body });
  return a;
}

afterEach(() => {
  document.body.innerHTML = "";
});

// =============================================================================
// useModalAccessibility
// =============================================================================

describe("useModalAccessibility", () => {
  it("returns a ref object", () => {
    const onClose = jest.fn();
    const { result } = renderHook(() => useModalAccessibility(false, onClose));
    expect(result.current).toHaveProperty("current");
  });

  it("focuses the first focusable element when opened", async () => {
    const onClose = jest.fn();
    const btn1 = createButton("First");
    const btn2 = createButton("Second");
    const container = createModalContainer(btn1, btn2);

    const focusSpy = jest.spyOn(btn1, "focus");

    const { result, rerender } = renderHook(
      ({ isOpen }) => useModalAccessibility(isOpen, onClose),
      { initialProps: { isOpen: false } },
    );

    // Attach the ref
    Object.defineProperty(result.current, "current", {
      value: container,
      writable: true,
    });

    // Open the modal
    rerender({ isOpen: true });

    // Wait for requestAnimationFrame
    await new Promise((r) => setTimeout(r, 50));

    expect(focusSpy).toHaveBeenCalled();
  });

  it("focuses the modal container when no focusable elements", async () => {
    const onClose = jest.fn();
    const container = document.createElement("div");
    container.setAttribute("tabindex", "-1");
    document.body.appendChild(container);

    const focusSpy = jest.spyOn(container, "focus");

    const { result, rerender } = renderHook(
      ({ isOpen }) => useModalAccessibility(isOpen, onClose),
      { initialProps: { isOpen: false } },
    );

    Object.defineProperty(result.current, "current", {
      value: container,
      writable: true,
    });

    rerender({ isOpen: true });
    await new Promise((r) => setTimeout(r, 50));

    expect(focusSpy).toHaveBeenCalled();
  });

  it("saves and restores previously focused element on open/close", () => {
    const onClose = jest.fn();
    const externalButton = document.createElement("button");
    document.body.appendChild(externalButton);
    externalButton.focus();

    const focusSpy = jest.spyOn(externalButton, "focus");

    const btn1 = createButton("Inside");
    const container = createModalContainer(btn1);

    const { result, rerender } = renderHook(
      ({ isOpen }) => useModalAccessibility(isOpen, onClose),
      { initialProps: { isOpen: false } },
    );

    Object.defineProperty(result.current, "current", {
      value: container,
      writable: true,
    });

    // Open
    rerender({ isOpen: true });

    // Close — should restore focus
    rerender({ isOpen: false });

    expect(focusSpy).toHaveBeenCalled();
  });

  it("calls onClose when Escape is pressed while open", () => {
    const onClose = jest.fn();
    const { rerender } = renderHook(
      ({ isOpen }) => useModalAccessibility(isOpen, onClose),
      { initialProps: { isOpen: true } },
    );

    fireKeyDown("Escape");
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("does not call onClose when Escape is pressed while closed", () => {
    const onClose = jest.fn();
    renderHook(() => useModalAccessibility(false, onClose));

    fireKeyDown("Escape");
    expect(onClose).not.toHaveBeenCalled();
  });

  it("does not call onClose for non-Escape keys", () => {
    const onClose = jest.fn();
    renderHook(() => useModalAccessibility(true, onClose));

    fireKeyDown("Enter");
    fireKeyDown("Tab");
    fireKeyDown("a");
    expect(onClose).not.toHaveBeenCalled();
  });

  it("traps focus: Tab on last element wraps to first", () => {
    const onClose = jest.fn();
    const btn1 = createButton("First");
    const btn2 = createButton("Second");
    const container = createModalContainer(btn1, btn2);

    const focusSpy = jest.spyOn(btn1, "focus");

    const { result } = renderHook(() => useModalAccessibility(true, onClose));

    Object.defineProperty(result.current, "current", {
      value: container,
      writable: true,
    });

    // Simulate active element is last button
    Object.defineProperty(document, "activeElement", {
      get: () => btn2,
      configurable: true,
    });

    // Tab forward
    const event = fireKeyDown("Tab");

    expect(focusSpy).toHaveBeenCalled();

    // Restore
    Object.defineProperty(document, "activeElement", {
      get: () => document.body,
      configurable: true,
    });
  });

  it("traps focus: Shift+Tab on first element wraps to last", () => {
    const onClose = jest.fn();
    const btn1 = createButton("First");
    const btn2 = createButton("Last");
    const container = createModalContainer(btn1, btn2);

    const focusSpy = jest.spyOn(btn2, "focus");

    const { result } = renderHook(() => useModalAccessibility(true, onClose));

    Object.defineProperty(result.current, "current", {
      value: container,
      writable: true,
    });

    Object.defineProperty(document, "activeElement", {
      get: () => btn1,
      configurable: true,
    });

    fireKeyDown("Tab", { shiftKey: true });

    expect(focusSpy).toHaveBeenCalled();

    Object.defineProperty(document, "activeElement", {
      get: () => document.body,
      configurable: true,
    });
  });

  it("does not trap Tab when focus is in the middle", () => {
    const onClose = jest.fn();
    const btn1 = createButton("First");
    const btn2 = createButton("Middle");
    const btn3 = createButton("Last");
    const container = createModalContainer(btn1, btn2, btn3);

    const firstFocusSpy = jest.spyOn(btn1, "focus");
    const lastFocusSpy = jest.spyOn(btn3, "focus");

    const { result } = renderHook(() => useModalAccessibility(true, onClose));

    Object.defineProperty(result.current, "current", {
      value: container,
      writable: true,
    });

    Object.defineProperty(document, "activeElement", {
      get: () => btn2,
      configurable: true,
    });

    // Tab forward — should NOT call focus on either first or last
    fireKeyDown("Tab");
    expect(firstFocusSpy).not.toHaveBeenCalled();
    // Shift+Tab — should NOT call focus on last
    fireKeyDown("Tab", { shiftKey: true });
    expect(lastFocusSpy).not.toHaveBeenCalled();

    Object.defineProperty(document, "activeElement", {
      get: () => document.body,
      configurable: true,
    });
  });

  it("handles no focusable elements during Tab trap", () => {
    const onClose = jest.fn();
    const container = document.createElement("div");
    document.body.appendChild(container);

    const { result } = renderHook(() => useModalAccessibility(true, onClose));

    Object.defineProperty(result.current, "current", {
      value: container,
      writable: true,
    });

    // Should not throw
    fireKeyDown("Tab");
    fireKeyDown("Tab", { shiftKey: true });
  });

  it("cleans up event listeners when isOpen changes to false", () => {
    const onClose = jest.fn();
    const { rerender } = renderHook(
      ({ isOpen }) => useModalAccessibility(isOpen, onClose),
      { initialProps: { isOpen: true } },
    );

    // Confirm Escape works
    fireKeyDown("Escape");
    expect(onClose).toHaveBeenCalledTimes(1);

    // Close
    rerender({ isOpen: false });

    // Now Escape should not trigger
    fireKeyDown("Escape");
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("handles Tab with no ref attached", () => {
    const onClose = jest.fn();
    renderHook(() => useModalAccessibility(true, onClose));

    // Should not throw when ref.current is null
    fireKeyDown("Tab");
  });

  it("finds all types of focusable elements", () => {
    const onClose = jest.fn();
    const btn = createButton("Button");
    const input = createInput();
    const link = createLink();
    const container = createModalContainer(btn, input, link);

    const { result } = renderHook(() => useModalAccessibility(true, onClose));

    Object.defineProperty(result.current, "current", {
      value: container,
      writable: true,
    });

    // Focus on link (last), Tab should wrap to btn
    Object.defineProperty(document, "activeElement", {
      get: () => link,
      configurable: true,
    });

    const focusSpy = jest.spyOn(btn, "focus");
    fireKeyDown("Tab");
    expect(focusSpy).toHaveBeenCalled();

    Object.defineProperty(document, "activeElement", {
      get: () => document.body,
      configurable: true,
    });
  });

  it("ignores disabled elements in focus trap", () => {
    const onClose = jest.fn();
    const btn = createButton("Active");
    const disabledBtn = createButton("Disabled");
    disabledBtn.disabled = true;
    const container = createModalContainer(btn, disabledBtn);

    const { result } = renderHook(() => useModalAccessibility(true, onClose));

    Object.defineProperty(result.current, "current", {
      value: container,
      writable: true,
    });

    // If on btn (both first and last focusable), Tab should wrap to itself
    Object.defineProperty(document, "activeElement", {
      get: () => btn,
      configurable: true,
    });

    const focusSpy = jest.spyOn(btn, "focus");
    fireKeyDown("Tab");
    expect(focusSpy).toHaveBeenCalled();

    Object.defineProperty(document, "activeElement", {
      get: () => document.body,
      configurable: true,
    });
  });
});

// =============================================================================
// useClickOutside
// =============================================================================

describe("useClickOutside", () => {
  it("calls onClose when clicking outside the ref element", async () => {
    const onClose = jest.fn();
    const container = document.createElement("div");
    document.body.appendChild(container);

    const ref = { current: container };

    renderHook(() => useClickOutside(ref, onClose, true));

    // Wait for the 10ms delay
    await new Promise((r) => setTimeout(r, 20));

    // Click outside
    const event = new MouseEvent("mousedown", { bubbles: true });
    document.dispatchEvent(event);

    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("does not call onClose when clicking inside the ref element", async () => {
    const onClose = jest.fn();
    const container = document.createElement("div");
    const child = document.createElement("span");
    container.appendChild(child);
    document.body.appendChild(container);

    const ref = { current: container };

    renderHook(() => useClickOutside(ref, onClose, true));

    await new Promise((r) => setTimeout(r, 20));

    // Click inside — on the child
    const event = new MouseEvent("mousedown", { bubbles: true });
    Object.defineProperty(event, "target", { value: child });
    container.dispatchEvent(event);

    expect(onClose).not.toHaveBeenCalled();
  });

  it("does not register listener when isOpen is false", async () => {
    const onClose = jest.fn();
    const container = document.createElement("div");
    document.body.appendChild(container);

    const ref = { current: container };

    renderHook(() => useClickOutside(ref, onClose, false));

    await new Promise((r) => setTimeout(r, 20));

    document.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));

    expect(onClose).not.toHaveBeenCalled();
  });

  it("cleans up listener when isOpen changes to false", async () => {
    const onClose = jest.fn();
    const container = document.createElement("div");
    document.body.appendChild(container);

    const ref = { current: container };

    const { rerender } = renderHook(
      ({ isOpen }) => useClickOutside(ref, onClose, isOpen),
      { initialProps: { isOpen: true } },
    );

    await new Promise((r) => setTimeout(r, 20));

    // Close
    rerender({ isOpen: false });

    // Wait for cleanup
    await new Promise((r) => setTimeout(r, 20));

    document.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
    expect(onClose).not.toHaveBeenCalled();
  });

  it("cleans up timeout on unmount before delay fires", () => {
    const onClose = jest.fn();
    const container = document.createElement("div");
    document.body.appendChild(container);

    const ref = { current: container };

    const { unmount } = renderHook(() => useClickOutside(ref, onClose, true));

    // Unmount immediately — before 10ms delay
    unmount();

    // No errors expected
  });

  it("does not call onClose when ref is null", async () => {
    const onClose = jest.fn();
    const ref = { current: null };

    renderHook(() => useClickOutside(ref, onClose, true));

    await new Promise((r) => setTimeout(r, 20));

    document.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));

    expect(onClose).not.toHaveBeenCalled();
  });
});
