export const STAGES = {
  intake: "接收反馈与环境提取",
  classify: "识别问题类型",
  retrieve: "检索知识库",
  logs: "读取日志并分析异常",
  analyze: "分析原因与建议",
  draft: "生成回复草稿",
};

export const STATUS = {
  pending: "待处理",
  processing: "处理中",
  review: "待审核",
  completed: "已完成",
  waiting: "待补充",
  failed: "执行失败",
  running: "执行中",
  skipped: "已跳过",
};

export async function readJson(url, options = {}) {
  const response = await fetch(url, { cache: "no-store", ...options });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || response.statusText);
  return payload;
}

// Resync the durable snapshot after a burst of events. The browser resumes the open stream
// with Last-Event-ID; a new stream starts after the newest event in the initial snapshot.
export function followIssue(
  baseUrl,
  { show, connection, error },
  { read = readJson, openStream = (url) => new EventSource(url), later = setTimeout, cancel = clearTimeout } = {},
) {
  const controller = new AbortController();
  let stream,
    retryTimer,
    reading = false,
    dirty = false,
    connected = false;
  let cursor = 0,
    revision = -1;
  const accept = (issue) => {
    if (controller.signal.aborted || issue.revision < revision) return;
    revision = issue.revision;
    cursor = Math.max(cursor, issue.events?.at(-1)?.id || 0);
    show(issue);
  };
  const scheduleRetry = () => {
    cancel(retryTimer);
    retryTimer = later(refresh, 5000);
  };
  function connect() {
    if (stream || controller.signal.aborted) return;
    stream = openStream(`${baseUrl}/events?after=${cursor}`);
    stream.onopen = () => {
      connected = true;
      connection("live");
      cancel(retryTimer);
      refresh();
    };
    stream.onmessage = (event) => {
      const id = Number(event.lastEventId || JSON.parse(event.data).id);
      if (id <= cursor) return;
      cursor = id;
      refresh();
    };
    stream.onerror = () => {
      connected = false;
      connection("reconnecting");
      scheduleRetry();
    };
  }
  async function refresh() {
    if (controller.signal.aborted) return;
    if (reading) {
      dirty = true;
      return;
    }
    reading = true;
    do {
      dirty = false;
      try {
        const snapshot = await read(baseUrl, { signal: controller.signal });
        if (controller.signal.aborted) return;
        accept(snapshot);
        error("");
        connect();
        if (!connected) scheduleRetry();
      } catch (exception) {
        if (!controller.signal.aborted) {
          error(exception.message || "读取 Issue 失败。");
          scheduleRetry();
        }
      }
    } while (dirty && !controller.signal.aborted);
    reading = false;
  }
  refresh();
  return {
    accept,
    refresh,
    close() {
      controller.abort();
      cancel(retryTimer);
      stream?.close();
    },
  };
}

export function progressText(issue) {
  return `${issue.queued ? 0 : issue.completed_steps} / ${Object.keys(STAGES).length}`;
}

export const BOARD_CARD_LIMIT = 5;

// The queue is paginated by receipt ID. A quiet lane can have no cards on page one
// even though it still has open issues. Read only the status previews missing from that page.
export async function boardPage(first, readStatus) {
  if (!first.next_before) return first;
  const statuses = Object.keys(first.counts).filter(
    (status) =>
      first.entries.filter((entry) => entry.status === status).length <
      Math.min(BOARD_CARD_LIMIT, first.counts[status]),
  );
  if (!statuses.length) return first;
  const pages = await Promise.all(statuses.map(readStatus));
  const unique = new Map(first.entries.map((issue) => [issue.id, issue]));
  for (const page of pages) {
    for (const issue of page.entries) {
      if (!unique.has(issue.id) || unique.get(issue.id).revision <= issue.revision) unique.set(issue.id, issue);
    }
  }
  return { ...first, entries: [...unique.values()].sort((a, b) => b.id - a.id) };
}
