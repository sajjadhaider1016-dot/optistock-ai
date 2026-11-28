import { Suspense } from "react";
import { AuthShell, ResetForm } from "@/features/auth/AuthForm";

export const metadata = { title: "Choose a new password" };

export default function ResetPage() {
  return (
    <AuthShell title="Choose a new password" subtitle="All other sessions will be signed out.">
      <Suspense>
        <ResetForm />
      </Suspense>
    </AuthShell>
  );
}
