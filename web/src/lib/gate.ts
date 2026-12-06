/** One write in flight per button (spec 028): a second tap while the first is saving does nothing, so
 * a double tap makes one change. Checked synchronously, before React re-renders the disabled state. */
export class Gate {
  private keys = new Set<string>();

  has(key: string): boolean {
    return this.keys.has(key);
  }

  /** True when `key` was free and is now taken; false when a write for it is still running. */
  enter(key: string): boolean {
    if (this.keys.has(key)) return false;
    this.keys.add(key);
    return true;
  }

  leave(key: string): void {
    this.keys.delete(key);
  }

  /** Runs `fn` unless `key` is busy; resolves to undefined when it was skipped. */
  async run<T>(key: string, fn: () => Promise<T>, onChange?: () => void): Promise<T | undefined> {
    if (!this.enter(key)) return undefined;
    onChange?.();
    try {
      return await fn();
    } finally {
      this.leave(key);
      onChange?.();
    }
  }
}
