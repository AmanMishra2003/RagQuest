import { useEffect, useRef, useState } from 'react';
import './App.css';
import ChatInput from './components/ChatInput';
import { SourcesHeaderIcon, SparkleIcon } from './components/Icons';
import MessageList from './components/MessageList';
import RoleSelector from './components/RoleSelector';
import Sidebar from './components/Sidebar';
import SourcesPanel from './components/SourcesPanel';
import SourceViewer from './components/SourceViewer';
import {
  INITIAL_SHOWCASE_MESSAGES,
  INITIAL_SHOWCASE_SOURCES,
  ROLES,
} from './data/roles';
import {
  checkHealth,
  fetchRoles,
  fetchSourceDetail,
  sendChatMessage,
} from './services/api';

function normalizeSources(rawSources = []) {
  return rawSources.map((src, idx) => ({
    source_id: src.source_id || src.citation || `source-${idx}`,
    type: src.type || 'document',
    title: src.title || src.source_id || 'Authorized Source',
    subtitle: src.subtitle || src.citation || '',
    citation: src.citation || `[SOURCE: ${src.source_id || idx}]`,
    snippet: src.snippet || src.preview || '',
    actionLabel:
      src.actionLabel ||
      (src.type === 'slack'
        ? 'View Message'
        : src.type === 'document'
          ? 'View Document'
          : 'View Details'),
    content: src.content || src.snippet || '',
    page_number: src.page_number ?? null,
    isPreview: Boolean(src.isPreview),
  }));
}

