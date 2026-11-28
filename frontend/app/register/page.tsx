import { AuthShell, RegisterForm } from "@/features/auth/AuthForm";

export const metadata = { title: "Create account" };

export default function RegisterPage() {
  return (
    <AuthShell title="Create your workspace" subtitle="Your data stays private to your organization.">
      <RegisterForm />
    </AuthShell>
  );
}
