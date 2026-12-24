'use client';
import React, { useState } from 'react';
import Link from 'next/link';
import { Mail } from 'lucide-react';
import { resendVerification } from '@/lib/authApi';

interface VerifyEmailProps {
    email?: string;
}

export default function VerifyEmail({ email }: VerifyEmailProps) {
    const [statusMessage, setStatusMessage] = useState('');
    const [errorMessage, setErrorMessage] = useState('');
    const [isSending, setIsSending] = useState(false);

    const handleResend = async () => {
        if (!email) {
            setErrorMessage('Return to sign in and enter your email to resend a verification link.');
            return;
        }
        setIsSending(true);
        setStatusMessage('');
        setErrorMessage('');
        try {
            const response = await resendVerification(email);
            setStatusMessage(response.message);
        } catch (err) {
            setErrorMessage(
                err instanceof Error ? err.message : 'Unable to resend verification email right now.'
            );
        } finally {
            setIsSending(false);
        }
    };

    return (
        <div className="min-h-screen bg-gray-50 flex flex-col items-center justify-center px-4 py-12">
            <div className="max-w-md w-full bg-white rounded-3xl shadow-xl border border-gray-100 p-8 text-center">
                
                {/* Email Icon Envelope */}
                <div className="w-16 h-16 bg-purple-50 rounded-2xl flex items-center justify-center mx-auto mb-6 text-purple-600">
                    <Mail className="w-8 h-8" />
                </div>

                <h1 className="text-2xl font-extrabold text-gray-900 mb-2">Check your email</h1>
                <p className="text-sm text-gray-600 mb-6">
                    We&apos;ve sent a verification link to{' '}
                    <span className="font-semibold text-gray-900">{email || 'your email address'}</span>.
                </p>

                <div className="bg-purple-50/60 border border-purple-100 rounded-2xl p-4 text-xs text-purple-900 font-medium mb-6">
                    Click the link in your email to verify your account before signing in.
                </div>

                <Link
                    href="/signin"
                    className="block w-full py-3.5 rounded-xl bg-gray-900 text-white text-sm font-medium hover:bg-gray-800 transition-all shadow-md mb-4"
                >
                    Back to sign in
                </Link>

                <p className="text-xs text-gray-500">
                    Didn&apos;t receive the email?{' '}
                    <button
                        type="button"
                        onClick={handleResend}
                        disabled={isSending}
                        className="text-purple-600 font-semibold hover:underline disabled:opacity-50"
                    >
                        {isSending ? 'Sending...' : 'Resend email'}
                    </button>
                </p>

                {statusMessage && (
                    <p className="mt-3 text-xs text-emerald-700" role="status">
                        {statusMessage}
                    </p>
                )}
                {errorMessage && (
                    <p className="mt-3 text-xs text-red-600" role="alert">
                        {errorMessage}
                    </p>
                )}

            </div>
        </div>
    );
}