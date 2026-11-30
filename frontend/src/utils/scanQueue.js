// Attendance scans are decided and shown on the device at once, saved in this browser, and
// uploaded to the server in batches (SRS FR-24 to FR-30). If the internet drops, the scans stay
// saved here (they survive closing the tab) and are sent when the connection comes back.
import { api } from "../api/client.js";

const QUEUE = "oasis_scan_queue_v1"; // scans not yet confirmed by the server
const LOG = "oasis_scan_log_v1"; // what this device recorded per event: {eventId: {studentId: {in, out}}}
const REJECTS = "oasis_scan_rejects_v1"; // scans the server did not accept, for an officer to review
const BATCH = 100;
const EVERY_MS = 3000;
const KEEP_LOG_MS = 3 * 24 * 3600 * 1000;

const read = (key, fallback) => {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback;
  } catch {
    return fallback;
  }
};
const write = (key, value) => {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // storage full or blocked: the scan still goes to the server while online
  }
};

const listeners = new Set();
let state = { pending: read(QUEUE, []).length, online: navigator.onLine, sending: false, lastSync: null };
const notify = () => listeners.forEach((fn) => fn(getStatus()));
const setState = (changes) => {
  state = { ...state, ...changes };
  notify();
};

export function getStatus() {
  return { ...state, rejected: read(REJECTS, []).length };
}

export function subscribe(fn) {
  listeners.add(fn);
  fn(getStatus());
  return () => listeners.delete(fn);
}

/** What this device has recorded for a student at an event: {in, out} (ISO times) or undefined. */
export function localRecord(eventId, studentId) {
  return read(LOG, {})[eventId]?.[studentId];
}

function remember(eventId, studentId, field, at) {
  const log = read(LOG, {});
  const now = Date.now();
  for (const id of Object.keys(log)) {
    if (now - (log[id]._touched || 0) > KEEP_LOG_MS) delete log[id];
  }
  const ev = (log[eventId] ||= {});
  ev._touched = now;
  ev[studentId] = { ...(ev[studentId] || {}), [field]: at };
  write(LOG, log);
}

/** Saves one scan on the device and returns at once; it is uploaded in the background. */
export function recordScan(eventId, studentId, action) {
  const at = new Date().toISOString();
  remember(eventId, studentId, action === "in" ? "in" : "out", at);
  const queue = read(QUEUE, []);
  queue.push({
    client_id: crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`,
    event: eventId,
    user: studentId,
    scanned_at: at,
  });
  write(QUEUE, queue);
  setState({ pending: queue.length });
  if (queue.length >= 20) flush();
  return at;
}

export async function flush() {
  if (state.sending) return;
  const queue = read(QUEUE, []);
  if (queue.length === 0) {
    setState({ pending: 0 });
    return;
  }
  const batch = queue.slice(0, BATCH);
  setState({ sending: true });
  try {
    const { results } = await api.attendance.batch(batch);
    const done = new Set(results.map((r) => r.client_id));
    const rejected = results.filter((r) => r.status === "rejected");
    if (rejected.length) {
      const byId = Object.fromEntries(batch.map((s) => [s.client_id, s]));
      const list = read(REJECTS, []);
      rejected.forEach((r) => {
        const scan = byId[r.client_id] || {};
        list.unshift({ ...scan, message: r.message });
        // what the device recorded did not count: forget it, so the next scan is judged again
        const log = read(LOG, {});
        if (log[scan.event]?.[scan.user]) {
          const entry = log[scan.event][scan.user];
          if (entry.out === scan.scanned_at) delete entry.out;
          else if (entry.in === scan.scanned_at) delete log[scan.event][scan.user];
          write(LOG, log);
        }
      });
      write(REJECTS, list.slice(0, 100));
    }
    const rest = read(QUEUE, []).filter((s) => !done.has(s.client_id));
    write(QUEUE, rest);
    setState({ pending: rest.length, online: true, sending: false, lastSync: new Date().toISOString() });
    if (rest.length) flush();
  } catch (error) {
    // no connection (or the server is down): keep everything and try again later
    setState({ online: navigator.onLine && error.status !== undefined, sending: false });
  }
}

/** The scans the server did not accept, newest first. */
export function rejectedScans() {
  return read(REJECTS, []);
}

export function clearRejected() {
  write(REJECTS, []);
  notify();
}

let timer = null;
/** Starts uploading saved scans in the background (once per page). */
export function startScanSync() {
  if (timer) return;
  timer = setInterval(flush, EVERY_MS);
  window.addEventListener("online", () => {
    setState({ online: true });
    flush();
  });
  window.addEventListener("offline", () => setState({ online: false }));
  flush();
}
