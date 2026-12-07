import React, { useEffect, useId, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Background, Handle, MarkerType, Position, ReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import "./workspace.css";
import "./flow-detail.css";
import "./board.css";
import { IssueBoard, IssueProgress } from "./issue-board.jsx";
import "./activity-review.css";
import { STAGES, STATUS, boardPage, followIssue, progressText, readJson } from "./workflow.js";

const STAGE_KEYS = Object.keys(STAGES);
const COUNTERS = ["pending", "processing", "review", "waiting", "failed", "completed"];
const ACTIONS = {
  start: "开始执行",
  retry: "重新执行",
  supplement: "提交补充信息",
  submit_review: "按现有材料提交审核",
  approve: "确认审核通过",
};
const shortTime = (value) => (value ? new Date(value).toLocaleString("zh-CN", { hour12: false }) : "—");
const label = (state) => STATUS[state] || state;
const stepLabel = (key) => STAGES[key] || key;
function Badge({ status, children }) {
  return (
    <span className="iw-badge" data-status={status}>
      {children || label(status)}
    </span>
  );
}
function useVisible() {
  const [visible, setVisible] = useState(!document.hidden);
  useEffect(() => {
    const change = () => setVisible(!document.hidden);
    document.addEventListener("visibilitychange", change);
    return () => document.removeEventListener("visibilitychange", change);
  }, []);
  return visible;
}

function IssueList({ onSelect, visible }) {
  const [view, setView] = useState(() => {
    try {
      return localStorage.getItem("orbbec.issueWorkspace.view") === "list" ? "list" : "board";
    } catch {
      return "board";
    }
  });
  const [filter, setFilter] = useState("");
  const [cursors, setCursors] = useState([null]);
  const [page, setPage] = useState(null);
  const [counts, setCounts] = useState(null);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  const [syncedAt, setSyncedAt] = useState(null);
  const before = cursors.at(-1);
  useEffect(() => {
    if (!visible) return;
    const controller = new AbortController();
    let timer;
    async function refresh() {
      const query = new URLSearchParams();
      if (filter) query.set("status", filter);
      if (before) query.set("before", before);
      try {
        const options = { signal: controller.signal };
        const first = await readJson(`/api/issues?${query}`, options);
        const result =
          view === "board" && !filter
            ? await boardPage(first, (status) =>
                readJson(`/api/issues?status=${encodeURIComponent(status)}`, options),
              )
            : first;
        if (!controller.signal.aborted) {
          setPage(result);
          setCounts(result.counts);
          setSyncedAt(new Date());
          setError("");
        }
      } catch (e) {
        if (!controller.signal.aborted) setError(e.message);
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(refresh, 10000);
      }
    }
    refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [visible, view, filter, before, reload]);
  function changePage(next) {
    setCursors(next);
    setPage(null);
    setError("");
  }
  const total = counts && Object.values(counts).reduce((sum, count) => sum + count, 0);
  function chooseFilter(key) {
    setFilter(key);
    changePage([null]);
    setReload((r) => r + 1);
  }
  function chooseView(next, nextFilter = filter) {
    if (view === next && nextFilter === filter) return;
    setView(next);
    setFilter(nextFilter);
    changePage([null]);
    try {
      localStorage.setItem("orbbec.issueWorkspace.view", next);
    } catch {
      // The current tab can still switch views when browser storage is disabled.
    }
  }
  return (
    <section className="iw-list" aria-labelledby="issueListTitle">
      <header className="iw-heading">
        <h2 id="issueListTitle">Agent 问题处理中心</h2>
        <div className="iw-queue-sync">
          {syncedAt && (
            <time dateTime={syncedAt.toISOString()}>
              更新于 {syncedAt.toLocaleTimeString("zh-CN", { hour12: false })}
            </time>
          )}
          <button type="button" onClick={() => setReload((r) => r + 1)}>
            刷新
          </button>
        </div>
      </header>
      <div className="iw-board-toolbar">
        <div className="iw-status-filters" role="group" aria-label="按问题状态筛选">
          {["", ...COUNTERS].map((key) => (
            <button
              key={key}
              type="button"
              data-issue-filter={key}
              data-status={key || "all"}
              aria-pressed={key === filter}
              onClick={() => {
                if (key !== filter) chooseFilter(key);
              }}
            >
              {key && <i aria-hidden="true" />}
              {key ? label(key) : "全部"} <span>{counts ? (key ? counts[key] : total) : "—"}</span>
            </button>
          ))}
        </div>
        <div className="iw-view-switch" role="group" aria-label="问题视图">
          {[
            ["board", "看板"],
            ["list", "列表"],
          ].map(([key, name]) => (
            <button
              key={key}
              type="button"
              data-issue-view={key}
              aria-pressed={view === key}
              onClick={() => chooseView(key)}
            >
              <i aria-hidden="true" />
              {name}
            </button>
          ))}
        </div>
      </div>
      {error && (
        <p role="alert" className="iw-error">
          {error}
        </p>
      )}
      {view === "board" ? (
        error && !page ? null : (
          <IssueBoard
            page={page}
            counts={counts}
            filter={filter}
            onSelect={onSelect}
            openList={(status) => chooseView("list", status)}
          />
        )
      ) : (
        <div className="iw-queue" aria-busy={!page && !error}>
          <header className="iw-table-title">
            <h3>{filter ? `${label(filter)}的问题` : "问题队列"}</h3>
            {counts && <span>{filter ? counts[filter] : total} 条</span>}
          </header>
          <div className="iw-queue-head" aria-hidden="true">
            <span>问题</span>
            <span>处理状态</span>
            <span>执行进度</span>
            <span>最近更新</span>
          </div>
          {page?.entries.map((issue) => {
            return (
              <button
                type="button"
                key={issue.id}
                className="iw-queue-row"
                data-issue-id={issue.id}
                onClick={() => onSelect(issue.id)}
              >
                <span className="iw-subject">
                  <strong>{issue.title}</strong>
                  <small>
                    <span>{issue.issue_id}</span> · {issue.category === "test_issue" ? "测试问题" : "工具优化"}
                  </small>
                </span>
                <span>
                  <Badge status={issue.status} />
                </span>
                <span className="iw-progress">
                  {issue.current_step && <span className="iw-current-step">{stepLabel(issue.current_step)}</span>}
                  <IssueProgress issue={issue} />
                </span>
                <time dateTime={issue.updated_at}>{shortTime(issue.updated_at)}</time>
              </button>
            );
          })}
          {!page && !error && (
            <p className="iw-empty" role="status">
              正在读取问题…
            </p>
          )}
          {page && !page.entries.length && (
            <p className="iw-empty">{filter ? `当前没有${label(filter)}的问题` : "尚未收到问题"}</p>
          )}
          <footer className="iw-page">
            <span>第 {cursors.length} 页</span>
            <button type="button" disabled={cursors.length < 2} onClick={() => changePage(cursors.slice(0, -1))}>
              上一页
            </button>
            <button
              type="button"
              disabled={!page?.next_before}
              onClick={() => changePage([...cursors, page.next_before])}
            >
              下一页
            </button>
          </footer>
        </div>
      )}
    </section>
  );
}

const FLOW_GLYPHS = {
  intake: "M3 10l2-6h10l2 6v5H3z M3 10h4l1 2h4l1-2h4",
  classify: "M3 4h5v4H3z M12 3l5 3-5 3z M4 12h4v4H4z M12 14h5 M14.5 11.5v5",
  retrieve: "M13.5 8a5.5 5.5 0 1 0-11 0 5.5 5.5 0 0 0 11 0z M12 12l4.5 4.5",
  logs: "M3 3.5h14v13H3z M6 7l2 2-2 2 M10 12h4",
  analyze: "M3 16h14 M4 12l4-5 3 3 5-6 M13 4h3v3",
  draft: "M3.5 16.5l3.5-.8L16 6.5 13.5 4 4.3 13.1z M11.8 5.8l2.5 2.5",
  follow: "M10 1.8v2.7 M10 15.5v2.7 M1.8 10h2.7 M15.5 10h2.7 M16 10a6 6 0 1 0-12 0 6 6 0 0 0 12 0z M10 9.8v.4",
  fit: "M3 7V3h4 M13 3h4v4 M17 13v4h-4 M7 17H3v-4",
  plus: "M4 10h12 M10 4v12",
  minus: "M4 10h12",
};

function FlowGlyph({ name }) {
  return (
    <svg className="iw-flow-glyph" viewBox="0 0 20 20" aria-hidden="true" focusable="false">
      <path
        d={FLOW_GLYPHS[name]}
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function StepNode({ data }) {
  return (
    <>
      {data.input && <Handle type="target" position={data.input} isConnectable={false} />}
      <button
        type="button"
        className="iw-step nodrag nopan"
        data-stage={data.stepKey}
        data-status={data.status}
        aria-pressed={data.selected}
        onClick={() => data.select(data.stepKey)}
      >
        <span className="iw-step-top">
          <span className="iw-stage-icon" data-stage={data.stepKey}>
            <FlowGlyph name={data.stepKey} />
          </span>
          <span className="iw-step-number">{data.number}</span>
        </span>
        <strong>{stepLabel(data.stepKey)}</strong>
        <span className="iw-step-foot">
          <small className="iw-step-state">{data.status === "pending" ? "等待中" : label(data.status)}</small>
          {data.duration && <small className="iw-step-duration">{data.duration}</small>}
        </span>
      </button>
      {data.output && <Handle type="source" position={data.output} isConnectable={false} />}
    </>
  );
}
const NODE_TYPES = { issueStep: StepNode };
const GRAPH_FIT = { padding: { x: "10px", y: "13px" }, maxZoom: 1.35 };
function elapsedText(ms) {
  if (!Number.isFinite(ms) || ms < 0) return "";
  return ms < 1000 ? `${Math.round(ms)} 毫秒` : `${(ms / 1000).toFixed(1)} 秒`;
}
function duration(step) {
  if (!step?.started_at || !step.finished_at) return "";
  return elapsedText(step.elapsed_ms ?? Date.parse(step.finished_at) - Date.parse(step.started_at));
}

function WorkflowGraph({ steps, selected, select, following, resume }) {
  const box = useRef(null);
  const graph = useRef(null);
  const [columns, setColumns] = useState(3);
  const [zoom, setZoom] = useState(100);
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      if (!entry.contentRect.width) return;
      setColumns(entry.contentRect.width < 580 ? 2 : 3);
      graph.current?.fitView(GRAPH_FIT);
    });
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);
  // Keep the selected step in view as the run advances, without resetting the user's zoom.
  useEffect(() => {
    const instance = graph.current;
    if (!following || !instance?.viewportInitialized || !box.current) return;
    const bounds = instance.getNodesBounds([selected]);
    if (!bounds.width) return;
    const view = instance.getViewport();
    const left = bounds.x * view.zoom + view.x,
      top = bounds.y * view.zoom + view.y;
    if (
      left >= 0 &&
      top >= 0 &&
      left + bounds.width * view.zoom <= box.current.clientWidth &&
      top + bounds.height * view.zoom <= box.current.clientHeight
    )
      return;
    instance.setCenter(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2, { zoom: view.zoom });
  }, [selected, following]);
  const { nodes, edges } = useMemo(() => {
    const nodes = STAGE_KEYS.map((stepKey, i) => {
      const step = steps.find((item) => item.key === stepKey);
      const row = Math.floor(i / columns),
        slot = i % columns,
        reverse = row % 2 === 1;
      const input = !i ? null : !slot ? Position.Top : reverse ? Position.Right : Position.Left;
      const output =
        i === STAGE_KEYS.length - 1
          ? null
          : slot === columns - 1
            ? Position.Bottom
            : reverse
              ? Position.Left
              : Position.Right;
      return {
        id: stepKey,
        type: "issueStep",
        position: { x: (reverse ? columns - 1 - slot : slot) * (columns === 2 ? 165 : 209), y: row * 109 },
        data: {
          stepKey,
          number: String(i + 1).padStart(2, "0"),
          input,
          output,
          selected: selected === stepKey,
          select,
          status: step?.status || "pending",
          duration: duration(step),
        },
      };
    });
    const edges = nodes.slice(1).map((node, i) => {
      const begun = node.data.status !== "pending";
      return {
        id: `${nodes[i].id}-${node.id}`,
        source: nodes[i].id,
        target: node.id,
        type: "smoothstep",
        className: begun ? "iw-edge-started" : "iw-edge-pending",
        markerEnd: { type: MarkerType.ArrowClosed, color: begun ? "#47978f" : "#84979f" },
        animated: node.data.status === "running",
      };
    });
    return { nodes, edges };
  }, [columns, steps, selected, select]);
  return (
    <div className="iw-canvas-shell">
      <div ref={box} className="iw-flow" data-columns={columns} aria-label="执行工作流画布">
        <ReactFlow
          key={columns}
          nodes={nodes}
          edges={edges}
          nodeTypes={NODE_TYPES}
          onInit={(instance) => {
            graph.current = instance;
            setZoom(Math.round(instance.getZoom() * 100));
          }}
          onMove={(_, view) => setZoom(Math.round(view.zoom * 100))}
          fitView
          fitViewOptions={GRAPH_FIT}
          nodesDraggable={false}
          nodesConnectable={false}
          nodesFocusable={false}
          edgesFocusable={false}
          elementsSelectable={false}
          deleteKeyCode={null}
          zoomOnScroll={false}
          zoomOnDoubleClick={false}
          minZoom={0.4}
          maxZoom={2}
        >
          <Background gap={15} size={1.1} />
        </ReactFlow>
      </div>
      <div className="iw-canvas-tools">
        <button
          type="button"
          data-flow-follow=""
          aria-pressed={following}
          className="iw-follow-step"
          title={following ? "固定当前节点" : "恢复自动跟随当前步骤"}
          onClick={() => (following ? select(selected) : resume())}
        >
          <FlowGlyph name="follow" />
          {following ? "跟随当前步骤" : "恢复跟随"}
        </button>
        <div className="iw-viewport-tools" role="group" aria-label="工作流视图控制">
          <button
            type="button"
            aria-label="缩小"
            title="缩小"
            disabled={zoom <= 40}
            onClick={() => graph.current?.zoomOut()}
          >
            <FlowGlyph name="minus" />
          </button>
          <output aria-label="缩放比例">{zoom}%</output>
          <button
            type="button"
            aria-label="放大"
            title="放大"
            disabled={zoom >= 200}
            onClick={() => graph.current?.zoomIn()}
          >
            <FlowGlyph name="plus" />
          </button>
          <button
            type="button"
            aria-label="适应画布"
            title="适应画布"
            className="iw-fit-view"
            onClick={() => graph.current?.fitView(GRAPH_FIT)}
          >
            <FlowGlyph name="fit" />
          </button>
        </div>
      </div>
    </div>
  );
}

const FIELD_LABELS = {
  name: "工具名称",
  input: "调用输入",
  output: "调用输出",
  error: "错误",
  elapsed_ms: "耗时（毫秒）",
};
function Value({ value }) {
  if (value == null || value === "" || (typeof value === "object" && !Object.keys(value).length))
    return <span className="iw-muted">暂无记录</span>;
  if (Array.isArray(value))
    return (
      <ul className="iw-values">
        {value.map((v, i) => (
          <li key={i}>
            <Value value={v} />
          </li>
        ))}
      </ul>
    );
  if (typeof value === "object")
    return (
      <dl className="iw-values">
        {Object.entries(value).map(([k, v]) => (
          <div key={k}>
            <dt>{Object.hasOwn(FIELD_LABELS, k) ? FIELD_LABELS[k] : k}</dt>
            <dd>
              <Value value={v} />
            </dd>
          </div>
        ))}
      </dl>
    );
  return <span className="iw-pre">{String(value)}</span>;
}
const INSPECT_TABS = [
  { key: "overview", name: "概览" },
  { key: "io", name: "输入 / 输出" },
  { key: "calls", name: "调用记录" },
];

function StepDetail({ stepKey, step, revealOutput, pin }) {
  const [tab, setTab] = useState("overview");
  const panelId = useId();
  const waiting = !step || step.status === "pending";
  const calls = step?.tool_calls || [];
  const activeTool = calls.find((call) => call?.status === "running")?.name;
  const number = String(STAGE_KEYS.indexOf(stepKey) + 1).padStart(2, "0");
  const title = waiting ? "等待中" : label(step.status);
  function inspect(key) {
    setTab(key);
    pin();
  }
  function navigate(event, index) {
    const last = INSPECT_TABS.length - 1;
    const next = {
      ArrowLeft: (index + last) % INSPECT_TABS.length,
      ArrowRight: (index + 1) % INSPECT_TABS.length,
      Home: 0,
      End: last,
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    inspect(INSPECT_TABS[next].key);
    event.currentTarget.parentElement.children[next].focus();
  }
  return (
    <section className="iw-inspector" aria-label="节点详情">
      <header className="iw-inspector-head">
        <span className="iw-stage-icon" data-stage={stepKey}>
          <FlowGlyph name={stepKey} />
        </span>
        <div className="iw-inspector-heading">
          <small>步骤 {number}</small>
          <h4>{stepLabel(stepKey)}</h4>
        </div>
        <Badge status={step?.status || "pending"}>{title}</Badge>
      </header>
      <div className="iw-inspect-tabs" role="tablist" aria-label="节点检查器">
        {INSPECT_TABS.map(({ key, name }, index) => (
          <button
            type="button"
            key={key}
            role="tab"
            id={`${panelId}-tab-${key}`}
            aria-controls={`${panelId}-panel`}
            aria-selected={tab === key}
            tabIndex={tab === key ? 0 : -1}
            onClick={() => inspect(key)}
            onKeyDown={(e) => navigate(e, index)}
          >
            {name}
            {key === "calls" && <span className="iw-call-count">{calls.length}</span>}
          </button>
        ))}
      </div>
      <div
        className="iw-inspect-body"
        role="tabpanel"
        id={`${panelId}-panel`}
        aria-labelledby={`${panelId}-tab-${tab}`}
      >
        {tab === "overview" && (
          <>
            {waiting && <p className="iw-muted">本次执行尚未到达此步骤。</p>}
            {step?.error && (
              <p className="iw-error" role="alert">
                {step.error}
              </p>
            )}
            {step?.conclusion && <p className="iw-conclusion">{step.conclusion}</p>}
            {activeTool && (
              <p className="iw-conclusion">
                正在调用 <code>{activeTool}</code>
              </p>
            )}
            {revealOutput && (
              <button type="button" className="iw-text-link" onClick={revealOutput}>
                {stepKey === "draft" ? "阅读回复草稿" : "阅读分析报告"}
              </button>
            )}
            {!!step?.sources?.length && (
              <div className="iw-sources">
                <h5>来源与依据</h5>
                <Value value={step.sources} />
              </div>
            )}
            {step?.started_at && (
              <dl className="iw-step-times">
                <div>
                  <dt>开始时间</dt>
                  <dd>
                    <time dateTime={step.started_at}>{shortTime(step.started_at)}</time>
                  </dd>
                </div>
                {step.finished_at && (
                  <>
                    <div>
                      <dt>结束时间</dt>
                      <dd>
                        <time dateTime={step.finished_at}>{shortTime(step.finished_at)}</time>
                      </dd>
                    </div>
                    <div>
                      <dt>耗时</dt>
                      <dd>{duration(step)}</dd>
                    </div>
                  </>
                )}
              </dl>
            )}
          </>
        )}
        {tab === "io" && (
          <dl className="iw-fields iw-node-io">
            {[
              ["输入", step?.inputs],
              ["输出", step?.output],
            ].map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>
                  <Value value={value} />
                </dd>
              </div>
            ))}
          </dl>
        )}
        {tab === "calls" &&
          (calls.length ? (
            <ol className="iw-call-list">
              {calls.map((call, index) => {
                if (!call || typeof call !== "object")
                  return (
                    <li key={index}>
                      <Value value={call} />
                    </li>
                  );
                return (
                  <li key={call.id || index}>
                    <details className="iw-technical">
                      <summary>
                        <code>{call.name || "工具调用"}</code>
                        {call.status && <Badge status={call.status} />}
                        {Number.isFinite(call.elapsed_ms) && <small>{elapsedText(call.elapsed_ms)}</small>}
                      </summary>
                      <Value value={call} />
                    </details>
                  </li>
                );
              })}
            </ol>
          ) : (
            <p className="iw-muted">此节点暂无工具调用记录。</p>
          ))}
      </div>
    </section>
  );
}

