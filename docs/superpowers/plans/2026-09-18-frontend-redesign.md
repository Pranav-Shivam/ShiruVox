# Frontend Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a light/dark/system theme system, a small shared design-token + UI-primitive layer, and working on-screen markdown rendering, then apply all three across every page/component in `frontend/src`.

**Architecture:** CSS custom-property tokens (swapped via a `.dark` class on `<html>`, driven by a `ThemeProvider`) consumed by hand-rolled primitives in `src/components/ui/`. A shared `parseAndSanitizeMarkdown` helper (extracted from the existing PDF-export pipeline) powers a new `MarkdownMessage` component used wherever LLM-generated text is displayed.

**Tech Stack:** React 19, Tailwind v4 (`@tailwindcss/vite`), `marked` + `dompurify` (already installed), new: `lucide-react`, `@tailwindcss/typography`. Vitest + Testing Library for tests.

**Spec:** `docs/superpowers/specs/2026-09-18-frontend-redesign-design.md`

## Global Constraints

- Every touched file must use token classes (`bg-bg`, `bg-surface`, `bg-surface-raised`, `border-border`, `border-border-strong`, `text-fg`, `text-fg-muted`, `bg-accent`, `text-accent-fg`) for neutral chrome — never raw `gray-*`/`white` literals.
- Semantic/fixed-hue accents (status badges, persona colors, diff-row highlights) keep literal Tailwind colors (red/green/yellow/purple/blue/amber) but must add an explicit `dark:` variant pair — these are the one exception to the "no raw color literals" rule, per the spec's rejected-alternatives reasoning (tokenizing every one-off hue isn't worth it).
- No live Mermaid rendering on-screen. Fenced ` ```mermaid ` blocks render as plain code blocks in chat/explanation text.
- **Do not change accessible names, visible text, placeholder text, or `aria-label` values** in any file that has an existing test (`DictationButton.test.tsx`, `Home.test.tsx`, `PrReview.test.tsx`, `VideoCall.test.tsx`, `AudioLibrary.test.tsx`, `ProtectedRoute.test.tsx`). Only classNames, wrapper markup, and icons may change in those files. Each task below names the exact strings that must survive untouched.
- `AudioPlayer.tsx` is out of scope — it's an intentionally fixed dark "media player" skin (slate/indigo), not part of the neutral token system. Do not touch it.
- After every task: run `npm run build` (in `frontend/`) to typecheck, and `npm test` to confirm the full suite is still green, before committing.

---

## Task 1: Dependencies + design tokens

**Files:**
- Modify: `frontend/package.json`
- Modify: `frontend/src/index.css`

**Interfaces:**
- Produces: Tailwind utility classes `bg-bg`, `bg-surface`, `bg-surface-raised`, `border-border`, `border-border-strong`, `text-fg`, `text-fg-muted`, `bg-accent`, `bg-accent-hover`, `text-accent-fg`, `bg-danger-bg`, `text-danger-fg`, `bg-success-bg`, `text-success-fg`, `bg-warning-bg`, `text-warning-fg`, `bg-info-bg`, `text-info-fg`. A `dark:` variant (via `@custom-variant`). `prose`/`prose-invert` from the typography plugin. All later tasks consume these class names.

- [ ] **Step 1: Install new dependencies**

```bash
cd frontend
npm install lucide-react
npm install -D @tailwindcss/typography
```

- [ ] **Step 2: Replace `src/index.css` with token definitions**

Replace the entire file (currently just `@import "tailwindcss";`) with:

```css
@import "tailwindcss";
@plugin "@tailwindcss/typography";

@custom-variant dark (&:where(.dark, .dark *));

:root {
  --color-bg: #f8fafc;
  --color-surface: #ffffff;
  --color-surface-raised: #f1f5f9;
  --color-border: #e2e8f0;
  --color-border-strong: #cbd5e1;
  --color-fg: #0f172a;
  --color-fg-muted: #64748b;
  --color-accent: #4f46e5;
  --color-accent-hover: #4338ca;
  --color-accent-fg: #ffffff;
  --color-danger-bg: #fef2f2;
  --color-danger-fg: #b91c1c;
  --color-success-bg: #f0fdf4;
  --color-success-fg: #15803d;
  --color-warning-bg: #fefce8;
  --color-warning-fg: #a16207;
  --color-info-bg: #eff6ff;
  --color-info-fg: #1d4ed8;
}

.dark {
  --color-bg: #020617;
  --color-surface: #0f172a;
  --color-surface-raised: #1e293b;
  --color-border: #334155;
  --color-border-strong: #475569;
  --color-fg: #f1f5f9;
  --color-fg-muted: #94a3b8;
  --color-accent: #6366f1;
  --color-accent-hover: #818cf8;
  --color-accent-fg: #ffffff;
  --color-danger-bg: #450a0a;
  --color-danger-fg: #fca5a5;
  --color-success-bg: #052e16;
  --color-success-fg: #86efac;
  --color-warning-bg: #422006;
  --color-warning-fg: #fde047;
  --color-info-bg: #172554;
  --color-info-fg: #93c5fd;
}

@theme inline {
  --color-bg: var(--color-bg);
  --color-surface: var(--color-surface);
  --color-surface-raised: var(--color-surface-raised);
  --color-border: var(--color-border);
  --color-border-strong: var(--color-border-strong);
  --color-fg: var(--color-fg);
  --color-fg-muted: var(--color-fg-muted);
  --color-accent: var(--color-accent);
  --color-accent-hover: var(--color-accent-hover);
  --color-accent-fg: var(--color-accent-fg);
  --color-danger-bg: var(--color-danger-bg);
  --color-danger-fg: var(--color-danger-fg);
  --color-success-bg: var(--color-success-bg);
  --color-success-fg: var(--color-success-fg);
  --color-warning-bg: var(--color-warning-bg);
  --color-warning-fg: var(--color-warning-fg);
  --color-info-bg: var(--color-info-bg);
  --color-info-fg: var(--color-info-fg);
}

body {
  background-color: var(--color-bg);
  color: var(--color-fg);
}
```

- [ ] **Step 3: Verify the build picks up the new tokens**

Run: `npm run build`
Expected: build succeeds with no Tailwind/PostCSS errors. (No visual check yet — nothing consumes the tokens until Task 3 onward.)

- [ ] **Step 4: Commit**

```bash
git add frontend/package.json frontend/package-lock.json frontend/src/index.css
git commit -m "feat(frontend): add design tokens, lucide-react, tailwind typography plugin"
```

---

## Task 2: ThemeProvider

**Files:**
- Create: `frontend/src/theme/ThemeContext.tsx`
- Create: `frontend/src/__tests__/ThemeContext.test.tsx`
- Modify: `frontend/src/main.tsx`

**Interfaces:**
- Consumes: nothing (self-contained).
- Produces: `ThemeProvider` (component), `useTheme(): { theme: "light" | "dark" | "system"; resolvedTheme: "light" | "dark"; setTheme: (t: Theme) => void }`, exported `Theme` type. Task 3's `ThemeSwitch` consumes `useTheme`.

- [ ] **Step 1: Write the failing test**

Create `frontend/src/__tests__/ThemeContext.test.tsx`:

```tsx
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ThemeProvider, useTheme } from "../theme/ThemeContext";

function Consumer() {
  const { theme, resolvedTheme, setTheme } = useTheme();
  return (
    <div>
      <span data-testid="theme">{theme}</span>
      <span data-testid="resolved">{resolvedTheme}</span>
      <button onClick={() => setTheme("dark")}>set dark</button>
    </div>
  );
}

function stubMatchMedia(prefersDark: boolean) {
  const listeners: Array<(e: MediaQueryListEvent) => void> = [];
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockImplementation((query: string) => ({
      matches: prefersDark,
      media: query,
      addEventListener: (_: string, cb: (e: MediaQueryListEvent) => void) => listeners.push(cb),
      removeEventListener: vi.fn(),
    }))
  );
  return { fire: (matches: boolean) => listeners.forEach((cb) => cb({ matches } as MediaQueryListEvent)) };
}

describe("ThemeProvider", () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.classList.remove("dark");
    document.documentElement.removeAttribute("data-theme");
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("defaults to system and resolves from matchMedia", () => {
    stubMatchMedia(true);
    render(
      <ThemeProvider>
        <Consumer />
      </ThemeProvider>
    );

    expect(screen.getByTestId("theme")).toHaveTextContent("system");
    expect(screen.getByTestId("resolved")).toHaveTextContent("dark");
    expect(document.documentElement.classList.contains("dark")).toBe(true);
  });

  it("persists an explicit choice to localStorage and applies it", () => {
    stubMatchMedia(false);
    render(
      <ThemeProvider>
        <Consumer />
      </ThemeProvider>
    );

    fireEvent.click(screen.getByText("set dark"));

    expect(localStorage.getItem("shiruvox-theme")).toBe("dark");
    expect(screen.getByTestId("resolved")).toHaveTextContent("dark");
    expect(document.documentElement.classList.contains("dark")).toBe(true);
  });

  it("follows OS changes live while in system mode", () => {
    const { fire } = stubMatchMedia(false);
    render(
      <ThemeProvider>
        <Consumer />
      </ThemeProvider>
    );

    expect(screen.getByTestId("resolved")).toHaveTextContent("light");
    fire(true);
    expect(screen.getByTestId("resolved")).toHaveTextContent("dark");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npx vitest run src/__tests__/ThemeContext.test.tsx`
Expected: FAIL — `Cannot find module '../theme/ThemeContext'`

- [ ] **Step 3: Write `ThemeContext.tsx`**

Create `frontend/src/theme/ThemeContext.tsx`:

```tsx
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

export type Theme = "light" | "dark" | "system";

const STORAGE_KEY = "shiruvox-theme";

type ThemeContextValue = {
  theme: Theme;
  resolvedTheme: "light" | "dark";
  setTheme: (theme: Theme) => void;
};

const ThemeContext = createContext<ThemeContextValue | undefined>(undefined);

function readStoredTheme(): Theme {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored === "light" || stored === "dark" || stored === "system") return stored;
  } catch {
    // localStorage unavailable - fall back to system
  }
  return "system";
}

function systemPrefersDark(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-color-scheme: dark)").matches;
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<Theme>(() => readStoredTheme());
  const [systemDark, setSystemDark] = useState<boolean>(() => systemPrefersDark());

  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const handleChange = (e: MediaQueryListEvent) => setSystemDark(e.matches);
    media.addEventListener("change", handleChange);
    return () => media.removeEventListener("change", handleChange);
  }, []);

  const resolvedTheme = theme === "system" ? (systemDark ? "dark" : "light") : theme;

  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle("dark", resolvedTheme === "dark");
    root.setAttribute("data-theme", resolvedTheme);
  }, [resolvedTheme]);

  function setTheme(next: Theme) {
    setThemeState(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // localStorage unavailable - theme choice just won't persist across reloads
    }
  }

  const value = useMemo(() => ({ theme, resolvedTheme, setTheme }), [theme, resolvedTheme]);

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used within a ThemeProvider");
  return ctx;
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `npx vitest run src/__tests__/ThemeContext.test.tsx`
Expected: PASS (3 tests)

- [ ] **Step 5: Wire `ThemeProvider` into the app root**

In `frontend/src/main.tsx`, wrap `<App />`:

```tsx
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { ThemeProvider } from './theme/ThemeContext.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider>
      <App />
    </ThemeProvider>
  </StrictMode>,
)
```

- [ ] **Step 6: Run full suite, confirm nothing else broke**

Run: `npm test`
Expected: all tests PASS

- [ ] **Step 7: Commit**

```bash
git add frontend/src/theme frontend/src/__tests__/ThemeContext.test.tsx frontend/src/main.tsx
git commit -m "feat(frontend): add ThemeProvider (light/dark/system)"
```

---

## Task 3: Primitives — Button, Badge

**Files:**
- Create: `frontend/src/components/ui/Button.tsx`
- Create: `frontend/src/components/ui/Badge.tsx`
- Create: `frontend/src/__tests__/Button.test.tsx`

**Interfaces:**
- Consumes: token classes from Task 1.
- Produces: `Button({variant, size, ...props})`, `Badge({tone, children})` — consumed by every task from Task 7 onward.

No `IconButton` primitive — every button in this app carries a text label (several are locked in by existing tests), so there's no icon-only button anywhere in the rollout to justify one. Icons that do appear (nav, theme switch, send) sit alongside text or inside `ThemeSwitch`'s own bespoke radio-button markup, not behind a shared icon-only wrapper.

- [ ] **Step 1: Write the failing test**

Create `frontend/src/__tests__/Button.test.tsx`:

```tsx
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npx vitest run src/__tests__/Button.test.tsx`
Expected: FAIL — `Cannot find module '../components/ui/Button'`

- [ ] **Step 3: Write the primitives**

Create `frontend/src/components/ui/Button.tsx`:

```tsx
import type { ButtonHTMLAttributes } from "react";

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
type ButtonSize = "sm" | "md";

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary: "bg-accent text-accent-fg hover:bg-accent-hover",
  secondary: "border border-border text-fg hover:bg-surface-raised",
  ghost: "text-fg-muted hover:bg-surface-raised hover:text-fg",
  danger: "bg-danger-bg text-danger-fg hover:opacity-90",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "px-2 py-1 text-xs",
  md: "px-4 py-2 text-sm",
};

export type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
};

export function Button({ variant = "secondary", size = "md", className = "", type, ...props }: ButtonProps) {
  return (
    <button
      type={type ?? "button"}
      className={`rounded-md font-medium transition disabled:cursor-not-allowed disabled:opacity-50 ${VARIANT_CLASSES[variant]} ${SIZE_CLASSES[size]} ${className}`}
      {...props}
    />
  );
}
```

Create `frontend/src/components/ui/Badge.tsx`:

```tsx
import type { ReactNode } from "react";

type BadgeTone = "neutral" | "success" | "warning" | "danger" | "info";

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: "bg-surface-raised text-fg-muted",
  success: "bg-success-bg text-success-fg",
  warning: "bg-warning-bg text-warning-fg",
  danger: "bg-danger-bg text-danger-fg",
  info: "bg-info-bg text-info-fg",
};

export function Badge({ tone = "neutral", children }: { tone?: BadgeTone; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${TONE_CLASSES[tone]}`}>
      {children}
    </span>
  );
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `npx vitest run src/__tests__/Button.test.tsx`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/ui/Button.tsx frontend/src/components/ui/Badge.tsx frontend/src/__tests__/Button.test.tsx
git commit -m "feat(frontend): add Button, Badge primitives"
```

---

## Task 4: Primitives — Input, Textarea, Select, Card

**Files:**
- Create: `frontend/src/components/ui/Input.tsx`
- Create: `frontend/src/components/ui/Textarea.tsx`
- Create: `frontend/src/components/ui/Select.tsx`
- Create: `frontend/src/components/ui/Card.tsx`

**Interfaces:**
- Consumes: token classes from Task 1.
- Produces: `Input`, `Textarea`, `Select`, `Card` — thin styled wrappers around their native elements, forwarding all native props. Consumed from Task 8 onward.

These are trivial styled pass-throughs with no behavior of their own (native `<input>`/`<textarea>`/`<select>`/`<div>` already have full a11y and browser test coverage); their correctness is verified by the components that use them in later tasks, so this task's deliverable is checked by typecheck + build rather than a dedicated unit test.

- [ ] **Step 1: Write `Input.tsx`**

```tsx
import type { InputHTMLAttributes } from "react";

export function Input({ className = "", ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={`rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg placeholder:text-fg-muted focus:border-accent focus:outline-none disabled:opacity-50 ${className}`}
      {...props}
    />
  );
}
```

- [ ] **Step 2: Write `Textarea.tsx`**

```tsx
import type { TextareaHTMLAttributes } from "react";

