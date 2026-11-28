import { AuthShell, ForgotForm } from "@/features/auth/AuthForm";

export const metadata = { title: "Reset password" };

export default function ForgotPage() {
  return (
    <AuthShell title="Reset your password" subtitle="We will e-mail you a single-use link.">
      <ForgotForm />
    </AuthShell>
  );
}
