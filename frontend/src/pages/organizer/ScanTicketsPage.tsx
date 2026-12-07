import { zodResolver } from '@hookform/resolvers/zod';
import {
  ArrowLeft,
  CalendarBlank,
  Camera,
  CameraSlash,
  CheckCircle,
  MapPin,
  QrCode,
  WarningCircle,
  XCircle,
} from '@phosphor-icons/react';
import jsQR from 'jsqr';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, useParams } from 'react-router';
import { ApiError } from '@/api/client';
import { organizerApi } from '@/api/endpoints';
import { ErrorState, FormAlert } from '@/components/PageState';
import { Seo } from '@/components/Seo';
import { Skeleton, SkeletonGroup } from '@/components/Skeletons';
import { Button } from '@/components/ui/button';
import { Field, FieldError, FieldHint, FieldLabel, Input } from '@/components/ui/field';
import { useFetch } from '@/hooks/useFetch';
import { formatDateTime, formatTime } from '@/lib/format';
import { cn } from '@/lib/utils';
import type { TicketScanOutcome, TicketScanResult } from '@/types/api';
import { manualScanSchema, type ManualScanInput } from '@/types/schemas';

/*
 * KAN-60 (#42): Door ticket scanning for organizers and admins.
 * Supports live camera QR decoding via jsQR plus manual code fallback.
 * After showing a scan result, automatically returns to scanning after 3.5 seconds.
 */

const AUTO_RETURN_MS = 3500;
const ERROR_COOLDOWN_MS = 2500;
const DECODE_INTERVAL_MS = 150;

type CameraStatus = 'starting' | 'active' | 'stopped' | 'unavailable';

function formatScannedTime(iso: string | null): string {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  const now = new Date();
  const sameDay =
    date.getFullYear() === now.getFullYear() &&
    date.getMonth() === now.getMonth() &&
    date.getDate() === now.getDate();
  return sameDay ? formatTime(iso) : formatDateTime(iso);
}

const OUTCOME_COPY: Record<
  TicketScanOutcome,
  { heading: string; detail: (result: TicketScanResult) => string }
> = {
  valid: {
    heading: 'Valid ticket',
    detail: () => 'Ticket has been marked as used.',
  },
  already_used: {
    heading: 'Ticket already used',
    detail: (result) => {
      const when = formatScannedTime(result.scannedAt);
      return when ? `Already scanned at ${when}.` : 'This ticket was already scanned.';
    },
  },
  cancelled: {
    heading: 'Cancelled ticket',
    detail: () => 'The participant cancelled this registration.',
  },
  wrong_event: {
    heading: 'Ticket for another event',
    detail: () => 'This ticket belongs to a different event.',
  },
  invalid: {
    heading: 'Invalid ticket',
    detail: () => 'No ticket was found with this code.',
  },
};

