import { Link, useLocation } from "react-router-dom";
import { ClipboardEdit, FileSearch, Network, Route } from "lucide-react";

const TABS = [
  {
    label: "8A · Knowledge Graph",
    path: "/knowledge-graph",
    icon: Network,
  },
  {
    label: "8B · Adaptive Path",
    path: "/learning-path",
    icon: Route,
  },
  {
    label: "8C · Answer Evaluator",
    path: "/answer-evaluator",
    icon: ClipboardEdit,
  },
  {
    label: "8D · Syllabus Gap",
    path: "/syllabus-gap",
    icon: FileSearch,
  },
];

export function AdvancedAiTabs() {
  const location = useLocation();

  return (
    <div className="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-card p-1.5 shadow-sm">
      {TABS.map((tab) => {
        const Icon = tab.icon;
        const active = location.pathname === tab.path;
        return (
          <Link
            key={tab.path}
            to={tab.path}
            className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition-colors sm:text-sm ${
              active
                ? "bg-primary text-primary-foreground shadow-sm"
                : "text-muted-foreground hover:bg-muted hover:text-foreground"
            }`}
          >
            <Icon className="h-4 w-4" />
            <span>{tab.label}</span>
          </Link>
        );
      })}
    </div>
  );
}
