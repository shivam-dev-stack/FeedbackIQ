'use client';
import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { AlertCircle, CheckCircle2, Mail } from 'lucide-react';
import { resendVerification } from '@/lib/authApi';

interface VerifyEmailProps {
    email?: string;
}

type VerificationViewState = 'pending' | 'verified' | 'error';

interface ParsedRedirectResult {
    state: VerificationViewState;
    errorDetail?: string;
    shouldScrubUrl: boolean;
}

function parseVerificationRedirect(): ParsedRedirectResult {
    if (typeof window === 'undefined') {
        return { state: 'pending', shouldScrubUrl: false };
    }

    const hashRaw = window.location.hash.startsWith('#')
        ? window.location.hash.slice(1)
        : window.location.hash;
    const hashParams = new URLSearchParams(hashRaw);
    const queryParams = new URLSearchParams(window.location.search);

    const errorCode = hashParams.get('error_code') || queryParams.get('error_code');
    const error = hashParams.get('error') || queryParams.get('error');
    const errorDescription =
        hashParams.get('error_description') || queryParams.get('error_description');

    if (error || errorCode) {
        const message =
            errorDescription?.replace(/\+/g, ' ') ||
            'This verification link is invalid or has expired. Request a new link below.';
        return {
            state: 'error',
            errorDetail: message,
            shouldScrubUrl: Boolean(hashRaw),
        };
    }

    const type = hashParams.get('type') || queryParams.get('type');
    const hasAccessToken = hashParams.has('access_token');
    const isVerifiedFlag = queryParams.get('verified') === 'true';

    if (
        (hasAccessToken && (!type || type === 'signup' || type === 'email')) ||
        isVerifiedFlag ||
        type === 'signup'
    ) {
        return {
            state: 'verified',
            shouldScrubUrl: hasAccessToken || hashRaw.includes('refresh_token'),
        };
    }

    return { state: 'pending', shouldScrubUrl: false };
}

export default function VerifyEmail({ email }: VerifyEmailProps) {
    const [viewState, setViewState] = useState<VerificationViewState>('pending');
    const [linkError, setLinkError] = useState('');
    const [emailInput, setEmailInput] = useState(email || '');
    const [statusMessage, setStatusMessage] = useState('');
    const [errorMessage, setErrorMessage] = useState('');
    const [isSending, setIsSending] = useState(false);

    useEffect(() => {
        const parsed = parseVerificationRedirect();
        if (parsed.shouldScrubUrl) {
            const cleanUrl = `${window.location.pathname}${window.location.search}`;
            window.history.replaceState(null, '', cleanUrl);
        }
        if (parsed.state !== 'pending') {
            queueMicrotask(() => {
                setViewState(parsed.state);
                if (parsed.errorDetail) {
                    setLinkError(parsed.errorDetail);
                }
            });
        }
    }, []);

    const handleResend = async (e?: React.FormEvent) => {
        if (e) e.preventDefault();
        const targetEmail = (emailInput || email || '').trim();
        if (!targetEmail) {
            setErrorMessage('Enter your email address to resend a verification link.');
            return;
        }
        setIsSending(true);
        setStatusMessage('');
        setErrorMessage('');
        try {
            const response = await resendVerification(targetEmail);
            setStatusMessage(response.message);
        } catch (err) {
            setErrorMessage(
                err instanceof Error ? err.message : 'Unable to resend verification email right now.'
            );
        } finally {
            setIsSending(false);
        }
    };

    const showEmailInput = !email;

    return (
        <div className="min-h-screen bg-gray-50 flex flex-col items-center justify-center px-4 py-12">
            <div className="max-w-md w-full bg-white rounded-3xl shadow-xl border border-gray-100 p-8 text-center">
                {viewState === 'verified' ? (
                    <>
                        <div className="w-16 h-16 bg-emerald-50 rounded-2xl flex items-center justify-center mx-auto mb-6 text-emerald-600">
                            <CheckCircle2 className="w-8 h-8" />
                        </div>

                        <h1 className="text-2xl font-extrabold text-gray-900 mb-2">Email verified</h1>
                        <p className="text-sm text-gray-600 mb-6">
                            Your email address has been confirmed. You can now sign in to your FeedbackIQ workspace.
                        </p>

                        <Link
                            href="/signin"
                            className="block w-full py-3.5 rounded-xl bg-purple-600 text-white text-sm font-medium hover:bg-purple-700 transition-all shadow-md"
                        >
                            Sign in to FeedbackIQ
                        </Link>
                    </>
                ) : (
                    <>
                        <div
                            className={`w-16 h-16 rounded-2xl flex items-center justify-center mx-auto mb-6 ${
                                viewState === 'error'
                                    ? 'bg-red-50 text-red-600'
                                    : 'bg-purple-50 text-purple-600'
                            }`}
                        >
                            {viewState === 'error' ? (
                                <AlertCircle className="w-8 h-8" />
                            ) : (
                                <Mail className="w-8 h-8" />
                            )}
                        </div>

                        <h1 className="text-2xl font-extrabold text-gray-900 mb-2">
                            {viewState === 'error' ? 'Verification link expired' : 'Check your email'}
                        </h1>
                        <p className="text-sm text-gray-600 mb-6">
                            {viewState === 'error' ? (
                                linkError
                            ) : (
                                <>
                                    We&apos;ve sent a verification link to{' '}
                                    <span className="font-semibold text-gray-900">
                                        {email || 'your email address'}
                                    </span>
                                    .
                                </>
                            )}
                        </p>

                        {viewState === 'pending' && (
                            <div className="bg-purple-50/60 border border-purple-100 rounded-2xl p-4 text-xs text-purple-900 font-medium mb-6">
                                Click the link in your email to verify your account before signing in.
                            </div>
                        )}

                        <Link
                            href="/signin"
                            className="block w-full py-3.5 rounded-xl bg-gray-900 text-white text-sm font-medium hover:bg-gray-800 transition-all shadow-md mb-5"
                        >
                            Back to sign in
                        </Link>

                        {showEmailInput ? (
                            <form onSubmit={handleResend} className="space-y-3 text-left">
                                <label
                                    htmlFor="resend-email"
                                    className="block text-xs font-semibold text-gray-700 uppercase tracking-wider"
                                >
                                    Resend verification link
                                </label>
                                <div className="flex gap-2">
                                    <input
                                        id="resend-email"
                                        type="email"
                                        value={emailInput}
                                        onChange={(e) => setEmailInput(e.target.value)}
                                        placeholder="you@company.com"
                                        className="flex-1 px-3 py-2.5 rounded-xl border border-gray-200 text-sm focus:outline-none focus:border-purple-600"
                                        required
                                    />
                                    <button
                                        type="submit"
                                        disabled={isSending}
                                        className="px-4 py-2.5 rounded-xl bg-purple-600 text-white text-xs font-semibold hover:bg-purple-700 disabled:opacity-50"
                                    >
                                        {isSending ? 'Sending...' : 'Resend'}
                                    </button>
                                </div>
                            </form>
                        ) : (
                            <p className="text-xs text-gray-500">
                                Didn&apos;t receive the email?{' '}
                                <button
                                    type="button"
                                    onClick={() => void handleResend()}
                                    disabled={isSending}
                                    className="text-purple-600 font-semibold hover:underline disabled:opacity-50"
                                >
                                    {isSending ? 'Sending...' : 'Resend email'}
                                </button>
                            </p>
                        )}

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
                    </>
                )}
            </div>
        </div>
    );
}