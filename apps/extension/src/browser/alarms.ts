// Thin wrapper over chrome.alarms / browser.alarms.
// Alarms survive MV3 service-worker and MV2 event-page shutdowns: the browser
// wakes the background and delivers onAlarm, unlike setInterval/setTimeout.

export type AlarmInfo = { name: string; scheduledTime?: number };
export type AlarmCreateInfo = { when?: number; periodInMinutes?: number };

function alarmsApi(): any {
  const g = globalThis as any;
  return g.browser?.alarms ?? g.chrome?.alarms ?? null;
}

export async function createAlarm(name: string, info: AlarmCreateInfo): Promise<void> {
  await alarmsApi()?.create(name, info);
}

export async function clearAlarm(name: string): Promise<void> {
  await alarmsApi()?.clear(name);
}

export function onAlarm(handler: (alarm: AlarmInfo) => void): void {
  alarmsApi()?.onAlarm.addListener(handler);
}