export function Textarea({ className = "", ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={`rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg placeholder:text-fg-muted focus:border-accent focus:outline-none disabled:opacity-50 ${className}`}
      {...props}
    />
  );
}
```

- [ ] **Step 3: Write `Select.tsx`**

```tsx
import type { SelectHTMLAttributes } from "react";

export function Select({ className = "", children, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={`rounded-md border border-border bg-surface px-2 py-1 text-sm text-fg focus:border-accent focus:outline-none disabled:opacity-50 ${className}`}
      {...props}
    >
      {children}
    </select>
  );
}
```

- [ ] **Step 4: Write `Card.tsx`**

```tsx
import type { HTMLAttributes } from "react";

export function Card({ className = "", ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={`rounded-lg border border-border bg-surface ${className}`} {...props} />;
}
```

- [ ] **Step 5: Verify build**

Run: `npm run build`
Expected: succeeds with no type errors.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/ui/Input.tsx frontend/src/components/ui/Textarea.tsx frontend/src/components/ui/Select.tsx frontend/src/components/ui/Card.tsx
git commit -m "feat(frontend): add Input, Textarea, Select, Card primitives"
```

---

## Task 5: ThemeSwitch

**Files:**
- Create: `frontend/src/components/ui/ThemeSwitch.tsx`
- Create: `frontend/src/__tests__/ThemeSwitch.test.tsx`

**Interfaces:**
- Consumes: `useTheme` from `../../theme/ThemeContext` (Task 2).
- Produces: `ThemeSwitch` component — consumed by `Layout` in Task 7.

- [ ] **Step 1: Write the failing test**

Create `frontend/src/__tests__/ThemeSwitch.test.tsx`:

```tsx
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npx vitest run src/__tests__/ThemeSwitch.test.tsx`
Expected: FAIL — `Cannot find module '../components/ui/ThemeSwitch'`

- [ ] **Step 3: Write `ThemeSwitch.tsx`**

```tsx
import { Monitor, Moon, Sun } from "lucide-react";

import { useTheme, type Theme } from "../../theme/ThemeContext";

const OPTIONS: { value: Theme; label: string; icon: typeof Sun }[] = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
  { value: "system", label: "System", icon: Monitor },
];

export function ThemeSwitch() {
  const { theme, setTheme } = useTheme();
  return (
    <div
      className="inline-flex items-center gap-0.5 rounded-md border border-border bg-surface p-0.5"
      role="radiogroup"
      aria-label="Theme"
    >
      {OPTIONS.map(({ value, label, icon: Icon }) => (
        <button
          key={value}
          type="button"
          role="radio"
          aria-checked={theme === value}
          aria-label={label}
          title={label}
          onClick={() => setTheme(value)}
          className={`flex h-7 w-7 items-center justify-center rounded transition ${
            theme === value ? "bg-accent text-accent-fg" : "text-fg-muted hover:bg-surface-raised hover:text-fg"
          }`}
        >
          <Icon size={14} aria-hidden="true" />
        </button>
      ))}
    </div>
  );
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `npx vitest run src/__tests__/ThemeSwitch.test.tsx`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/ui/ThemeSwitch.tsx frontend/src/__tests__/ThemeSwitch.test.tsx
git commit -m "feat(frontend): add ThemeSwitch primitive"
```

---

## Task 6: Shared markdown helper + MarkdownMessage

**Files:**
- Create: `frontend/src/lib/markdown.ts`
- Create: `frontend/src/lib/markdown.test.ts`
- Modify: `frontend/src/lib/exportPdf.ts`
- Create: `frontend/src/components/ui/MarkdownMessage.tsx`
- Create: `frontend/src/__tests__/MarkdownMessage.test.tsx`

**Interfaces:**
- Consumes: nothing new (marked/DOMPurify already installed).
- Produces: `parseAndSanitizeMarkdown(markdown: string): string` (sync) from `lib/markdown.ts`, reused by `exportPdf.ts`'s existing `renderMarkdownToSafeHtml`. `MarkdownMessage({content, className})` component — consumed by `ChatPanel` (Task 8) and `ExplanationPanel`/`StudyPanel` (Task 9).

- [ ] **Step 1: Write the failing test for the extracted helper**

Create `frontend/src/lib/markdown.test.ts`:

```ts
import { describe, expect, it } from "vitest";

import { parseAndSanitizeMarkdown } from "./markdown";

describe("parseAndSanitizeMarkdown", () => {
  it("parses markdown and strips script tags and inline event handlers", () => {
    const html = parseAndSanitizeMarkdown(
      "# Title\n\n<script>window.__pwned = true;</script>\n\n<img src=\"x\" onerror=\"window.__pwned = true\">\n\nSome **bold** text."
    );

    expect(html.toLowerCase()).not.toContain("<script");
    expect(html.toLowerCase()).not.toContain("onerror");
    expect(html).toContain("<h1");
    expect(html).toContain("<strong>bold</strong>");
  });

  it("converts single newlines to line breaks (gfm breaks mode)", () => {
    const html = parseAndSanitizeMarkdown("line one\nline two");
    expect(html).toContain("<br");
  });

  it("leaves fenced mermaid blocks as plain code, unrendered", () => {
    const html = parseAndSanitizeMarkdown("```mermaid\ngraph TD;\nA-->B;\n```");
    expect(html).toContain("<code");
    expect(html).not.toContain("<svg");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npx vitest run src/lib/markdown.test.ts`
Expected: FAIL — `Cannot find module './markdown'`

- [ ] **Step 3: Extract the helper into `lib/markdown.ts`**

Create `frontend/src/lib/markdown.ts`:

```ts
import DOMPurify from "dompurify";
import { marked } from "marked";

marked.setOptions({ breaks: true, gfm: true });

export const MARKDOWN_SANITIZE_CONFIG = {
  ADD_TAGS: ["div", "span"],
  ADD_ATTR: ["id", "class", "style", "data-*"],
  FORCE_BODY: false,
};

/**
 * Parses Markdown to sanitized HTML. Fenced ```mermaid blocks are left as
 * plain code -- callers that need rendered diagrams (PDF export) layer
 * that on top via `renderMarkdownToSafeHtml` in exportPdf.ts.
 */
export function parseAndSanitizeMarkdown(markdown: string): string {
  const rawHtml = marked.parse(markdown) as string;
  return DOMPurify.sanitize(rawHtml, MARKDOWN_SANITIZE_CONFIG);
}
```

- [ ] **Step 4: Run the new test to verify it passes**

Run: `npx vitest run src/lib/markdown.test.ts`
Expected: PASS (3 tests)

- [ ] **Step 5: Refactor `exportPdf.ts` to reuse the extracted helper (no behavior change)**

In `frontend/src/lib/exportPdf.ts`:

Replace:
```ts
import DOMPurify from "dompurify";
import { marked } from "marked";
import mermaid from "mermaid";
```
with:
```ts
import DOMPurify from "dompurify";
import mermaid from "mermaid";

import { parseAndSanitizeMarkdown } from "./markdown";
```

Delete these two lines (now owned by `lib/markdown.ts`):
```ts
marked.setOptions({ breaks: true, gfm: true });
```
and the `HTML_SANITIZE_CONFIG` constant block:
```ts
const HTML_SANITIZE_CONFIG = {
  ADD_TAGS: ["div", "span"],
  ADD_ATTR: ["id", "class", "style", "data-*"],
  FORCE_BODY: false,
};
```

Inside `renderMarkdownToSafeHtml`, replace:
```ts
  const rawHtml = await marked.parse(withPlaceholders);
  let safeHtml = DOMPurify.sanitize(rawHtml, HTML_SANITIZE_CONFIG);
```
with:
```ts
  let safeHtml = parseAndSanitizeMarkdown(withPlaceholders);
```

- [ ] **Step 6: Run the existing PDF export test suite to confirm no regression**

Run: `npx vitest run src/lib/exportPdf.test.ts`
Expected: PASS — same 4+ tests as before, unchanged.

- [ ] **Step 7: Write the failing test for `MarkdownMessage`**

Create `frontend/src/__tests__/MarkdownMessage.test.tsx`:

```tsx
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { MarkdownMessage } from "../components/ui/MarkdownMessage";

describe("MarkdownMessage", () => {
  it("renders markdown as formatted HTML instead of raw syntax", () => {
    render(<MarkdownMessage content={"**bold** and a list:\n- one\n- two"} />);

    expect(screen.getByText("bold").tagName).toBe("STRONG");
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
  });

  it("strips script tags", () => {
    const { container } = render(<MarkdownMessage content={'<script>window.__x = 1</script>hello'} />);
    expect(container.querySelector("script")).toBeNull();
    expect(container.textContent).toContain("hello");
  });
});
```

- [ ] **Step 8: Run test to verify it fails**

Run: `npx vitest run src/__tests__/MarkdownMessage.test.tsx`
Expected: FAIL — `Cannot find module '../components/ui/MarkdownMessage'`

- [ ] **Step 9: Write `MarkdownMessage.tsx`**

```tsx
import { useMemo } from "react";

import { parseAndSanitizeMarkdown } from "../../lib/markdown";

export function MarkdownMessage({ content, className = "" }: { content: string; className?: string }) {
  const html = useMemo(() => parseAndSanitizeMarkdown(content), [content]);
  return (
    <div
      className={`prose prose-sm max-w-none prose-neutral dark:prose-invert prose-p:my-1 prose-pre:bg-surface-raised prose-code:text-fg ${className}`}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}
```

- [ ] **Step 10: Run test to verify it passes**

Run: `npx vitest run src/__tests__/MarkdownMessage.test.tsx`
Expected: PASS (2 tests)

- [ ] **Step 11: Run full suite**

Run: `npm test`
Expected: all tests PASS, including unchanged `exportPdf.test.ts`.

- [ ] **Step 12: Commit**

```bash
git add frontend/src/lib/markdown.ts frontend/src/lib/markdown.test.ts frontend/src/lib/exportPdf.ts frontend/src/components/ui/MarkdownMessage.tsx frontend/src/__tests__/MarkdownMessage.test.tsx
git commit -m "feat(frontend): extract shared markdown sanitizer, add MarkdownMessage"
```

---

## Task 7: Layout redesign + AudioLibrary nav integration

**Files:**
- Modify: `frontend/src/components/Layout.tsx`
- Modify: `frontend/src/pages/AudioLibrary.tsx`

**Interfaces:**
- Consumes: `ThemeSwitch` (Task 5), token classes (Task 1).
- Produces: no new exports; `Layout` behavior (children rendering, nav routes) unchanged.

**Existing-test constraint:** `AudioLibrary.test.tsx` asserts `screen.getByText(/no tracks yet/i)`, `screen.getByText(/drop your audio files here/i)`, `screen.findByText("song.mp3")`, `screen.getByRole("region", {name: /audio player/i})`. Do not change any of that text; only wrap the page in `Layout`.

- [ ] **Step 1: Replace `Layout.tsx`**

```tsx
import type { ReactNode } from "react";
import { FolderOpen, GitPullRequest, Headphones, LogOut, Mic, Search, Video } from "lucide-react";
import { NavLink, useNavigate } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { ThemeSwitch } from "./ui/ThemeSwitch";

const NAV_ITEMS = [
  { to: "/sources", label: "Sources", icon: FolderOpen },
  { to: "/search", label: "Search", icon: Search },
  { to: "/audio", label: "Audio", icon: Headphones },
  { to: "/videocall", label: "Video Call", icon: Video },
  { to: "/pr-review", label: "PR Review", icon: GitPullRequest },
  { to: "/voice", label: "Voice", icon: Mic },
];

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition ${
    isActive ? "bg-accent text-accent-fg" : "text-fg-muted hover:bg-surface-raised hover:text-fg"
  }`;

export function Layout({ children }: { children: ReactNode }) {
  const { logout } = useAuth();
  const navigate = useNavigate();

  function handleLogout() {
    logout();
    navigate("/login", { replace: true });
  }

  return (
    <div className="flex min-h-screen bg-bg">
      <aside className="flex w-56 flex-shrink-0 flex-col border-r border-border bg-surface p-4">
        <h1 className="px-3 text-lg font-semibold text-fg">ShiruVox</h1>
        <nav className="mt-6 flex-1 space-y-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} className={navLinkClass}>
              <Icon size={16} aria-hidden="true" />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-4 flex items-center justify-between px-1">
          <ThemeSwitch />
        </div>
        <button
          type="button"
          onClick={handleLogout}
          className="mt-3 flex items-center gap-2.5 rounded-md px-3 py-2 text-left text-sm font-medium text-fg-muted hover:bg-surface-raised hover:text-fg"
        >
          <LogOut size={16} aria-hidden="true" />
          Log out
        </button>
      </aside>
      <main className="min-w-0 flex-1 overflow-y-auto">{children}</main>
    </div>
  );
}
```

- [ ] **Step 2: Wrap `AudioLibrary` in `Layout`**

In `frontend/src/pages/AudioLibrary.tsx`:

Add the import:
```tsx
import { Layout } from "../components/Layout";
```

Change the outer element of the returned JSX from:
```tsx
    <div className="min-h-screen bg-gradient-to-br from-slate-950 to-slate-900 text-slate-100">
```
to:
```tsx
    <Layout>
    <div className="h-full overflow-y-auto bg-gradient-to-br from-slate-950 to-slate-900 text-slate-100">
```

And close it by changing the final:
```tsx
    </div>
  );
}
```
to:
```tsx
    </div>
    </Layout>
  );
}
```

Leave every other line of `AudioLibrary.tsx` — text, classNames, structure — untouched. This page intentionally keeps its own fixed-dark aesthetic; only nav integration changes.

Also update the file's leading comment, which is now stale (it claims the page intentionally stays outside `Layout`, which is no longer true after this step). Replace:
```tsx
// Standalone page: intentionally does NOT import Layout/App routing so this
// module can compile and run on its own, ahead of being wired into the
// shared shell (see task brief). It ports the drag-drop upload zone from
// github.com/Pranav-Shivam/AudioPlayer's App.js, re-skinned with Tailwind.
```
with:
```tsx
// Ports the drag-drop upload zone from github.com/Pranav-Shivam/AudioPlayer's
// App.js, re-skinned with Tailwind. Keeps its own fixed-dark aesthetic
// (like AudioPlayer.tsx) rather than the neutral light/dark token system.
```

- [ ] **Step 3: Run the AudioLibrary test suite to confirm text/roles survived**

Run: `npx vitest run src/__tests__/AudioLibrary.test.tsx`
Expected: PASS (2 tests, unchanged)

- [ ] **Step 4: Manual check**

Run: `npm run dev`, open `/sources` and `/audio`. Confirm: sidebar shows icons next to each nav label, a 3-way theme switch above "Log out", clicking each theme option changes the whole app (`/audio`'s own dark hero stays visually similar since it was already dark). Confirm `/audio` now shows the sidebar nav.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/Layout.tsx frontend/src/pages/AudioLibrary.tsx
git commit -m "feat(frontend): redesign Layout with icons + theme switch, add AudioLibrary to nav shell"
```

---

## Task 8: ChatPanel + personas

**Files:**
- Modify: `frontend/src/components/ChatPanel.tsx`
- Modify: `frontend/src/lib/personas.ts`

**Interfaces:**
- Consumes: `Button`, `Badge`, `Select`, `Input`, `MarkdownMessage` (Tasks 3, 4, 6).
- Produces: no new exports.

No existing test covers `ChatPanel` or `personas.ts` — no text-preservation constraint here, but keep existing behavior (streaming, dual-mode, export) unchanged; only classNames/markup/imports change.

- [ ] **Step 1: Replace `personas.ts`**

```ts
// Mirrors the hardcoded PERSONAS dict in backend/app/chat/persona.py.
// Not fetched from an API — there's no list-personas route, so this is kept
// in sync by hand. Dual-learner mode always uses lucas + marcus (the
// backend's default pairing).

export type Persona = {
  id: string;
  name: string;
  level: string;
  colorClass: string;
};

export const PERSONAS: Persona[] = [
  {
    id: "pranav",
    name: "Pranav",
    level: "expert",
    colorClass:
      "bg-purple-50 border-purple-200 text-purple-900 dark:bg-purple-950/40 dark:border-purple-800 dark:text-purple-200",
  },
  {
    id: "lucas",
    name: "Lucas",
    level: "beginner",
    colorClass:
      "bg-blue-50 border-blue-200 text-blue-900 dark:bg-blue-950/40 dark:border-blue-800 dark:text-blue-200",
  },
  {
    id: "marcus",
    name: "Marcus",
    level: "advanced",
    colorClass:
      "bg-amber-50 border-amber-200 text-amber-900 dark:bg-amber-950/40 dark:border-amber-800 dark:text-amber-200",
  },
];

export function personaById(id: string | null | undefined): Persona | undefined {
  return PERSONAS.find((p) => p.id === id);
}
```

- [ ] **Step 2: Replace `ChatPanel.tsx`**

```tsx
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Send } from "lucide-react";

import {
  exportConversation,
  getMessages,
  listConversations,
  streamChatMessage,
  streamDualLearner,
  type Citation,
  type MessageItem,
} from "../lib/api";
import { exportMarkdownAsPdf } from "../lib/exportPdf";
import { PERSONAS, personaById } from "../lib/personas";
import { Badge } from "./ui/Badge";
import { Button } from "./ui/Button";
import { Input } from "./ui/Input";
import { MarkdownMessage } from "./ui/MarkdownMessage";
import { Select } from "./ui/Select";

function CitationChips({ citations }: { citations: Citation[] }) {
  if (!citations || citations.length === 0) return null;
  return (
    <div className="mt-1 flex flex-wrap gap-1">
      {citations.map((c) => (
        <Badge key={c.chunk_id}>
          {c.page_number != null
            ? `p. ${c.page_number}`
            : c.timestamp_seconds != null
              ? `${Math.floor(c.timestamp_seconds / 60)}:${String(Math.floor(c.timestamp_seconds % 60)).padStart(2, "0")}`
              : "source"}
        </Badge>
      ))}
    </div>
  );
}

function MessageBubble({ message }: { message: MessageItem }) {
  const persona = personaById(message.persona_id);
  const isUser = message.role === "user";
  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      <div
        className={`max-w-[80%] rounded-lg border px-3 py-2 text-sm ${
          isUser ? "border-accent bg-accent text-accent-fg" : persona ? persona.colorClass : "border-border bg-surface text-fg"
        }`}
      >
        {!isUser && (
          <p className="mb-0.5 text-[11px] font-semibold uppercase tracking-wide opacity-70">
            {persona ? persona.name : "Assistant"}
          </p>
        )}
        <MarkdownMessage content={message.content} className={isUser ? "prose-invert" : ""} />
        {message.status === "failed" && <p className="mt-1 text-[11px] text-danger-fg">Failed to generate.</p>}
        <CitationChips citations={message.citations} />
      </div>
    </div>
  );
}

export function ChatPanel({ sourceType, sourceId }: { sourceType: string; sourceId: string }) {
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [dualMode, setDualMode] = useState(false);
  const [personaId, setPersonaId] = useState<string>("");
  const [provider, setProvider] = useState<string>("openai");
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);

  const [streamingSingle, setStreamingSingle] = useState<string | null>(null);
  const [streamingDual, setStreamingDual] = useState<Record<string, string>>({});

  const scrollRef = useRef<HTMLDivElement | null>(null);

  async function loadConversation() {
    setLoadingHistory(true);
    try {
      const convRes = await listConversations();
      const match = convRes.data.find((c) => c.source_type === sourceType && c.source_id === sourceId);
      if (match) {
        setConversationId(match.id);
        const msgsRes = await getMessages(match.id, 1, 100);
        setMessages(msgsRes.data.items);
      } else {
        setConversationId(null);
        setMessages([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load conversation.");
    } finally {
      setLoadingHistory(false);
    }
  }

  useEffect(() => {
    loadConversation();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sourceType, sourceId]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
  }, [messages, streamingSingle, streamingDual]);

  async function handleSendSingle(e: FormEvent) {
    e.preventDefault();
    const content = input.trim();
    if (!content || sending) return;

    setError(null);
    setSending(true);
    setInput("");
    setStreamingSingle("");
    setMessages((prev) => [
      ...prev,
      { id: `local-${Date.now()}`, role: "user", persona_id: null, content, citations: [], status: "ready" },
    ]);

    try {
      await streamChatMessage(sourceType, sourceId, { content, persona_id: personaId || null, provider }, (chunk) => {
        setStreamingSingle((prev) => (prev ?? "") + chunk);
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Message failed to send.");
    } finally {
      setStreamingSingle(null);
      setSending(false);
      await loadConversation();
    }
  }

  async function handleSendDual(e: FormEvent) {
    e.preventDefault();
    if (sending) return;

    setError(null);
    setSending(true);
    const userMessage = input.trim();
    setInput("");
    setStreamingDual({});
    if (userMessage) {
      setMessages((prev) => [
        ...prev,
        { id: `local-${Date.now()}`, role: "user", persona_id: null, content: userMessage, citations: [], status: "ready" },
      ]);
    }

    try {
      await streamDualLearner(sourceType, sourceId, { user_message: userMessage || null, provider }, (frame) => {
        setStreamingDual((prev) => ({ ...prev, [frame.persona]: (prev[frame.persona] ?? "") + frame.delta }));
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Dual-learner turn failed.");
    } finally {
      setStreamingDual({});
      setSending(false);
      await loadConversation();
    }
  }

  async function handleExport() {
    if (!conversationId) return;
    try {
      const markdown = await exportConversation(conversationId);
      const blob = new Blob([markdown], { type: "text/markdown" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `conversation-${conversationId}.md`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed.");
    }
  }

  async function handleExportPdf() {
    if (!conversationId) return;
    try {
      const markdown = await exportConversation(conversationId);
      await exportMarkdownAsPdf(markdown, `Conversation ${conversationId}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "PDF export failed.");
    }
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-border px-4 py-2">
        <div className="flex items-center gap-3">
          <label className="flex items-center gap-1.5 text-sm text-fg-muted">
            <input type="checkbox" checked={dualMode} onChange={(e) => setDualMode(e.target.checked)} />
            Dual-learner mode
          </label>
          {!dualMode && (
            <Select value={personaId} onChange={(e) => setPersonaId(e.target.value)}>
              <option value="">Default tutor</option>
              {PERSONAS.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.level})
                </option>
              ))}
            </Select>
          )}
          <Select value={provider} onChange={(e) => setProvider(e.target.value)}>
            <option value="openai">OpenAI</option>
            <option value="anthropic">Anthropic</option>
            <option value="gemini">Gemini</option>
            <option value="ollama">Ollama</option>
          </Select>
        </div>
        <div className="flex items-center gap-2">
          <Button size="sm" onClick={handleExport} disabled={!conversationId}>
            Export Markdown
          </Button>
          <Button size="sm" onClick={handleExportPdf} disabled={!conversationId}>
            Export as PDF
          </Button>
        </div>
      </div>

      <div ref={scrollRef} className="flex-1 space-y-3 overflow-y-auto px-4 py-3">
        {loadingHistory ? (
          <p className="text-sm text-fg-muted">Loading conversation...</p>
        ) : messages.length === 0 && !streamingSingle && Object.keys(streamingDual).length === 0 ? (
          <p className="text-sm text-fg-muted">No messages yet. Say hello.</p>
        ) : null}

        {messages.map((m) => (
          <MessageBubble key={m.id} message={m} />
        ))}

        {streamingSingle !== null && (
          <MessageBubble
            message={{
              id: "streaming-single",
              role: "assistant",
              persona_id: personaId || null,
              content: streamingSingle || "...",
              citations: [],
              status: "ready",
            }}
          />
        )}

        {Object.entries(streamingDual).map(([pid, text]) => (
          <MessageBubble
            key={`streaming-${pid}`}
            message={{ id: `streaming-${pid}`, role: "assistant", persona_id: pid, content: text, citations: [], status: "ready" }}
          />
        ))}
      </div>

      {error && <p className="border-t border-danger-fg/20 bg-danger-bg px-4 py-2 text-sm text-danger-fg">{error}</p>}

      <form onSubmit={dualMode ? handleSendDual : handleSendSingle} className="flex gap-2 border-t border-border p-3">
        <Input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={dualMode ? "Message both personas (optional)..." : "Ask a question..."}
          className="flex-1"
        />
        <Button type="submit" variant="primary" disabled={sending || (!dualMode && !input.trim())}>
          <span className="flex items-center gap-1.5">
            <Send size={14} aria-hidden="true" />
            {sending ? "Sending..." : "Send"}
          </span>
        </Button>
      </form>
    </div>
  );
}
```

- [ ] **Step 3: Verify build + full suite**

Run: `npm run build && npm test`
Expected: both succeed.

- [ ] **Step 4: Manual check**

Run: `npm run dev`, open a source's chat tab. Send a message containing `**bold**` and a `- list`. Confirm it renders formatted, not as raw asterisks/dashes. Toggle dark mode and confirm persona bubble colors stay readable.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/ChatPanel.tsx frontend/src/lib/personas.ts
git commit -m "feat(frontend): redesign ChatPanel with tokens/primitives, render markdown in messages"
```

---

## Task 9: NotesPanel, ExplanationPanel, StudyPanel

**Files:**
- Modify: `frontend/src/components/NotesPanel.tsx`
- Modify: `frontend/src/components/ExplanationPanel.tsx`
- Modify: `frontend/src/components/StudyPanel.tsx`

**Interfaces:**
- Consumes: `Button`, `Input`, `Textarea`, `Badge`, `MarkdownMessage` (Tasks 3, 4, 6).
- Produces: no new exports.

No existing tests cover these three files.

- [ ] **Step 1: Replace `NotesPanel.tsx`**

```tsx
import { useEffect, useRef, useState } from "react";

import { DictationButton } from "./DictationButton";
import { getNote, updateNote } from "../lib/api";
import { exportMarkdownAsPdf } from "../lib/exportPdf";
import { Button } from "./ui/Button";
import { Textarea } from "./ui/Textarea";

type SaveState = "idle" | "saving" | "saved" | "error";

export function NotesPanel({ sourceType, sourceId }: { sourceType: string; sourceId: string }) {
  const [content, setContent] = useState("");
  const [loading, setLoading] = useState(true);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [pdfError, setPdfError] = useState<string | null>(null);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    getNote(sourceType, sourceId)
      .then((res) => {
        if (!cancelled) setContent(res.data.content);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [sourceType, sourceId]);

  function scheduleSave(nextContent: string) {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(async () => {
      setSaveState("saving");
      try {
        await updateNote(sourceType, sourceId, nextContent);
        setSaveState("saved");
      } catch {
        setSaveState("error");
      }
    }, 800);
  }

  function handleChange(value: string) {
    setContent(value);
    scheduleSave(value);
  }

  function handleInsertDictatedText(cleanedText: string) {
    const next = content.trim().length > 0 ? `${content}\n${cleanedText}` : cleanedText;
    setContent(next);
    scheduleSave(next);
  }

  async function handleSaveNow() {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    setSaveState("saving");
    try {
      await updateNote(sourceType, sourceId, content);
      setSaveState("saved");
    } catch {
      setSaveState("error");
    }
  }

  async function handleExportPdf() {
    setPdfError(null);
    try {
      await exportMarkdownAsPdf(content, `Note - ${sourceType} ${sourceId}`);
    } catch (err) {
      setPdfError(err instanceof Error ? err.message : "PDF export failed.");
    }
  }

  if (loading) {
    return <p className="p-4 text-sm text-fg-muted">Loading notes...</p>;
  }

  return (
    <div className="flex h-full flex-col p-4">
      <div className="mb-2 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-fg">Notes</h3>
        <div className="flex items-center gap-2">
          <span className="text-xs text-fg-muted">
            {saveState === "saving" && "Saving..."}
            {saveState === "saved" && "Saved"}
            {saveState === "error" && "Failed to save"}
          </span>
          <Button size="sm" onClick={handleSaveNow}>
            Save now
          </Button>
          <Button size="sm" onClick={handleExportPdf} disabled={!content.trim()}>
            Export as PDF
          </Button>
          <DictationButton onInsertText={handleInsertDictatedText} />
        </div>
      </div>
      {pdfError && <p className="mb-2 text-xs text-danger-fg">{pdfError}</p>}
      <Textarea
        value={content}
        onChange={(e) => handleChange(e.target.value)}
        placeholder="Jot down notes about this source..."
        className="min-h-[200px] flex-1 resize-none"
      />
    </div>
  );
}
```

- [ ] **Step 2: Replace `ExplanationPanel.tsx`**

```tsx
import { useEffect, useState } from "react";

import { getVideoBlocks, type VideoBlock } from "../lib/api";
import { Badge } from "./ui/Badge";
import { Button } from "./ui/Button";
import { Input } from "./ui/Input";
import { MarkdownMessage } from "./ui/MarkdownMessage";

function formatTimestamp(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const hrs = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }
  return `${mins}:${String(secs).padStart(2, "0")}`;
}

export function ExplanationPanel({ videoId }: { videoId: string }) {
  const [blocks, setBlocks] = useState<VideoBlock[]>([]);
  const [blockIndex, setBlockIndex] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    setBlockIndex(0);
    getVideoBlocks(videoId)
      .then((res) => {
        if (!cancelled) setBlocks(res.data.blocks);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load explanation.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [videoId]);

  const block = blocks[blockIndex];
  const blockCount = blocks.length;

  function goToBlock(next: number) {
    if (next < 0 || next >= blockCount) return;
    setBlockIndex(next);
  }

  const keyTerms = block?.key_terms
    ? block.key_terms
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean)
    : [];

  return (
    <div className="flex h-full flex-col p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-fg">Explanation</h3>
        {blockCount > 0 && (
          <div className="flex items-center gap-2">
            <Button size="sm" onClick={() => goToBlock(blockIndex - 1)} disabled={blockIndex <= 0}>
              Prev
            </Button>
            <div className="flex items-center gap-1 text-xs text-fg-muted">
              <span>Block</span>
              <Input
                type="number"
                min={1}
                max={blockCount}
                value={blockIndex + 1}
                onChange={(e) => {
                  const value = Number(e.target.value);
                  if (Number.isFinite(value)) goToBlock(Math.floor(value) - 1);
                }}
                className="w-14 px-1.5 py-1 text-center text-xs"
              />
              <span>of {blockCount}</span>
            </div>
            <Button size="sm" onClick={() => goToBlock(blockIndex + 1)} disabled={blockIndex >= blockCount - 1}>
              Next
            </Button>
          </div>
        )}
      </div>

      <div className="flex-1 overflow-y-auto">
        {loading && (
          <p className="text-sm text-fg-muted">
            Generating explanation... on first view this covers the entire video, split into blocks, and
            may take anywhere from a few seconds to a couple of minutes for longer videos since it can
            require several AI calls over the full transcript.
          </p>
        )}
        {error && <p className="text-sm text-danger-fg">{error}</p>}
        {!loading && !error && block && (
          <div className="space-y-4">
            {block.start_seconds !== null && (
              <p className="text-xs text-fg-muted">
                {formatTimestamp(block.start_seconds)}
                {block.end_seconds !== null ? ` - ${formatTimestamp(block.end_seconds)}` : ""}
              </p>
            )}
            <div>
              <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-fg-muted">Explanation</h4>
              <MarkdownMessage content={block.explanation} />
            </div>
            {keyTerms.length > 0 && (
              <div>
                <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-fg-muted">Key Terms</h4>
                <div className="flex flex-wrap gap-1.5">
                  {keyTerms.map((term) => (
                    <Badge key={term}>{term}</Badge>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
        {!loading && !error && !block && <p className="text-sm text-fg-muted">No explanation available for this video yet.</p>}
      </div>
    </div>
  );
}
```

- [ ] **Step 3: Replace `StudyPanel.tsx`**

```tsx
import { useEffect, useState } from "react";

import { getPageSummary, type PageSummary } from "../lib/api";
import { Badge } from "./ui/Badge";
import { Button } from "./ui/Button";
import { Input } from "./ui/Input";
import { MarkdownMessage } from "./ui/MarkdownMessage";

export function StudyPanel({ documentId, pageCount }: { documentId: string; pageCount: number | null }) {
  const [pageNumber, setPageNumber] = useState(1);
  const [cache, setCache] = useState<Record<number, PageSummary>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const summary = cache[pageNumber];
  const maxPage = pageCount && pageCount > 0 ? pageCount : null;

  useEffect(() => {
    if (cache[pageNumber]) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    getPageSummary(documentId, pageNumber)
      .then((res) => {
        if (cancelled) return;
        setCache((prev) => ({ ...prev, [pageNumber]: res.data }));
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load page summary.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [documentId, pageNumber]);

  function goToPage(next: number) {
    if (next < 1) return;
    if (maxPage && next > maxPage) return;
    setPageNumber(next);
  }

  const keyTerms = summary?.key_terms
    ? summary.key_terms
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean)
    : [];

  return (
    <div className="flex h-full flex-col p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-fg">Study</h3>
        <div className="flex items-center gap-2">
          <Button size="sm" onClick={() => goToPage(pageNumber - 1)} disabled={pageNumber <= 1}>
            Prev
          </Button>
          <div className="flex items-center gap-1 text-xs text-fg-muted">
            <span>Page</span>
            <Input
              type="number"
              min={1}
              max={maxPage ?? undefined}
              value={pageNumber}
              onChange={(e) => {
                const value = Number(e.target.value);
                if (Number.isFinite(value)) goToPage(Math.floor(value));
              }}
              className="w-14 px-1.5 py-1 text-center text-xs"
            />
            {maxPage && <span>of {maxPage}</span>}
          </div>
          <Button size="sm" onClick={() => goToPage(pageNumber + 1)} disabled={maxPage != null && pageNumber >= maxPage}>
            Next
          </Button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto">
        {loading && !summary && <p className="text-sm text-fg-muted">Generating explanation... this can take a few seconds on first view.</p>}
        {error && <p className="text-sm text-danger-fg">{error}</p>}
        {!loading && !error && summary && (
          <div className="space-y-4">
            <div>
              <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-fg-muted">Explanation</h4>
              <MarkdownMessage content={summary.explanation} />
            </div>
            {keyTerms.length > 0 && (
              <div>
                <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-fg-muted">Key Terms</h4>
                <div className="flex flex-wrap gap-1.5">
                  {keyTerms.map((term) => (
                    <Badge key={term}>{term}</Badge>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
        {!loading && !error && !summary && <p className="text-sm text-fg-muted">No summary available for this page.</p>}
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Verify build + full suite**

Run: `npm run build && npm test`
Expected: both succeed.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/NotesPanel.tsx frontend/src/components/ExplanationPanel.tsx frontend/src/components/StudyPanel.tsx
git commit -m "feat(frontend): redesign Notes/Explanation/Study panels, render markdown in explanations"
```

---

## Task 10: TagsPanel, TranscriptPanel, DictationButton

**Files:**
- Modify: `frontend/src/components/TagsPanel.tsx`
- Modify: `frontend/src/components/TranscriptPanel.tsx`
- Modify: `frontend/src/components/DictationButton.tsx`

**Interfaces:**
- Consumes: `Button`, `Input`, `Badge` (Tasks 3, 4).
- Produces: no new exports.

**Existing-test constraint (`DictationButton.test.tsx`):** must keep exact button text `"Mic unavailable"` (disabled), `"Dictate"` (exact, matched via `/^dictate$/i`), `"Stop dictating"`, `"Cleaning..."`, and the `title`/`aria-pressed` attributes. Do not add icons to this component — restyle classNames only.

- [ ] **Step 1: Replace `TagsPanel.tsx`**

```tsx
import { useEffect, useState } from "react";

import { assignDocumentTag, listDocumentTags } from "../lib/api";
import { Badge } from "./ui/Badge";
import { Button } from "./ui/Button";
import { Input } from "./ui/Input";

export function TagsPanel({ documentId }: { documentId: string }) {
  const [tags, setTags] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [newTag, setNewTag] = useState("");
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    listDocumentTags(documentId)
      .then((res) => {
        if (!cancelled) setTags(res.data.tags);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [documentId]);

  async function handleAdd() {
    const name = newTag.trim();
    if (!name) return;
    setAdding(true);
    try {
      const res = await assignDocumentTag(documentId, name);
      setTags(res.data.tags);
      setNewTag("");
    } finally {
      setAdding(false);
    }
  }

  if (loading) {
    return <p className="p-4 text-sm text-fg-muted">Loading tags...</p>;
  }

  return (
    <div className="flex h-full flex-col p-4">
      <h3 className="mb-2 text-sm font-semibold text-fg">Tags</h3>

      <div className="mb-4 flex flex-wrap gap-2">
        {tags.length === 0 ? (
          <span className="text-xs text-fg-muted">No tags yet.</span>
        ) : (
          tags.map((tag) => <Badge key={tag}>{tag}</Badge>)
        )}
      </div>

      <div className="flex items-center gap-2">
        <Input
          type="text"
          value={newTag}
          onChange={(e) => setNewTag(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") handleAdd();
          }}
          placeholder="New tag..."
          className="flex-1 px-3 py-1.5"
        />
        <Button size="sm" onClick={handleAdd} disabled={adding || !newTag.trim()}>
          Add
        </Button>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Replace `TranscriptPanel.tsx`**

```tsx
import { useEffect, useState } from "react";

import { getVideoTranscript, type TranscriptChunkItem } from "../lib/api";

function formatTimestamp(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const hrs = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }
  return `${mins}:${String(secs).padStart(2, "0")}`;
}

export function TranscriptPanel({ videoId }: { videoId: string }) {
  const [chunks, setChunks] = useState<TranscriptChunkItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(false);
    getVideoTranscript(videoId)
      .then((res) => {
        if (!cancelled) setChunks(res.data.chunks);
      })
      .catch(() => {
        if (!cancelled) setError(true);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [videoId]);

  if (loading) {
    return <p className="p-4 text-sm text-fg-muted">Loading transcript...</p>;
  }

  if (error) {
    return <p className="p-4 text-sm text-fg-muted">Couldn't load the transcript.</p>;
  }

  if (chunks.length === 0) {
    return <p className="p-4 text-sm text-fg-muted">No transcript is available for this video yet.</p>;
  }

  return (
    <div className="h-full overflow-y-auto p-4">
      <h3 className="mb-2 text-sm font-semibold text-fg">Transcript</h3>
      <div className="space-y-3">
        {chunks.map((chunk) => (
          <div key={chunk.position} className="flex gap-3 text-sm">
            <span className="w-14 shrink-0 font-mono text-xs text-fg-muted">
              {chunk.timestamp_seconds !== null ? formatTimestamp(chunk.timestamp_seconds) : "--:--"}
            </span>
            <p className="text-fg">{chunk.text}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
```

- [ ] **Step 3: Retint `DictationButton.tsx` (text unchanged)**

In `frontend/src/components/DictationButton.tsx`, replace the disabled-state return:
```tsx
  if (!supported) {
    return (
      <button
        type="button"
        disabled
        title="Dictation isn't supported in this browser."
        className="cursor-not-allowed rounded-md border border-gray-200 px-2 py-1 text-xs font-medium text-gray-300"
      >
        Mic unavailable
      </button>
    );
  }
```
with:
```tsx
  if (!supported) {
    return (
      <button
        type="button"
        disabled
        title="Dictation isn't supported in this browser."
        className="cursor-not-allowed rounded-md border border-border px-2 py-1 text-xs font-medium text-fg-muted opacity-50"
      >
        Mic unavailable
      </button>
    );
  }
```

Replace the main return:
```tsx
  return (
    <div className="flex flex-col items-end gap-1">
      <button
        type="button"
        onClick={isListening ? stopListening : startListening}
        disabled={isCleaning}
        aria-pressed={isListening}
        title={isListening ? "Stop dictation" : "Start dictation"}
        className={`rounded-md border px-2 py-1 text-xs font-medium ${
          isListening
            ? "border-red-300 bg-red-50 text-red-600"
            : "border-gray-300 text-gray-600 hover:bg-gray-100"
        }`}
      >
        {isCleaning ? "Cleaning..." : isListening ? "Stop dictating" : "Dictate"}
      </button>
      {isListening && interimText && (
        <span className="max-w-[220px] truncate text-xs italic text-gray-400">{interimText}</span>
      )}
      {error && <span className="max-w-[220px] text-xs text-red-500">{error}</span>}
    </div>
  );
```
with:
```tsx
  return (
    <div className="flex flex-col items-end gap-1">
      <button
        type="button"
        onClick={isListening ? stopListening : startListening}
        disabled={isCleaning}
        aria-pressed={isListening}
        title={isListening ? "Stop dictation" : "Start dictation"}
        className={`rounded-md border px-2 py-1 text-xs font-medium transition ${
          isListening
            ? "border-danger-fg/30 bg-danger-bg text-danger-fg"
            : "border-border text-fg-muted hover:bg-surface-raised hover:text-fg"
        }`}
      >
        {isCleaning ? "Cleaning..." : isListening ? "Stop dictating" : "Dictate"}
      </button>
      {isListening && interimText && (
        <span className="max-w-[220px] truncate text-xs italic text-fg-muted">{interimText}</span>
      )}
      {error && <span className="max-w-[220px] text-xs text-danger-fg">{error}</span>}
    </div>
  );
```

- [ ] **Step 4: Run the DictationButton test suite to confirm text/roles survived**

Run: `npx vitest run src/__tests__/DictationButton.test.tsx`
Expected: PASS (3 tests, unchanged)

- [ ] **Step 5: Verify build + full suite**

Run: `npm run build && npm test`
Expected: both succeed.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/TagsPanel.tsx frontend/src/components/TranscriptPanel.tsx frontend/src/components/DictationButton.tsx
git commit -m "feat(frontend): redesign Tags/Transcript panels and retint DictationButton"
```

---

## Task 11: Login, Home, Workspace

**Files:**
- Modify: `frontend/src/pages/Login.tsx`
- Modify: `frontend/src/pages/Home.tsx`
- Modify: `frontend/src/pages/Workspace.tsx`

**Interfaces:**
- Consumes: `Button`, `Input`, `Card`, `Badge` (Tasks 3, 4).
- Produces: no new exports.

**Existing-test constraint (`Home.test.tsx`):** must keep the exact text `"Backend status: ok"` format (`Backend status: {status}`).

- [ ] **Step 1: Replace `Login.tsx`**

```tsx
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { loginUser, registerUser } from "../lib/api";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Input } from "../components/ui/Input";

export function Login() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { login } = useAuth();
  const navigate = useNavigate();

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === "register") {
        await registerUser(email, password);
      }
      const res = await loginUser(email, password);
      login(res.data.access_token);
      navigate("/sources", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-bg">
      <Card className="w-full max-w-sm p-8 shadow-sm">
        <h1 className="text-2xl font-semibold text-fg">ShiruVox</h1>
        <p className="mt-1 text-sm text-fg-muted">
          {mode === "login" ? "Log in to your account." : "Create a new account."}
        </p>

        <form className="mt-6 space-y-4" onSubmit={handleSubmit}>
          <div>
            <label className="block text-sm font-medium text-fg" htmlFor="email">
              Email
            </label>
            <Input
              id="email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-fg" htmlFor="password">
              Password
            </label>
            <Input
              id="password"
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full"
            />
          </div>

          {error && <p className="text-sm text-danger-fg">{error}</p>}

          <Button type="submit" variant="primary" disabled={busy} className="w-full">
            {busy ? "Please wait..." : mode === "login" ? "Log in" : "Register"}
          </Button>
        </form>

        <button
          type="button"
          className="mt-4 w-full text-center text-sm text-fg-muted hover:text-fg"
          onClick={() => {
            setMode(mode === "login" ? "register" : "login");
            setError(null);
          }}
        >
          {mode === "login" ? "Need an account? Register" : "Already have an account? Log in"}
        </button>
      </Card>
    </div>
  );
}
```

- [ ] **Step 2: Retint `Home.tsx` (text unchanged)**

Replace:
```tsx
  return (
    <div className="p-6">
      <h1 className="text-2xl font-semibold">ShiruVox</h1>
      <p className="mt-2 text-gray-600">Backend status: {status}</p>
    </div>
  );
```
with:
```tsx
  return (
    <div className="p-6">
      <h1 className="text-2xl font-semibold text-fg">ShiruVox</h1>
      <p className="mt-2 text-fg-muted">Backend status: {status}</p>
    </div>
  );
```

- [ ] **Step 3: Run the Home test to confirm text survived**

Run: `npx vitest run src/__tests__/Home.test.tsx`
Expected: PASS

- [ ] **Step 4: Retint `Workspace.tsx`**

Replace:
```tsx
  if (!type || !id || (type !== "document" && type !== "video")) {
    return (
      <Layout>
        <div className="p-8 text-sm text-red-600">Invalid source.</div>
      </Layout>
    );
  }

  return (
    <Layout>
      <div className="flex h-screen flex-col">
        <div className="border-b border-gray-200 bg-white px-6 py-3">
          <Link to="/sources" className="text-xs text-gray-400 hover:text-gray-700">
            &larr; Back to sources
          </Link>
          <div className="mt-1 flex items-center gap-2">
            <h1 className="truncate text-lg font-semibold text-gray-900">{title || "Loading..."}</h1>
            {status && (
              <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-medium text-gray-500">{status}</span>
            )}
          </div>
        </div>

        <div className="flex border-b border-gray-200 bg-white px-6">
          {(type === "document"
            ? (["chat", "notes", "tags", "study"] as Tab[])
            : (["chat", "notes", "transcript", "explanation"] as Tab[])
          ).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTab(t)}
              className={`px-4 py-2 text-sm font-medium capitalize ${
                tab === t ? "border-b-2 border-gray-900 text-gray-900" : "text-gray-500 hover:text-gray-800"
              }`}
            >
              {t}
            </button>
          ))}
        </div>
```
with:
```tsx
  if (!type || !id || (type !== "document" && type !== "video")) {
    return (
      <Layout>
        <div className="p-8 text-sm text-danger-fg">Invalid source.</div>
      </Layout>
    );
  }

  return (
    <Layout>
      <div className="flex h-screen flex-col">
        <div className="border-b border-border bg-surface px-6 py-3">
          <Link to="/sources" className="text-xs text-fg-muted hover:text-fg">
            &larr; Back to sources
          </Link>
          <div className="mt-1 flex items-center gap-2">
            <h1 className="truncate text-lg font-semibold text-fg">{title || "Loading..."}</h1>
            {status && <Badge>{status}</Badge>}
          </div>
        </div>

        <div className="flex border-b border-border bg-surface px-6">
          {(type === "document"
            ? (["chat", "notes", "tags", "study"] as Tab[])
            : (["chat", "notes", "transcript", "explanation"] as Tab[])
          ).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTab(t)}
              className={`px-4 py-2 text-sm font-medium capitalize transition ${
                tab === t ? "border-b-2 border-accent text-fg" : "text-fg-muted hover:text-fg"
              }`}
            >
              {t}
            </button>
          ))}
        </div>
```

Add the import at the top of `Workspace.tsx`:
```tsx
import { Badge } from "../components/ui/Badge";
```

- [ ] **Step 5: Verify build + full suite**

Run: `npm run build && npm test`
Expected: both succeed.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/pages/Login.tsx frontend/src/pages/Home.tsx frontend/src/pages/Workspace.tsx
git commit -m "feat(frontend): redesign Login/Home/Workspace with tokens/primitives"
```

---

## Task 12: Sources, Search

**Files:**
- Modify: `frontend/src/pages/Sources.tsx`
- Modify: `frontend/src/pages/Search.tsx`

**Interfaces:**
- Consumes: `Button`, `Input`, `Card` (Tasks 3, 4).
- Produces: no new exports.

No existing tests cover these two pages. Status badges (`ready`/`failed`/queued) keep literal green/red/yellow with added `dark:` variants, per Global Constraints.

- [ ] **Step 1: Replace `Sources.tsx`**

```tsx
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { Layout } from "../components/Layout";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Input } from "../components/ui/Input";
import {
  deleteDocument,
  deleteVideo,
  listDocuments,
  listVideos,
  refreshDocument,
  refreshVideo,
  submitVideo,
  uploadDocument,
  type DocumentItem,
  type VideoItem,
} from "../lib/api";

type SourceRow = {
  type: "document" | "video";
  id: string;
  title: string;
  status: string;
};

function statusClass(status: string): string {
  if (status === "ready") return "bg-green-100 text-green-700 dark:bg-green-950/50 dark:text-green-300";
  if (status === "failed") return "bg-red-100 text-red-700 dark:bg-red-950/50 dark:text-red-300";
  return "bg-yellow-100 text-yellow-700 dark:bg-yellow-950/50 dark:text-yellow-300";
}

export function Sources() {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [videos, setVideos] = useState<VideoItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [videoUrl, setVideoUrl] = useState("");
  const [submittingVideo, setSubmittingVideo] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [refreshingId, setRefreshingId] = useState<string | null>(null);

  async function refresh() {
    setLoading(true);
    setError(null);
    try {
      const [docsRes, videosRes] = await Promise.all([listDocuments(), listVideos()]);
      setDocuments(docsRes.data);
      setVideos(videosRes.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sources.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  async function handleUpload(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      await uploadDocument(file);
      setFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function handleSubmitVideo(e: FormEvent) {
    e.preventDefault();
    if (!videoUrl.trim()) return;
    setSubmittingVideo(true);
    setError(null);
    try {
      await submitVideo(videoUrl.trim());
      setVideoUrl("");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit video.");
    } finally {
      setSubmittingVideo(false);
    }
  }

  async function handleDelete(row: SourceRow) {
    if (!window.confirm(`Delete "${row.title}"? This cannot be undone.`)) return;
    setDeletingId(row.id);
    setError(null);
    try {
      if (row.type === "document") {
        await deleteDocument(row.id);
      } else {
        await deleteVideo(row.id);
      }
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete source.");
    } finally {
      setDeletingId(null);
    }
  }

  async function handleRefresh(row: SourceRow) {
    setRefreshingId(row.id);
    setError(null);
    try {
      if (row.type === "document") {
        await refreshDocument(row.id);
      } else {
        await refreshVideo(row.id);
      }
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to refresh source.");
    } finally {
      setRefreshingId(null);
    }
  }

  const rows: SourceRow[] = [
    ...documents.map((d) => ({ type: "document" as const, id: d.id, title: d.title, status: d.status })),
    ...videos.map((v) => ({ type: "video" as const, id: v.id, title: v.title ?? v.url, status: v.status })),
  ];

  return (
    <Layout>
      <div className="mx-auto max-w-4xl p-8">
        <h1 className="text-2xl font-semibold text-fg">Sources</h1>
        <p className="mt-1 text-sm text-fg-muted">Upload a PDF or submit a YouTube URL to start chatting with it.</p>

        {error && <p className="mt-4 rounded-md bg-danger-bg px-3 py-2 text-sm text-danger-fg">{error}</p>}

        <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Card className="p-4">
            <form onSubmit={handleUpload}>
              <h2 className="text-sm font-semibold text-fg">Upload a PDF</h2>
              <input
                ref={fileInputRef}
                type="file"
                accept="application/pdf"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                className="mt-3 w-full text-sm text-fg"
              />
              <Button type="submit" variant="primary" size="sm" disabled={!file || uploading} className="mt-3">
                {uploading ? "Uploading..." : "Upload"}
              </Button>
            </form>
          </Card>

          <Card className="p-4">
            <form onSubmit={handleSubmitVideo}>
              <h2 className="text-sm font-semibold text-fg">Submit a YouTube URL</h2>
              <Input
                type="url"
                placeholder="https://www.youtube.com/watch?v=..."
                value={videoUrl}
                onChange={(e) => setVideoUrl(e.target.value)}
                className="mt-3 w-full"
              />
              <Button type="submit" variant="primary" size="sm" disabled={!videoUrl.trim() || submittingVideo} className="mt-3">
                {submittingVideo ? "Submitting..." : "Submit"}
              </Button>
            </form>
          </Card>
        </div>

        <div className="mt-8">
          <h2 className="text-sm font-semibold text-fg">Your sources</h2>
          {loading ? (
            <p className="mt-2 text-sm text-fg-muted">Loading...</p>
          ) : rows.length === 0 ? (
            <p className="mt-2 text-sm text-fg-muted">No sources yet.</p>
          ) : (
            <Card className="mt-3 overflow-hidden">
              <ul className="divide-y divide-border">
                {rows.map((row) => (
                  <li key={`${row.type}-${row.id}`} className="flex items-center px-4 py-3 hover:bg-surface-raised">
                    <Link to={`/sources/${row.type}/${row.id}`} className="flex min-w-0 flex-1 items-center justify-between">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-fg">{row.title}</p>
                        <p className="text-xs uppercase tracking-wide text-fg-muted">{row.type}</p>
                      </div>
                      <span className={`ml-3 flex-shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${statusClass(row.status)}`}>
                        {row.status}
                      </span>
                    </Link>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => handleRefresh(row)}
                      disabled={refreshingId === row.id || deletingId === row.id}
                      className="ml-3 flex-shrink-0"
                    >
                      {refreshingId === row.id ? "Refreshing..." : "Refresh"}
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      onClick={() => handleDelete(row)}
                      disabled={deletingId === row.id || refreshingId === row.id}
                      className="ml-3 flex-shrink-0"
                    >
                      {deletingId === row.id ? "Deleting..." : "Delete"}
                    </Button>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>
    </Layout>
  );
}
```

`Card` is a plain `<div>` (Task 4) — it's used purely for the bordered/surfaced wrapper, with the real `<form>`/`<ul>` nested inside it, exactly as written above.

- [ ] **Step 2: Replace `Search.tsx`**

```tsx
import { useState, type FormEvent } from "react";

import { Layout } from "../components/Layout";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Input } from "../components/ui/Input";
import { globalSearch, type SearchHit } from "../lib/api";

export function Search() {
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searched, setSearched] = useState(false);

  async function handleSearch(e: FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    setSearching(true);
    setError(null);
    try {
      const res = await globalSearch(query.trim());
      setHits(res.data.hits);
      setSearched(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed.");
    } finally {
      setSearching(false);
    }
  }

  return (
    <Layout>
      <div className="mx-auto max-w-3xl p-8">
        <h1 className="text-2xl font-semibold text-fg">Search</h1>
        <p className="mt-1 text-sm text-fg-muted">Search across all of your documents and videos.</p>

        <form onSubmit={handleSearch} className="mt-4 flex gap-2">
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="What are you looking for?"
            className="flex-1"
          />
          <Button type="submit" variant="primary" disabled={searching || !query.trim()}>
            {searching ? "Searching..." : "Search"}
          </Button>
        </form>

        {error && <p className="mt-4 rounded-md bg-danger-bg px-3 py-2 text-sm text-danger-fg">{error}</p>}

        <div className="mt-6 space-y-3">
          {searched && hits.length === 0 && !error && <p className="text-sm text-fg-muted">No results found.</p>}
          {hits.map((hit) => (
            <Card key={hit.chunk_id} className="p-4">
              <p className="text-sm text-fg">{hit.text}</p>
              <p className="mt-2 text-xs text-fg-muted">
                {hit.page_number != null && `Page ${hit.page_number}`}
                {hit.timestamp_seconds != null &&
                  `${Math.floor(hit.timestamp_seconds / 60)}:${String(Math.floor(hit.timestamp_seconds % 60)).padStart(2, "0")}`}
              </p>
            </Card>
          ))}
        </div>
      </div>
    </Layout>
  );
}
```

- [ ] **Step 3: Verify build + full suite**

Run: `npm run build && npm test`
Expected: both succeed.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/pages/Sources.tsx frontend/src/pages/Search.tsx
git commit -m "feat(frontend): redesign Sources/Search with tokens/primitives"
```

---

## Task 13: PrReview restyle

**Files:**
- Modify: `frontend/src/pages/PrReview.tsx`

**Interfaces:**
- Consumes: `Button` (Task 3). The raw `<input>`/`<textarea>` elements and card `<div>`s in this file are retinted in place via the mapping table below, not swapped for the `Input`/`Textarea`/`Card` components. Only JSX/className lines change; all functions (`loadPrDiff`, `diffLines`, etc.) and state stay exactly as-is.

**Existing-test constraint (`PrReview.test.tsx`) — do not change:**
- Placeholders: `"Organization"`, `"Project"`, `"Repository"`, `"Personal Access Token"`, `"PR number"`, and the conventions placeholder containing `"Always add a test"`.
- Button accessible names: exactly `"Load PR"` and `"Run AI Review"`.
- Text content: `"Fix divide-by-zero"` (from PR title, unchanged prop), the `/1 file\(s\)/` pattern (keep the literal string `"file(s)"` in `Diff ({fileDiffs.length} file(s))`), `"Yellow"` (raw `{review.classification}`, unchanged), `"Health score: 88/100"` format (keep `Health score: {review.health_score}/100`), and the finding issue text (unchanged prop data).

This is a mechanical restyle: apply the following literal string replacements using the Edit tool with `replace_all: true` where a string repeats. Every one of these strings was confirmed present in the current file (grepped exhaustively) — after all replacements, `grep -n "gray-\|text-white\|bg-white"  src/pages/PrReview.tsx` must return zero matches.

- [ ] **Step 1: Apply neutral chrome replacements (repeat for every occurrence with `replace_all: true`)**

| Old (literal) | New |
|---|---|
| `"flex w-full items-center justify-between px-3 py-2 text-left text-sm font-mono text-gray-800"` | `"flex w-full items-center justify-between px-3 py-2 text-left text-sm font-mono text-fg"` |
| `"flex-1 rounded-md border border-gray-300 px-3 py-2 text-sm"` | `"flex-1 rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg"` |
| `"font-mono text-xs text-gray-500"` | `"font-mono text-xs text-fg-muted"` |
| `"max-h-96 overflow-auto border-t border-gray-100"` | `"max-h-96 overflow-auto border-t border-border"` |
| `"ml-2 flex-shrink-0 text-xs text-gray-400"` | `"ml-2 flex-shrink-0 text-xs text-fg-muted"` |
| `"mt-1 text-gray-500"` | `"mt-1 text-fg-muted"` |
| `"mt-1 text-sm text-gray-500"` | `"mt-1 text-sm text-fg-muted"` |
| `"mt-1 text-sm text-gray-600"` | `"mt-1 text-sm text-fg-muted"` |
| `"mt-1 text-sm text-gray-700"` | `"mt-1 text-sm text-fg"` |
| `"mt-1 text-xs text-gray-400"` | `"mt-1 text-xs text-fg-muted"` |
| `"mt-1 text-xs text-gray-500"` | `"mt-1 text-xs text-fg-muted"` |
| `"mt-2 text-sm text-gray-600"` | `"mt-2 text-sm text-fg-muted"` |
| `"mt-2 w-full rounded-md border border-gray-300 px-3 py-2 text-sm"` | `"mt-2 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg"` |
| `"mt-3 rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700 disabled:opacity-50"` | *(replace whole element with `<Button variant="primary" ...>` — see Step 2)* |
| `"mt-3 text-sm text-gray-800"` | `"mt-3 text-sm text-fg"` |
| `"mt-3 w-full rounded-md border border-gray-300 px-3 py-2 text-sm"` | `"mt-3 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg"` |
| `"mt-6 rounded-lg border border-gray-200 bg-white p-4"` | `"mt-6 rounded-lg border border-border bg-surface p-4"` |
| `"rounded-lg border border-gray-200 bg-white p-4"` | `"rounded-lg border border-border bg-surface p-4"` |
| `"rounded-lg border border-gray-200 bg-white"` | `"rounded-lg border border-border bg-surface"` |
| `"rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700 disabled:opacity-50"` | *(replace whole element with `<Button variant="primary" ...>` — see Step 2)* |
| `"rounded-md border border-gray-200 px-3 py-2 text-sm"` | `"rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg"` |
| `"rounded-md border border-gray-300 px-3 py-2 text-sm"` | `"rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg"` |
| `"text-2xl font-semibold text-gray-900"` | `"text-2xl font-semibold text-fg"` |
| `"text-gray-800"` | `"text-fg"` |
| `"text-lg font-semibold text-gray-900"` | `"text-lg font-semibold text-fg"` |
| `"text-sm font-semibold text-gray-800"` | `"text-sm font-semibold text-fg"` |
| `"text-sm text-gray-700"` | `"text-sm text-fg"` |
| `"text-xs font-semibold uppercase tracking-wide text-gray-500"` | `"text-xs font-semibold uppercase tracking-wide text-fg-muted"` |
| `"text-xs text-gray-400"` | `"text-xs text-fg-muted"` |
| `"w-10 select-none border-r border-gray-100 px-2 text-right text-gray-400"` | `"w-10 select-none border-r border-border px-2 text-right text-fg-muted"` |

- [ ] **Step 2: Replace the three raw `bg-gray-900` primary buttons with the `Button` primitive**

Add the import at the top of the file:
```tsx
import { Button } from "../components/ui/Button";
```

Replace:
```tsx
            <button
              type="submit"
              disabled={loadingPr || !creds.org || !creds.project || !creds.repo || !creds.pat || !prId.trim()}
              className="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700 disabled:opacity-50"
            >
              {loadingPr ? "Loading..." : "Load PR"}
            </button>
```
with:
```tsx
            <Button
              type="submit"
              variant="primary"
              disabled={loadingPr || !creds.org || !creds.project || !creds.repo || !creds.pat || !prId.trim()}
            >
              {loadingPr ? "Loading..." : "Load PR"}
            </Button>
```

Replace:
```tsx
              <button
                type="button"
                onClick={handleRunReview}
                disabled={runningReview || fileDiffs.length === 0}
                className="mt-3 rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700 disabled:opacity-50"
              >
                {runningReview ? "Running AI review..." : "Run AI Review"}
              </button>
```
with:
```tsx
              <Button
                variant="primary"
                onClick={handleRunReview}
                disabled={runningReview || fileDiffs.length === 0}
                className="mt-3"
              >
                {runningReview ? "Running AI review..." : "Run AI Review"}
              </Button>
```

- [ ] **Step 3: Retint semantic colors (danger/success/warning), keep literal + add `dark:`**

Replace:
```tsx
function opRowClass(type: DiffOp["type"]): string {
  if (type === "add") return "bg-green-50";
  if (type === "remove") return "bg-red-50";
  return "";
}
```
with:
```tsx
function opRowClass(type: DiffOp["type"]): string {
  if (type === "add") return "bg-green-50 dark:bg-green-950/40";
  if (type === "remove") return "bg-red-50 dark:bg-red-950/40";
  return "";
}
```

Replace:
```tsx
function classificationClass(classification: string): string {
  const c = classification.toLowerCase();
  if (c === "red") return "bg-red-100 text-red-700";
  if (c === "green") return "bg-green-100 text-green-700";
  return "bg-yellow-100 text-yellow-700";
}
```
with:
```tsx
function classificationClass(classification: string): string {
  const c = classification.toLowerCase();
  if (c === "red") return "bg-red-100 text-red-700 dark:bg-red-950/50 dark:text-red-300";
  if (c === "green") return "bg-green-100 text-green-700 dark:bg-green-950/50 dark:text-green-300";
  return "bg-yellow-100 text-yellow-700 dark:bg-yellow-950/50 dark:text-yellow-300";
}
```

Apply (`replace_all: true` where repeated):

| Old (literal) | New |
|---|---|
| `"mt-3 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700"` | `"mt-3 rounded-md bg-danger-bg px-3 py-2 text-sm text-danger-fg"` |

- [ ] **Step 4: Run the PrReview test suite to confirm text/roles/placeholders survived**

Run: `npx vitest run src/__tests__/PrReview.test.tsx`
Expected: PASS (2 tests, unchanged)

- [ ] **Step 5: Grep-verify no raw literals remain**

Run: `grep -n "gray-\|text-white\|bg-white" frontend/src/pages/PrReview.tsx`
Expected: no output (zero matches)

- [ ] **Step 6: Verify build + full suite**

Run: `npm run build && npm test`
Expected: both succeed.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/pages/PrReview.tsx
git commit -m "feat(frontend): redesign PrReview with tokens/primitives"
```

---

## Task 14: VideoCall restyle

**Files:**
- Modify: `frontend/src/pages/VideoCall.tsx`

**Interfaces:**
- Consumes: `Button` (Task 3). The raw `<input>`/`<textarea>` elements in this file are retinted in place via the mapping table below, not swapped for the `Input`/`Textarea` components. Only JSX/className lines change; all WebRTC/PeerJS logic stays exactly as-is.

**Existing-test constraint (`VideoCall.test.tsx`) — do not change:**
- Heading text: `"Video Call"`.
- `aria-label` values: `"Your local video"`, `"Remote peer video"` (exact, on the `<video>` elements).
- Button accessible names: exactly `"Create Room"`, `"Start Camera"`, `"Stop Media"`, `"Manual mode"`, `"Generate Offer"`.
- Placeholder: `"XXXXXX"`.
- Label text `"Your offer SDP"` with its `htmlFor="local-offer"` / textarea `id="local-offer"` association (`getByLabelText` depends on this).

This is a mechanical restyle: apply the following literal replacements. After all replacements, `grep -n "gray-\|text-white\|bg-white"  src/pages/VideoCall.tsx` must return zero matches (the two `bg-black/60` labels and `text-white` on the video overlay badges are intentionally kept as literal — they sit on top of live video, not app chrome — see Step 4).

- [ ] **Step 1: Add imports and retint the connection-state badge map**

Add at the top of the file:
```tsx
import { Button } from "../components/ui/Button";
```

Replace:
```tsx
const connBadgeClass: Record<ConnState, string> = {
  idle: "border-gray-200 bg-gray-100 text-gray-500",
  connecting: "border-yellow-300 bg-yellow-50 text-yellow-700",
  connected: "border-green-300 bg-green-50 text-green-700",
  error: "border-red-300 bg-red-50 text-red-700",
};
```
with:
```tsx
const connBadgeClass: Record<ConnState, string> = {
  idle: "border-border bg-surface-raised text-fg-muted",
  connecting: "border-yellow-300 bg-yellow-50 text-yellow-700 dark:border-yellow-800 dark:bg-yellow-950/50 dark:text-yellow-300",
  connected: "border-green-300 bg-green-50 text-green-700 dark:border-green-800 dark:bg-green-950/50 dark:text-green-300",
  error: "border-red-300 bg-red-50 text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300",
};
```

- [ ] **Step 2: Apply neutral chrome replacements (repeat for every occurrence with `replace_all: true`)**

| Old (literal) | New |
|---|---|
| `"absolute inset-0 flex items-center justify-center text-xs text-gray-400"` | `"absolute inset-0 flex items-center justify-center text-xs text-fg-muted"` |
| `"flex border-b border-gray-200"` | `"flex border-b border-border"` |
| `"flex h-5 w-5 items-center justify-center rounded-full border border-gray-300 text-[10px] font-bold text-gray-500"` | `"flex h-5 w-5 items-center justify-center rounded-full border border-border-strong text-[10px] font-bold text-fg-muted"` |
| `"flex items-center gap-2 border-b border-gray-200 bg-gray-50 px-4 py-2"` | `"flex items-center gap-2 border-b border-border bg-surface-raised px-4 py-2"` |
| `"flex items-center gap-3 text-xs text-gray-400"` | `"flex items-center gap-3 text-xs text-fg-muted"` |
| `"flex-1 rounded-md border border-gray-300 px-3 py-2 font-mono text-sm uppercase tracking-widest focus:border-gray-500 focus:outline-none"` | `"flex-1 rounded-md border border-border bg-surface px-3 py-2 font-mono text-sm uppercase tracking-widest text-fg focus:border-accent focus:outline-none"` |
| `"h-6 w-px bg-gray-200"` | `"h-6 w-px bg-border"` |
| `"h-px flex-1 bg-gray-200"` | `"h-px flex-1 bg-border"` |
| `"mt-1 text-sm text-gray-500"` | `"mt-1 text-sm text-fg-muted"` |
| `"mt-8 rounded-lg border border-gray-200 bg-white"` | `"mt-8 rounded-lg border border-border bg-surface"` |
| `"relative aspect-video overflow-hidden rounded-lg bg-gray-900"` | `"relative aspect-video overflow-hidden rounded-lg bg-slate-900"` |
| `"rounded bg-gray-100 px-2 py-0.5 text-[10px] font-semibold uppercase text-gray-500"` | `"rounded bg-surface-raised px-2 py-0.5 text-[10px] font-semibold uppercase text-fg-muted"` |
| `"rounded-lg border border-gray-200 bg-gray-50 py-4 font-mono text-3xl font-bold tracking-[0.2em] text-gray-900"` | `"rounded-lg border border-border bg-surface-raised py-4 font-mono text-3xl font-bold tracking-[0.2em] text-fg"` |
| `"rounded-lg border border-gray-200"` | `"rounded-lg border border-border"` |
| `"rounded-md border border-gray-300 px-3 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100 disabled:opacity-40"` | *(replace with `<Button variant="secondary">` — see Step 3)* |
| `"rounded-md border border-gray-300 px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100 disabled:opacity-50"` | *(replace with `<Button variant="secondary">` — see Step 3)* |
| `"rounded-md border border-gray-300 px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100"` | *(replace with `<Button variant="secondary">` — see Step 3)* |
| `"text-[11px] text-gray-500"` | `"text-[11px] text-fg-muted"` |
| `"text-2xl font-semibold text-gray-900"` | `"text-2xl font-semibold text-fg"` |
| `"text-sm font-semibold text-gray-900"` | `"text-sm font-semibold text-fg"` |
| `"text-xs font-semibold text-gray-900"` | `"text-xs font-semibold text-fg"` |
| `"text-xs text-gray-500"` | `"text-xs text-fg-muted"` |
| `"w-full rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700 disabled:opacity-50"` | *(replace with `<Button variant="primary">` — see Step 3)* |
| `"w-full rounded-md border border-gray-200 bg-gray-50 p-2 font-mono text-[11px] text-gray-600"` | `"w-full rounded-md border border-border bg-surface-raised p-2 font-mono text-[11px] text-fg-muted"` |
| `"w-full rounded-md border border-gray-200 p-2 font-mono text-[11px] text-gray-600 focus:border-gray-500 focus:outline-none disabled:opacity-50"` | `"w-full rounded-md border border-border bg-surface p-2 font-mono text-[11px] text-fg focus:border-accent focus:outline-none disabled:opacity-50"` |
| `"w-full rounded-md border border-gray-200 p-2 font-mono text-[11px] text-gray-600 focus:border-gray-500 focus:outline-none"` | `"w-full rounded-md border border-border bg-surface p-2 font-mono text-[11px] text-fg focus:border-accent focus:outline-none"` |
| `"w-full rounded-md border border-gray-300 px-3 py-1.5 text-xs font-medium text-gray-600 hover:bg-gray-100 disabled:opacity-40"` | *(replace with `<Button variant="secondary" size="sm">` — see Step 3)* |

- [ ] **Step 3: Replace raw buttons with `Button` primitive**

Every `<button ...>` element in this file whose className was one of the three "replace with `Button variant=..."` rows above becomes a `<Button variant="..." ...other props>`, keeping every existing prop (`type`, `onClick`, `disabled`, `aria-pressed`) and children text exactly as-is, and dropping the `className` attribute (or replacing it with just layout utilities like `"w-full"`/`"ml-auto"`/`"flex-1"` where the original had them mixed in, e.g. `"mt-3 rounded-md ..."` keeps `className="mt-3"`, `"w-full rounded-md ..."` keeps `className="w-full"`). There are 8 such buttons in this file:

1. `toggleTrack("video")` button ("Mute camera"/"Unmute camera") → `<Button variant="secondary" ...>`
2. `toggleTrack("audio")` button ("Mute mic"/"Unmute mic") → `<Button variant="secondary" ...>`
3. `startMedia("camera")` button ("Start Camera") → `<Button variant="primary" ...>`
4. `startMedia("screen")` button ("Share Screen") → `<Button variant="secondary" ...>`
5. `stopMedia` button ("Stop Media") → `<Button variant="secondary" ...>`
6. `hangUp` button ("End Call", currently `bg-red-50 ... text-red-700`) → `<Button variant="danger" className="ml-auto" ...>`
7. `createRoom` button ("Create Room"/"Creating...") → `<Button variant="primary" className="w-full" ...>`
8. `joinRoom` button ("Join"/"Joining...") → `<Button variant="secondary" ...>`
9. `resetRoom` button ("Cancel") → `<Button variant="secondary" ...>`
10. `createOffer` button ("Generate Offer"/"Gathering...") → `<Button variant="primary" className="w-full" ...>`
11. `copyText(offerSdp, "Offer")` button ("Copy Offer") → `<Button variant="secondary" size="sm" className="w-full" ...>`
12. `createAnswer` button ("Generate Answer"/"Generating...") → `<Button variant="primary" className="w-full" ...>`
13. `copyText(answerSdp, "Answer")` button ("Copy Answer") → `<Button variant="secondary" size="sm" className="w-full" ...>`
14. `completeConnection` button ("Connect"/"Connecting...") → `<Button variant="primary" className="w-full" ...>`

Example (item 6, the "End Call" button) — replace:
```tsx
          <button
            type="button"
            onClick={hangUp}
            className="ml-auto rounded-md bg-red-50 px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-100"
          >
            End Call
          </button>
```
with:
```tsx
          <Button variant="danger" onClick={hangUp} className="ml-auto">
            End Call
          </Button>
```

Apply the same pattern for the other 13 buttons listed above, keeping every existing `onClick`/`disabled`/`aria-pressed` prop and the exact children text/expression.

**Do not touch** the two mode-toggle buttons ("Room mode" / "Manual mode" — they use a computed template-literal className with active/inactive states, not a static string) — leave their structure as-is; only retint their `gray-` literals inside the template string:

Replace:
```tsx
              className={`flex-1 px-4 py-2 text-sm font-medium ${
                mode === "room" ? "border-b-2 border-gray-900 text-gray-900" : "text-gray-500 hover:text-gray-800"
              }`}
```
with:
```tsx
              className={`flex-1 px-4 py-2 text-sm font-medium transition ${
                mode === "room" ? "border-b-2 border-accent text-fg" : "text-fg-muted hover:text-fg"
              }`}
```
(this string appears twice — for "Room mode" and "Manual mode" — apply to both, substituting `mode === "room"` / `mode === "manual"` as already written in each).

And the `step3Lock` wrapper:
```tsx
              <div className={`rounded-lg border border-gray-200 ${step3Lock === "locked" ? "opacity-40" : ""}`}>
```
with:
```tsx
              <div className={`rounded-lg border border-border ${step3Lock === "locked" ? "opacity-40" : ""}`}>
```

- [ ] **Step 4: Leave video-overlay text literal (intentional exception)**

The two `"absolute bottom-2 left-2 rounded bg-black/60 px-2 py-0.5 text-[11px] font-medium uppercase tracking-wide text-white"` labels ("You" / "Remote") sit on top of a live video feed, not app chrome — `bg-black/60`/`text-white` there is correct in both themes and must stay unchanged.

- [ ] **Step 5: Run the VideoCall test suite to confirm text/roles/aria-labels survived**

Run: `npx vitest run src/__tests__/VideoCall.test.tsx`
Expected: PASS (3 tests, unchanged)

- [ ] **Step 6: Grep-verify no stray neutral literals remain**

Run: `grep -n "gray-" frontend/src/pages/VideoCall.tsx`
Expected: no output (zero matches; `bg-black/60`/`text-white` from Step 4 don't match this pattern)

- [ ] **Step 7: Verify build + full suite**

Run: `npm run build && npm test`
Expected: both succeed.

- [ ] **Step 8: Commit**

```bash
git add frontend/src/pages/VideoCall.tsx
git commit -m "feat(frontend): redesign VideoCall with tokens/primitives"
```

---

## Task 15: Voice Assistant page

**Files:**
- Create: `frontend/src/lib/audio/pcmUtils.ts`
- Test: `frontend/src/lib/audio/pcmUtils.test.ts`
- Create: `frontend/src/lib/voiceSocket.ts`
- Test: `frontend/src/lib/voiceSocket.test.ts`
- Create: `frontend/src/lib/audio/micRecorder.ts`
- Test: `frontend/src/lib/audio/micRecorder.test.ts`
- Create: `frontend/src/lib/audio/pcmPlayer.ts`
- Test: `frontend/src/lib/audio/pcmPlayer.test.ts`
- Create: `frontend/src/pages/VoiceAssistant.tsx`
- Test: `frontend/src/__tests__/VoiceAssistant.test.tsx`
- Modify: `frontend/src/App.tsx`

**Spec:** `docs/superpowers/specs/2026-09-18-voice-assistant-ui-design.md` — this task implements that spec in full. `Layout.tsx`'s Voice nav entry was already added in Task 7.

**Backend contract (fixed, not touched by this task):** WebSocket `GET /api/v1/voice/stream?token=<jwt>` (`backend/api/v1/voice/routes.py`). Client→server: `{type:"audio", pcm16: <base64 16kHz mono PCM16>}` (one message per full utterance — no incremental STT), `{type:"text", text}`, `{type:"barge_in"}`. Server→client: `{type:"transcript", text}`, `{type:"thinking"}`, `{type:"token", token}`, `{type:"audio", sample_rate, pcm16: <base64>}`, `{type:"tts_finished"}`.

**Interfaces:**
- Consumes: `Button`, `MarkdownMessage` (Tasks 3, 6), `Layout` (Task 7, already has the `/voice` nav entry), token classes (Task 1), `TOKEN_KEY` from `lib/api.ts`.
- Produces: no exports consumed by later tasks — this is a leaf page.

- [ ] **Step 1: Write the failing test for pure PCM utilities**

Create `frontend/src/lib/audio/pcmUtils.test.ts`:

```ts
import { describe, expect, it } from "vitest";

import { base64ToInt16, downsampleTo16kMono, floatTo16BitPCM, int16ToBase64, int16ToFloat32 } from "./pcmUtils";

describe("floatTo16BitPCM", () => {
  it("clamps to [-1, 1] and scales to the Int16 range", () => {
    const result = floatTo16BitPCM(new Float32Array([1, -1, 0, 0.5, -2, 2]));
    expect(Array.from(result)).toEqual([32767, -32768, 0, 16383, -32768, 32767]);
  });
});

describe("int16ToBase64 / base64ToInt16", () => {
  it("round-trips exactly", () => {
    const original = new Int16Array([0, 32767, -32768, 1234, -1234]);
    const base64 = int16ToBase64(original);
    expect(base64ToInt16(base64)).toEqual(original);
  });
});

describe("int16ToFloat32", () => {
  it("scales back into roughly [-1, 1]", () => {
    const result = int16ToFloat32(new Int16Array([32767, -32768, 0]));
    expect(result[0]).toBeCloseTo(1, 3);
    expect(result[1]).toBeCloseTo(-1, 3);
    expect(result[2]).toBeCloseTo(0, 3);
  });
});

describe("downsampleTo16kMono", () => {
  it("averages groups of samples down to the target rate", () => {
    const input = new Float32Array([0, 1, 2, 3, 4, 5]); // 48kHz -> 16kHz, ratio 3
    const result = downsampleTo16kMono(input, 48000);
    expect(Array.from(result)).toEqual([1, 4]);
  });

  it("returns the input unchanged when already at 16kHz", () => {
    const input = new Float32Array([0.1, 0.2, 0.3]);
    expect(downsampleTo16kMono(input, 16000)).toBe(input);
  });

  it("throws if the input rate is below the 16kHz target", () => {
    expect(() => downsampleTo16kMono(new Float32Array([0]), 8000)).toThrow();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npx vitest run src/lib/audio/pcmUtils.test.ts`
Expected: FAIL — `Cannot find module './pcmUtils'`

- [ ] **Step 3: Write `pcmUtils.ts`**

Create `frontend/src/lib/audio/pcmUtils.ts`:

```ts
/** Pure PCM16 <-> Float32 <-> base64 conversion helpers, shared by
 * micRecorder.ts (encode for the STT upload) and pcmPlayer.ts (decode
 * TTS playback chunks). No browser APIs here so this file is unit
 * tested directly, with no mocking. */

export function floatTo16BitPCM(input: Float32Array): Int16Array {
  const output = new Int16Array(input.length);
  for (let i = 0; i < input.length; i++) {
    const s = Math.max(-1, Math.min(1, input[i]));
    output[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return output;
}

export function int16ToFloat32(input: Int16Array): Float32Array {
  const output = new Float32Array(input.length);
  for (let i = 0; i < input.length; i++) {
    const s = input[i];
    output[i] = s < 0 ? s / 0x8000 : s / 0x7fff;
  }
  return output;
}

export function int16ToBase64(input: Int16Array): string {
  const bytes = new Uint8Array(input.buffer, input.byteOffset, input.byteLength);
  let binary = "";
  for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
  return btoa(binary);
}

export function base64ToInt16(base64: string): Int16Array {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return new Int16Array(bytes.buffer);
}

/** Averaging decimation to 16kHz mono — matches the backend's fixed
 * `sample_rate=16000` assumption in routes.py's STT call. */
export function downsampleTo16kMono(input: Float32Array, inputSampleRate: number): Float32Array {
  const targetRate = 16000;
  if (inputSampleRate === targetRate) return input;
  if (inputSampleRate < targetRate) {
    throw new Error(`Input sample rate ${inputSampleRate} is below the 16kHz target`);
  }
  const ratio = inputSampleRate / targetRate;
  const outputLength = Math.floor(input.length / ratio);
  const output = new Float32Array(outputLength);
  for (let i = 0; i < outputLength; i++) {
    const start = Math.floor(i * ratio);
    const end = Math.floor((i + 1) * ratio);
    let sum = 0;
    let count = 0;
    for (let j = start; j < end && j < input.length; j++) {
      sum += input[j];
      count++;
    }
    output[i] = count > 0 ? sum / count : 0;
  }
  return output;
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `npx vitest run src/lib/audio/pcmUtils.test.ts`
Expected: PASS (6 tests)

- [ ] **Step 5: Commit**

```bash
git add frontend/src/lib/audio/pcmUtils.ts frontend/src/lib/audio/pcmUtils.test.ts
git commit -m "feat(frontend): add pure PCM16 encode/decode/downsample helpers"
```

---

- [ ] **Step 6: Write the failing test for `voiceSocket.ts`**

Create `frontend/src/lib/voiceSocket.test.ts`:

```ts
import { afterEach, describe, expect, it, vi } from "vitest";

import { buildVoiceSocketUrl, VoiceSocket } from "./voiceSocket";

describe("buildVoiceSocketUrl", () => {
  it("converts http(s) to ws(s), appends the stream path and token", () => {
    expect(buildVoiceSocketUrl("http://localhost:8000/api/v1", "abc123")).toBe(
      "ws://localhost:8000/api/v1/voice/stream?token=abc123"
    );
    expect(buildVoiceSocketUrl("https://api.example.com/api/v1", "a b")).toBe(
      "wss://api.example.com/api/v1/voice/stream?token=a%20b"
    );
  });
});

class FakeWebSocket {
  static instances: FakeWebSocket[] = [];
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  send = vi.fn();
  close = vi.fn();
  constructor(public url: string) {
    FakeWebSocket.instances.push(this);
  }
}

describe("VoiceSocket", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    FakeWebSocket.instances = [];
  });

  it("opens a WebSocket to the given URL on connect()", () => {
    vi.stubGlobal("WebSocket", FakeWebSocket);
    const socket = new VoiceSocket("ws://fake/stream");
    socket.connect();
    expect(FakeWebSocket.instances).toHaveLength(1);
    expect(FakeWebSocket.instances[0].url).toBe("ws://fake/stream");
  });

  it("parses incoming JSON frames and forwards them to the message handler", () => {
    vi.stubGlobal("WebSocket", FakeWebSocket);
    const socket = new VoiceSocket("ws://fake/stream");
    const handler = vi.fn();
    socket.onMessage(handler);
    socket.connect();

    FakeWebSocket.instances[0].onmessage?.({ data: JSON.stringify({ type: "transcript", text: "hi" }) });

    expect(handler).toHaveBeenCalledWith({ type: "transcript", text: "hi" });
  });

  it("send() JSON-encodes the message onto the underlying socket", () => {
    vi.stubGlobal("WebSocket", FakeWebSocket);
    const socket = new VoiceSocket("ws://fake/stream");
    socket.connect();
    socket.send({ type: "barge_in" });
    expect(FakeWebSocket.instances[0].send).toHaveBeenCalledWith(JSON.stringify({ type: "barge_in" }));
  });

  it("close() closes the underlying socket", () => {
    vi.stubGlobal("WebSocket", FakeWebSocket);
    const socket = new VoiceSocket("ws://fake/stream");
    socket.connect();
    socket.close();
    expect(FakeWebSocket.instances[0].close).toHaveBeenCalledTimes(1);
  });

  it("forwards the underlying socket's close event to the close handler", () => {
    vi.stubGlobal("WebSocket", FakeWebSocket);
    const socket = new VoiceSocket("ws://fake/stream");
    const onClose = vi.fn();
    socket.onClose(onClose);
    socket.connect();

    FakeWebSocket.instances[0].onclose?.();

    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
```

- [ ] **Step 7: Run test to verify it fails**

Run: `npx vitest run src/lib/voiceSocket.test.ts`
Expected: FAIL — `Cannot find module './voiceSocket'`

- [ ] **Step 8: Write `voiceSocket.ts`**

Create `frontend/src/lib/voiceSocket.ts`:

```ts
/** Thin wrapper around the browser WebSocket for /api/v1/voice/stream.
 * No reconnect logic (see spec: a fresh connection means a fresh
 * VoiceSession server-side anyway, so auto-reconnect wouldn't restore
 * anything). */

export type VoiceServerMessage =
  | { type: "transcript"; text: string }
  | { type: "thinking" }
  | { type: "token"; token: string }
  | { type: "audio"; sample_rate: number; pcm16: string }
  | { type: "tts_finished" };

export type VoiceClientMessage = { type: "audio"; pcm16: string } | { type: "text"; text: string } | { type: "barge_in" };

export function buildVoiceSocketUrl(apiBaseUrl: string, token: string): string {
  const wsBase = apiBaseUrl.replace(/^http/, "ws");
  return `${wsBase}/voice/stream?token=${encodeURIComponent(token)}`;
}

export class VoiceSocket {
  private ws: WebSocket | null = null;
  private handler: ((msg: VoiceServerMessage) => void) | null = null;
  private closeHandler: (() => void) | null = null;

  constructor(private readonly url: string) {}

  connect(): void {
    this.ws = new WebSocket(this.url);
    this.ws.onmessage = (event) => {
      try {
        this.handler?.(JSON.parse(event.data as string) as VoiceServerMessage);
      } catch {
        // ignore malformed frame
      }
    };
    this.ws.onclose = () => this.closeHandler?.();
  }

  onMessage(handler: (msg: VoiceServerMessage) => void): void {
    this.handler = handler;
  }

  /** Fires on any close, expected or not — close() below detaches this
   * handler first so a deliberate close (e.g. page unmount) doesn't also
   * trigger the "disconnected" UI notice. */
  onClose(handler: () => void): void {
    this.closeHandler = handler;
  }

  send(msg: VoiceClientMessage): void {
    this.ws?.send(JSON.stringify(msg));
  }

  close(): void {
    if (this.ws) this.ws.onclose = null;
    this.ws?.close();
    this.ws = null;
  }
}
```

- [ ] **Step 9: Run test to verify it passes**

Run: `npx vitest run src/lib/voiceSocket.test.ts`
Expected: PASS (5 tests)

- [ ] **Step 10: Commit**

```bash
git add frontend/src/lib/voiceSocket.ts frontend/src/lib/voiceSocket.test.ts
git commit -m "feat(frontend): add VoiceSocket WebSocket wrapper"
```

---

- [ ] **Step 11: Write the failing test for `micRecorder.ts`**

Create `frontend/src/lib/audio/micRecorder.test.ts`:

```ts
import { afterEach, describe, expect, it, vi } from "vitest";

import { base64ToInt16 } from "./pcmUtils";

class FakePort {
  onmessage: ((event: { data: Float32Array }) => void) | null = null;
  postMessage = vi.fn();
}

class FakeAudioWorkletNode {
  port = new FakePort();
  connect = vi.fn();
  disconnect = vi.fn();
}

class FakeGainNode {
  gain = { value: 1 };
  connect = vi.fn();
}

class FakeAudioContext {
  sampleRate = 48000;
  destination = {};
  audioWorklet = { addModule: vi.fn().mockResolvedValue(undefined) };
  createMediaStreamSource = vi.fn(() => ({ connect: vi.fn() }));
  createGain = vi.fn(() => new FakeGainNode());
  close = vi.fn();
}

describe("MicRecorder", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("captures worklet frames and returns them as base64 PCM16 on stop", async () => {
    vi.stubGlobal("AudioContext", FakeAudioContext);
    vi.stubGlobal("AudioWorkletNode", FakeAudioWorkletNode);
    vi.stubGlobal("URL", { ...URL, createObjectURL: vi.fn(() => "blob:fake") });

    const fakeTrack = { stop: vi.fn() };
    const fakeStream = { getTracks: () => [fakeTrack] } as unknown as MediaStream;
    vi.stubGlobal("navigator", {
      ...navigator,
      mediaDevices: { getUserMedia: vi.fn().mockResolvedValue(fakeStream) },
    });

    const { MicRecorder } = await import("./micRecorder");
    const recorder = new MicRecorder();
    await recorder.start();

    const node = (recorder as unknown as { node: FakeAudioWorkletNode }).node;
    node.port.onmessage?.({ data: new Float32Array([0, 0.5, -0.5]) });
    node.port.onmessage?.({ data: new Float32Array([1, -1]) });

    const base64 = recorder.stop();
    const int16 = base64ToInt16(base64);

    expect(int16.length).toBeGreaterThan(0);
    expect(fakeTrack.stop).toHaveBeenCalledTimes(1);
  });

  it("surfaces getUserMedia rejection to the caller", async () => {
    vi.stubGlobal("navigator", {
      ...navigator,
      mediaDevices: { getUserMedia: vi.fn().mockRejectedValue(new Error("denied")) },
    });

    const { MicRecorder } = await import("./micRecorder");
    const recorder = new MicRecorder();
    await expect(recorder.start()).rejects.toThrow("denied");
  });
});
```

- [ ] **Step 12: Run test to verify it fails**

Run: `npx vitest run src/lib/audio/micRecorder.test.ts`
Expected: FAIL — `Cannot find module './micRecorder'`

- [ ] **Step 13: Write `micRecorder.ts`**

Create `frontend/src/lib/audio/micRecorder.ts`:

```ts
import { downsampleTo16kMono, floatTo16BitPCM, int16ToBase64 } from "./pcmUtils";

/** Runs in the AudioWorkletGlobalScope, not this module's scope — loaded
 * into the AudioContext via a Blob URL so no separate static asset/public
 * file is needed. Posts each raw render-quantum (input is whatever the mic's
 * native sample rate is; downsampling to 16kHz happens on the main thread in
 * stop(), after all frames are collected). */
const WORKLET_SOURCE = `
class PCMCaptureProcessor extends AudioWorkletProcessor {
  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (channel) this.port.postMessage(channel.slice());
    return true;
  }
}
registerProcessor("pcm-capture-processor", PCMCaptureProcessor);
`;

export class MicRecorder {
  private audioContext: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private node: AudioWorkletNode | null = null;
  private chunks: Float32Array[] = [];

  async start(): Promise<void> {
    this.chunks = [];
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });

    this.audioContext = new AudioContext();
    const blobUrl = URL.createObjectURL(new Blob([WORKLET_SOURCE], { type: "application/javascript" }));
    await this.audioContext.audioWorklet.addModule(blobUrl);

    const source = this.audioContext.createMediaStreamSource(this.stream);
    this.node = new AudioWorkletNode(this.audioContext, "pcm-capture-processor");
    this.node.port.onmessage = (event: MessageEvent<Float32Array>) => {
      this.chunks.push(event.data);
    };

    // Route through a silent gain rather than leaving the node unconnected —
    // some browsers won't call process() on a node with no path to destination.
    const silentGain = this.audioContext.createGain();
    silentGain.gain.value = 0;
    source.connect(this.node);
    this.node.connect(silentGain);
    silentGain.connect(this.audioContext.destination);
  }

  /** Downsamples, encodes, and tears down capture. Returns base64 PCM16
   * ready to send as `{type: "audio", pcm16}`. */
  stop(): string {
    const sampleRate = this.audioContext?.sampleRate ?? 48000;
    const totalLength = this.chunks.reduce((sum, chunk) => sum + chunk.length, 0);
    const merged = new Float32Array(totalLength);
    let offset = 0;
    for (const chunk of this.chunks) {
      merged.set(chunk, offset);
      offset += chunk.length;
    }
    this.chunks = [];

    this.node?.disconnect();
    this.stream?.getTracks().forEach((track) => track.stop());
    this.audioContext?.close();
    this.audioContext = null;
    this.node = null;
    this.stream = null;

    const downsampled = downsampleTo16kMono(merged, sampleRate);
    return int16ToBase64(floatTo16BitPCM(downsampled));
  }
}
```

- [ ] **Step 14: Run test to verify it passes**

Run: `npx vitest run src/lib/audio/micRecorder.test.ts`
Expected: PASS (2 tests)

- [ ] **Step 15: Commit**

```bash
git add frontend/src/lib/audio/micRecorder.ts frontend/src/lib/audio/micRecorder.test.ts
git commit -m "feat(frontend): add MicRecorder (push-to-talk mic capture via AudioWorklet)"
```

---

- [ ] **Step 16: Write the failing test for `pcmPlayer.ts`**

Create `frontend/src/lib/audio/pcmPlayer.test.ts`:

```ts
import { afterEach, describe, expect, it, vi } from "vitest";

import { int16ToBase64 } from "./pcmUtils";

class FakeAudioBuffer {
  duration: number;
  copyToChannel = vi.fn();
  constructor(length: number, sampleRate: number) {
    this.duration = length / sampleRate;
  }
}

class FakeBufferSource {
  buffer: FakeAudioBuffer | null = null;
  connect = vi.fn();
  start = vi.fn();
  stop = vi.fn();
}

class FakeAudioContext {
  currentTime = 0;
  destination = {};
  createBuffer = vi.fn((_channels: number, length: number, sampleRate: number) => new FakeAudioBuffer(length, sampleRate));
  createBufferSource = vi.fn(() => new FakeBufferSource());
}

describe("PcmPlayer", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("schedules chunks back-to-back with no overlap", async () => {
    vi.stubGlobal("AudioContext", FakeAudioContext);
    const { PcmPlayer } = await import("./pcmPlayer");
    const player = new PcmPlayer();
    const base64 = int16ToBase64(new Int16Array([0, 16384, -16384]));

    player.enqueue(base64, 16000);
    player.enqueue(base64, 16000);

    const ctx = (player as unknown as { audioContext: FakeAudioContext }).audioContext;
    const sources = ctx.createBufferSource.mock.results.map((r) => r.value as FakeBufferSource);
    expect(sources).toHaveLength(2);
    expect(sources[0].start).toHaveBeenCalledWith(0);
    expect(sources[1].start).toHaveBeenCalledWith(3 / 16000);
  });

  it("stop() stops every scheduled source and clears the queue", async () => {
    vi.stubGlobal("AudioContext", FakeAudioContext);
    const { PcmPlayer } = await import("./pcmPlayer");
    const player = new PcmPlayer();
    const base64 = int16ToBase64(new Int16Array([0, 0]));
    player.enqueue(base64, 16000);

    const ctx = (player as unknown as { audioContext: FakeAudioContext }).audioContext;
    const source = ctx.createBufferSource.mock.results[0].value as FakeBufferSource;

    player.stop();

    expect(source.stop).toHaveBeenCalledTimes(1);
  });
});
```

- [ ] **Step 17: Run test to verify it fails**

Run: `npx vitest run src/lib/audio/pcmPlayer.test.ts`
Expected: FAIL — `Cannot find module './pcmPlayer'`

- [ ] **Step 18: Write `pcmPlayer.ts`**

Create `frontend/src/lib/audio/pcmPlayer.ts`:

```ts
import { base64ToInt16, int16ToFloat32 } from "./pcmUtils";

/** Queues TTS chunks (one per orchestrator TTS_CHUNK event, roughly one per
 * sentence) on a single AudioContext so they play back-to-back without
 * overlapping or cutting each other off. */
export class PcmPlayer {
  private audioContext: AudioContext | null = null;
  private queue: AudioBufferSourceNode[] = [];
  private nextStartTime = 0;

  private getContext(): AudioContext {
    if (!this.audioContext) {
      this.audioContext = new AudioContext();
      this.nextStartTime = this.audioContext.currentTime;
    }
    return this.audioContext;
  }

  enqueue(base64Pcm16: string, sampleRate: number): void {
    const ctx = this.getContext();
    const float32 = int16ToFloat32(base64ToInt16(base64Pcm16));

    const buffer = ctx.createBuffer(1, float32.length, sampleRate);
    buffer.copyToChannel(float32, 0);

    const source = ctx.createBufferSource();
    source.buffer = buffer;
    source.connect(ctx.destination);

    const startAt = Math.max(this.nextStartTime, ctx.currentTime);
    source.start(startAt);
    this.nextStartTime = startAt + buffer.duration;
    this.queue.push(source);
  }

  /** Stops everything still queued/playing — called on barge-in. */
  stop(): void {
    for (const source of this.queue) {
      try {
        source.stop();
      } catch {
        // already finished playing on its own
      }
    }
    this.queue = [];
    if (this.audioContext) {
      this.nextStartTime = this.audioContext.currentTime;
    }
  }
}
```

- [ ] **Step 19: Run test to verify it passes**

Run: `npx vitest run src/lib/audio/pcmPlayer.test.ts`
Expected: PASS (2 tests)

- [ ] **Step 20: Commit**

```bash
git add frontend/src/lib/audio/pcmPlayer.ts frontend/src/lib/audio/pcmPlayer.test.ts
git commit -m "feat(frontend): add PcmPlayer (sequential TTS chunk playback queue)"
```

---

- [ ] **Step 21: Write the failing test for the `VoiceAssistant` page**

Create `frontend/src/__tests__/VoiceAssistant.test.tsx`:

```tsx
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../auth/AuthContext";

const mockStart = vi.fn().mockResolvedValue(undefined);
const mockStop = vi.fn().mockReturnValue("ZmFrZQ==");
const mockEnqueue = vi.fn();
const mockPlayerStop = vi.fn();
const mockSend = vi.fn();
const mockConnect = vi.fn();
const mockClose = vi.fn();
let capturedOnMessage: ((msg: unknown) => void) | null = null;

vi.mock("../lib/audio/micRecorder", () => ({
  MicRecorder: vi.fn().mockImplementation(() => ({ start: mockStart, stop: mockStop })),
}));

vi.mock("../lib/audio/pcmPlayer", () => ({
  PcmPlayer: vi.fn().mockImplementation(() => ({ enqueue: mockEnqueue, stop: mockPlayerStop })),
}));

let capturedOnClose: (() => void) | null = null;

vi.mock("../lib/voiceSocket", () => ({
  buildVoiceSocketUrl: vi.fn(() => "ws://fake/stream"),
  VoiceSocket: vi.fn().mockImplementation(() => ({
    onMessage: (handler: (msg: unknown) => void) => {
      capturedOnMessage = handler;
    },
    onClose: (handler: () => void) => {
      capturedOnClose = handler;
    },
    connect: mockConnect,
    send: mockSend,
    close: mockClose,
  })),
}));

import { VoiceAssistant } from "../pages/VoiceAssistant";

function renderPage() {
  return render(
    <MemoryRouter>
      <AuthProvider>
        <VoiceAssistant />
      </AuthProvider>
    </MemoryRouter>
  );
}

describe("VoiceAssistant", () => {
  beforeEach(() => {
    localStorage.setItem("shiruvox_token", "fake-jwt");
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
    capturedOnMessage = null;
    capturedOnClose = null;
    localStorage.clear();
  });

  it("connects the voice socket on mount", () => {
    renderPage();
    expect(mockConnect).toHaveBeenCalledTimes(1);
  });

  it("starts recording on mic click, then sends the captured audio on the next click", async () => {
    renderPage();

    fireEvent.click(screen.getByRole("button", { name: /start talking/i }));
    await waitFor(() => expect(mockStart).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole("button", { name: /stop recording/i }));
    await waitFor(() => expect(mockSend).toHaveBeenCalledWith({ type: "audio", pcm16: "ZmFrZQ==" }));
  });

  it("renders a user bubble on transcript and streams tokens into an assistant bubble", () => {
    renderPage();

    capturedOnMessage?.({ type: "transcript", text: "hello there" });
    expect(screen.getByText("hello there")).toBeInTheDocument();

    capturedOnMessage?.({ type: "thinking" });
    capturedOnMessage?.({ type: "token", token: "Hi" });
    capturedOnMessage?.({ type: "token", token: " back" });

    expect(screen.getByText("Hi back")).toBeInTheDocument();
  });

  it("enqueues incoming audio chunks to the pcm player", () => {
    renderPage();
    capturedOnMessage?.({ type: "audio", sample_rate: 24000, pcm16: "ZmFrZQ==" });
    expect(mockEnqueue).toHaveBeenCalledWith("ZmFrZQ==", 24000);
  });

  it("shows a disconnected notice if the socket closes unexpectedly", () => {
    renderPage();
    capturedOnClose?.();
    expect(screen.getByText(/disconnected/i)).toBeInTheDocument();
  });
});
```

- [ ] **Step 22: Run test to verify it fails**

Run: `npx vitest run src/__tests__/VoiceAssistant.test.tsx`
Expected: FAIL — `Cannot find module '../pages/VoiceAssistant'`

- [ ] **Step 23: Write `VoiceAssistant.tsx`**

Create `frontend/src/pages/VoiceAssistant.tsx`:

```tsx
import { useEffect, useRef, useState } from "react";
import { Mic, Square } from "lucide-react";

import { Layout } from "../components/Layout";
import { Button } from "../components/ui/Button";
import { MarkdownMessage } from "../components/ui/MarkdownMessage";
import { TOKEN_KEY } from "../lib/api";
import { MicRecorder } from "../lib/audio/micRecorder";
import { PcmPlayer } from "../lib/audio/pcmPlayer";
import { buildVoiceSocketUrl, VoiceSocket, type VoiceServerMessage } from "../lib/voiceSocket";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

type Turn = { id: string; role: "user" | "assistant"; content: string };
type MicState = "idle" | "recording" | "speaking";

export function VoiceAssistant() {
  const [micState, setMicState] = useState<MicState>("idle");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [disconnected, setDisconnected] = useState(false);

  const socketRef = useRef<VoiceSocket | null>(null);
  const recorderRef = useRef(new MicRecorder());
  const playerRef = useRef(new PcmPlayer());
  const assistantTurnIdRef = useRef<string | null>(null);

  useEffect(() => {
    function handleServerMessage(msg: VoiceServerMessage) {
      if (msg.type === "transcript") {
        setTurns((prev) => [...prev, { id: `user-${Date.now()}`, role: "user", content: msg.text }]);
      } else if (msg.type === "thinking") {
        const id = `assistant-${Date.now()}`;
        assistantTurnIdRef.current = id;
        setTurns((prev) => [...prev, { id, role: "assistant", content: "" }]);
        setMicState("speaking");
      } else if (msg.type === "token") {
        const id = assistantTurnIdRef.current;
        if (!id) return;
        setTurns((prev) => prev.map((t) => (t.id === id ? { ...t, content: t.content + msg.token } : t)));
      } else if (msg.type === "audio") {
        playerRef.current.enqueue(msg.pcm16, msg.sample_rate);
      } else if (msg.type === "tts_finished") {
        assistantTurnIdRef.current = null;
        setMicState("idle");
      }
    }

    const token = localStorage.getItem(TOKEN_KEY) ?? "";
    const socket = new VoiceSocket(buildVoiceSocketUrl(API_BASE_URL, token));
    socket.onMessage(handleServerMessage);
    socket.onClose(() => setDisconnected(true));
    socket.connect();
    socketRef.current = socket;

    return () => socket.close();
  }, []);

  async function handleMicClick() {
    setError(null);

    if (micState === "speaking") {
      playerRef.current.stop();
      socketRef.current?.send({ type: "barge_in" });
    }

    if (micState === "recording") {
      const pcm16 = recorderRef.current.stop();
      socketRef.current?.send({ type: "audio", pcm16 });
      setMicState("idle");
      return;
    }

    try {
      await recorderRef.current.start();
      setMicState("recording");
    } catch {
      setError("Microphone access was denied.");
    }
  }

  const micLabel =
    micState === "recording" ? "Stop recording" : micState === "speaking" ? "Interrupt and talk" : "Start talking";

  return (
    <Layout>
      <div className="flex h-full flex-col items-center gap-4 overflow-y-auto p-6">
        <h1 className="text-lg font-semibold text-fg">Voice Assistant</h1>

        <Button
          variant={micState === "recording" ? "danger" : "primary"}
          onClick={handleMicClick}
          aria-pressed={micState === "recording"}
        >
          <span className="flex items-center gap-1.5">
            {micState === "recording" ? <Square size={14} aria-hidden="true" /> : <Mic size={14} aria-hidden="true" />}
            {micLabel}
          </span>
        </Button>

        {error && <p className="text-sm text-danger-fg">{error}</p>}
        {disconnected && <p className="text-sm text-danger-fg">Disconnected from the voice assistant.</p>}

        <div className="w-full max-w-2xl flex-1 space-y-3 overflow-y-auto">
          {turns.map((turn) => (
            <div key={turn.id} className={`flex ${turn.role === "user" ? "justify-end" : "justify-start"}`}>
              <div
                className={`max-w-[80%] rounded-lg border px-3 py-2 text-sm ${
                  turn.role === "user" ? "border-accent bg-accent text-accent-fg" : "border-border bg-surface text-fg"
                }`}
              >
                {turn.role === "assistant" ? (
                  <MarkdownMessage content={turn.content || "..."} />
                ) : (
                  <p className="whitespace-pre-wrap">{turn.content}</p>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </Layout>
  );
}
```

- [ ] **Step 24: Run test to verify it passes**

Run: `npx vitest run src/__tests__/VoiceAssistant.test.tsx`
Expected: PASS (5 tests)

- [ ] **Step 25: Add the `/voice` route**

In `frontend/src/App.tsx`, add the import:

```tsx
import { VoiceAssistant } from "./pages/VoiceAssistant";
```

And add the route (next to the other `ProtectedRoute`-wrapped routes, before the catch-all `*` route):

```tsx
          <Route
            path="/voice"
            element={
              <ProtectedRoute>
                <VoiceAssistant />
              </ProtectedRoute>
            }
          />
```

- [ ] **Step 26: Run the full suite + build**

Run: `cd frontend && npm run build && npm test`
Expected: build succeeds, all tests PASS (including the pre-existing suite — this task doesn't touch any file with a text-preservation constraint).

- [ ] **Step 27: Manual check**

Run: `npm run dev`, open `/voice`. Click "Start talking", grant mic permission, speak, click "Stop recording". Confirm: a user transcript bubble appears, then an assistant bubble streams in token-by-token, then spoken audio plays back. Click the mic again while the assistant is speaking and confirm playback stops immediately and a new recording starts (barge-in).

- [ ] **Step 28: Commit**

```bash
git add frontend/src/pages/VoiceAssistant.tsx frontend/src/__tests__/VoiceAssistant.test.tsx frontend/src/App.tsx
git commit -m "feat(frontend): add Voice Assistant page (mic capture, live transcript, TTS playback)"
```

---

## Task 16: Final regression pass

**Files:** none (verification only)

- [ ] **Step 1: Full automated suite**

Run: `cd frontend && npm run build && npm test`
Expected: build succeeds, all tests pass.

- [ ] **Step 2: Grep the whole `src/` tree for leftover raw literals**

Run: `grep -rn "text-gray-\|bg-gray-\|border-gray-\|bg-white\b" frontend/src --include=*.tsx | grep -v AudioLibrary.tsx | grep -v AudioPlayer.tsx`
Expected: no output. (`AudioLibrary.tsx`/`AudioPlayer.tsx` are the documented fixed-dark exception.)

- [ ] **Step 3: Manual browser pass**

Run: `npm run dev`. For each of Light / Dark / System (toggle via the sidebar `ThemeSwitch`):
- Visit `/sources`, `/search`, `/audio`, `/videocall`, `/pr-review`, `/voice`, `/login`, and a document/video workspace (all tabs: chat, notes, tags/study or transcript/explanation).
- Confirm text is readable (no light-on-light or dark-on-dark), borders/surfaces are visually distinct, and the chat/explanation panels render markdown (bold, lists, code) instead of raw syntax.
- With theme set to "System", change the OS theme and confirm the app follows live without a reload.

- [ ] **Step 4: No commit for this task** — it's verification only. If Step 2 or Step 3 surfaces a miss, fix it in the relevant earlier task's file and amend that task's commit message context (create a small follow-up commit, e.g. `fix(frontend): retint missed literal in <file>`), then re-run Steps 1-3.
