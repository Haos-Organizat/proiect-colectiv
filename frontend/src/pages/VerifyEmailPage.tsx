import { ArrowLeft, EnvelopeSimple } from '@phosphor-icons/react';
import { useEffect, useState, type FormEvent } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { ApiError } from '@/api/client';
import { authApi } from '@/api/endpoints';
import type { VerifyEmailResult } from '@/api/flask';
import { FormAlert } from '@/components/PageState';
import { Seo } from '@/components/Seo';
import { Button } from '@/components/ui/button';
import { Field, FieldError, FieldLabel, Input } from '@/components/ui/field';
import { useAuth } from '@/hooks/useAuth';

// Deduplicate requests per token so React 19 StrictMode does not consume a single-use token twice.
const inFlightVerifications = new Map<string, Promise<VerifyEmailResult>>();

function verifyOnce(token: string): Promise<VerifyEmailResult> {
  const existing = inFlightVerifications.get(token);
  if (existing) return existing;
  const promise = authApi.verifyEmail(token).finally(() => {
    window.setTimeout(() => inFlightVerifications.delete(token), 5000);
  });
  inFlightVerifications.set(token, promise);
  return promise;
}

export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = (params.get('token') ?? '').trim();
  const { setUser } = useAuth();
  const navigate = useNavigate();

  const [error, setError] = useState<{ code: string; message: string } | null>(null);
  const [resendEmail, setResendEmail] = useState('');
  const [resendError, setResendError] = useState<string | null>(null);
  const [resendStatus, setResendStatus] = useState<string | null>(null);
  const [resending, setResending] = useState(false);

  useEffect(() => {
    if (!token) {
      return;
    }

    let active = true;
    verifyOnce(token)
      .then((result) => {
        if (!active) return;
        setUser(result.user);
        navigate('/', { replace: true, state: { emailVerified: true } });
      })
      .catch((err: unknown) => {
        if (!active) return;
        if (err instanceof ApiError && err.code === 'token_used') {
          navigate('/login', { replace: true, state: { authNotice: err.message } });
          return;
        }
        setError({
          code: err instanceof ApiError ? err.code : 'unknown_error',
          message:
            err instanceof ApiError
              ? err.message
              : 'Could not verify your email right now. Please try again.',
        });
      });

    return () => {
      active = false;
    };
  }, [token, setUser, navigate]);

  const handleResend = async (e: FormEvent) => {
    e.preventDefault();
    setResendError(null);
    setResendStatus(null);
    const email = resendEmail.trim();
    if (!email || !email.includes('@')) {
      setResendError('Please enter a valid email address.');
      return;
    }

    setResending(true);
    try {
      const res = await authApi.resendVerification(email);
      setResendStatus(res.message);
    } catch (err) {
      setResendError(
        err instanceof ApiError
          ? err.message
          : 'Could not resend the confirmation email. Please try again.',
      );
    } finally {
      setResending(false);
    }
  };

  const displayError = !token
    ? { code: 'token_invalid', message: 'This confirmation link is invalid.' }
    : error;

  return (
    <div className="mx-auto max-w-[560px] px-4 py-14 md:px-8 md:py-20">
      <Seo title="Confirm email" noindex />
      <div className="grid gap-6 rounded-[16px] border border-border bg-card p-6 md:p-8">
        <p className="type-label text-primary-text">Your account</p>

        {!displayError ? (
          <div className="grid gap-3">
            <h1 className="type-h2">Confirming your email...</h1>
            <p className="text-muted-foreground">
              Please wait a moment while we activate your account.
            </p>
          </div>
        ) : (
          <div className="grid gap-5">
            <h1 className="type-h2">
              {displayError.code === 'token_expired'
                ? 'Confirmation link expired.'
                : 'Confirmation link invalid.'}
            </h1>
            <FormAlert>{displayError.message}</FormAlert>

            {displayError.code === 'token_expired' && (
              <form
                noValidate
                onSubmit={handleResend}
                className="grid gap-4 border-t border-border pt-5"
              >
                <Field error={resendError ?? undefined}>
                  <FieldLabel>Email</FieldLabel>
                  <Input
                    type="email"
                    autoComplete="email"
                    inputMode="email"
                    value={resendEmail}
                    onChange={(e) => setResendEmail(e.target.value)}
                    placeholder="you@student.ubbcluj.ro"
                  />
                  <FieldError />
                </Field>
                {resendStatus && (
                  <p role="status" className="text-sm font-medium text-success">
                    {resendStatus}
                  </p>
                )}
                <Button type="submit" disabled={resending}>
                  <EnvelopeSimple aria-hidden />
                  {resending ? 'Sending...' : 'Resend confirmation email'}
                </Button>
              </form>
            )}

            <Button variant="outline" asChild>
              <Link to="/login">
                <ArrowLeft aria-hidden /> Back to log in
              </Link>
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}
