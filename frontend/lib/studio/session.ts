/**
 * Server-side Studio sessions (decision D11): the browser holds only an opaque random identifier; the access token and
 * everything else stay here. In-process, behind an interface, so a database-backed store can replace it later. A
 * restart signs everyone out, and a second server instance would not see these sessions.
 */
import { randomBytes } from "node:crypto";

export type StudioSession = {
  id: string;
  issuer: string;
  subject: string;
  accessToken: string;
  createdAt: number;
  lastSeenAt: number;
};

export type FlowState = { state: string; nonce: string; verifier: string; createdAt: number };

export interface SessionStore {
  create(data: { issuer: string; subject: string; accessToken: string }): StudioSession;
  /** The live session, refreshing its idle timer, or null when unknown, idle too long, or past its absolute lifetime. */
  get(id: string | undefined | null): StudioSession | null;
  destroy(id: string | undefined | null): void;
  destroyAll(): void;
  count(): number;
  saveFlow(id: string, flow: FlowState): void;
  /** Single use: returns the flow and forgets it. */
  takeFlow(id: string | undefined | null): FlowState | null;
}

export const MAX_SESSIONS = 2;
export const FLOW_TTL_MS = 10 * 60_000;
const ID_PATTERN = /^[A-Za-z0-9_-]{43}$/;

export function newId(): string {
  return randomBytes(32).toString("base64url");
}

export function looksLikeId(value: string | undefined | null): value is string {
  return typeof value === "string" && ID_PATTERN.test(value);
}

export class MemorySessionStore implements SessionStore {
  private sessions = new Map<string, StudioSession>();
  private flows = new Map<string, FlowState>();

  private readonly idleMs: () => number;
  private readonly absoluteMs: () => number;
  private readonly now: () => number;

  constructor(idleMs: () => number, absoluteMs: () => number, now: () => number = Date.now) {
    this.idleMs = idleMs;
    this.absoluteMs = absoluteMs;
    this.now = now;
  }

  create(data: { issuer: string; subject: string; accessToken: string }): StudioSession {
    this.sweep();
    // At most MAX_SESSIONS at once: signing in again retires the oldest.
    const live = [...this.sessions.values()].sort((a, b) => a.createdAt - b.createdAt);
    while (live.length >= MAX_SESSIONS) this.sessions.delete(live.shift()!.id);
    const now = this.now();
    const session: StudioSession = { id: newId(), ...data, createdAt: now, lastSeenAt: now };
    this.sessions.set(session.id, session);
    return session;
  }

  get(id: string | undefined | null): StudioSession | null {
    if (!looksLikeId(id)) return null;
    const session = this.sessions.get(id);
    if (!session) return null;
    const now = this.now();
    if (now - session.lastSeenAt > this.idleMs() || now - session.createdAt > this.absoluteMs()) {
      this.sessions.delete(id);
      return null;
    }
    session.lastSeenAt = now;
    return session;
  }

  destroy(id: string | undefined | null): void {
    if (typeof id === "string") this.sessions.delete(id);
  }

  destroyAll(): void {
    this.sessions.clear();
    this.flows.clear();
  }

  count(): number {
    this.sweep();
    return this.sessions.size;
  }

  saveFlow(id: string, flow: FlowState): void {
    this.sweep();
    this.flows.set(id, flow);
  }

  takeFlow(id: string | undefined | null): FlowState | null {
    if (!looksLikeId(id)) return null;
    const flow = this.flows.get(id);
    this.flows.delete(id);
    if (!flow || this.now() - flow.createdAt > FLOW_TTL_MS) return null;
    return flow;
  }

  private sweep(): void {
    const now = this.now();
    for (const [id, session] of this.sessions) {
      if (now - session.lastSeenAt > this.idleMs() || now - session.createdAt > this.absoluteMs()) this.sessions.delete(id);
    }
    for (const [id, flow] of this.flows) if (now - flow.createdAt > FLOW_TTL_MS) this.flows.delete(id);
  }
}
