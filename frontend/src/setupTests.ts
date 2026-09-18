import "@testing-library/jest-dom/vitest";

// jsdom doesn't implement matchMedia; ThemeProvider (src/theme/ThemeContext.tsx)
// calls it to resolve the "system" theme, so any test rendering a component
// wrapped in ThemeProvider needs this stub.
if (typeof window !== "undefined" && !window.matchMedia) {
  window.matchMedia = (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  });
}
