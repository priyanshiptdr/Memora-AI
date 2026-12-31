import { AlertCircle, CheckCircle2 } from "lucide-react";

import { cn } from "@/utils/cn";

interface AlertProps {
  variant?: "error" | "success" | "info";
  message: string;
  className?: string;
}

export function Alert({ variant = "error", message, className }: AlertProps) {
  const styles = {
    error: "border-destructive/30 bg-destructive/10 text-destructive",
    success: "border-success/30 bg-success/10 text-success",
    info: "border-primary/30 bg-accent text-accent-foreground",
  };

  const Icon = variant === "success" ? CheckCircle2 : AlertCircle;

  return (
    <div
      role="alert"
      className={cn(
        "flex items-start gap-2.5 rounded-lg border px-3.5 py-3 text-sm",
        styles[variant],
        className
      )}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <span>{message}</span>
    </div>
  );
}
