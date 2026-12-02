import { useEffect, useRef, useState } from 'react';
import { getInitials } from '../data/roles';
import {
  CheckIcon,
  ChevronDownIcon,
  UserFilledCircleIcon,
  UserOutlineIcon,
} from './Icons';

export default function RoleSelector({ roles, selectedRole, onSelectRole, disabled = false }) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef(null);
  const isOpen = open && !disabled;

  useEffect(() => {
    function handleOutsideClick(event) {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setOpen(false);
      }
    }
    function handleEscape(event) {
      if (event.key === 'Escape') setOpen(false);
    }
    document.addEventListener('mousedown', handleOutsideClick);
    document.addEventListener('keydown', handleEscape);
    return () => {
      document.removeEventListener('mousedown', handleOutsideClick);
      document.removeEventListener('keydown', handleEscape);
    };
  }, []);

  const initials = getInitials(selectedRole?.name);

  return (
    <div className="header-profile-area" ref={containerRef}>
      <div className="role-dropdown-wrapper">
        <button
          type="button"
          className={`role-trigger-glass ${isOpen ? 'is-open' : ''}`}
          onClick={() => {
            if (!disabled) setOpen((prev) => !prev);
          }}
          disabled={disabled}
          title={disabled ? 'Finish or cancel the active request before switching roles' : undefined}
          aria-haspopup="listbox"
          aria-expanded={isOpen}
        >
          <span className="role-trigger-icon">
            <UserOutlineIcon size={17} />
          </span>
          <span className="role-trigger-text">
            <span className="role-trigger-primary">
              {selectedRole.employeeId} — {selectedRole.name}
            </span>
            <span className="role-trigger-secondary">
              {selectedRole.role} · {selectedRole.department}
            </span>
          </span>
          <span className={`role-trigger-chevron ${isOpen ? 'is-rotated' : ''}`}>
            <ChevronDownIcon size={16} />
          </span>
        </button>

        {isOpen && (
          <div className="role-menu-glass" role="listbox" aria-label="Select employee role">
            {roles.map((item) => {
              const isSelected = item.role === selectedRole.role;
              return (
                <button
                  key={item.role}
                  type="button"
                  role="option"
                  aria-selected={isSelected}
                  className={`role-option ${isSelected ? 'is-selected' : ''}`}
                  onClick={() => {
                    onSelectRole(item);
                    setOpen(false);
                  }}
                >
                  <span className="role-option-avatar">
                    <UserFilledCircleIcon size={26} active={isSelected} />
                  </span>
                  <span className="role-option-text">
                    <span className="role-option-primary">
                      {item.employeeId} — {item.name}
                    </span>
                    <span className="role-option-secondary">
                      {item.role} · {item.department}
                    </span>
                  </span>
                  {isSelected && (
                    <span className="role-option-check">
                      <CheckIcon size={16} />
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        )}
      </div>

      <div
        className="user-avatar-circle"
        title={`${selectedRole.name} (${selectedRole.role})`}
        aria-label={`Active profile ${selectedRole.name}`}
      >
        {initials}
      </div>
    </div>
  );
}
