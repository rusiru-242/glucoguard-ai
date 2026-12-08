import { useNavigate, useSearchParams } from "react-router";
import { LoginCard } from "@/components/LoginCard";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { useAuth } from "@/state/auth";

export function LoginPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = params.get("next") || "/batch";
  const safeNext = next.startsWith("/") && !next.startsWith("//") ? next : "/batch";

  if (user) {
    return (
      <Card className="mx-auto w-full max-w-md">
        <CardHeader>
          <h1 className="text-headline-sm font-semibold text-fg">Signed in as {user}</h1>
          <CardDescription>
            You have access to Batch CSV/Excel analysis and Saved Reports.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          <Button onClick={() => navigate("/batch")}>Go to Batch analysis</Button>
          <Button variant="outline" onClick={() => navigate("/report")}>
            View Reports
          </Button>
          <Button variant="ghost" onClick={logout}>
            Sign out
          </Button>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="py-6">
      <LoginCard onSuccess={() => navigate(safeNext, { replace: true })} />
    </div>
  );
}
