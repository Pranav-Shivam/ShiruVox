
# Frontend Redesign: Design System, Theming, Markdown Rendering

Date: 2026-09-18
Status: Approved (sections confirmed by user in chat)

## Problem

The frontend (`frontend/src`, 17 files, ~3,400 lines) has no design system:

- Every component hardcodes literal Tailwind `gray-*`/`white` classes for
  backgrounds, borders, and text. No shared tokens, no shared UI primitives
  (buttons, inputs, cards are duplicated ad hoc in every file).
- No dark mode. No theme switching of any kind.
- Chat messages, notes previews, and explanation text render as raw plain
  text (`<p className="whitespace-pre-wrap">{content}</p>`). `marked` +
  `dompurify` are installed but only wired into PDF export
  (`src/lib/exportPdf.ts`) — never used for on-screen rendering. This is
  why markdown syntax (`**bold**`, `- list`, etc.) shows up as raw
  characters in the chat UI.
- No icons anywhere; all controls are text buttons/native selects.

## Goals

1. Add day / night / system theme modes, persisted, with live OS-level
   follow when in "system" mode.
2. Introduce a small semantic design-token layer + shared UI primitives so
   every component draws from one source of truth instead of literal
   color classes.
3. Fix on-screen markdown rendering in chat (and explanation text) so
   formatted responses actually render instead of showing raw syntax.
4. Apply the resulting system across the entire app (all pages/panels) in
   one pass, polishing visual consistency (spacing, icons, contrast) along
   the way.

## Non-goals

- No live Mermaid diagram rendering inside chat bubbles. PDF export keeps
  its existing full render pipeline; on-screen, fenced ```mermaid blocks
  render as plain code blocks.
- No introduction of a full component/primitive library (Radix, shadcn,
  Headless UI). The app's interaction surface (native selects, buttons,
  textareas, no dialogs/menus/popovers) doesn't need one.
- No backend changes.

## Approach

Rejected alternatives:

- **Scatter `dark:` Tailwind variants across every className** — doubles
  the maintenance surface across 17 files that already duplicate color
  literals; high risk of missed spots and inconsistency over time.
- **Adopt a full component kit (shadcn/Radix)** — pulls in dependency
  weight (Radix primitives, `class-variance-authority`, `tailwind-merge`)
  for interaction patterns (dialogs, popovers, menus) this app doesn't
  have. Not justified by current complexity.

Chosen approach: **semantic CSS-variable design tokens + a `.dark` class
toggle + a small set of hand-rolled primitives**, all consuming token
classes instead of literal colors.

### 1. Theme system

- `ThemeContext` / `ThemeProvider` (`src/theme/ThemeContext.tsx`) holds
  `theme: "light" | "dark" | "system"`, persisted to `localStorage`
  (key: `shiruvox-theme`).
- Resolves an effective `light`/`dark` value and applies it as both a
  `data-theme` attribute and a `.dark` class on `<html>`.
- When `theme === "system"`, subscribes to
  `matchMedia("(prefers-color-scheme: dark)")` and updates live on OS
  changes.
- Tokens defined once in `src/index.css` as CSS variables under `:root`
  (light) and `:root.dark` (dark): `--color-bg`, `--color-surface`,
  `--color-surface-raised`, `--color-border`, `--color-fg`,
  `--color-fg-muted`, `--color-accent`, `--color-accent-fg`,
  `--color-danger`, `--color-danger-fg`.
- Tailwind v4 `@theme` block maps utility names to these variables
  (`bg-surface`, `text-fg`, `border-border`, `text-fg-muted`,
  `bg-accent`, etc.) plus a `@custom-variant dark (&:where(.dark, .dark *));`
  so `dark:` remains available for the rare case a component needs an
  override beyond the token swap.

### 2. Shared primitives (`src/components/ui/`)

| Component                | Purpose                                                        |
| ------------------------ | -------------------------------------------------------------- |
| `Button`               | primary / secondary / ghost / danger variants, sm/md sizes     |
| `IconButton`           | icon-only square button (export, send, theme trigger)          |
| `Select`               | styled wrapper around native`<select>` (keeps native a11y)   |
| `Input` / `Textarea` | consistent border/focus-ring styling                           |
| `Card` / `Panel`     | surface container, replaces raw styled`div`s                 |
| `ThemeSwitch`          | 3-way segmented control (Sun/Moon/Monitor icons, lucide-react) |
| `Badge`                | small pill for citations/key-terms/persona tags                |
| `MarkdownMessage`      | see below                                                      |

All primitives use only token classes (`bg-surface`, `border-border`,
`text-fg`, `text-fg-muted`, `bg-accent`) — never raw `gray-*` literals —
so the theme swap is centralized and consistent.

### 3. Markdown rendering

New `MarkdownMessage` component: `marked.parse()` → `DOMPurify.sanitize()`
→ rendered via `dangerouslySetInnerHTML`, styled with
`@tailwindcss/typography`'s `prose` / `prose-invert` classes (invert
switches automatically with the `.dark` class). Used in:

- `ChatPanel`'s `MessageBubble` — replaces
  `<p className="whitespace-pre-wrap">{message.content}</p>`.
- `ExplanationPanel` — block explanation text.

Sanitization config mirrors the one already in `exportPdf.ts`. No live
Mermaid rendering (see Non-goals).

### 4. New dependencies

- `lucide-react` — icon set for nav items, buttons, theme switch.
- `@tailwindcss/typography` — `prose`/`prose-invert` markdown styling.

### 5. Rollout (single implementation effort, phased)

1. Design-token CSS + `ThemeProvider` + Tailwind config wiring.
2. UI primitives (`src/components/ui/*`) + `MarkdownMessage`.
3. `Layout` — sidebar nav gets icons per link, `ThemeSwitch` in footer.
4. Workspace panel stack: `ChatPanel`, `NotesPanel`, `ExplanationPanel`,
   `StudyPanel`, `TagsPanel`, `TranscriptPanel`, `AudioPlayer`,
   `DictationButton`. Persona colors (`src/lib/personas.ts`) get
   dark-safe variants (current `bg-purple-50 text-purple-900` etc. are
   unreadable in dark mode).
5. Remaining pages: `Login`, `Sources`, `Search`, `PrReview`, `VideoCall`,
   `AudioLibrary`, `Home`.

Every touched file uses tokens/primitives — no raw `gray-*`/`white`
literals left behind.

### 6. Testing

- Add a smoke test for `MarkdownMessage` (renders bold/list/code, strips
  `<script>` tags — sanitizer regression guard).
- Add a smoke test for `ThemeProvider` (persists choice to localStorage,
  resolves system preference correctly).
- Existing vitest suite (`exportPdf.test.ts`, etc.) stays green, unmodified.
- Manual browser pass: toggle all 3 modes on every page, check contrast/
  readability, verify OS-level dark-mode change updates "system" mode
  live without a page reload.

## Open risks

- `@tailwindcss/typography`'s default `prose` sizing may need trimming
  (`prose-sm`) to fit compact chat bubbles — verified visually during
  implementation, not blocking the design.
- Touching 17 files in one effort is a large diff; implementation plan
  should phase it (per Rollout above) so each phase is independently
  reviewable/testable rather than one giant commit.
