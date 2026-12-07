// /etc/firefox-esr/firefox-esr.js
// Ajustes de bajo consumo de RAM y disco para Firefox ESR en 2 GB de RAM

pref("dom.ipc.processCount", 2);
pref("browser.sessionhistory.max_total_viewers", 1);
pref("browser.cache.memory.capacity", 32768);
pref("browser.cache.disk.capacity", 65536);
pref("network.prefetch-next", false);
pref("network.dns.disablePrefetch", true);
pref("network.http.speculative-parallel-limit", 0);
pref("toolkit.cosmeticAnimations.enabled", false);
pref("general.smoothScroll", false);
pref("media.autoplay.default", 5);
pref("media.autoplay.blocking_policy", 2);
pref("browser.ml.chat.enabled", false);
pref("browser.tabs.unloadOnLowMemory", true);
