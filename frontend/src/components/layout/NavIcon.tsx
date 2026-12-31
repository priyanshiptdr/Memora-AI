import {
  AlertTriangle,
  BarChart3,
  BookOpen,
  Bot,
  CalendarClock,
  ClipboardCheck,
  FileText,
  Layers,
  LayoutDashboard,
  Network,
  NotebookPen,
  Settings,
  Trophy,
} from "lucide-react";

import type { NavItemConfig } from "@/utils/constants";

const ICON_MAP = {
  LayoutDashboard,
  BookOpen,
  FileText,
  Bot,
  Layers,
  ClipboardCheck,
  Network,
  CalendarClock,
  NotebookPen,
  AlertTriangle,
  BarChart3,
  Trophy,
  Settings,
} as const;

interface NavIconProps {
  name: NavItemConfig["iconName"];
  className?: string;
}

export function NavIcon({ name, className }: NavIconProps) {
  const Icon = ICON_MAP[name];
  return <Icon className={className} />;
}
