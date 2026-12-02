import { useEffect, useState } from 'react';
import { Document, Page, pdfjs } from 'react-pdf';
import 'react-pdf/dist/Page/AnnotationLayer.css';
import 'react-pdf/dist/Page/TextLayer.css';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { getSourcePdfUrl } from '../services/api';
import { CloseIcon, SourceTypeIcon } from './Icons';

pdfjs.GlobalWorkerOptions.workerSrc = new URL(
  'pdfjs-dist/build/pdf.worker.min.mjs',
  import.meta.url,
).toString();

function formatSqlCell(value) {
  if (value === null || value === undefined) {
    return <span className="sql-null-badge">NULL</span>;
  }
  if (value === '') {
    return <span className="sql-empty-badge">&quot;&quot;</span>;
  }
  if (typeof value === 'boolean') {
    return <span className="sql-bool-badge">{value ? 'true' : 'false'}</span>;
  }
  return String(value);
}

function PdfDocumentView({ source, roleName }) {
  const citedPage = source.page_number ? Number(source.page_number) : 1;
  const [pageNumber, setPageNumber] = useState(citedPage);
  const [numPages, setNumPages] = useState(source.total_pages || 1);
  const [viewMode, setViewMode] = useState('pdf');
  const [pdfLoadError, setPdfLoadError] = useState(false);

  useEffect(() => {
    setPageNumber(source.page_number ? Number(source.page_number) : 1);
    setNumPages(source.total_pages || 1);
    setPdfLoadError(false);
    setViewMode('pdf');
  }, [source.source_id, source.page_number, source.total_pages]);

  const pdfUrl = getSourcePdfUrl({ sourceId: source.source_id, role: roleName });
  const pages = source.pages || [];
  const activePageText =
    pages.find((p) => p.page_number === pageNumber)?.text ||
    source.content ||
    'No extracted text available for this page.';

  return (
    <div className="source-pdf-viewer">
      <div className="pdf-toolbar-glass">
        <div className="pdf-nav-group">
          <button
            type="button"
            className="pdf-nav-btn"
            disabled={pageNumber <= 1}
            onClick={() => setPageNumber((p) => Math.max(1, p - 1))}
          >
            Prev
          </button>
          <span className="pdf-page-indicator">
            Page {pageNumber} of {numPages}
          </span>
          <button
            type="button"
            className="pdf-nav-btn"
            disabled={pageNumber >= numPages}
            onClick={() => setPageNumber((p) => Math.min(numPages, p + 1))}
          >
            Next
          </button>
        </div>

        <div className="pdf-meta-controls">
          {source.page_number && (
            <button
              type="button"
              className={`pdf-cited-pill ${
                pageNumber === citedPage ? 'is-current' : ''
              }`}
              onClick={() => setPageNumber(citedPage)}
            >
              Cited Page p.{citedPage}
            </button>
          )}
          <div className="pdf-mode-toggle">
            <button
              type="button"
              className={`pdf-mode-btn ${viewMode === 'pdf' ? 'is-active' : ''}`}
              onClick={() => setViewMode('pdf')}
            >
              PDF
            </button>
            <button
              type="button"
              className={`pdf-mode-btn ${viewMode === 'text' ? 'is-active' : ''}`}
              onClick={() => setViewMode('text')}
            >
              Text
            </button>
          </div>
        </div>
      </div>

      {viewMode === 'pdf' && !pdfLoadError ? (
        <div
          className={`pdf-canvas-stage ${
            source.page_number && pageNumber === citedPage ? 'is-cited-page' : ''
          }`}
        >
          <Document
            file={pdfUrl}
            onLoadSuccess={({ numPages: loadedPages }) => setNumPages(loadedPages)}
            onLoadError={() => setPdfLoadError(true)}
            loading={
              <p className="modal-loading-text">Rendering PDF page {pageNumber}...</p>
            }
          >
            <Page
              pageNumber={pageNumber}
              width={660}
              renderTextLayer
              renderAnnotationLayer
            />
          </Document>
        </div>
      ) : (
        <div
          className={`extracted-page-box ${
            source.page_number && pageNumber === citedPage ? 'is-cited-page' : ''
          }`}
        >
          {pdfLoadError && (
            <div className="viewer-notice-pill">
              PDF canvas unavailable in current browser context; showing extracted page text.
            </div>
          )}
          <pre className="source-modal-content">{activePageText}</pre>
        </div>
      )}
    </div>
  );
}

