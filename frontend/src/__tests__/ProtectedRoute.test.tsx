import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, beforeEach } from "vitest";

import { AuthProvider } from "../auth/AuthContext";
import { ProtectedRoute } from "../auth/ProtectedRoute";
import { ToastProvider } from "../components/ToastContext";

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <ToastProvider>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<div>Login Page</div>} />
            <Route
              path="/home"
              element={
                <ProtectedRoute>
                  <div>Home Page</div>
                </ProtectedRoute>
              }
            />
          </Routes>
        </AuthProvider>
      </ToastProvider>
    </MemoryRouter>
  );
}

describe("ProtectedRoute", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("redirects to /login when there is no token", () => {
    renderAt("/home");

    expect(screen.getByText("Login Page")).toBeInTheDocument();
  });

  it("renders children when a token is present", () => {
    localStorage.setItem("shiruvox_token", "fake-token");

    renderAt("/home");

    expect(screen.getByText("Home Page")).toBeInTheDocument();
  });
});
