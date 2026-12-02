# Conversation 14 — Explaining `nvidia-*` / `cuda-*` Entries in `requirements.txt`

**Date:** 2026-12-02

## User Prompt
> what are these nvidia dependencies?

## Summary of Explanation
- `sentence-transformers` depends on `torch`, and `uv.lock` resolves packages cross-platform (Linux, macOS, Windows).
- On Linux, standard PyPI `torch` pulls in NVIDIA CUDA runtime wheels (`nvidia-*`, `cuda-bindings`, `cuda-toolkit`, `triton`), so `uv export` writes them into [requirements.txt](file:///Users/mac/Desktop/RagQuest/backend/requirements.txt) guarded by `; sys_platform == 'linux'` environment markers.
- Verified via `uv pip list --python backend/.venv/bin/python`: **none** of those `nvidia`/`cuda`/`triton` packages are installed in the local macOS `.venv`, and `pip` skips them automatically on macOS/Windows.
- Created [conversation14.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation14.md).
