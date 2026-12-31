export const APP_NAME = "Memora AI";
export const APP_TAGLINE = "Learn Smarter. Remember Better. Achieve More.";

export interface NavItemConfig {
  id: string;
  label: string;
  path: string;
  iconName:
    | "LayoutDashboard"
    | "BookOpen"
    | "FileText"
    | "Bot"
    | "Layers"
    | "ClipboardCheck"
    | "Network"
    | "CalendarClock"
    | "NotebookPen"
    | "AlertTriangle"
    | "BarChart3"
    | "Trophy"
    | "Settings";
  implemented?: boolean;
  description: string;
}

export const NAV_ITEMS: NavItemConfig[] = [
  {
    id: "dashboard",
    label: "Dashboard",
    path: "/dashboard",
    iconName: "LayoutDashboard",
    implemented: true,
    description: "Your personalized learning overview and quick-start workspace.",
  },
  {
    id: "subjects",
    label: "Subjects",
    path: "/subjects",
    iconName: "BookOpen",
    implemented: true,
    description: "Organize courses, syllabi, and isolated subject workspaces.",
  },
  {
    id: "documents",
    label: "Documents",
    path: "/documents",
    iconName: "FileText",
    implemented: true,
    description: "Upload PDFs, slides, DOCX files, and scanned notes with OCR.",
  },
  {
    id: "tutor",
    label: "AI Tutor",
    path: "/tutor",
    iconName: "Bot",
    implemented: true,
    description: "Ask grounded questions with real citations from your subject materials.",
  },
  {
    id: "flashcards",
    label: "Flashcards",
    path: "/flashcards",
    iconName: "Layers",
    implemented: true,
    description: "Spaced-repetition decks generated from your notes and weak topics.",
  },
  {
    id: "quizzes",
    label: "Quizzes",
    path: "/quizzes",
    iconName: "ClipboardCheck",
    implemented: true,
    description: "Practice tests with server-side scoring and detailed explanations.",
  },
  {
    id: "knowledge-graph",
    label: "Knowledge Graph",
    path: "/knowledge-graph",
    iconName: "Network",
    implemented: true,
    description: "Interactive concept maps showing prerequisites and topic connections.",
  },
  {
    id: "study-planner",
    label: "Study Planner",
    path: "/study-planner",
    iconName: "CalendarClock",
    implemented: true,
    description: "Adaptive study schedules tailored to exams and retention curves.",
  },
  {
    id: "study-material",
    label: "Study Material",
    path: "/study-material",
    iconName: "NotebookPen",
    implemented: true,
    description: "Structured summaries, formula sheets, question bank, and PDF export.",
  },
  {
    id: "weak-areas",
    label: "Weak Areas",
    path: "/weak-areas",
    iconName: "AlertTriangle",
    implemented: true,
    description: "Rule-based diagnostics highlighting concepts needing review.",
  },
  {
    id: "analytics",
    label: "Analytics",
    path: "/analytics",
    iconName: "BarChart3",
    implemented: true,
    description: "Mastery trends, retention metrics, and study consistency charts.",
  },
  {
    id: "achievements",
    label: "Achievements",
    path: "/achievements",
    iconName: "Trophy",
    description: "Learning milestones, streaks, and mastery badges.",
  },
  {
    id: "settings",
    label: "Settings",
    path: "/settings",
    iconName: "Settings",
    description: "Account preferences, notifications, and study defaults.",
  },
];
