// Job-role profiles from architecture.md Section 4.
// Note: Permissions/scopes are intentionally NOT stored on the frontend.
// The backend resolves the active scopes and enforces all access checks.
export const ROLES = [
  { role: 'VP of Engineering', employeeId: 'EMP-002', name: 'Meera Krishnan', department: 'Engineering' },
  { role: 'VP of Partnerships', employeeId: 'EMP-001', name: 'Siddharth Kapoor', department: 'Partnerships' },
  { role: 'Backend Engineer', employeeId: 'EMP-052', name: 'Aarav Shetty', department: 'Engineering' },
  { role: 'Frontend Engineer', employeeId: 'EMP-023', name: 'Harish Pandey', department: 'Engineering' },
  { role: 'Platform Engineer', employeeId: 'EMP-012', name: 'Divya Sinha', department: 'Engineering' },
  { role: 'QA Engineer', employeeId: 'EMP-033', name: 'Esha Purohit', department: 'Engineering' },
  { role: 'Release Manager', employeeId: 'EMP-022', name: 'Vikram Mehta', department: 'Engineering' },
  { role: 'Build & Release Engineer', employeeId: 'EMP-034', name: 'Aditi Vaidya', department: 'Infrastructure' },
  { role: 'Cloud Network Engineer', employeeId: 'EMP-004', name: 'Akash Saxena', department: 'Infrastructure' },
  { role: 'DevOps Engineer', employeeId: 'EMP-087', name: 'Ananya Rao', department: 'Infrastructure' },
  { role: 'Junior SRE', employeeId: 'EMP-104', name: 'Rohan Verma', department: 'Infrastructure' },
  { role: 'On-Call SRE Lead', employeeId: 'EMP-015', name: 'Kabir Deshmukh', department: 'Infrastructure' },
  { role: 'Site Reliability Engineer', employeeId: 'EMP-013', name: 'Ishaan Khanna', department: 'Infrastructure' },
  { role: 'Systems Engineer', employeeId: 'EMP-024', name: 'Esha Singh', department: 'Infrastructure' },
  { role: 'Creator Onboarding Specialist', employeeId: 'EMP-005', name: 'Divya Tiwari', department: 'Partnerships' },
  { role: 'Partner Success Manager', employeeId: 'EMP-035', name: 'Divya Chopra', department: 'Partnerships' },
  { role: 'Senior Account Manager', employeeId: 'EMP-031', name: 'Arjun Sen', department: 'Partnerships' },
  { role: 'Content Moderator', employeeId: 'EMP-006', name: 'Tarun Doshi', department: 'Trust & Safety' },
  { role: 'Moderation Lead', employeeId: 'EMP-054', name: 'Devika Nair', department: 'Trust & Safety' },
  { role: 'Policy Enforcement Specialist', employeeId: 'EMP-026', name: 'Sameer Hegde', department: 'Trust & Safety' },
  { role: 'Trust & Safety Analyst', employeeId: 'EMP-016', name: 'Maya Mukherjee', department: 'Trust & Safety' },
  { role: 'Accounts Payable Specialist', employeeId: 'EMP-007', name: 'Sahil Pillai', department: 'Finance' },
  { role: 'Finance Operations Lead', employeeId: 'EMP-040', name: 'Priya Sharma', department: 'Finance' },
  { role: 'Payroll & Payouts Associate', employeeId: 'EMP-017', name: 'Karthik Shukla', department: 'Finance' },
  { role: 'Compliance Analyst', employeeId: 'EMP-020', name: 'Nandini Purohit', department: 'Legal' },
  { role: 'DMCA Operations Specialist', employeeId: 'EMP-010', name: 'Vivek Bhat', department: 'Legal' },
  { role: 'Legal Counsel', employeeId: 'EMP-050', name: 'Amrita Mahajan', department: 'Legal' },
  { role: 'Creator Communications Associate', employeeId: 'EMP-018', name: 'Aditi Mahajan', department: 'Communications' },
  { role: 'PR & Comms Manager', employeeId: 'EMP-125', name: 'Sneha Kulkarni', department: 'Communications' },
  { role: 'Social Media Specialist', employeeId: 'EMP-028', name: 'Ashwin Sethi', department: 'Communications' },
  { role: 'Product Manager', employeeId: 'EMP-039', name: 'Shubham Joshi', department: 'Product' },
  { role: 'UX Designer', employeeId: 'EMP-009', name: 'Tarun Kulkarni', department: 'Product' },
  { role: 'People Operations Partner', employeeId: 'EMP-011', name: 'Sahil Kohli', department: 'HR' },
  { role: 'Technical Recruiter', employeeId: 'EMP-042', name: 'Tarun Venkatesh', department: 'HR' },
];

