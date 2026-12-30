/* Service worker for browser schedule reminders: focus or open the event page on click. */
self.addEventListener('install', () => {
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener('notificationclick', event => {
  const notification = event.notification;
  const data = notification.data || {};
  const url = typeof data.url === 'string' && data.url ? data.url : '/my-schedule';
  notification.close();
  event.waitUntil((async () => {
    let target;
    try {
      target = new URL(url, self.location.origin);
    } catch {
      return;
    }
    if (target.origin !== self.location.origin) return;
    const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    const sameOrigin = windows.filter(client => {
      try {
        return new URL(client.url).origin === target.origin;
      } catch {
        return false;
      }
    });
    // Prefer a window already showing the event page, then any same-origin window.
    const ordered = [
      ...sameOrigin.filter(client => client.url === target.href),
      ...sameOrigin.filter(client => client.url !== target.href),
    ];
    for (const client of ordered) {
      try {
        await client.focus();
        if (client.url !== target.href) await client.navigate(target.href);
        return;
      } catch {
        // Try the next window; a new window is the final fallback.
      }
    }
    await self.clients.openWindow(target.href);
  })());
});
