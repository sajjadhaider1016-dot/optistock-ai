import { Suspense } from "react";
import { AuthShell, LoginForm } from "@/features/auth/AuthForm";

export const metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <AuthShell title="Sign in" subtitle="Access your organization's inventory workspace.">
      <Suspense>
        <LoginForm />
      </Suspense>
    </AuthShell>
  );
}