function parseCitationTarget(sourceOrCitation) {
  if (typeof sourceOrCitation === 'string') {
    const raw = sourceOrCitation.trim();
    const match = raw.match(/^\[(DOC|SQL|LOG|EMAIL|SLACK):\s*(.+?)\]$/i);
    if (!match) {
      return { source_id: raw, citation: raw, type: 'document', title: raw };
    }
    const kind = match[1].toUpperCase();
    let target = match[2]
      .trim()
      .replace(/[\u2010\u2011\u2012\u2013\u2014\u2015\u2212]/g, '-');
    // Strip trailing decorative notes inside brackets like "(Section 4.2)" unless it's a page range "(#p1-p3)"
    target = target.replace(/\s*\((?!\s*#?p\d+)[^)]*\)\s*$/i, '').trim();
    let pageNumber = null;
    if (kind === 'DOC') {
      const pageMatch = target.match(/#p(\d+)/i);
      if (pageMatch) {
        pageNumber = Number(pageMatch[1]);
      }
      target = target
        .replace(/\s*\(#p\d+.*$/i, '')
        .replace(/#.*$/, '')
        .replace(/,\s*pp?\.?\s*\d+.*$/i, '')
        .trim();
    } else if (kind === 'LOG') {
      target = target
        .replace(/^(.*:\d+)\s*(?:[-,]|\.\.)\s*.*$/, '$1')
        .trim();
    } else if (kind === 'EMAIL') {
      const emMatch = target.match(/^(EM-\d+)/i);
      if (emMatch) target = emMatch[1].toUpperCase();
    } else if (kind === 'SLACK') {
      const slMatch = target.match(/^(SL-\d+)/i);
      if (slMatch) target = slMatch[1].toUpperCase();
    }
    const typeMap = {
      DOC: 'document',
      SQL: 'sql',
      LOG: 'log',
      EMAIL: 'email',
      SLACK: 'slack',
    };
    return {
      source_id: target,
      citation: raw,
      type: typeMap[kind] || 'document',
      title: target,
      page_number: pageNumber,
      isPreview: false,
    };
  }

  const citation = sourceOrCitation?.citation || '';
  if (!sourceOrCitation?.source_id && citation) {
    return { ...sourceOrCitation, ...parseCitationTarget(citation) };
  }
  return sourceOrCitation;
}

export function App() {
  const [roles, setRoles] = useState(ROLES);
  const [selectedRole, setSelectedRole] = useState(ROLES[0]);
  const [activeTab, setActiveTab] = useState('chat');

  const [messages, setMessages] = useState(INITIAL_SHOWCASE_MESSAGES);
  const [sources, setSources] = useState(INITIAL_SHOWCASE_SOURCES);
  const [isSourcesOpen, setIsSourcesOpen] = useState(true);

  const [inputValue, setInputValue] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);

  const [activeSource, setActiveSource] = useState(null);
  const [sourceLoading, setSourceLoading] = useState(false);
  const [sourceError, setSourceError] = useState(null);

  const [recentByRole, setRecentByRole] = useState({});
  const abortControllerRef = useRef(null);
  const [systemStatus, setSystemStatus] = useState({
    online: true,
    subtitle: 'Last updated: 2 min ago',
  });

  useEffect(() => {
    let active = true;

    async function hydrateBackend() {
      try {
        await checkHealth();
        if (active) {
          setSystemStatus({ online: true, subtitle: 'Backend connected' });
        }
      } catch {
        if (active) {
          setSystemStatus({ online: false, subtitle: 'UI preview · API offline' });
        }
      }

      try {
        const backendRoles = await fetchRoles();
        if (active && Array.isArray(backendRoles) && backendRoles.length > 0) {
          setRoles(backendRoles);
          setSelectedRole((prev) =>
            backendRoles.find((r) => r.role === prev.role) || backendRoles[0],
          );
        }
      } catch {
        // Keep static Section 4 role list when backend is not yet running
      }
    }

    hydrateBackend();
    return () => {
      active = false;
    };
  }, []);

  // Enforce role-switch isolation: clear prior-role messages & sources,
  // while keeping the Sources panel visible (showing 0 sources until queried).
  function handleRoleChange(nextRole) {
    if (isLoading || nextRole.role === selectedRole.role) return;
    setSelectedRole(nextRole);
    setMessages([]);
    setSources([]);
    setError(null);
    setActiveSource(null);
    setSourceError(null);
    setIsSourcesOpen(true);
    setActiveTab('chat');
  }

  function handleCancelRequest() {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setIsLoading(false);
  }

  async function submitQuestion(questionText, { replaceLastAssistant = false } = {}) {
    const trimmed = questionText.trim();
    if (!trimmed || isLoading) return;

    const lastMsgIsAssistant = messages[messages.length - 1]?.sender === 'assistant';
    const baseMessages =
      replaceLastAssistant && lastMsgIsAssistant
        ? messages.slice(0, -1)
        : messages;

    const nextMessages = replaceLastAssistant
      ? baseMessages
      : [
          ...baseMessages,
          {
            id: `user-${Date.now()}`,
            sender: 'user',
            text: trimmed,
          },
        ];

    setMessages(nextMessages);
    if (!replaceLastAssistant) setInputValue('');
    setIsLoading(true);
    setError(null);

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const data = await sendChatMessage({
        role: selectedRole.role,
        question: trimmed,
        signal: controller.signal,
      });

      const normalizedSources = normalizeSources(data.sources || []);
      const citations = normalizedSources.map((s) => ({
        citation: s.citation,
        source_id: s.source_id,
      }));

      const assistantMsg = {
        id: `assistant-${Date.now()}`,
        sender: 'assistant',
        answer: data.answer || 'No authorized answer returned.',
        citations,
        sources: normalizedSources,
        groupedEvidence: data.grouped_evidence || null,
        security: data.security || null,
        classification: data.classification || null,
      };

      setMessages([...nextMessages, assistantMsg]);
      setSources(normalizedSources);
      setIsSourcesOpen((prev) => prev || normalizedSources.length > 0);

      setRecentByRole((prev) => {
        const list = prev[selectedRole.role] || [];
        return {
          ...prev,
          [selectedRole.role]: [
            { id: assistantMsg.id, question: trimmed, time: new Date().toLocaleTimeString() },
            ...list.slice(0, 9),
          ],
        };
      });
    } catch (err) {
      if (err.name === 'AbortError') {
        setError('Request cancelled.');
      } else {
        setError(
          err.message === 'Failed to fetch'
            ? 'Backend API is not reachable at http://localhost:8000 yet. Start FastAPI to query live data.'
            : err.message,
        );
      }
    } finally {
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null;
      }
      setIsLoading(false);
    }
  }

  function handleRegenerate() {
    const lastUser = [...messages].reverse().find((m) => m.sender === 'user');
    if (lastUser) {
      submitQuestion(lastUser.text, { replaceLastAssistant: true });
    }
  }

  async function handleOpenSource(sourceOrCitation) {
    const parsedTarget = parseCitationTarget(sourceOrCitation);
    const matched =
      sources.find(
        (s) =>
          (parsedTarget?.citation && s.citation === parsedTarget.citation) ||
          (parsedTarget?.source_id && s.source_id === parsedTarget.source_id),
      ) || parsedTarget;

    if (!matched?.source_id) {
      return;
    }

    setActiveSource({
      ...matched,
      page_number: parsedTarget?.page_number ?? matched.page_number ?? null,
    });
    setSourceError(null);

    if (matched.isPreview) {
      return;
    }

    setSourceLoading(true);
    try {
      const detail = await fetchSourceDetail({
        sourceId: matched.source_id,
        role: selectedRole.role,
        citation: matched.citation || parsedTarget?.citation,
      });
      setActiveSource((prev) => ({
        ...prev,
        ...detail,
        content: detail.content ?? detail.text ?? prev?.content ?? '',
      }));
    } catch (err) {
      setSourceError(err.message);
    } finally {
      setSourceLoading(false);
    }
  }

  const lastUserMessage = [...messages].reverse().find((m) => m.sender === 'user');
  const canRegenerate =
    Boolean(lastUserMessage) && !messages.every((m) => m.isPreview);

  return (
    <div className="app-viewport">
      {/* Ambient background mesh so frosted glass surfaces genuinely refract color */}
      <div className="ambient-mesh" aria-hidden="true">
        <div className="ambient-orb orb-one" />
        <div className="ambient-orb orb-two" />
        <div className="ambient-orb orb-three" />
      </div>

      <div className="app-shell-glass">
        <Sidebar
          activeTab={activeTab}
          onSelectTab={setActiveTab}
          systemStatus={systemStatus}
        />

        <div className="main-panel">
          <header className="top-header-glass">
            <div className="header-brand">
              <span className="header-sparkle-wrap">
                <SparkleIcon size={24} />
              </span>
              <div>
                <h1 className="header-title">ChatBuddy</h1>
                <p className="header-subtitle">Company Knowledge Assistant</p>
              </div>
            </div>

            <div className="header-right-controls">
              {activeTab === 'chat' && !isSourcesOpen && (
                <button
                  type="button"
                  className="reopen-sources-pill"
                  onClick={() => setIsSourcesOpen(true)}
                >
                  <SourcesHeaderIcon size={15} />
                  <span>Sources ({sources.length})</span>
                </button>
              )}

              <RoleSelector
                roles={roles}
                selectedRole={selectedRole}
                onSelectRole={handleRoleChange}
                disabled={isLoading}
              />
            </div>
          </header>

          {activeTab === 'chat' && (
            <div className="workspace-grid">
              <section className="chat-column" aria-label="Chat Conversation">
                <MessageList
                  messages={messages}
                  isLoading={isLoading}
                  error={error}
                  onCitationClick={(cit) => {
                    setIsSourcesOpen(true);
                    handleOpenSource(cit);
                  }}
                  onRegenerate={handleRegenerate}
                  canRegenerate={canRegenerate}
                  onCancel={handleCancelRequest}
                />

                <ChatInput
                  value={inputValue}
                  onChange={setInputValue}
                  onSubmit={() => submitQuestion(inputValue)}
                  onCancel={handleCancelRequest}
                  isLoading={isLoading}
                  disabled={isLoading}
                  selectedRole={selectedRole}
                />
              </section>

              <SourcesPanel
                sources={sources}
                isOpen={isSourcesOpen}
                onClose={() => setIsSourcesOpen(false)}
                onOpenSource={handleOpenSource}
                activeSourceId={activeSource?.source_id}
                selectedRole={selectedRole}
                isBackendOnline={systemStatus.online}
                onRestorePreview={() => {
                  setSelectedRole(ROLES[0]);
                  setMessages(INITIAL_SHOWCASE_MESSAGES);
                  setSources(INITIAL_SHOWCASE_SOURCES);
                  setError(null);
                  setIsSourcesOpen(true);
                }}
              />
            </div>
          )}

          {activeTab === 'browse' && (
            <section className="secondary-view">
              <div className="secondary-card-glass">
                <h2>Indexed MWI Knowledge Sources</h2>
                <p>
                  All retrieval runs on the backend and enforces{' '}
                  <strong>{selectedRole.role}</strong> ({selectedRole.employeeId})
                  permissions per source before generating answers.
                </p>
                <div className="knowledge-grid">
                  <div className="knowledge-tile-glass">
                    <h3>Company Documents</h3>
                    <p>16 PDFs, 4 DOCX, 3 Markdown, and 2 TXT policy &amp; spec files.</p>
                  </div>
                  <div className="knowledge-tile-glass">
                    <h3>Enterprise SQLite</h3>
                    <p>11 structured tables queried via authorized read-only templates.</p>
                  </div>
                  <div className="knowledge-tile-glass">
                    <h3>Operational Logs</h3>
                    <p>6 log files searched deterministically with line-level citations.</p>
                  </div>
                  <div className="knowledge-tile-glass">
                    <h3>Emails &amp; Slack</h3>
                    <p>~200 emails and ~650 Slack messages across 7 channels.</p>
                  </div>
                </div>
              </div>
            </section>
          )}

          {activeTab === 'recent' && (
            <section className="secondary-view">
              <div className="secondary-card-glass">
                <h2>Recent Chats — {selectedRole.name}</h2>
                <p>
                  Session queries are isolated per role in frontend memory so
                  switching roles never leaks prior evidence.
                </p>
                {(recentByRole[selectedRole.role] || []).length === 0 ? (
                  <div className="sources-empty-glass">
                    No live queries asked as {selectedRole.role} in this session yet.
                  </div>
                ) : (
                  <ul className="recent-list">
                    {recentByRole[selectedRole.role].map((item) => (
                      <li key={item.id} className="recent-item-glass">
                        <span>{item.question}</span>
                        <span className="recent-time">{item.time}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </section>
          )}

          {activeTab === 'about' && (
            <section className="secondary-view">
              <div className="secondary-card-glass">
                <h2>About MWI Knowledge Assistant</h2>
                <p>
                  Built for RAG-Quest 2026. The frontend acts as an untrusted
                  interface that sends only the selected job role and question to
                  the backend.
                </p>
                <ul className="about-list">
                  <li>Three-tier enforcement: BASELINE, SCOPE-GATED, and VP-TIER.</li>
                  <li>Active permissions evaluated against fixed date 2026-11-25.</li>
                  <li>
                    Unauthorized documents, SQLite tables, and log files are skipped
                    prior to LLM context construction.
                  </li>
                  <li>Every returned citation is verified against current-request evidence.</li>
                </ul>
              </div>
            </section>
          )}
        </div>
      </div>

      <SourceViewer
        source={activeSource}
        isLoading={sourceLoading}
        error={sourceError}
        onClose={() => {
          setActiveSource(null);
          setSourceError(null);
        }}
        selectedRole={selectedRole}
      />
    </div>
  );
}

export default App;
