// /usr/lib/firefox-esr/defaults/pref/99-linux-liviano.js
// Ajustes de bajo consumo de RAM y disco para Firefox ESR en 2 GB de RAM

pref("dom.ipc.processCount", 2);
pref("dom.ipc.processCount.webIsolated", 1);
pref("browser.sessionhistory.max_total_viewers", 1);
pref("browser.cache.memory.capacity", 32768);
pref("browser.cache.disk.smart_size.enabled", false);
pref("browser.cache.disk.capacity", 65536);
pref("browser.sessionstore.interval", 60000);
pref("media.memory_cache_max_size", 16384);
pref("network.prefetch-next", false);
pref("network.dns.disablePrefetch", true);
pref("network.http.speculative-parallel-limit", 0);
pref("toolkit.cosmeticAnimations.enabled", false);
pref("general.smoothScroll", false);
pref("media.autoplay.default", 5);
pref("media.autoplay.blocking_policy", 2);
pref("browser.ml.chat.enabled", false);
pref("browser.tabs.unloadOnLowMemory", true);
pref("extensions.pocket.enabled", false);
pref("browser.newtabpage.activity-stream.feeds.telemetry", false);
