import { Link } from "react-router-dom";
import { ArrowLeft, Construction } from "lucide-react";

import { NavIcon } from "@/components/layout/NavIcon";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { NavItemConfig } from "@/utils/constants";

interface ComingSoonPageProps {
  item: NavItemConfig;
}

export function ComingSoonPage({ item }: ComingSoonPageProps) {
  return (
    <div className="mx-auto flex max-w-2xl flex-col items-center justify-center py-12">
      <Card className="w-full text-center">
        <CardHeader className="items-center space-y-3">
          <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-primary/15 to-secondary/15 text-primary">
            <NavIcon name={item.iconName} className="h-7 w-7" />
          </div>
          <div className="inline-flex items-center gap-1.5 rounded-full border border-warning/30 bg-warning/10 px-3 py-1 text-xs font-medium text-warning">
            <Construction className="h-3.5 w-3.5" />
            <span>Coming in a later phase</span>
          </div>
          <CardTitle className="text-2xl">{item.label}</CardTitle>
          <CardDescription className="max-w-md text-sm">
            {item.description}
          </CardDescription>
        </CardHeader>
        <CardContent className="pb-8">
          <Button asChild variant="outline">
            <Link to="/dashboard">
              <ArrowLeft className="h-4 w-4" />
              Back to Dashboard
            </Link>
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
