import {
  BookIcon,
  ChatNavIcon,
  ClockIcon,
  InfoCircleIcon,
  MwiLogo,
} from './Icons';

const NAV_ITEMS = [
  { id: 'chat', label: 'Ask ChatBuddy', Icon: ChatNavIcon },
  { id: 'browse', label: 'Browse Knowledge', Icon: BookIcon },
  { id: 'recent', label: 'Recent Chats', Icon: ClockIcon },
  { id: 'about', label: 'About', Icon: InfoCircleIcon },
];

export default function Sidebar({ activeTab, onSelectTab, systemStatus }) {
  return (
    <aside className="sidebar-glass" aria-label="Primary Navigation">
      {/* Subtle decorative wave motif matching the design */}
      <svg
        className="sidebar-waves"
        viewBox="0 0 240 220"
        fill="none"
        aria-hidden="true"
      >
        <path
          d="M-20 120C30 95 75 155 135 125C185 100 215 130 260 115"
          stroke="url(#waveGrad)"
          strokeWidth="1.2"
        />
        <path
          d="M-20 142C35 112 85 170 145 140C195 115 220 145 260 132"
          stroke="url(#waveGrad)"
          strokeWidth="1.1"
        />
        <path
          d="M-20 164C45 132 95 186 155 156C205 132 225 162 260 150"
          stroke="url(#waveGrad)"
          strokeWidth="1"
        />
        <defs>
          <linearGradient id="waveGrad" x1="0" y1="110" x2="240" y2="160" gradientUnits="userSpaceOnUse">
            <stop stopColor="#4F7DF3" stopOpacity="0.35" />
            <stop offset="1" stopColor="#818CF8" stopOpacity="0.06" />
          </linearGradient>
        </defs>
      </svg>

      <div className="sidebar-top">
        <div className="brand-block">
          <MwiLogo size={26} />
          <div className="brand-subtitle">
            <span>Media Wave</span>
            <span>Interactive</span>
          </div>
        </div>

        <nav className="sidebar-nav">
          {NAV_ITEMS.map(({ id, label, Icon }) => {
            const isActive = activeTab === id;
            return (
              <button
                key={id}
                type="button"
                className={`sidebar-nav-item ${isActive ? 'is-active' : ''}`}
                onClick={() => onSelectTab(id)}
              >
                <span className="sidebar-nav-icon">
                  <Icon size={17} />
                </span>
                <span>{label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      <div className="sidebar-footer">
        <div className="status-card-glass">
          <div className="status-row">
            <span
              className={`status-dot ${systemStatus.online ? 'is-online' : 'is-preview'}`}
              aria-hidden="true"
            />
            <span className="status-title">
              {systemStatus.online ? 'System Online' : 'Prototype Mode'}
            </span>
          </div>
          <div className="status-meta">{systemStatus.subtitle}</div>
        </div>
      </div>
    </aside>
  );
}
