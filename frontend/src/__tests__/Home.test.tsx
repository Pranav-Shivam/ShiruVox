import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Home } from "../pages/Home";

describe("Home", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows backend status once the health check resolves", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ success: true, message: "Service healthy.", data: { status: "ok" } }),
      })
    );

    render(
      <MemoryRouter>
        <Home />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText(/backend status: ok/i)).toBeInTheDocument());
  });
});
