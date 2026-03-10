/**
 * Tests for ConfirmDialog component.
 */
import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";

// Mock framer-motion to render children directly
jest.mock("framer-motion", () => ({
  motion: {
    div: React.forwardRef(({ children, ...props }: any, ref: any) => (
      <div ref={ref} {...props}>
        {children}
      </div>
    )),
  },
  AnimatePresence: ({ children }: any) => <>{children}</>,
}));

// Mock phosphor icons
jest.mock("@phosphor-icons/react", () => ({
  Warning: () => <span data-testid="icon-warning" />,
  Trash: () => <span data-testid="icon-trash" />,
  ShieldCheck: () => <span data-testid="icon-shield" />,
}));

// Mock the modal accessibility hook
jest.mock("@/hooks/useModalAccessibility", () => ({
  useModalAccessibility: () => React.createRef(),
}));

import { ConfirmDialog } from "../ConfirmDialog";

describe("ConfirmDialog", () => {
  const defaultProps = {
    open: true,
    onConfirm: jest.fn(),
    onCancel: jest.fn(),
    title: "Delete Item?",
    description: "This action cannot be undone.",
  };

  beforeEach(() => {
    jest.clearAllMocks();
  });

  it("renders title and description when open", () => {
    render(<ConfirmDialog {...defaultProps} />);
    expect(screen.getByText("Delete Item?")).toBeInTheDocument();
    expect(screen.getByText("This action cannot be undone.")).toBeInTheDocument();
  });

  it("does not render when open is false", () => {
    render(<ConfirmDialog {...defaultProps} open={false} />);
    expect(screen.queryByText("Delete Item?")).not.toBeInTheDocument();
  });

  it("renders default button labels", () => {
    render(<ConfirmDialog {...defaultProps} />);
    expect(screen.getByText("Confirm")).toBeInTheDocument();
    expect(screen.getByText("Cancel")).toBeInTheDocument();
  });

  it("renders custom button labels", () => {
    render(
      <ConfirmDialog
        {...defaultProps}
        confirmLabel="Yes, Delete"
        cancelLabel="No, Keep"
      />,
    );
    expect(screen.getByText("Yes, Delete")).toBeInTheDocument();
    expect(screen.getByText("No, Keep")).toBeInTheDocument();
  });

  it("calls onConfirm when confirm button clicked", () => {
    render(<ConfirmDialog {...defaultProps} />);
    fireEvent.click(screen.getByText("Confirm"));
    expect(defaultProps.onConfirm).toHaveBeenCalledTimes(1);
  });

  it("calls onCancel when cancel button clicked", () => {
    render(<ConfirmDialog {...defaultProps} />);
    fireEvent.click(screen.getByText("Cancel"));
    expect(defaultProps.onCancel).toHaveBeenCalledTimes(1);
  });

  it("disables confirm button and shows Processing when isPending", () => {
    render(<ConfirmDialog {...defaultProps} isPending={true} />);
    expect(screen.getByText("Processing…")).toBeInTheDocument();
    const btn = screen.getByText("Processing…").closest("button");
    expect(btn).toBeDisabled();
    // Cancel should also be disabled
    const cancelBtn = screen.getByText("Cancel").closest("button");
    expect(cancelBtn).toBeDisabled();
  });

  it("renders danger variant by default", () => {
    render(<ConfirmDialog {...defaultProps} />);
    expect(screen.getByTestId("icon-trash")).toBeInTheDocument();
  });

  it("renders warning variant", () => {
    render(<ConfirmDialog {...defaultProps} variant="warning" />);
    expect(screen.getByTestId("icon-warning")).toBeInTheDocument();
  });

  it("renders info variant", () => {
    render(<ConfirmDialog {...defaultProps} variant="info" />);
    expect(screen.getByTestId("icon-shield")).toBeInTheDocument();
  });

  it("renders children content", () => {
    render(
      <ConfirmDialog {...defaultProps}>
        <p>Extra content</p>
      </ConfirmDialog>,
    );
    expect(screen.getByText("Extra content")).toBeInTheDocument();
  });

  it("has alertdialog role", () => {
    render(<ConfirmDialog {...defaultProps} />);
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
  });
});
