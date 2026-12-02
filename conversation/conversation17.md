# Conversation 17 — Why Functional Loaders Were Used Instead of `DocumentLoader` Classes

**Date:** 2026-12-02

## User Prompt
> why didn't you use documentloader with diff class to get document structure

## Summary of Explanation
1. **Why functions instead of custom `BaseDocumentLoader` subclasses:**
   - Followed the earlier direction (*"make class for modelManager, embedding Manager, and function chunking"*) and `architecture.md`'s guidance to avoid empty class abstractions.
   - `ModelManager` and `EmbeddingManager` manage stateful cached models, whereas file parsing (`path -> list[Document]`) is stateless, so a handler dict (`{".pdf": chunk_pdf_file, ".docx": chunk_docx_file, ".md": chunk_markdown_file, ".txt": chunk_text_file}`) in [documents_loader.py](file:///Users/mac/Desktop/RagQuest/backend/app/ingestion/documents_loader.py) avoids boilerplate class wrappers.
2. **Why direct `pymupdf` / `python-docx` parsers instead of LangChain's `PyMuPDFLoader` / `Docx2txtLoader` / `DirectoryLoader`:**
   - **DOCX tables & metadata:** `Docx2txtLoader` flattens DOCX to raw text and loses table structure; `python-docx` lets us walk paragraphs and tables in order (`_iter_docx_blocks`), extract Page-1 `Classification`/`Document ID`/`Owner`, convert tables to Markdown pipe rows, and track section headings.
   - **PDF headers & metadata:** `pymupdf` directly lets us strip repeating MWI page headers/footers and propagate Page-1 metadata to all pages while preserving exact `#pX` provenance.
   - **Dependencies:** Avoids adding `langchain-community` or `docx2txt` when `pymupdf` and `python-docx` are already in the baseline.
3. **Extensibility:** If class-based loaders (`BaseDocumentLoader` + `PDFLoader`/`DocxLoader`/etc., separating `load()` from `chunk()`) are preferred later, the existing functions can be wrapped cleanly with no parsing rewrite.
- Created [conversation17.md](file:///Users/mac/Desktop/RagQuest/conversation/conversation17.md).
