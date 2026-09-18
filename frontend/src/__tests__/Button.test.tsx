import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Button } from "../components/ui/Button";

describe("Button", () => {
  it("renders children and applies the primary variant by default styling hook classes", () => {
    render(<Button>Save</Button>);
    const button = screen.getByRole("button", { name: "Save" });
    expect(button).toHaveClass("border-border");
  });

  it("applies the primary variant's accent classes", () => {
    render(<Button variant="primary">Send</Button>);
    expect(screen.getByRole("button", { name: "Send" })).toHaveClass("bg-accent");
  });

  it("applies the danger variant's classes", () => {
    render(<Button variant="danger">Delete</Button>);
    expect(screen.getByRole("button", { name: "Delete" })).toHaveClass("bg-danger-bg");
  });

  it("respects the disabled prop", () => {
    render(<Button disabled>Busy</Button>);
    expect(screen.getByRole("button", { name: "Busy" })).toBeDisabled();
  });
});
