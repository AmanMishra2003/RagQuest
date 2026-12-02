import {
  CloseIcon,
  ExternalLinkIcon,
  SourcesHeaderIcon,
  SourceTypeIcon,
} from './Icons';

export default function SourcesPanel({
  sources,
  isOpen,
  onClose,
  onOpenSource,
  activeSourceId,
  selectedRole,
  isBackendOnline,
  onRestorePreview,
}) {
  if (!isOpen) return null;

  return (
    <aside className="sources-panel-glass" aria-label="Authorized Sources">
      <div className="sources-panel-header">
        <div className="sources-panel-title">
          <SourcesHeaderIcon size={17} />
          <span>Sources ({sources.length})</span>
        </div>
        <button
          type="button"
          className="sources-close-btn"
          onClick={onClose}
          aria-label="Close sources panel"
        >
          <CloseIcon size={16} />
        </button>
      </div>

      <div className="sources-list-scroll">
        {sources.length === 0 ? (
          <div className="sources-empty-glass">
            <p>
              No sources loaded for <strong>{selectedRole?.role}</strong> yet.
              Prior-role sources clear automatically on role switch.
            </p>
            {!isBackendOnline && onRestorePreview && (
              <button
                type="button"
                className="source-action-btn"
                style={{ marginTop: '12px' }}
                onClick={onRestorePreview}
              >
                Show UI Mockup Preview
              </button>
            )}
          </div>
        ) : (
          sources.map((src) => {
            const isSelected = activeSourceId === src.source_id;
            return (
              <article
                key={src.source_id || src.citation}
                className={`source-card-glass ${isSelected ? 'is-highlighted' : ''}`}
              >
                <div className="source-card-top">
                  <span className="source-card-icon">
                    <SourceTypeIcon type={src.type} size={20} />
                  </span>
                  <div className="source-card-meta">
                    <h3 className="source-card-title">{src.title || src.source_id}</h3>
                    {src.subtitle && (
                      <p className="source-card-subtitle">{src.subtitle}</p>
                    )}
                    {src.snippet && (
                      <p className="source-card-snippet">{src.snippet}</p>
                    )}
                  </div>
                </div>

                <div className="source-card-actions">
                  <button
                    type="button"
                    className="source-action-btn"
                    onClick={() => onOpenSource(src)}
                  >
                    <span>{src.actionLabel || 'View Details'}</span>
                    <ExternalLinkIcon size={12} />
                  </button>
                </div>
              </article>
            );
          })
        )}
      </div>
    </aside>
  );
}