const ACTIVITY_FILTERS = { all: "全部", tools: "工具调用", errors: "异常", human: "人工操作" };
const HUMAN_EVENTS = new Set(["start", "retry", "supplement", "submit_review", "approve", "legacy"]);

function eventTitle(event) {
  if (event.kind === "legacy") return `人工记录 · ${label(event.status)}`;
  if (event.kind === "supplement") return "已补充问题信息";
  if (event.kind === "approve") return "人工审核通过";
  if (event.kind === "submit_review") return "已提交人工审核";
  return event.message;
}

function activityRows(events, filter, stage) {
  const seenCalls = new Set();
  const seenSteps = new Set();
  const rows = [];
  for (const event of events) {
    if (stage && event.step !== stage) continue;
    const tool = event.kind.startsWith("tool_");
    if (filter === "tools" && !tool) continue;
    if (filter === "errors" && event.status !== "failed") continue;
    if (filter === "human" && !HUMAN_EVENTS.has(event.kind)) continue;
    if (tool && event.tool_call_id) {
      if (seenCalls.has(event.tool_call_id)) continue;
      seenCalls.add(event.tool_call_id);
    } else if (event.kind.startsWith("step_")) {
      const key = `${event.attempt}/${event.step}`;
      if (seenSteps.has(key)) continue;
      seenSteps.add(key);
    }
    rows.push(event);
  }
  return rows;
}

