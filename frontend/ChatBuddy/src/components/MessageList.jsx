import { Children, cloneElement, isValidElement, useEffect, useMemo, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  CheckIcon,
  CopyIcon,
  RefreshIcon,
  SourcesHeaderIcon,
  SparkleIcon,
  ThumbDownIcon,
  ThumbUpIcon,
  UserFilledCircleIcon,
} from './Icons';

const CITATION_REGEX = /(\[(?:DOC|SQL|LOG|EMAIL|SLACK):[^\]]+\])/gi;
const SINGLE_CITATION_REGEX = /^\[(DOC|SQL|LOG|EMAIL|SLACK):[^\]]+\]$/i;

const EVIDENCE_GROUPS = [
  { key: 'documents', label: 'Documents & Policies' },
  { key: 'sql', label: 'SQLite Database' },
  { key: 'logs', label: 'Operational Logs' },
  { key: 'emails', label: 'Emails' },
  { key: 'slack', label: 'Slack' },
];

function renderCitationNodes(children, onCitationClick) {
  return Children.map(children, (child) => {
    if (typeof child === 'string') {
      const parts = child.split(CITATION_REGEX);
      if (parts.length === 1) return child;
      return parts.map((part, idx) => {
        if (!part) return null;
        if (SINGLE_CITATION_REGEX.test(part)) {
          return (
            <button
              key={`${part}-${idx}`}
              type="button"
              className="inline-citation-btn"
              onClick={() => onCitationClick(part)}
              title={`Inspect ${part}`}
            >
              {part}
            </button>
          );
        }
        return part;
      });
    }

    if (isValidElement(child) && child.props?.children !== undefined && child.type !== 'button') {
      return cloneElement(child, {
        children: renderCitationNodes(child.props.children, onCitationClick),
      });
    }
    return child;
  });
}

function buildMarkdownComponents(onCitationClick) {
  return {
    h1: ({ children }) => <h2 className="md-heading md-h1">{renderCitationNodes(children, onCitationClick)}</h2>,
    h2: ({ children }) => <h3 className="md-heading md-h2">{renderCitationNodes(children, onCitationClick)}</h3>,
    h3: ({ children }) => <h4 className="md-heading md-h3">{renderCitationNodes(children, onCitationClick)}</h4>,
    h4: ({ children }) => <h5 className="md-heading md-h4">{renderCitationNodes(children, onCitationClick)}</h5>,
    p: ({ children }) => <p className="md-para">{renderCitationNodes(children, onCitationClick)}</p>,
    ul: ({ children }) => <ul className="md-list md-ul">{children}</ul>,
    ol: ({ children }) => <ol className="md-list md-ol">{children}</ol>,
    li: ({ children }) => <li className="md-list-item">{renderCitationNodes(children, onCitationClick)}</li>,
    strong: ({ children }) => <strong className="md-strong">{renderCitationNodes(children, onCitationClick)}</strong>,
    blockquote: ({ children }) => (
      <blockquote className="md-blockquote">{renderCitationNodes(children, onCitationClick)}</blockquote>
    ),
    table: ({ children }) => (
      <div className="markdown-table-scroll">
        <table className="md-table">{children}</table>
      </div>
    ),
    th: ({ children }) => <th className="md-th">{renderCitationNodes(children, onCitationClick)}</th>,
    td: ({ children }) => <td className="md-td">{renderCitationNodes(children, onCitationClick)}</td>,
    code: ({ className, children, ...props }) => {
      const text = String(children ?? '').trim();
      const isBlock = Boolean(className) || String(children ?? '').includes('\n');
      if (!isBlock && SINGLE_CITATION_REGEX.test(text)) {
        return (
          <button
            type="button"
            className="inline-citation-btn"
            onClick={() => onCitationClick(text)}
            title={`Inspect ${text}`}
          >
            {text}
          </button>
        );
      }
      if (isBlock) {
        return (
          <pre className="md-code-block">
            <code className={className} {...props}>
              {children}
            </code>
          </pre>
        );
      }
      return (
        <code className="md-inline-code" {...props}>
          {children}
        </code>
      );
    },
  };
}

function getZoneTag(prob, thresholds = {}) {
  const tLow = thresholds.t_low ?? 0.35;
  const tMaybe = thresholds.t_maybe ?? 0.45;
  const tHigh = thresholds.t_high ?? 0.7;
  if (prob >= tHigh) return { label: 'HIGH', cls: 'is-high' };
  if (prob >= tMaybe) return { label: 'MAYBE', cls: 'is-maybe' };
  if (prob >= tLow) return { label: 'LOW', cls: 'is-low' };
  return { label: 'NOISE', cls: 'is-noise' };
}

