import { CloseIcon, SourceTypeIcon } from './Icons';

export default function SourceViewer({
  source,
  isLoading,
  error,
  onClose,
  selectedRole,
}) {
  if (!source) return null;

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
            <SourceTypeIcon type={source.type} size={22} />
            <div>
              <h3>{source.title || source.source_id}</h3>
              <p>
                {source.citation || source.source_id}
                {source.subtitle ? ` · ${source.subtitle}` : ''}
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
            <pre className="source-modal-content">
              {source.content || source.snippet || 'No preview content available.'}
            </pre>
          )}
        </div>
      </div>
    </div>
  );
}