function Activity({ events, attempt, historical, connection }) {
  const [filter, setFilter] = useState("all");
  const [stage, setStage] = useState("");
  const [limit, setLimit] = useState(6);
  const [rawOpen, setRawOpen] = useState(false);
  const newest = useMemo(() => [...events].reverse(), [events]);
  const rows = useMemo(() => activityRows(newest, filter, stage), [newest, filter, stage]);
  const availableSteps = Object.keys(STAGES).filter((key) => events.some((event) => event.step === key));
  const activeStep = historical ? null : attempt?.steps.find((step) => step.status === "running");
  const activeCall = activeStep?.tool_calls.find((call) => call.status === "running");
  const streamLabel = historical
    ? "历史记录"
    : { live: "实时", reconnecting: "重连中", connecting: "连接中" }[connection];
  return (
    <section className="iw-card iw-activity" aria-label="实时活动">
      <header className="iw-section-head">
        <h3>处理动态</h3>
        <span className="iw-feed-state" data-live={!historical && connection === "live"}>
          {streamLabel}
        </span>
      </header>
      {activeCall && (
        <div className="iw-active-call" data-active-tool={activeCall.name} role="status">
          <span>{connection === "live" ? "正在调用" : "最近记录的调用"}</span>
          <strong>{activeCall.name}</strong>
          <small>
            {stepLabel(activeStep.key)} · 第 {attempt.attempt} 次执行
          </small>
        </div>
      )}
      <div className="iw-feed-controls">
        <div className="iw-feed-filters" role="group" aria-label="按活动类型筛选">
          {Object.entries(ACTIVITY_FILTERS).map(([key, name]) => (
            <button
              type="button"
              key={key}
              data-activity-filter={key}
              aria-pressed={filter === key}
              onClick={() => {
                setFilter(key);
                setLimit(6);
              }}
            >
              {name}
            </button>
          ))}
        </div>
        <select
          aria-label="按执行步骤筛选动态"
          value={stage}
          onChange={(e) => {
            setStage(e.target.value);
            setLimit(6);
          }}
        >
          <option value="">所有步骤</option>
          {availableSteps.map((key) => (
            <option value={key} key={key}>
              {stepLabel(key)}
            </option>
          ))}
        </select>
      </div>
      {rows.length ? (
        <ol className="iw-milestones" aria-label="最近处理动态">
          {rows.slice(0, limit).map((event, index) => {
            const tool = event.kind.startsWith("tool_");
            const title = tool
              ? event.tool_name || event.message
              : event.step
                ? stepLabel(event.step)
                : eventTitle(event);
            const showMessage = event.message && title !== event.message && !tool;
            const previous = rows[index - 1];
            const date = new Date(event.created_at);
            const sameGroup =
              previous &&
              previous.attempt === event.attempt &&
              new Date(previous.created_at).toDateString() === date.toDateString();
            const fullTime = shortTime(event.created_at);
            return (
              <li key={event.id} data-status={event.status} data-activity-event={event.id}>
                <time dateTime={event.created_at} title={fullTime}>
                  {sameGroup ? date.toLocaleTimeString("zh-CN", { hour12: false }) : fullTime}
                  {!sameGroup && event.attempt > 0 && ` · 第 ${event.attempt} 次`}
                </time>
                <div className="iw-feed-row-title">
                  <strong>{title}</strong>
                  {(tool || event.step) && <span className="iw-feed-status">{label(event.status)}</span>}
                </div>
                {tool && <small>{stepLabel(event.step)} · 工具调用</small>}
                {showMessage && <p>{event.message}</p>}
              </li>
            );
          })}
        </ol>
      ) : (
        <p className="iw-feed-empty">{events.length ? "当前筛选下暂无活动。" : "尚无执行记录。"}</p>
      )}
      {rows.length > limit && (
        <button className="iw-feed-more" type="button" onClick={() => setLimit((value) => value + 8)}>
          显示更早动态
        </button>
      )}
      {!!events.length && (
        <details className="iw-raw-events" onToggle={(e) => setRawOpen(e.currentTarget.open)}>
          <summary>原始事件（{events.length}）</summary>
          {rawOpen && (
            <ol aria-label="原始事件记录">
              {newest.map((event) => (
                <li key={event.id} data-status={event.status}>
                  <time dateTime={event.created_at}>
                    {shortTime(event.created_at)} · #{event.id}
                  </time>
                  <code>{event.kind}</code>
                  <strong>{event.message || eventTitle(event)}</strong>
                  <small>
                    {event.attempt > 0 && `第 ${event.attempt} 次 · `}
                    {event.step && `${stepLabel(event.step)} · `}
                    {label(event.status)}
                  </small>
                  {event.tool_call_id && <code className="iw-call-id">{event.tool_call_id}</code>}
                </li>
              ))}
            </ol>
          )}
        </details>
      )}
    </section>
  );
}

