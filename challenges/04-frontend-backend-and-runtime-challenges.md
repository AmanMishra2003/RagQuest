# 04 — Frontend, FastAPI & Runtime Environment Challenges

## 1. Role-Switch Async Race Condition in React
- **Problem:** In [App.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/App.jsx), `ChatInput` disabled during an active request (`isLoading = true`), while [RoleSelector.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/components/RoleSelector.jsx) remained clickable. Switching roles while `POST /api/chat` was still awaiting allowed the previous role's response to overwrite the newly cleared chat state—violating role-switch isolation.
- **Resolution:**
  - Disabled `RoleSelector` whenever `isLoading` is `true` and guarded `handleRoleChange` on `isLoading`.
  - Wired `AbortController` into `sendChatMessage()` ([api.js](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/services/api.js#L20-L26)) and added a red **Cancel** button in [ChatInput.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/components/ChatInput.jsx#L50-L71) and [MessageList.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/components/MessageList.jsx#L294-L307).

## 2. Mobile Horizontal Overflow on Probability Breakdown Rows
- **Problem:** The 5-column `.classification-prob-row` CSS grid (`minmax(150px, 1.4fr) minmax(90px, 1fr) 54px 56px 76px`) exceeded narrow mobile container widths (`< 720px`).
- **Resolution:** Added a `@media (max-width: 720px)` rule in [App.css](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/App.css#L1436-L1449) that spans the label onto its own top row (`grid-column: 1 / -1`) and keeps the progress bar, percentage, and badges aligned below it.

## 3. Heavy ML Model Loading Latency & Concurrency
- **Problem:** Loading `all-MiniLM-L6-v2` and `MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33` per request would stall API responses, and concurrent first requests could load duplicate model weights into RAM.
- **Resolution:**
  - Protected lazy-loaded caches in [model_manager.py](file:///Users/mac/Desktop/RagQuest/backend/app/services/model_manager.py) with `threading.Lock` (`self._lock`).
  - Preloaded both models once at FastAPI startup inside `lifespan()` in [server.py](file:///Users/mac/Desktop/RagQuest/backend/server.py#L29-L37) and stored shared services on `app.state.services`.

## 4. Offline Sandbox Network Constraints
- **Problem:** Running `uv add` or first-time Hugging Face model downloads inside the network-isolated sandbox failed with DNS resolution errors (`nodename nor servname provided, or not known`).
- **Resolution:** Downloaded `MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33` and installed `fastapi` cleanly into `backend/.venv` and `~/.cache/huggingface/hub` outside the sandbox once, while configuring `ModelManager(local_files_only=True)` in [server.py](file:///Users/mac/Desktop/RagQuest/backend/server.py#L32) and tests so runtime execution works completely offline inside the sandbox.

## 5. Minor Remaining UI Polish Items
- **Static Browse tab text ([App.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/App.jsx#L351)):** Still reads `"16 PDFs, 4 DOCX"` rather than the verified `20` PDFs and `5` DOCX (`30` total files).
- **Cancel banner styling ([App.jsx](file:///Users/mac/Desktop/RagQuest/frontend/ChatBuddy/src/App.jsx#L184)):** Clicking Cancel displays `"Request cancelled."` inside the red `.error-banner-glass` alert rather than a neutral status notice.
