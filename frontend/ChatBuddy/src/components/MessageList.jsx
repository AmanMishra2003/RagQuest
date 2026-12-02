import { useEffect, useRef, useState } from 'react';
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
}) {
  const bottomRef = useRef(null);
  const [copiedId, setCopiedId] = useState(null);
  const [feedbackById, setFeedbackById] = useState({});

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
                  <div className="assistant-answer-text">
                    {msg.answer.split('\n\n').map((para, pIdx) => (
                      <p key={pIdx}>{para}</p>
                    ))}
                  </div>
                ) : (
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
                )}

                {citations.length > 0 && (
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