function Markdown({ text }) {
  const target = useRef(null);
  useEffect(() => {
    if (typeof text === "string" && target.current) {
      if (typeof window.renderMarkdown === "function") target.current.replaceChildren(window.renderMarkdown(text));
      else target.current.textContent = text;
    }
  }, [text]);
  return typeof text === "string" ? <div className="iw-markdown iw-pre" ref={target} /> : <Value value={text} />;
}

function DevicePassword({ issueId }) {
  const valueId = useId();
  const request = useRef(null);
  const [password, setPassword] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => () => request.current?.abort(), []);

  async function togglePassword() {
    if (password !== null) {
      setPassword(null);
      return;
    }
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    setError("");
    try {
      const payload = await readJson(`/api/issues/${issueId}/ssh-password`, {
        method: "POST",
        signal: controller.signal,
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      if (!controller.signal.aborted) {
        if (typeof payload.password !== "string") throw new Error("未收到设备密码。");
        setPassword(payload.password);
      }
    } catch (exception) {
      if (!controller.signal.aborted) setError(exception.message || "暂时无法读取设备密码。");
    } finally {
      request.current = null;
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  return (
    <>
      <div className="iw-device-password" aria-busy={loading}>
        <div>
          <strong>SSH 登录密码</strong>
          <span id={valueId}>
            {password === null ? <span className="iw-muted">已隐藏</span> : <code>{password}</code>}
          </span>
        </div>
        <button type="button" onClick={togglePassword} disabled={loading} aria-controls={valueId}>
          {loading ? "正在读取…" : password === null ? "显示密码" : "隐藏密码"}
        </button>
      </div>
      {error && <p className="iw-error" role="alert">{error}</p>}
    </>
  );
}

function DeviceDetails({ issue, readOnly }) {
  const { ssh, host, devices } = issue.diagnostics || {};
  const facts = [
    ["设备地址", ssh?.host],
    ["SSH 用户名", ssh?.username],
    ["SSH 端口", ssh?.port],
    ["主机名", host?.hostname],
    ["操作系统", host?.os],
    ["系统架构", host?.architecture],
    ["内核版本", host?.kernel],
  ].filter(([, value]) => (typeof value === "string" && value.trim()) || typeof value === "number");
  const cameras = [devices?.usb, devices?.ros2]
    .flatMap((items) => Array.isArray(items) ? items : [])
    .map((camera) => [
      camera?.name || camera?.camera_name || camera?.camera_model,
      camera?.connection,
      camera?.pid && `PID ${camera.pid}`,
      camera?.firmware_version && `固件 ${camera.firmware_version}`,
    ].filter(Boolean).join(" · "))
    .filter(Boolean);
  const canShowPassword = !readOnly && issue.ssh_password_available === true;
  if (!facts.length && !cameras.length && !canShowPassword) return null;

  return (
    <section className="iw-device-info" aria-label="设备信息">
      <h3>设备信息</h3>
      {facts.length > 0 && (
        <dl className="iw-device-facts">
          {facts.map(([name, value]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{name.startsWith("SSH") || name === "设备地址" ? <code>{value}</code> : value}</dd>
            </div>
          ))}
        </dl>
      )}
      {cameras.length > 0 && (
        <div className="iw-device-cameras">
          <strong>相机</strong>
          <ul>{cameras.map((camera, index) => <li key={index}>{camera}</li>)}</ul>
        </div>
      )}
      {canShowPassword && <DevicePassword key={issue.id} issueId={issue.id} />}
    </section>
  );
}

function Attachments({ issue, readOnly }) {
  const data = issue.diagnostics;
  if (!data || !issue.has_diagnostics) return null;
  const download = `/api/feedback/inbox/${issue.id}`;
  const { id, received_at, category, title, suggestion, diagnostics } = issue;
  return (
    <details className="iw-attachments">
      <summary>查看反馈附件</summary>
      {data.task && (
        <p>
          测试任务 <code>{data.task.run_id}</code> {data.task.status && ` · ${data.task.status}（采集时）`}
        </p>
      )}
      {data.ssh && (
        <p>
          SSH <code>{`ssh -p ${data.ssh.port} ${data.ssh.username}@${data.ssh.host}`}</code>
        </p>
      )}
      {data.log && (
        <details>
          <summary>预览 {data.log.filename || "上传日志"}</summary>
          <pre>{data.log.content}</pre>
        </details>
      )}
      {data.summary && (
        <details>
          <summary>预览 summary.md</summary>
          <Markdown text={data.summary.content} />
        </details>
      )}
      <details>
        <summary>预览反馈 JSON</summary>
        <pre>{JSON.stringify({ id, received_at, category, title, suggestion, diagnostics }, null, 2)}</pre>
      </details>
      {!readOnly && (
        <div className="iw-downloads">
          {data.summary && (
            <a href={download + "/summary.md"} download="summary.md">
              下载 summary.md
            </a>
          )}
          <a href={download + "/diagnostics"} download={`feedback-${issue.id}.json`}>
            下载反馈 JSON
          </a>
        </div>
      )}
    </details>
  );
}

function executionResult(attempt) {
  const analyzed = attempt?.steps.find((step) => step.key === "analyze")?.output;
  const draft = attempt?.steps.find((step) => step.key === "draft")?.output;
  return (
    attempt?.result || {
      report: analyzed?.report,
      missing_info: analyzed?.missing_info,
      reply_draft: draft?.reply_draft || draft,
    }
  );
}

function CurrentStatus({ issue, attempt, historical, actions, act, busy, actionError, actionNotice }) {
  const [editing, setEditing] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const [note, setNote] = useState("");
  const [reviewNote, setReviewNote] = useState("");
  const editor = useRef(null);
  const reviewHeading = useRef(null);
  const reviewTrigger = useRef(null);
  useEffect(() => {
    if (editing) editor.current?.focus();
  }, [editing]);
  useEffect(() => {
    if (reviewing) reviewHeading.current?.focus({ preventScroll: true });
  }, [reviewing]);

  const state = historical ? attempt.status : issue.status;
  const result = executionResult(attempt);
  const missing = state === "waiting" ? result.missing_info || [] : [];
  const failedStep = attempt?.steps.find((step) => step.status === "failed");
  const canApprove = !historical && state === "review" && actions.includes("approve");
  const canSupplement = !historical && actions.includes("supplement");
  const composing = editing && canSupplement;
  const buttons = historical ? [] : actions.filter((action) => action !== "approve");
  const secondary = canSupplement ? ["supplement", ...buttons.filter((a) => a !== "supplement")] : buttons;
  const canReadReview = state === "review" && (canApprove || result.report || result.reply_draft);
  const titles = {
    pending: issue.queued ? "已加入分析队列" : "等待开始分析",
    processing: issue.current_step ? `正在执行 · ${stepLabel(issue.current_step)}` : "正在处理问题",
    waiting: missing.length ? `需要补充 ${missing.length} 项信息` : "需要补充问题信息",
    failed: failedStep ? `执行失败 · ${stepLabel(failedStep.key)}` : "本次执行失败",
    review: "分析结果等待人工审核",
    completed: issue.events.some((e) => e.kind === "approve") ? "人工审核已通过" : "问题已完成",
  };
  async function submitNote(e) {
    e.preventDefault();
    if (!busy && note.trim() && (await act("supplement", note.trim()))) {
      setNote("");
      setEditing(false);
    }
  }
  function closeReview() {
    setReviewing(false);
    requestAnimationFrame(() => reviewTrigger.current?.focus());
  }
  return (
    <section
      className="iw-status-panel"
      data-status={state}
      aria-label={historical ? "历史执行状态" : "当前处理状态"}
    >
      <span className="iw-status-icon" aria-hidden="true" />
      <div className="iw-status-copy">
        <h3>{historical ? `第 ${attempt.attempt} 次执行 · 结束时${label(state)}` : titles[state]}</h3>
        {historical && attempt.finished_at && (
          <p className="iw-status-reason">结束于 {shortTime(attempt.finished_at)}</p>
        )}
        {!historical && state === "processing" && issue.attempt > 0 && (
          <p className="iw-status-reason">
            第 {issue.attempt} 次执行 · 已结束 {progressText(issue)} 步
          </p>
        )}
        {state === "review" && !historical && attempt && (
          <p className="iw-status-reason">第 {attempt.attempt} 次执行 · 回复草稿与分析建议</p>
        )}
        {missing.length > 0 && (
          <ul className="iw-missing-items">
            {missing.map((item, index) => (
              <li key={index}>
                <Value value={item} />
              </li>
            ))}
          </ul>
        )}
        {state === "failed" && attempt?.error && <p className="iw-status-reason">{attempt.error}</p>}
      </div>
      {(canReadReview || secondary.length > 0) && !composing && !reviewing && (
        <div className="iw-actions">
          {canReadReview && (
            <button
              type="button"
              ref={reviewTrigger}
              data-review-open=""
              className={canApprove ? "iw-primary" : ""}
              aria-expanded={reviewing}
              onClick={() => setReviewing(true)}
            >
              {canApprove ? "审核本轮结果" : "查看本轮结果"}
            </button>
          )}
          {secondary.map((action, index) => (
            <button
              type="button"
              key={action}
              data-issue-action={action}
              className={!canReadReview && index === 0 ? "iw-primary" : undefined}
              disabled={busy}
              onClick={() => (action === "supplement" ? setEditing(true) : act(action))}
            >
              {action === "supplement" ? "补充信息" : ACTIONS[action]}
            </button>
          ))}
        </div>
      )}
      {canReadReview && reviewing && (
        <section className="iw-review-pack" aria-label="本轮审核材料">
          <header>
            <h4 ref={reviewHeading} tabIndex={-1}>
              回复草稿
            </h4>
            <button type="button" className="iw-text-link" disabled={busy} onClick={closeReview}>
              收起
            </button>
          </header>
          {result.reply_draft ? (
            <div className="iw-review-document">
              <Markdown text={result.reply_draft} />
            </div>
          ) : (
            <p className="iw-muted">本轮未生成回复草稿。</p>
          )}
          <details className="iw-review-report">
            <summary>分析报告与建议</summary>
            {result.report ? (
              <div className="iw-review-document">
                <Markdown text={result.report} />
              </div>
            ) : (
              <p className="iw-muted">本轮未生成分析报告。</p>
            )}
          </details>
          {!!result.missing_info?.length && (
            <details className="iw-review-report">
              <summary>分析中待确认的资料（{result.missing_info.length}）</summary>
              <Value value={result.missing_info} />
            </details>
          )}
          {canApprove && (
            <div className="iw-review-decision">
              <details className="iw-review-comment">
                <summary>添加审核意见</summary>
                <label>
                  审核意见（选填）
                  <textarea
                    rows={2}
                    maxLength={4000}
                    disabled={busy}
                    value={reviewNote}
                    onChange={(event) => setReviewNote(event.target.value)}
                  />
                </label>
              </details>
              <div className="iw-review-confirm">
                <span>通过后，此问题将标记为已完成。</span>
                <button
                  type="button"
                  data-issue-action="approve"
                  className="iw-primary"
                  disabled={busy}
                  onClick={() => act("approve", reviewNote.trim())}
                >
                  确认审核通过
                </button>
              </div>
            </div>
          )}
        </section>
      )}
      {composing && (
        <form className="iw-supplement-form" onSubmit={submitNote}>
          <label>
            补充问题信息
            <textarea
              rows={3}
              maxLength={4000}
              value={note}
              ref={editor}
              disabled={busy}
              required
              onChange={(e) => setNote(e.target.value)}
              placeholder="填入补充说明、复现步骤或日志片段"
            />
          </label>
          <div className="iw-actions">
            <button
              type="submit"
              data-issue-action="supplement"
              className="iw-primary"
              disabled={busy || !note.trim()}
            >
              提交补充信息
            </button>
            <button type="button" disabled={busy} onClick={() => setEditing(false)}>
              取消
            </button>
          </div>
        </form>
      )}
      {!historical && actionError && (
        <p className="iw-error" role="alert">
          {actionError}
        </p>
      )}
      {!historical && actionNotice && (
        <p className="iw-action-notice" role="status">
          {actionNotice}
        </p>
      )}
    </section>
  );
}

function IssueDetail({ baseUrl, readOnly, onBack, visible }) {
  const [issue, setIssue] = useState(null);
  const [connection, setConnection] = useState("connecting");
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [actionNotice, setActionNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const submissionRef = useRef(null);
  const draftRef = useRef(null);
  const reportRef = useRef(null);
  const [submissionOpen, setSubmissionOpen] = useState(false);
  const [attemptChoice, setAttemptChoice] = useState("");
  const [nodeChoice, setNodeChoice] = useState("");
  const monitor = useRef(null);
  const write = useRef(null);
  useEffect(() => {
    if (!visible) return;
    setConnection("connecting");
    monitor.current = followIssue(baseUrl, { show: setIssue, connection: setConnection, error: setError });
    return () => {
      monitor.current.close();
      monitor.current = null;
    };
  }, [baseUrl, visible]);
  useEffect(() => () => write.current?.abort(), []);
  async function act(action, note = "") {
    if (write.current || !issue) return;
    const request = new AbortController();
    write.current = request;
    setBusy(true);
    setActionError("");
    setActionNotice("");
    try {
      const result = await readJson(`${baseUrl}/actions`, {
        method: "POST",
        signal: request.signal,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action,
          expected_revision: issue.revision,
          note,
        }),
      });
      if (!request.signal.aborted) {
        monitor.current?.accept(result);
        setAttemptChoice("");
        setNodeChoice("");
        const confirmations = {
          supplement: "补充信息已加入分析队列。",
          approve: "审核已通过。",
          submit_review: "已提交审核。",
          start: "已加入分析队列。",
          retry: "已加入重新执行队列。",
        };
        setActionNotice(confirmations[action]);
        return true;
      }
    } catch (e) {
      if (!request.signal.aborted) {
        setActionError(e.message);
        monitor.current?.refresh();
      }
    } finally {
      write.current = null;
      if (!request.signal.aborted) setBusy(false);
    }
  }
  const attempts = issue?.attempts || [];
  const queued = issue?.status === "pending" && issue.queued;
  const attempt =
    attempts.find((item) => String(item.attempt) === attemptChoice) || (queued ? null : attempts.at(-1));
  const steps = attempt?.steps || [];
  const finishedSteps = steps.filter((step) => step.status === "completed" || step.status === "skipped").length;
  const stepKey =
    nodeChoice ||
    steps.find((s) => s.status === "running" || s.status === "failed")?.key ||
    steps.filter((s) => s.status === "completed" || s.status === "skipped").at(-1)?.key ||
    "intake";
  const result = executionResult(attempt);
  const actions = (issue?.actions || []).filter(
    (a) => ACTIONS[a] && (!readOnly || (a === "supplement" && issue.status === "waiting")),
  );
  const historical = !!attempt && (queued || attempt !== attempts.at(-1));
  function scrollToResult(ref) {
    ref.current.focus({ preventScroll: true });
    ref.current.scrollIntoView({ block: "start" });
  }
  let revealOutput;
  if (stepKey === "analyze" && result.report) revealOutput = () => scrollToResult(reportRef);
  if (stepKey === "draft" && result.reply_draft) revealOutput = () => scrollToResult(draftRef);
  return (
    <section className="iw-detail">
      <div className="iw-nav">
        {onBack && (
          <button type="button" onClick={onBack}>
            ‹ 返回工作台
          </button>
        )}
        <span className="iw-connection" data-state={connection} role="status">
          {connection === "live"
            ? "事件流已连接"
            : connection === "reconnecting"
              ? "事件流重连中"
              : "正在连接事件流"}
        </span>
        <button type="button" onClick={() => monitor.current?.refresh()}>
          刷新
        </button>
      </div>
      {error && (
        <p className="iw-error" role="alert">
          {error}
        </p>
      )}
      {!issue && !error && <p className="iw-empty">正在读取 Issue…</p>}
      {issue && (
        <>
          <header className="iw-issue-heading">
            <div className="iw-issue-lead">
              <div className="iw-heading-meta">
                <span className="iw-issue-id">{issue.issue_id}</span>
                <Badge status={issue.status} />
                <small>{issue.category === "test_issue" ? "测试问题" : "工具优化"}</small>
              </div>
              <h2>{issue.title}</h2>
              <p className="iw-times">
                提交于 {shortTime(issue.received_at)} · 最近更新 {shortTime(issue.updated_at)}
              </p>
            </div>
            <button
              type="button"
              className="iw-source-link"
              onClick={() => {
                const details = submissionRef.current;
                details.open = true;
                details.querySelector("summary").focus({ preventScroll: true });
                details.scrollIntoView({ block: "start" });
              }}
            >
              查看原始反馈{issue.has_diagnostics && "与附件"}
            </button>
          </header>
          <CurrentStatus
            key={`${issue.id}/${issue.status}/${attempt?.attempt || 0}/${historical}`}
            issue={issue}
            attempt={attempt}
            historical={historical}
            actions={actions}
            act={act}
            busy={busy}
            actionError={actionError}
            actionNotice={actionNotice}
          />
          <div className="iw-columns">
            <section className="iw-card">
              <header className="iw-section-head">
                <div className="iw-flow-title">
                  <h3>执行工作流</h3>
                  <span className="iw-step-count">
                    {finishedSteps} / {STAGE_KEYS.length} 步骤已结束
                  </span>
                </div>
                {attempts.length > 0 && (
                  <label>
                    执行批次{" "}
                    <select
                      aria-label="执行批次"
                      value={attemptChoice}
                      onChange={(e) => {
                        setAttemptChoice(e.target.value);
                        setNodeChoice("");
                      }}
                    >
                      <option value="">
                        {queued ? "最新 · 等待执行" : `最新 · 第 ${attempts.at(-1).attempt} 次`}
                      </option>
                      {(queued ? attempts : attempts.slice(0, -1)).map((a) => (
                        <option key={a.attempt} value={a.attempt}>
                          第 {a.attempt} 次 · {label(a.status)}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
              </header>
              <WorkflowGraph
                steps={steps}
                selected={stepKey}
                select={setNodeChoice}
                following={!nodeChoice}
                resume={() => setNodeChoice("")}
              />
              <StepDetail
                key={`${attempt?.attempt || 0}/${stepKey}`}
                pin={() => setNodeChoice(stepKey)}
                stepKey={stepKey}
                step={steps.find((s) => s.key === stepKey)}
                revealOutput={revealOutput}
              />
            </section>
            <Activity
              key={`${issue.id}/${attemptChoice}`}
              attempt={attempt}
              historical={historical}
              connection={connection}
              events={historical ? issue.events.filter((e) => e.attempt === attempt.attempt) : issue.events}
            />
          </div>
          <section className="iw-card iw-results" ref={reportRef} tabIndex={-1}>
            <h3>分析报告{historical && ` · 第 ${attempt.attempt} 次执行`}</h3>
            {result?.report ? (
              <Markdown text={result.report} />
            ) : (
              <p className="iw-muted">本次执行尚未生成报告。</p>
            )}
            {!!result?.evidence?.length && (
              <details>
                <summary>分析依据</summary>
                <Value value={result.evidence} />
              </details>
            )}
            {!!result?.missing_info?.length && (historical || issue.status !== "waiting") && (
              <div className="iw-missing">
                <h4>待补充信息</h4>
                <Value value={result.missing_info} />
              </div>
            )}
          </section>
          <section className="iw-card iw-results" ref={draftRef} tabIndex={-1}>
            <h3>回复草稿{historical && ` · 第 ${attempt.attempt} 次执行`}</h3>
            {result?.reply_draft ? (
              <Markdown text={result.reply_draft} />
            ) : (
              <p className="iw-muted">本次执行尚未生成回复草稿。</p>
            )}
          </section>
          <details
            className="iw-submission"
            ref={submissionRef}
            onToggle={(e) => {
              if (e.target === e.currentTarget) setSubmissionOpen(e.currentTarget.open);
            }}
          >
            <summary>原始反馈{issue.has_diagnostics && "与附件"}</summary>
            <p className="iw-pre">{issue.suggestion}</p>
            {submissionOpen && (
              <>
                <DeviceDetails issue={issue} readOnly={readOnly} />
                <Attachments issue={issue} readOnly={readOnly} />
              </>
            )}
          </details>
          {!!issue.supplements?.length && (
            <details className="iw-submission">
              <summary>已补充的信息（{issue.supplements.length}）</summary>
              {issue.supplements.map((s, i) => (
                <p className="iw-pre" key={i}>
                  <time>{shortTime(s.created_at)}</time> {s.note}
                </p>
              ))}
            </details>
          )}
        </>
      )}
    </section>
  );
}

function Workspace({ issueId = null, baseUrl, readOnly = false }) {
  const [selected, setSelected] = useState(issueId);
  const container = useRef(null);
  const openedCard = useRef(null);
  const visible = useVisible();
  function openIssue(id) {
    openedCard.current = container.current.querySelector(`[data-issue-id="${id}"]`);
    setSelected(id);
  }
  useEffect(() => {
    if (!openedCard.current) return;
    if (selected) {
      const back = container.current.querySelector(".iw-nav button");
      back?.focus({ preventScroll: true });
      back?.scrollIntoView({ block: "nearest" });
    } else {
      openedCard.current.focus({ preventScroll: true });
      openedCard.current.scrollIntoView({ block: "nearest" });
      openedCard.current = null;
    }
  }, [selected]);
  return (
    <div className="issue-workspace" ref={container}>
      {!issueId && (
        <div hidden={!!selected}>
          <IssueList visible={visible && !selected} onSelect={openIssue} />
        </div>
      )}
      {selected && (
        <IssueDetail
          key={selected}
          baseUrl={baseUrl || `/api/issues/${selected}`}
          readOnly={readOnly}
          visible={visible}
          onBack={issueId ? null : () => setSelected(null)}
        />
      )}
    </div>
  );
}
export function mountIssueWorkspace(container, options = {}) {
  const root = createRoot(container);
  root.render(<Workspace {...options} />);
  return () => root.unmount();
}
