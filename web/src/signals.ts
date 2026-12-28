// AbortSignal.any arrived late in some browsers (Safari 17.4, Chrome 116). Older phones would fail every request without this.
export function anySignal(signals: AbortSignal[]): AbortSignal {
  if (typeof AbortSignal.any === 'function') return AbortSignal.any(signals);
  const controller = new AbortController();
  const stop = (from: AbortSignal) => { if (!controller.signal.aborted) controller.abort(from.reason); };
  for (const one of signals) {
    if (one.aborted) { stop(one); break; }
    one.addEventListener('abort', () => stop(one), { once: true, signal: controller.signal });
  }
  return controller.signal;
}
