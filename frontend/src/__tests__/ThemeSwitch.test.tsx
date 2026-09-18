import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ThemeSwitch } from "../components/ui/ThemeSwitch";
import { ThemeProvider } from "../theme/ThemeContext";

describe("ThemeSwitch", () => {
  it("marks the active theme option as checked and switches on click", () => {
    render(
      <ThemeProvider>
        <ThemeSwitch />
      </ThemeProvider>
    );

    const darkOption = screen.getByRole("radio", { name: "Dark" });
    expect(darkOption).toHaveAttribute("aria-checked", "false");

    fireEvent.click(darkOption);

    expect(darkOption).toHaveAttribute("aria-checked", "true");
  });
});
