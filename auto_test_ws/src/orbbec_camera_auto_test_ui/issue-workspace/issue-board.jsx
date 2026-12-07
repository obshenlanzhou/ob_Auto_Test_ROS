import React from "react";
import { BOARD_CARD_LIMIT, progressText, STAGES, STATUS } from "./workflow.js";

const LANES = [
  { id: "pending", title: "待处理", statuses: ["pending"] },
  { id: "processing", title: "分析中", statuses: ["processing"] },
  { id: "attention", title: "需要人工跟进", statuses: ["review", "waiting", "failed"] },
  { id: "completed", title: "已完成", statuses: ["completed"] },
];
const STAGE_KEYS = Object.keys(STAGES);
const cardDate = new Intl.DateTimeFormat("zh-CN", {
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

export function IssueProgress({ issue }) {
  const finished = issue.queued ? 0 : issue.completed_steps;
  return (
    <span className="iw-meter-row" aria-label={`已结束 ${finished} 个步骤，共 ${STAGE_KEYS.length} 个`}>
      <span className="iw-meter" aria-hidden="true">
        {STAGE_KEYS.map((key, idx) => (
          <i
            key={key}
            data-done={idx < finished || undefined}
            data-running={issue.current_step === key || undefined}
          />
        ))}
      </span>
      <small>{progressText(issue)}</small>
    </span>
  );
}

function IssueCard({ issue, onSelect }) {
  const updated = new Date(issue.updated_at);
  const summary = {
    pending: issue.queued ? "已进入分析队列" : "等待开始分析",
    processing: STAGES[issue.current_step] || "正在分析问题",
    review: "查看本次分析与回复草稿",
    waiting: "查看需要补充的资料",
    failed: "查看失败步骤与异常",
    completed: issue.attempt ? "查看处理结果" : "查看处理记录",
  }[issue.status];
  return (
    <button
      type="button"
      className="iw-issue-card"
      data-status={issue.status}
      data-issue-id={issue.id}
      onClick={() => onSelect(issue.id)}
    >
      <span className="iw-card-meta">
        <span className="iw-issue-id">{issue.issue_id}</span>
        <span>{issue.category === "test_issue" ? "测试问题" : "工具优化"}</span>
      </span>
      <strong className="iw-card-subject">{issue.title}</strong>
      <span className="iw-card-state">
        <span className="iw-badge" data-status={issue.status}>
          {STATUS[issue.status]}
        </span>
        <span>{summary}</span>
      </span>
      <span className="iw-card-footer">
        <IssueProgress issue={issue} />
        <time dateTime={issue.updated_at} title={issue.updated_at}>
          {Number.isNaN(updated.getTime()) ? "—" : cardDate.format(updated)}
        </time>
      </span>
    </button>
  );
}

export function IssueBoard({ page, counts, filter, onSelect, openList }) {
  const lanes = LANES.filter((lane) => !filter || lane.statuses.includes(filter));
  return (
    <div className="iw-board" data-filtered={!!filter || undefined}>
      {lanes.map((lane) => {
        const statuses = filter ? [filter] : lane.statuses;
        const total = counts ? statuses.reduce((sum, key) => sum + counts[key], 0) : null;
        const cards = (page?.entries || [])
          .filter((issue) => statuses.includes(issue.status))
          .slice(0, BOARD_CARD_LIMIT);
        const more = page
          ? statuses.filter((key) => counts[key] > cards.filter((card) => card.status === key).length)
          : [];
        return (
          <section key={lane.id} className="iw-lane" data-issue-lane={lane.id} aria-label={lane.title}>
            <header className="iw-lane-head">
              <span className="iw-lane-icon" aria-hidden="true" />
              <h3>{filter ? STATUS[filter] : lane.title}</h3>
              <span className="iw-lane-count">{total ?? "—"}</span>
            </header>
            <div className="iw-lane-content">
              {cards.map((issue) => (
                <IssueCard key={issue.id} issue={issue} onSelect={onSelect} />
              ))}
              {!page ? (
                <p className="iw-lane-empty" aria-label="正在读取问题">
                  载入中…
                </p>
              ) : (
                !cards.length && <p className="iw-lane-empty">暂无问题</p>
              )}
            </div>
            {more.length > 0 && (
              <div className="iw-lane-more">
                {more.map((key) => (
                  <button key={key} type="button" onClick={() => openList(key)}>
                    查看{STATUS[key]}全部 {counts[key]} 条 <span aria-hidden="true">→</span>
                  </button>
                ))}
              </div>
            )}
          </section>
        );
      })}
    </div>
  );
}