function getAnswerCopyText(msg) {
  if (msg.answer) return msg.answer;
  const parts = [];
  if (msg.lead) parts.push(msg.lead);
  if (msg.bullets?.length) {
    if (msg.bulletsTitle) parts.push(msg.bulletsTitle);
    parts.push(...msg.bullets.map((b) => `- ${b}`));
  }
  return parts.join('\n\n');
}

export default function MessageList({
  messages,
  isLoading,
  error,
  onCitationClick,
  onRegenerate,
  canRegenerate,
  onCancel,
}) {
  const bottomRef = useRef(null);
  const [copiedId, setCopiedId] = useState(null);
  const [feedbackById, setFeedbackById] = useState({});
  const markdownComponents = useMemo(
    () => buildMarkdownComponents(onCitationClick),
    [onCitationClick],
  );

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, isLoading, error]);

  async function handleCopy(msg) {
    const text = getAnswerCopyText(msg);
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(msg.id);
      setTimeout(() => setCopiedId((curr) => (curr === msg.id ? null : curr)), 1800);
    } catch {
      // Clipboard API unavailable in restricted contexts
    }
  }

  function toggleFeedback(msgId, value) {
    setFeedbackById((prev) => ({
      ...prev,
      [msgId]: prev[msgId] === value ? null : value,
    }));
  }

  return (
    <div className="messages-scroll">
      {(messages.length > 0 || isLoading || error) && (
        <div className="messages-spacer" aria-hidden="true" />
      )}

      {messages.length === 0 && !isLoading && (
        <div className="empty-chat-glass">
          <div className="empty-chat-badge">
            <SparkleIcon size={24} />
          </div>
          <h2>Ask ChatBuddy anything about MWI</h2>
          <p>
            Questions run across authorized company documents, SQLite records,
            operational logs, emails, and Slack messages for your active role.
          </p>
        </div>
      )}

      {messages.map((msg, index) => {
        if (msg.sender === 'user') {
          return (
            <div key={msg.id} className="message-row is-user">
              <div className="msg-avatar user-msg-avatar">
                <UserFilledCircleIcon size={28} />
              </div>
              <div className="user-bubble-glass">{msg.text}</div>
            </div>
          );
        }

        const isLastAssistant = index === messages.length - 1;
        const feedback = feedbackById[msg.id];
        const citations = msg.citations || [];

        return (
          <div key={msg.id} className="message-row is-assistant">
            <div className="msg-avatar assistant-msg-avatar">
              <SparkleIcon size={24} />
            </div>

            <div className="assistant-block">
              <div className="assistant-card-glass">
                {msg.answer ? (
                  <div className="assistant-answer-text structured-markdown-body">
                    <ReactMarkdown
                      remarkPlugins={[remarkGfm]}
                      components={markdownComponents}
                    >
                      {msg.answer}
                    </ReactMarkdown>
                  </div>
                ) : !msg.classification ? (
                  <div className="assistant-answer-text">
                    {msg.lead && <p>{msg.lead}</p>}
                    {msg.bullets?.length > 0 && (
                      <div className="assistant-bullets-group">
                        {msg.bulletsTitle && (
                          <p className="bullets-heading">{msg.bulletsTitle}</p>
                        )}
                        <ul>
                          {msg.bullets.map((bullet, bIdx) => (
                            <li key={bIdx}>{bullet}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                ) : null}

                {msg.groupedEvidence &&
                EVIDENCE_GROUPS.some(
                  (g) => (msg.groupedEvidence[g.key] || []).length > 0,
                ) ? (
                  <details className="grouped-evidence-details">
                    <summary className="grouped-evidence-summary">
                      <SourcesHeaderIcon size={15} />
                      <span>Supporting Evidence ({citations.length})</span>
                    </summary>
                    <div className="grouped-evidence-body">
                      {EVIDENCE_GROUPS.map((group) => {
                        const items = msg.groupedEvidence[group.key] || [];
                        if (items.length === 0) return null;
                        return (
                          <div key={group.key} className="evidence-group-block">
                            <div className="evidence-group-title">
                              {group.label} ({items.length})
                            </div>
                            <div className="citation-chip-list">
                              {items.map((item) => (
                                <button
                                  key={item.citation || item.source_id}
                                  type="button"
                                  className="citation-chip-glass"
                                  onClick={() => onCitationClick(item)}
                                  title={item.title || item.citation}
                                >
                                  {item.citation}
                                </button>
                              ))}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </details>
                ) : (
                  citations.length > 0 && (
                    <div className="inline-sources-box">
                      <div className="inline-sources-label">
                        <SourcesHeaderIcon size={15} />
                        <span>Sources:</span>
                      </div>
                      <div className="citation-chip-list">
                        {citations.map((cit) => (
                          <button
                            key={cit.citation || cit.source_id}
                            type="button"
                            className="citation-chip-glass"
                            onClick={() => onCitationClick(cit)}
                          >
                            {cit.citation}
                          </button>
                        ))}
                      </div>
                    </div>
                  )
                )}

                {msg.classification && (
                  <details className="classification-details-glass">
                    <summary className="classification-summary-bar">
                      <span
                        className={`classification-decision-badge ${
                          msg.classification.allow_retrieval ? 'is-allow' : 'is-deny'
                        }`}
                      >
                        {msg.classification.decision}
                      </span>
                      <span className="classification-meta">
                        {msg.classification.name || msg.classification.emp_id} (
                        {msg.classification.emp_id}) · Access check details
                      </span>
                    </summary>

                    <div className="classification-panel-glass">
                      {msg.classification.reason && (
                        <p className="classification-reason">{msg.classification.reason}</p>
                      )}

                      {msg.classification.thresholds && (
                        <div className="classification-thresholds">
                          <span>T_low: {msg.classification.thresholds.t_low}</span>
                          <span>T_maybe: {msg.classification.thresholds.t_maybe}</span>
                          <span>T_high: {msg.classification.thresholds.t_high}</span>
                          {msg.classification.thresholds.margin !== undefined && (
                            <span>Margin: {msg.classification.thresholds.margin}</span>
                          )}
                        </div>
                      )}

                      <div className="classification-prob-list">
                        {(msg.classification.probabilities || []).map((row) => {
                          const pct = Math.max(0, Math.min(100, row.probability * 100));
                          const zone = getZoneTag(
                            row.probability,
                            msg.classification.thresholds,
                          );
                          const accessCls =
                            row.tier === 'OFF_TOPIC'
                              ? 'is-offtopic'
                              : row.authorized
                                ? 'is-allowed'
                                : 'is-blocked';
                          const accessText =
                            row.tier === 'OFF_TOPIC'
                              ? 'OFF-TOPIC'
                              : row.authorized
                                ? 'ALLOWED'
                                : 'NO SCOPE';
                          return (
                            <div key={row.domain_id} className="classification-prob-row">
                              <div className="classification-prob-label" title={row.label}>
                                <span className="prob-domain-id">{row.domain_id}</span>
                                <span className="prob-domain-desc">{row.label}</span>
                              </div>
                              <div className="classification-bar-track">
                                <div
                                  className={`classification-bar-fill ${accessCls}`}
                                  style={{ width: `${pct}%` }}
                                />
                              </div>
                              <span className="classification-pct">
                                {pct.toFixed(1)}%
                              </span>
                              <span className={`classification-tag ${zone.cls}`}>
                                {zone.label}
                              </span>
                              <span className={`classification-tag ${accessCls}`}>
                                {accessText}
                              </span>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  </details>
                )}
              </div>

              <div className="message-actions-row">
                <button
                  type="button"
                  className={`action-icon-btn ${copiedId === msg.id ? 'is-active' : ''}`}
                  onClick={() => handleCopy(msg)}
                  title="Copy response"
                  aria-label="Copy response"
                >
                  {copiedId === msg.id ? <CheckIcon size={15} /> : <CopyIcon size={15} />}
                </button>
                <button
                  type="button"
                  className={`action-icon-btn ${feedback === 'up' ? 'is-active' : ''}`}
                  onClick={() => toggleFeedback(msg.id, 'up')}
                  title="Helpful"
                  aria-label="Mark response helpful"
                >
                  <ThumbUpIcon size={15} />
                </button>
                <button
                  type="button"
                  className={`action-icon-btn ${feedback === 'down' ? 'is-active' : ''}`}
                  onClick={() => toggleFeedback(msg.id, 'down')}
                  title="Not helpful"
                  aria-label="Mark response not helpful"
                >
                  <ThumbDownIcon size={15} />
                </button>

                {isLastAssistant && canRegenerate && (
                  <>
                    <span className="actions-divider" aria-hidden="true" />
                    <button
                      type="button"
                      className="regenerate-btn"
                      onClick={onRegenerate}
                      disabled={isLoading}
                    >
                      <RefreshIcon size={14} />
                      <span>Regenerate</span>
                    </button>
                  </>
                )}
              </div>
            </div>
          </div>
        );
      })}

      {isLoading && (
        <div className="message-row is-assistant">
          <div className="msg-avatar assistant-msg-avatar">
            <SparkleIcon size={24} />
          </div>
          <div className="assistant-card-glass loading-card">
            <div className="typing-dots" aria-label="Searching authorized sources">
              <span />
              <span />
              <span />
            </div>
            <span className="loading-label">
              Checking role permissions and retrieving authorized evidence...
            </span>
            {onCancel && (
              <button
                type="button"
                className="loading-cancel-btn"
                onClick={onCancel}
              >
                Cancel
              </button>
            )}
          </div>
        </div>
      )}

      {error && (
        <div className="error-banner-glass" role="alert">
          <strong>Request could not be completed:</strong> {error}
        </div>
      )}

      <div ref={bottomRef} />
    </div>
  );
}
