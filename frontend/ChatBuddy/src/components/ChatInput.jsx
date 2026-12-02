import { InfoCircleIcon, PaperclipIcon, SendIcon, StopIcon } from './Icons';

export default function ChatInput({
  value,
  onChange,
  onSubmit,
  onCancel,
  isLoading,
  disabled,
  selectedRole,
}) {
  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      if (value.trim() && !disabled) {
        onSubmit();
      }
    }
  }

  return (
    <div className="chat-composer-wrap">
      <form
        className="chat-input-glass"
        onSubmit={(event) => {
          event.preventDefault();
          if (value.trim() && !disabled) {
            onSubmit();
          }
        }}
      >
        <button
          type="button"
          className="attach-btn"
          title="Queries run across indexed company documents, SQLite, logs, emails, and Slack"
          aria-label="Knowledge sources attached on backend"
        >
          <PaperclipIcon size={18} />
        </button>

        <input
          type="text"
          className="chat-text-input"
          placeholder="Ask anything about MWI..."
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={handleKeyDown}
          disabled={disabled}
          aria-label={`Ask MWI knowledge assistant as ${selectedRole.role}`}
        />

        {isLoading ? (
          <button
            type="button"
            className="send-btn is-cancel"
            onClick={onCancel}
            title="Cancel question request"
            aria-label="Cancel question request"
          >
            <StopIcon size={14} />
          </button>
        ) : (
          <button
            type="submit"
            className="send-btn"
            disabled={disabled || !value.trim()}
            aria-label="Send message"
          >
            <SendIcon size={15} />
          </button>
        )}
      </form>

      <div className="auth-footnote">
        <span className="auth-footnote-icon">
          <InfoCircleIcon size={14} />
        </span>
        <span>Only information you&apos;re authorized to access will be shown.</span>
      </div>
    </div>
  );
}
