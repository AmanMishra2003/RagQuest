# Conversation 8 — Sources Panel Visibility Across Role Switches & Viewports

**Date:** 2026-12-02

## User Prompt
> i can see sources only on reload

## Summary of Findings & Changes
Identified two reasons `Sources (3)` only appeared on fresh reload:
1. **Role-switch clearing without live backend:** On initial reload, `sources` is seeded with `INITIAL_SHOWCASE_SOURCES` for `EMP-002 — Meera Krishnan`. Switching roles clears `sources` (`[]`) for role-switch safety, and because the backend is not yet running, no new citations populate `sources`.
2. **Responsive CSS hiding (`max-width: 880px`):** `.sources-panel-glass` previously had `display: none` under `880px` viewport width.

Implemented fixes:
- **[App.css](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/App.css):** Replaced `display: none` at `880px` with a `245px` docked panel (`<= 880px`) and an overlay drawer (`<= 720px`) so the Sources panel never disappears silently on narrower windows.
- **[SourcesPanel.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/components/SourcesPanel.jsx) & [App.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/App.jsx):** Updated the `Sources (0)` empty state to explain that prior-role sources clear on role switch, and added a **Show UI Mockup Preview** button when in offline prototype mode so the 3-card preview can be restored without reloading.

## Verification
- `npm --prefix /Users/mac/Desktop/RagQuest/frontend/ChatBuddy run build` — passed (`vite build`, 26 modules transformed).
- `npm --prefix /Users/mac/Desktop/RagQuest/frontend/ChatBuddy run lint` — passed (`eslint .`, exit code 0).

## Implementations
- Edited [App.css](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/App.css), [SourcesPanel.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/components/SourcesPanel.jsx), [App.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/App.jsx).
- Created [conversation8.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation8.md).