function DocumentSectionsView({ source }) {
  const sections = source.sections || [];
  if (sections.length > 0) {
    return (
      <div className="source-sections-list">
        {sections.map((sec, idx) => (
          <div key={`${sec.section_title}-${idx}`} className="source-section-card">
            <div className="source-section-header">
              <strong>{sec.section_title || `Section ${idx + 1}`}</strong>
              {sec.citation && <span className="viewer-code-pill">{sec.citation}</span>}
            </div>
            {source.file_format === 'md' ? (
              <div className="structured-markdown-body">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{sec.text}</ReactMarkdown>
              </div>
            ) : (
              <pre className="source-modal-content">{sec.text}</pre>
            )}
          </div>
        ))}
      </div>
    );
  }

  if (source.file_format === 'md') {
    return (
      <div className="structured-markdown-body">
        <ReactMarkdown remarkPlugins={[remarkGfm]}>
          {source.content || source.snippet || 'No document content available.'}
        </ReactMarkdown>
      </div>
    );
  }

  return (
    <pre className="source-modal-content">
      {source.content || source.snippet || 'No document content available.'}
    </pre>
  );
}

function SqlTableView({ source }) {
  const columns = source.columns || [];
  const rows = source.rows || [];

  return (
    <div className="source-sql-viewer">
      <div className="viewer-facts-row">
        <span className="viewer-fact-pill">
          Table: <code>{source.table_name}</code>
        </span>
        <span className="viewer-fact-pill">
          PK: <code>{source.primary_key_column}={source.primary_key}</code>
        </span>
        <span className="viewer-fact-pill">{source.citation}</span>
      </div>

      {rows.length > 0 && columns.length > 0 ? (
        <div className="source-sql-scroll">
          <table className="source-sql-table">
            <thead>
              <tr>
                {columns.map((col) => (
                  <th key={col}>{col}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, rIdx) => (
                <tr key={rIdx}>
                  {columns.map((col) => (
                    <td key={col}>{formatSqlCell(row[col])}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <pre className="source-modal-content">
          {source.content || 'No authorized SQLite columns available.'}
        </pre>
      )}
    </div>
  );
}

function LogEvidenceView({ source }) {
  const fields = source.fields && typeof source.fields === 'object' ? source.fields : null;
  const contextLines = source.context_lines || [];

  return (
    <div className="source-log-viewer">
      <div className="viewer-facts-row">
        <span className="viewer-fact-pill">
          File: <code>{source.filename || source.source_id}</code>
        </span>
        {source.line_number && (
          <span className="viewer-fact-pill">Line: {source.line_number}</span>
        )}
        {source.timestamp_utc && (
          <span className="viewer-fact-pill">Time: {source.timestamp_utc}</span>
        )}
        <span className="viewer-fact-pill">{source.citation}</span>
      </div>

      {fields && Object.keys(fields).length > 0 && (
        <div className="log-fields-card">
          <div className="log-card-label">Parsed Fields</div>
          <div className="log-fields-grid">
            {Object.entries(fields).map(([key, val]) => (
              <div key={key} className="log-field-item">
                <span className="log-field-key">{key}</span>
                <span className="log-field-val">
                  {typeof val === 'object' ? JSON.stringify(val) : String(val)}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {contextLines.length > 0 ? (
        <div className="log-lines-box">
          {contextLines.map((entry) => (
            <div
              key={entry.line_number}
              className={`log-line-row ${entry.is_target ? 'is-target' : ''}`}
            >
              <span className="log-line-num">{entry.line_number}</span>
              <code className="log-line-raw">{entry.raw_line}</code>
            </div>
          ))}
        </div>
      ) : (
        <pre className="source-modal-content">{source.raw_line || source.content}</pre>
      )}
    </div>
  );
}

function EmailEvidenceView({ source }) {
  const recipients = (source.recipients || []).join(', ');
  const cc = (source.cc || []).join(', ');
  const attachments = source.attachments || [];

  return (
    <div className="source-email-viewer">
      <div className="email-headers-card">
        <div className="email-subject">{source.subject || source.title}</div>
        <div className="email-header-grid">
          <span className="email-h-label">From</span>
          <span>{source.sender || 'Unknown'}</span>
          <span className="email-h-label">To</span>
          <span>{recipients || '—'}</span>
          {cc && (
            <>
              <span className="email-h-label">CC</span>
              <span>{cc}</span>
            </>
          )}
          <span className="email-h-label">Date</span>
          <span>{source.timestamp_utc || 'Unknown'}</span>
        </div>
      </div>

      <div className="email-body-card">
        <pre className="source-modal-content">{source.body || source.content}</pre>
      </div>

      {attachments.length > 0 && (
        <div className="email-attachments-card">
          <div className="log-card-label">Authorized Attachments ({attachments.length})</div>
          {attachments.map((att, idx) => (
            <details key={`${att.filename}-${idx}`} className="attachment-item">
              <summary>{att.filename}</summary>
              <pre className="source-modal-content">{att.content}</pre>
            </details>
          ))}
        </div>
      )}
    </div>
  );
}

function SlackEvidenceView({ source }) {
  const messages = source.messages || [];

  return (
    <div className="source-slack-viewer">
      <div className="viewer-facts-row">
        <span className="viewer-fact-pill">
          Channel: <code>{source.channel_name || source.channel_id}</code>
        </span>
        <span className="viewer-fact-pill">
          {source.is_private ? 'Private Channel' : 'Public Channel'}
        </span>
        {source.thread_ts && (
          <span className="viewer-fact-pill">Thread: {source.thread_ts}</span>
        )}
      </div>

      {messages.length > 0 ? (
        <div className="slack-thread-list">
          {messages.map((msg) => (
            <div
              key={msg.message_id}
              className={`slack-msg-card ${msg.is_highlighted ? 'is-highlighted' : ''}`}
            >
              <div className="slack-msg-meta">
                <span className="slack-sender">{msg.sender || msg.emp_id}</span>
                <span className="slack-id-pill">{msg.message_id}</span>
                <span className="slack-time">{msg.timestamp_utc}</span>
              </div>
              <p className="slack-msg-text">{msg.text}</p>
            </div>
          ))}
        </div>
      ) : (
        <pre className="source-modal-content">{source.content}</pre>
      )}
    </div>
  );
}

export default function SourceViewer({
  source,
  isLoading,
  error,
  onClose,
  selectedRole,
}) {
  useEffect(() => {
    if (!source) return undefined;
    function handleKeyDown(event) {
      if (event.key === 'Escape') {
        onClose();
      }
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [source, onClose]);

  if (!source) return null;

  function renderSourceBody() {
    if (source.type === 'document') {
      if (source.file_format === 'pdf') {
        return <PdfDocumentView source={source} roleName={selectedRole.role} />;
      }
      return <DocumentSectionsView source={source} />;
    }
    if (source.type === 'sql') {
      return <SqlTableView source={source} />;
    }
    if (source.type === 'log') {
      return <LogEvidenceView source={source} />;
    }
    if (source.type === 'email') {
      return <EmailEvidenceView source={source} />;
    }
    if (source.type === 'slack') {
      return <SlackEvidenceView source={source} />;
    }
    return (
      <pre className="source-modal-content">
        {source.content || source.snippet || 'No preview content available.'}
      </pre>
    );
  }

  return (
    <div
      className="modal-backdrop-glass"
      role="dialog"
      aria-modal="true"
      aria-label="Authorized Source Details"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="source-modal-glass">
        <div className="source-modal-header">
          <div className="source-modal-title-group">
            <button
              type="button"
              className="mobile-viewer-back-btn"
              onClick={onClose}
            >
              ← Back
            </button>
            <SourceTypeIcon type={source.type} size={22} />
            <div>
              <h3>{source.title || source.source_id}</h3>
              <p>
                <span className="viewer-type-badge">{String(source.type || 'source').toUpperCase()}</span>
                {' · '}
                {source.citation || source.source_id}
                {source.subtitle && source.subtitle !== source.citation ? ` · ${source.subtitle}` : ''}
              </p>
            </div>
          </div>

          <button
            type="button"
            className="sources-close-btn"
            onClick={onClose}
            aria-label="Close source viewer"
          >
            <CloseIcon size={17} />
          </button>
        </div>

        <div className="source-modal-meta-bar">
          <span>Verified for: {selectedRole.role}</span>
          {source.isPreview && <span className="preview-pill">Design Preview</span>}
        </div>

        <div className="source-modal-body">
          {isLoading ? (
            <p className="modal-loading-text">Re-verifying authorization and loading source...</p>
          ) : error ? (
            <div className="error-banner-glass">{error}</div>
          ) : (
            renderSourceBody()
          )}
        </div>
      </div>
    </div>
  );
}