export function ScanTicketsPage() {
  const { id = '' } = useParams();
  const summary = useFetch(() => organizerApi.scanSummary(id), `scan-summary-${id}`);

  const [counts, setCounts] = useState<{ checkedIn: number; totalRegistered: number } | null>(null);
  const [result, setResult] = useState<TicketScanResult | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [requestError, setRequestError] = useState<string | null>(null);

  const [cameraEnabled, setCameraEnabled] = useState(true);
  const [cameraRetryKey, setCameraRetryKey] = useState(0);
  const [cameraStatus, setCameraStatus] = useState<CameraStatus>('starting');
  const [cameraMessage, setCameraMessage] = useState<string | null>(null);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const pausedRef = useRef(false);
  const autoReturnTimerRef = useRef<number | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors },
  } = useForm<ManualScanInput>({
    resolver: zodResolver(manualScanSchema),
    mode: 'onBlur',
    reValidateMode: 'onChange',
    defaultValues: { code: '' },
  });

  const clearAutoReturn = useCallback(() => {
    if (autoReturnTimerRef.current !== null) {
      window.clearTimeout(autoReturnTimerRef.current);
      autoReturnTimerRef.current = null;
    }
  }, []);

  const resumeScanning = useCallback(() => {
    clearAutoReturn();
    setResult(null);
    setRequestError(null);
    pausedRef.current = false;
  }, [clearAutoReturn]);

  const submitCode = useCallback(
    async (rawCode: string, clearManualInput = false) => {
      const trimmed = rawCode.trim();
      if (!trimmed || submitting) return;

      clearAutoReturn();
      pausedRef.current = true;
      setSubmitting(true);
      setRequestError(null);

      try {
        const scanResult = await organizerApi.scanTicket(id, trimmed);
        setResult(scanResult);
        setCounts({
          checkedIn: scanResult.checkedIn,
          totalRegistered: scanResult.totalRegistered,
        });
        if (clearManualInput) {
          reset({ code: '' });
        }
        autoReturnTimerRef.current = window.setTimeout(() => {
          setResult(null);
          pausedRef.current = false;
          autoReturnTimerRef.current = null;
        }, AUTO_RETURN_MS);
      } catch (err) {
        if (err instanceof ApiError) {
          if (err.fields?.code) {
            setError('code', { message: err.fields.code });
          } else {
            setRequestError(err.message);
          }
        } else {
          setRequestError('Could not validate this ticket. Try again.');
        }
        // Keep a brief cooldown on camera scans so a server error never spams requests.
        if (clearManualInput) {
          pausedRef.current = false;
        } else {
          autoReturnTimerRef.current = window.setTimeout(() => {
            pausedRef.current = false;
            autoReturnTimerRef.current = null;
          }, ERROR_COOLDOWN_MS);
        }
      } finally {
        setSubmitting(false);
      }
    },
    [clearAutoReturn, id, reset, setError, submitting],
  );

  const submitCodeRef = useRef(submitCode);
  useEffect(() => {
    submitCodeRef.current = submitCode;
  }, [submitCode]);

  useEffect(() => {
    return () => clearAutoReturn();
  }, [clearAutoReturn]);

  const isEventCancelled =
    summary.status === 'success' && summary.data.event.status === 'cancelled';
  const eventReady = summary.status === 'success' && !isEventCancelled;

  useEffect(() => {
    if (!eventReady || !cameraEnabled) {
      return;
    }

    let cancelled = false;
    let stream: MediaStream | null = null;
    let frameId = 0;
    let lastDecode = 0;
    const videoEl = videoRef.current;

    const scanFrame = (timestamp: number) => {
      if (cancelled) return;
      frameId = window.requestAnimationFrame(scanFrame);

      if (pausedRef.current || timestamp - lastDecode < DECODE_INTERVAL_MS) {
        return;
      }
      lastDecode = timestamp;

      const video = videoRef.current;
      const canvas = canvasRef.current;
      if (!video || !canvas || video.readyState < 2 || video.videoWidth === 0) {
        return;
      }

      const width = video.videoWidth;
      const height = video.videoHeight;
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
      }
      const ctx = canvas.getContext('2d', { willReadFrequently: true });
      if (!ctx) return;

      ctx.drawImage(video, 0, 0, width, height);
      const imageData = ctx.getImageData(0, 0, width, height);
      const decoded = jsQR(imageData.data, width, height, { inversionAttempts: 'dontInvert' });
      if (decoded?.data) {
        void submitCodeRef.current(decoded.data, false);
      }
    };

    const startCamera = async () => {
      if (!navigator.mediaDevices?.getUserMedia) {
        if (!cancelled) {
          setCameraStatus('unavailable');
          setCameraMessage(
            'Camera access is not available in this browser. Enter the ticket code manually below.',
          );
        }
        return;
      }

      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: 'environment' } },
          audio: false,
        });
        if (cancelled) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        if (videoEl) {
          videoEl.srcObject = stream;
          await videoEl.play();
        }
        if (!cancelled) {
          setCameraStatus('active');
          setCameraMessage(null);
          frameId = window.requestAnimationFrame(scanFrame);
        }
      } catch {
        if (!cancelled) {
          setCameraStatus('unavailable');
          setCameraMessage(
            'Could not access the camera. Allow camera permission or enter the ticket code manually below.',
          );
        }
      }
    };

    void startCamera();

    return () => {
      cancelled = true;
      window.cancelAnimationFrame(frameId);
      if (stream) {
        stream.getTracks().forEach((track) => track.stop());
      }
      if (videoEl) {
        videoEl.srcObject = null;
      }
    };
  }, [cameraEnabled, cameraRetryKey, eventReady]);

  const checkedIn = counts?.checkedIn ?? summary.data?.checkedIn ?? 0;
  const totalRegistered = counts?.totalRegistered ?? summary.data?.totalRegistered ?? 0;
  const pct =
    totalRegistered > 0 ? Math.min(100, Math.round((checkedIn / totalRegistered) * 100)) : 0;

  const handleToggleCamera = () => {
    if (cameraEnabled && cameraStatus === 'active') {
      setCameraEnabled(false);
      setCameraStatus('stopped');
      setCameraMessage(null);
      return;
    }
    setCameraStatus('starting');
    setCameraMessage(null);
    setCameraEnabled(true);
    setCameraRetryKey((k) => k + 1);
  };

  return (
    <div className="mx-auto max-w-[1200px] px-4 py-10 md:px-8 md:py-16">
      <Seo
        title={
          summary.status === 'success'
            ? `Scan tickets: ${summary.data.event.title}`
            : 'Scan tickets'
        }
        noindex
      />

      <Button variant="ghost" size="sm" asChild className="mb-6 -ml-3">
        <Link to="/organizer">
          <ArrowLeft /> Back to events
        </Link>
      </Button>

      {summary.status === 'error' && <ErrorState error={summary.error} onRetry={summary.retry} />}

      {summary.status === 'loading' && (
        <SkeletonGroup label="Loading ticket scanner" className="grid gap-6">
          <Skeleton className="h-10 w-72" />
          <Skeleton className="h-24 w-full rounded-[16px]" />
          <Skeleton className="h-72 w-full rounded-[16px]" />
        </SkeletonGroup>
      )}

      {summary.status === 'success' && (
        <div className="grid gap-8">
          <header className="grid gap-3">
            <p className="type-label text-primary-text">Door check-in</p>
            <h1 className="type-h1">{summary.data.event.title}</h1>
            <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-muted-foreground">
              {summary.data.event.startsAt && (
                <p className="flex items-center gap-1.5 font-mono text-primary-text">
                  <CalendarBlank aria-hidden className="size-[18px] shrink-0" />
                  {formatDateTime(summary.data.event.startsAt)}
                </p>
              )}
              {summary.data.event.venue && (
                <p className="flex items-center gap-1.5">
                  <MapPin aria-hidden className="size-[18px] shrink-0" />
                  {summary.data.event.venue}
                </p>
              )}
            </div>
          </header>

          {isEventCancelled ? (
            <section
              role="alert"
              className="grid justify-items-start gap-4 rounded-[16px] border-2 border-destructive bg-card p-6"
            >
              <div className="flex items-start gap-3">
                <XCircle
                  weight="bold"
                  aria-hidden
                  className="mt-0.5 size-8 shrink-0 text-destructive"
                />
                <div className="grid gap-1">
                  <h2 className="type-h3 text-destructive">Event cancelled</h2>
                  <p className="text-muted-foreground">
                    This event has been cancelled. Tickets can no longer be scanned at the entrance.
                  </p>
                </div>
              </div>
              <Button variant="outline" size="sm" asChild>
                <Link to="/organizer">
                  <ArrowLeft /> Back to events
                </Link>
              </Button>
            </section>
          ) : (
            <>
              {/* Attendance counter */}
              <section
                aria-label="Attendance progress"
                className="grid gap-3 rounded-[16px] border border-border bg-card p-5"
              >
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <p className="type-label text-muted-foreground">Checked in</p>
                  <p className="font-mono text-sm text-muted-foreground">{pct}%</p>
                </div>
                <p className="font-display text-3xl font-black md:text-4xl">
                  <span className="font-mono">{checkedIn}</span> of{' '}
                  <span className="font-mono">{totalRegistered}</span>
                </p>
                <div
                  role="progressbar"
                  aria-label={`${checkedIn} of ${totalRegistered} participants checked in`}
                  aria-valuenow={pct}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  className="h-2 overflow-hidden rounded-full bg-muted"
                >
                  <div className="h-full bg-primary" style={{ width: `${pct}%` }} />
                </div>
              </section>

              <div className="grid gap-8 lg:grid-cols-[1.2fr_1fr] lg:items-start">
                {/* Camera + scan result panel */}
                <section className="grid gap-4 rounded-[16px] border border-border bg-card p-5">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <h2 className="type-h3 flex items-center gap-2">
                      <QrCode aria-hidden className="size-6" /> QR scanner
                    </h2>
                    <Button type="button" variant="outline" size="sm" onClick={handleToggleCamera}>
                      {cameraEnabled && cameraStatus === 'active' ? (
                        <>
                          <CameraSlash /> Stop camera
                        </>
                      ) : (
                        <>
                          <Camera /> Start camera
                        </>
                      )}
                    </Button>
                  </div>

                  {result && <ScanResultBanner result={result} onNext={resumeScanning} />}

                  {requestError && <FormAlert>{requestError}</FormAlert>}

                  <div
                    className={cn(
                      'relative aspect-[4/3] w-full overflow-hidden rounded-[12px] border border-border bg-secondary text-secondary-foreground',
                      result && 'hidden',
                    )}
                  >
                    <video
                      ref={videoRef}
                      playsInline
                      muted
                      aria-label="Camera preview for scanning ticket QR codes"
                      className={cn(
                        'size-full object-cover',
                        cameraStatus !== 'active' && 'hidden',
                      )}
                    />
                    <canvas ref={canvasRef} className="hidden" aria-hidden />

                    {cameraStatus === 'active' && (
                      <div
                        aria-hidden
                        className="pointer-events-none absolute inset-0 grid place-items-center p-6"
                      >
                        <div className="size-52 max-h-full max-w-full rounded-[12px] border-2 border-primary" />
                      </div>
                    )}

                    {cameraStatus !== 'active' && (
                      <div className="grid size-full place-items-center p-6 text-center">
                        <div className="grid justify-items-center gap-3">
                          <CameraSlash aria-hidden className="size-10 opacity-75" />
                          <p className="max-w-[36ch] text-sm">
                            {cameraStatus === 'starting' && 'Starting camera...'}
                            {cameraStatus === 'stopped' &&
                              'Camera is paused. Start the camera or enter a ticket code manually.'}
                            {cameraStatus === 'unavailable' &&
                              (cameraMessage ??
                                'Camera unavailable. Enter the ticket code manually.')}
                          </p>
                          {cameraStatus === 'unavailable' && (
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              onClick={handleToggleCamera}
                            >
                              <Camera /> Retry camera
                            </Button>
                          )}
                        </div>
                      </div>
                    )}
                  </div>

                  <p className="text-sm text-muted-foreground">
                    Point the camera at the participant's QR code. After each scan, the scanner
                    resets automatically for the next person.
                  </p>
                </section>

                {/* Manual code entry form */}
                <section className="grid gap-4 rounded-[16px] border border-border bg-card p-5">
                  <div className="grid gap-1">
                    <h2 className="type-h3">Manual check-in</h2>
                    <p className="text-sm text-muted-foreground">
                      If the camera cannot read the QR code, type the code printed beneath it.
                    </p>
                  </div>

                  <form
                    onSubmit={(e) => {
                      void handleSubmit((values) => submitCode(values.code, true))(e);
                    }}
                    noValidate
                    className="grid gap-4"
                  >
                    <Field error={errors.code?.message} hint>
                      <FieldLabel>Ticket code</FieldLabel>
                      <Input
                        type="text"
                        placeholder="UC-7F3K-2Q9M-XH4P"
                        autoComplete="off"
                        spellCheck={false}
                        className="font-mono uppercase"
                        {...register('code')}
                      />
                      <FieldHint>Case-insensitive, for example UC-7F3K-2Q9M-XH4P.</FieldHint>
                      <FieldError />
                    </Field>

                    <Button type="submit" disabled={submitting} className="w-full sm:w-auto">
                      {submitting ? 'Checking...' : 'Check ticket'}
                    </Button>
                  </form>
                </section>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}

function ScanResultBanner({ result, onNext }: { result: TicketScanResult; onNext: () => void }) {
  const isValid = result.outcome === 'valid';
  const copy = OUTCOME_COPY[result.outcome];
  const Icon = isValid ? CheckCircle : result.outcome === 'wrong_event' ? WarningCircle : XCircle;

  return (
    <div
      role={isValid ? 'status' : 'alert'}
      aria-live={isValid ? 'polite' : 'assertive'}
      className={cn(
        'grid gap-4 rounded-[16px] border-2 bg-card p-6 motion-safe:animate-fade-in',
        isValid ? 'border-success' : 'border-destructive',
      )}
    >
      <div className="flex items-start gap-3">
        <Icon
          weight="bold"
          aria-hidden
          className={cn('mt-0.5 size-9 shrink-0', isValid ? 'text-success' : 'text-destructive')}
        />
        <div className="grid min-w-0 gap-1">
          <p className={cn('type-h2', isValid ? 'text-success' : 'text-destructive')}>
            {copy.heading}
          </p>
          {result.holderName && <p className="type-h4 text-foreground">{result.holderName}</p>}
          <p className="text-base text-muted-foreground">{copy.detail(result)}</p>
          {result.code && (
            <p className="mt-1 font-mono text-sm font-medium text-foreground">{result.code}</p>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
        <p className="text-sm text-muted-foreground">Returning to scanner automatically...</p>
        <Button type="button" variant="secondary" size="sm" onClick={onNext}>
          Scan next ticket
        </Button>
      </div>
    </div>
  );
}
