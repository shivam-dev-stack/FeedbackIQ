import Navbar from '@/components/marketing/navbar';
import Footer from '@/components/marketing/footer';

export default function ContactPage() {
  return (
    <div className="flex min-h-screen flex-col bg-white">
      <Navbar />
      <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col justify-center px-6 py-20">
        <h1 className="text-4xl font-bold tracking-tight text-slate-900">Contact us</h1>
        <p className="mt-4 text-base leading-7 text-slate-600">
          Have questions about FeedbackIQ, security, or enterprise onboarding? Reach out to our team
          and we&apos;ll get back to you soon.
        </p>
      </main>
      <Footer />
    </div>
  );
}
