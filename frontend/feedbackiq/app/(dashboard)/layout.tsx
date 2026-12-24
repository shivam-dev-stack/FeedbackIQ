'use client';

import React from 'react';
import { WorkspaceProvider } from '@/components/dashboard/WorkspaceContext';
import DashboardSidebar from '@/components/dashboard/sidebar';

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return (
    <WorkspaceProvider>
      <div className="min-h-screen bg-slate-50 text-slate-900">
        <DashboardSidebar />
        <div className="lg:pl-64">{children}</div>
      </div>
    </WorkspaceProvider>
  );
}
