# Conversation 7 — Chat Alignment, ChatBuddy Branding, Sources Visibility & Dropdown Opacity

**Date:** 2026-12-02

## User Prompt
> add user prompt to right and response to left side 
> change name to chatbuddy
> why sources section only showing for first person dropdown has to much transparency i can see background text

## Summary of Changes & Explanations
1. **User Prompts on Right, Responses on Left ([App.css](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/App.css)):**
   - Updated `.message-row.is-user` to `flex-direction: row-reverse` and styled `.user-bubble-glass` with right-aligned chat-bubble corners (`16px 16px 4px 16px`), keeping `.message-row.is-assistant` aligned on the left.
2. **Renamed Brand to ChatBuddy ([index.html](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/index.html), [App.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/App.jsx), [Sidebar.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/components/Sidebar.jsx), [MessageList.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/components/MessageList.jsx)):**
   - Changed header title to `ChatBuddy`, sidebar nav item to `Ask ChatBuddy`, empty-state heading to `Ask ChatBuddy anything about MWI`, and page `<title>` to `ChatBuddy — MWI Company Knowledge Assistant`.
3. **Why Sources Only Showed for First Person & Fix ([App.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/App.jsx)):**
   - Explained that initial load displays the `Sources (3)` showcase for `EMP-002 — Meera Krishnan`, and `handleRoleChange()` previously cleared `sources` AND set `isSourcesOpen(false)`, collapsing the panel on role switch.
   - Updated `handleRoleChange()` to keep `isSourcesOpen(true)` (and always show the `Sources (N)` reopen pill when collapsed) so every role still sees the `Sources` panel (`Sources (0)` empty state until a live query is run) while maintaining strict role-switch isolation.
4. **Reduced Dropdown Transparency ([App.css](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/App.css)):**
   - Increased `.role-menu-glass` background opacity to `rgba(250, 252, 255, 0.97)` with crisp border and shadow so underlying text does not bleed through.

## Verification
- `npm --prefix /Users/mac/Desktop/RagQuest/frontend/ChatBuddy run build` — passed (`vite build`, 26 modules transformed).
- `npm --prefix /Users/mac/Desktop/RagQuest/frontend/ChatBuddy run lint` — passed (`eslint .`, exit code 0).

## Implementations
- Edited [index.html](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/index.html), [Sidebar.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/components/Sidebar.jsx), [MessageList.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/components/MessageList.jsx), [App.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/App.jsx), [App.css](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/App.css).
- Created [conversation7.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation7.md).
