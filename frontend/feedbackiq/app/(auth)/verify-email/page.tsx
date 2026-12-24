'use client';

import { Suspense } from 'react';
import { useSearchParams } from 'next/navigation';
import VerifyEmail from '@/components/auth/VerifyEmail';

function VerifyEmailContent() {
  const searchParams = useSearchParams();
  const email = searchParams.get('email') || undefined;
  return <VerifyEmail email={email} />;
}

export default function VerifyEmailPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-gray-50" />}>
      <VerifyEmailContent />
    </Suspense>
  );
}