export function getInitials(name = '') {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join('') || 'MW';
}

// Initial UI showcase matching the approved frontend mockup layout.
// Marked as `isPreview: true` so it clears cleanly on role change or new live session.
export const INITIAL_SHOWCASE_SOURCES = [
  {
    source_id: 'employee_handbook.pdf#p3',
    type: 'document',
    title: 'employee_handbook.pdf',
    subtitle: 'Page 3 · Company Policies',
    citation: '[DOC: employee_handbook.pdf#p3]',
    snippet: 'MWI supports flexible work arrangements, including up to 3 days of remote work per week...',
    actionLabel: 'View Document',
    content:
      "MWI supports flexible work arrangements, including up to 3 days of remote work per week, subject to manager approval and team coverage needs. Employees working remotely must maintain core collaboration hours, meet team response-time expectations, and comply with MWI's endpoint and VPN security guidelines.",
    isPreview: true,
  },
  {
    source_id: 'msg_1042',
    type: 'slack',
    title: 'Slack Message #1042',
    subtitle: 'Apr 14, 2025 · #general',
    citation: '[SLACK: msg_1042]',
    snippet: 'Reminder: remote work policy remains 3 days/week unless...',
    actionLabel: 'View Message',
    content:
      'Reminder: remote work policy remains 3 days/week unless your department lead approves an exception for travel or sprint-critical coverage. Please update your status in Slack on remote days.',
    isPreview: true,
  },
  {
    source_id: 'company_policies:POL-203',
    type: 'sql',
    title: 'company_policies.db',
    subtitle: 'Policy ID: POL-203',
    citation: '[SQL: company_policies:POL-203]',
    snippet: 'Remote work: 3 days/week, manager approval required...',
    actionLabel: 'View Details',
    content:
      'Record POL-203 | Category: Workplace Policy | Hybrid Allowance: Up to 3 remote days/week | Approval: Direct Manager | Security Clause: Endpoint encryption & VPN mandatory.',
    isPreview: true,
  },
];

export const INITIAL_SHOWCASE_MESSAGES = [
  {
    id: 'showcase-user-1',
    sender: 'user',
    text: "What is MWI's company policy on remote work?",
    isPreview: true,
  },
  {
    id: 'showcase-assistant-1',
    sender: 'assistant',
    lead: "MWI's remote work policy allows eligible employees to work remotely up to 3 days per week, subject to manager approval and team needs. The policy emphasizes maintaining collaboration, meeting response times, and adhering to data security requirements.",
    bulletsTitle: 'Key details:',
    bullets: [
      'Up to 3 remote days per week',
      'Requires manager approval',
      'Must follow security guidelines for remote access',
    ],
    citations: [
      {
        citation: '[DOC: employee_handbook.pdf#p3]',
        source_id: 'employee_handbook.pdf#p3',
      },
      {
        citation: '[SLACK: msg_1042]',
        source_id: 'msg_1042',
      },
    ],
    sources: INITIAL_SHOWCASE_SOURCES,
    isPreview: true,
  },
];
