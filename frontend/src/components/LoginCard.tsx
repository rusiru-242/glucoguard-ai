import { Loader2, Lock, LogIn } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/input";
import { useAuth } from "@/state/auth";

export function LoginCard({
  title = "Authorised sign in",
  description = "Sign in with your username and password to upload batch CSV/Excel files and manage saved reports.",
  onSuccess,
}: {
  title?: string;
  description?: string;
  onSuccess?: () => void;
}) {
  const { login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await login(username, password);
      if (!res.ok) {
        setError(res.error);
        return;
      }
      setError(null);
      onSuccess?.();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Card className="mx-auto w-full max-w-md" data-testid="login-card">
      <CardHeader className="space-y-2">
        <div className="inline-flex size-10 items-center justify-center rounded-xl bg-primary-container text-on-primary-container">
          <Lock className="size-5" aria-hidden />
        </div>
        <h1 className="text-headline-sm font-semibold text-fg">{title}</h1>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <div className="space-y-1.5">
            <Label htmlFor="login-username">Username</Label>
            <Input
              id="login-username"
              name="username"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Enter username"
              required
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="login-password">Password</Label>
            <Input
              id="login-password"
              name="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              required
            />
          </div>
          {error ? (
            <Alert tone="error" title="Sign in failed">
              {error}
            </Alert>
          ) : null}
          <Button type="submit" className="w-full" disabled={submitting} data-testid="login-submit">
            {submitting ? (
              <>
                <Loader2 className="size-4 animate-spin" aria-hidden /> Signing in…
              </>
            ) : (
              <>
                <LogIn className="size-4" aria-hidden /> Sign in
              </>
            )}
          </Button>
          <p className="text-center text-xs text-muted">
            Restricted access: only authorised users can upload batch datasets and view saved
            reports.
          </p>
        </form>
      </CardContent>
    </Card>
  );
}
