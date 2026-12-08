"use strict";

(() => {
  const storagePrefix = "orbbec-wall-e-feedback-receipt:";
  const historyLimit = 100;
  const fallback = new Map();

  function parse(progressLink, title) {
    let link;
    try {
      link = new URL(progressLink);
    } catch (_) {
      return null;
    }
    if (!["http:", "https:"].includes(link.protocol) || link.username || link.password
        || link.pathname !== "/feedback/progress" || link.search) return null;
    const match = /^#([1-9]\d{0,18})\.([a-f0-9]{64})$/.exec(link.hash);
    const id = Number(match?.[1]);
    if (!Number.isSafeInteger(id)) return null;
    return {
      id, key: match[2], origin: link.origin,
      title: typeof title === "string" ? title.trim().slice(0, 100) : "", href: link.href,
    };
  }

  function prefix(origin) {
    return `${storagePrefix}${encodeURIComponent(origin)}:`;
  }

  function read(storage, origin) {
    const scope = prefix(origin);
    const records = [];
    for (let i = 0; i < storage.length; i += 1) {
      const name = storage.key(i);
      if (!name?.startsWith(scope)) continue;
      try {
        const entry = JSON.parse(storage.getItem(name));
        const record = parse(entry?.href, entry?.title);
        if (record?.origin === origin && name === scope + record.id) {
          record.savedAt = Number.isFinite(entry.savedAt) ? entry.savedAt : 0;
          records.push(record);
        }
      } catch (_) {
        // Ignore records that could not be read or validated.
      }
    }
    return records;
  }

  function newest(records) {
    return [...records].sort((a, b) => b.savedAt - a.savedAt || b.id - a.id);
  }

  globalThis.wallEFeedbackReceipts = {
    list(origin) {
      if (typeof origin !== "string") return [];
      const records = new Map();
      try {
        for (const record of read(localStorage, origin)) records.set(record.id, record);
      } catch (_) {
        // Imported links on this page are still available.
      }
      for (const record of fallback.get(origin)?.values() || []) records.set(record.id, record);
      return newest(records.values()).slice(0, historyLimit);
    },
    remember(progressLink, title) {
      const record = parse(progressLink, title);
      if (!record) return null;
      const scope = prefix(record.origin);
      record.savedAt = Date.now();
      try {
        const storage = localStorage;
        if (!record.title) {
          const previous = read(storage, record.origin).find(entry => entry.href === record.href);
          record.title = previous?.title || "";
        }
        storage.setItem(scope + record.id, JSON.stringify({ href: record.href, title: record.title, savedAt: record.savedAt }));
        for (const old of newest(read(storage, record.origin)).slice(historyLimit)) storage.removeItem(scope + old.id);
        fallback.get(record.origin)?.delete(record.id);
      } catch (_) {
        let records = fallback.get(record.origin);
        if (!records) {
          records = new Map();
          fallback.set(record.origin, records);
        }
        records.set(record.id, record);
        for (const old of newest(records.values()).slice(historyLimit)) records.delete(old.id);
      }
      return record;
    },
  };
})();
