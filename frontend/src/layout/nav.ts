import {
  Activity,
  BedDouble,
  Bot,
  BookOpenText,
  ClipboardCheck,
  Boxes,
  Building2,
  FlaskConical,
  Gauge,
  LineChart,
  type LucideIcon,
  ShieldCheck,
  Users,
} from 'lucide-react'

export interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  permission?: string
  keywords?: string
}

export interface NavGroup {
  label: string
  items: NavItem[]
}

export const NAV: NavGroup[] = [
  {
    label: 'Overview',
    items: [
      { to: '/', label: 'Hospital dashboard', icon: Gauge, keywords: 'home kpi analytics trends risk' },
      { to: '/approvals', label: 'Approvals', icon: ClipboardCheck, permission: 'alerts.read', keywords: 'alerts recommendations investigate monitor audit' },
    ],
  },
  {
    label: 'Operations',
    items: [
      { to: '/departments', label: 'Departments', icon: Building2, keywords: 'icu er ward load' },
      { to: '/beds', label: 'Bed board', icon: BedDouble, keywords: 'beds availability' },
      { to: '/patients', label: 'Admissions', icon: Users, keywords: 'patients admissions census' },
      { to: '/resources', label: 'Resources', icon: Boxes, keywords: 'ventilators monitors nurses staff' },
    ],
  },
  {
    label: 'Planning',
    items: [
      { to: '/forecasts', label: 'Forecasts', icon: LineChart, keywords: 'prediction icu demand' },
      { to: '/scenarios', label: 'Scenarios & plans', icon: FlaskConical, keywords: 'simulation what-if optimize' },
    ],
  },
  {
    label: 'AI',
    items: [
      { to: '/copilot', label: 'Copilot', icon: Bot, keywords: 'agent chat ask' },
      { to: '/knowledge', label: 'Policies & SOPs', icon: BookOpenText, keywords: 'rag knowledge documents' },
    ],
  },
  {
    label: 'System',
    items: [
      { to: '/models', label: 'Model lab', icon: Activity, keywords: 'benchmarks mlflow evaluation' },
      { to: '/admin/users', label: 'Users & roles', icon: ShieldCheck, permission: 'users.read', keywords: 'admin rbac' },
    ],
  },
]
