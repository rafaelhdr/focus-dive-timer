import { afterEach, describe, expect, it, vi } from "vitest";
import { get, getJSON, remove, set, setJSON } from "./storage";

function memoryLocalStorage() {
  const data = new Map<string, string>();
  return {
    data,
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => void data.set(key, String(value)),
    removeItem: (key: string) => void data.delete(key),
  };
}

/** A promise-based storage.local, like Firefox's `browser.storage.local`. */
function promiseStorageArea() {
  const data = new Map<string, unknown>();
  return {
    data,
    get: vi.fn(async (key: string) => (data.has(key) ? { [key]: data.get(key) } : {})),
    set: vi.fn(async (items: Record<string, unknown>) => {
      for (const [k, v] of Object.entries(items)) data.set(k, v);
    }),
    remove: vi.fn(async (key: string) => void data.delete(key)),
  };
}

/** A callback-based `chrome.storage.local` with `chrome.runtime.lastError`. */
function chromeMock() {
  const data = new Map<string, unknown>();
  const chrome = {
    runtime: { lastError: undefined as { message: string } | undefined },
    storage: {
      local: {
        get: (key: string, cb: (res: Record<string, unknown>) => void) =>
          queueMicrotask(() => cb(data.has(key) ? { [key]: data.get(key) } : {})),
        set: (items: Record<string, unknown>, cb: () => void) =>
          queueMicrotask(() => {
            for (const [k, v] of Object.entries(items)) data.set(k, v);
            cb();
          }),
        remove: (key: string, cb: () => void) =>
          queueMicrotask(() => {
            data.delete(key);
            cb();
          }),
      },
    },
  };
  return { chrome, data };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("web driver (localStorage)", () => {
  it("gets, sets and removes string values", async () => {
    const ls = memoryLocalStorage();
    vi.stubGlobal("localStorage", ls);

    expect(await get("k")).toBeNull();
    await set("k", "v");
    expect(ls.data.get("k")).toBe("v");
    expect(await get("k")).toBe("v");
    await remove("k");
    expect(await get("k")).toBeNull();
  });

  it("is a no-op when localStorage is unavailable", async () => {
    vi.stubGlobal("localStorage", undefined);

    await expect(set("k", "v")).resolves.toBeUndefined();
    await expect(get("k")).resolves.toBeNull();
    await expect(remove("k")).resolves.toBeUndefined();
  });
});

describe("extension driver (browser.storage.local)", () => {
  it("uses the promise API and wins over localStorage", async () => {
    const area = promiseStorageArea();
    const ls = memoryLocalStorage();
    vi.stubGlobal("browser", { storage: { local: area } });
    vi.stubGlobal("localStorage", ls);

    await set("k", "v");
    expect(area.set).toHaveBeenCalledWith({ k: "v" });
    expect(ls.data.size).toBe(0);
    expect(await get("k")).toBe("v");
    await remove("k");
    expect(await get("k")).toBeNull();
  });

  it("returns non-string stored values as strings", async () => {
    const area = promiseStorageArea();
    area.data.set("n", 42);
    vi.stubGlobal("browser", { storage: { local: area } });

    expect(await get("n")).toBe("42");
  });
});

describe("extension driver (chrome.storage.local)", () => {
  it("wraps the callback API in promises", async () => {
    const { chrome, data } = chromeMock();
    vi.stubGlobal("chrome", chrome);

    await set("k", "v");
    expect(data.get("k")).toBe("v");
    expect(await get("k")).toBe("v");
    await remove("k");
    expect(data.has("k")).toBe(false);
    expect(await get("k")).toBeNull();
  });

  it("rejects with chrome.runtime.lastError", async () => {
    const { chrome } = chromeMock();
    chrome.runtime.lastError = { message: "QUOTA_BYTES quota exceeded" };
    vi.stubGlobal("chrome", chrome);

    await expect(set("k", "v")).rejects.toThrow("QUOTA_BYTES quota exceeded");
    await expect(get("k")).rejects.toThrow("QUOTA_BYTES quota exceeded");
    await expect(remove("k")).rejects.toThrow("QUOTA_BYTES quota exceeded");
  });

  it("prefers browser.storage over chrome.storage when both exist (Firefox)", async () => {
    const area = promiseStorageArea();
    const { chrome, data } = chromeMock();
    vi.stubGlobal("browser", { storage: { local: area } });
    vi.stubGlobal("chrome", chrome);

    await set("k", "v");
    expect(area.data.get("k")).toBe("v");
    expect(data.size).toBe(0);
  });
});

describe("JSON helpers", () => {
  it("round-trips values", async () => {
    vi.stubGlobal("localStorage", memoryLocalStorage());

    await setJSON("obj", { a: 1, b: [true, null] });
    expect(await getJSON("obj")).toEqual({ a: 1, b: [true, null] });
  });

  it("returns null for missing or corrupt values", async () => {
    const ls = memoryLocalStorage();
    vi.stubGlobal("localStorage", ls);
    ls.data.set("bad", "{not json");

    expect(await getJSON("missing")).toBeNull();
    expect(await getJSON("bad")).toBeNull();
  });
});
