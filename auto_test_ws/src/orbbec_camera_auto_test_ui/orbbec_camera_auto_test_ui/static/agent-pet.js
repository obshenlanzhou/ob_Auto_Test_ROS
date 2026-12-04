const AGENT_PET_MOTIONS = {
  idle: { row: 0, frames: 6, duration: 1100 },
  "run-right": { row: 1, frames: 8, duration: 800 },
  "run-left": { row: 2, frames: 8, duration: 800 },
  waving: { row: 3, frames: 4, duration: 700 },
  jumping: { row: 4, frames: 5, duration: 750 },
  failed: { row: 5, frames: 8, duration: 1220 },
  waiting: { row: 6, frames: 6, duration: 1100 },
  running: { row: 7, frames: 6, duration: 820 },
  review: { row: 8, frames: 6, duration: 1100 },
};
const AGENT_PET_POSITION_KEY = "orbbec-pet-position";

function mountAgentPet({ storageKey = AGENT_PET_POSITION_KEY, dock } = {}) {
  const widget = document.getElementById("agentWidget");
  const trigger = document.getElementById("openAgent");
  const panel = document.getElementById("agentPanel");
  const sprite = document.getElementById("agentPetSprite");
  const avatar = document.getElementById("agentAvatar");
  const actions = document.getElementById("agentPetActions");
  const actionsButton = document.getElementById("showAgentPetActions");
  const gap = 10;
  let enabled = false;
  let position;
  let drag;
  let suppressClick = false;
  let actionsOpener;
  let preview;
  let previewTimer;
  let waiting = false;
  let activeRunId = "";

  const clamp = (value, minimum, maximum) => Math.max(minimum, Math.min(value, maximum));

  function renderMotion(restart = false) {
    if (!enabled) return;
    const motion = (drag?.moved && drag.motion) || preview || (waiting ? "waiting" : activeRunId ? "running" : "idle");
    const iterations = preview && !drag?.moved ? "1" : "infinite";
    if (!restart && sprite.dataset.motion === motion && sprite.style.getPropertyValue("--pet-iterations") === iterations) return;
    const { row, frames, duration } = AGENT_PET_MOTIONS[motion];
    sprite.dataset.motion = motion;
    sprite.style.setProperty("--pet-row", row);
    sprite.style.setProperty("--pet-frames", frames);
    sprite.style.setProperty("--pet-duration", duration + "ms");
    sprite.style.setProperty("--pet-iterations", iterations);
    sprite.style.animationName = "none";
    void sprite.offsetWidth;
    sprite.style.removeProperty("animation-name");
  }

  function playOnce(motion) {
    clearTimeout(previewTimer);
    preview = motion;
    renderMotion(true);
    previewTimer = setTimeout(() => {
      preview = null;
      renderMotion();
    }, AGENT_PET_MOTIONS[motion].duration);
  }

  function positionOverlay(overlay, anchor) {
    if (overlay.hidden) return;
    const viewportWidth = document.documentElement.clientWidth;
    const viewportHeight = window.innerHeight;
    const above = Math.max(0, anchor.top - 2 * gap);
    const below = Math.max(0, viewportHeight - anchor.bottom - 2 * gap);
    const leftRoom = anchor.left - 2 * gap;
    const rightRoom = viewportWidth - anchor.right - 2 * gap;
    const verticalRoom = Math.max(above, below);
    const sideRoom = Math.floor(Math.max(leftRoom, rightRoom));
    const narrowChat = overlay === panel && verticalRoom < 200 && sideRoom >= 236;
    overlay.style.maxWidth = narrowChat ? sideRoom + "px" : "";
    overlay.style.maxHeight = "";
    const width = overlay.offsetWidth;
    const height = overlay.offsetHeight;
    let left = clamp(anchor.right - width, gap, viewportWidth - width - gap);
    let top;
    let tail;
    if (height > verticalRoom && width <= sideRoom) {
      const showRight = rightRoom >= leftRoom;
      left = showRight ? anchor.right + gap : anchor.left - width - gap;
      top = clamp(anchor.bottom - height, gap, viewportHeight - height - gap);
      tail = showRight ? "left" : "right";
    } else {
      const showAbove = height <= above || above >= below;
      const room = showAbove ? above : below;
      if (height > room) overlay.style.maxHeight = room + "px";
      top = showAbove ? anchor.top - overlay.offsetHeight - gap : anchor.bottom + gap;
      tail = showAbove ? "bottom" : "top";
    }
    top = Math.max(gap, top);
    overlay.style.left = left + "px";
    overlay.style.top = top + "px";
    if (overlay === panel) {
      const vertical = tail === "left" || tail === "right";
      const offset = vertical ? (anchor.top + anchor.bottom) / 2 - top : (anchor.left + anchor.right) / 2 - left;
      const extent = vertical ? overlay.offsetHeight : width;
      overlay.dataset.tail = tail;
      overlay.style.setProperty("--chat-tail-offset", clamp(offset, 24, extent - 24) + "px");
    }
  }

  function positionOverlays() {
    const anchor = trigger.getBoundingClientRect();
    if (panel) {
      if (widget.classList.contains("is-chat-fullscreen")) {
        for (const property of ["left", "top", "maxWidth", "maxHeight"]) panel.style[property] = "";
      } else {
        positionOverlay(panel, anchor);
      }
    }
    positionDock(anchor);
    const menuAnchor = actionsOpener === actionsButton && (!panel || !panel.hidden)
      ? actionsButton.getBoundingClientRect() : anchor;
    positionOverlay(actions, menuAnchor);
  }

  function positionDock(anchor) {
    if (dock?.parentElement === widget) positionOverlay(dock, anchor);
  }

  function movePet({ left, top }) {
    left = clamp(left, gap, document.documentElement.clientWidth - trigger.offsetWidth - gap);
    top = clamp(top, gap, window.innerHeight - trigger.offsetHeight - gap);
    widget.classList.add("is-pet-positioned");
    widget.style.left = left + "px";
    widget.style.top = top + "px";
    positionOverlays();
    return { left, top };
  }

  function refreshLayout() {
    if (position && !widget.classList.contains("is-chat-fullscreen")) movePet(position);
    else positionOverlays();
  }

  function closeActions(restoreFocus = true) {
    if (actions.hidden) return false;
    actions.hidden = true;
    actionsButton.setAttribute("aria-expanded", "false");
    if (restoreFocus) actionsOpener?.focus({ preventScroll: true });
    return true;
  }

  function openActions(opener) {
    if (!enabled) return;
    actionsOpener = opener;
    actions.hidden = false;
    actionsButton.setAttribute("aria-expanded", "true");
    positionOverlays();
    actions.querySelector("button").focus({ preventScroll: true });
  }

  trigger.addEventListener("pointerdown", (event) => {
    if (!enabled || !event.isPrimary || event.button !== 0) return;
    suppressClick = false;
    const { left, top } = trigger.getBoundingClientRect();
    drag = { id: event.pointerId, x: event.clientX, y: event.clientY, lastX: event.clientX, left, top, moved: false };
    trigger.setPointerCapture(event.pointerId);
  });
  trigger.addEventListener("pointermove", (event) => {
    if (drag?.id !== event.pointerId) return;
    const dx = event.clientX - drag.x;
    const dy = event.clientY - drag.y;
    if (!drag.moved && Math.hypot(dx, dy) < 5) return;
    if (!drag.moved) {
      drag.moved = true;
      widget.classList.add("is-dragging");
      closeActions(false);
    }
    if (Math.abs(event.clientX - drag.lastX) > 1) {
      drag.motion = event.clientX < drag.lastX ? "run-left" : "run-right";
      drag.lastX = event.clientX;
    }
    drag.motion ||= "running";
    renderMotion();
    position = movePet({ left: drag.left + dx, top: drag.top + dy });
  });

  function finishDrag(event) {
    if (drag?.id !== event.pointerId) return;
    const moved = drag.moved;
    drag = null;
    widget.classList.remove("is-dragging");
    if (!moved) return;
    suppressClick = true;
    try {
      localStorage.setItem(storageKey, JSON.stringify(position));
    } catch (_) {}
    renderMotion();
  }
  for (const event of ["pointerup", "pointercancel", "lostpointercapture"]) {
    trigger.addEventListener(event, finishDrag);
  }

  trigger.addEventListener("pointerenter", (event) => {
    if (enabled && event.pointerType === "mouse" && !drag && !waiting && !activeRunId && !preview) playOnce("waving");
  });
  trigger.addEventListener("contextmenu", (event) => {
    if (!enabled) return;
    event.preventDefault();
    openActions(trigger);
  });
  actionsButton.addEventListener("click", () => {
    if (!closeActions()) openActions(actionsButton);
  });
  actions.addEventListener("click", (event) => {
    const motion = event.target.closest("[data-pet-action]")?.dataset.petAction;
    if (!motion) return;
    playOnce(motion);
    closeActions();
  });
  document.addEventListener("pointerdown", (event) => {
    if (!actions.contains(event.target) && !actionsButton.contains(event.target)) closeActions(false);
  });
  widget.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && closeActions()) {
      event.preventDefault();
    }
  }, { capture: true });
  window.addEventListener("resize", refreshLayout);
  if (dock) new ResizeObserver(() => positionDock(trigger.getBoundingClientRect())).observe(dock);

  return {
    configure(available) {
      enabled = Boolean(available);
      trigger.hidden = false;
      widget.classList.toggle("has-pet", enabled);
      avatar.hidden = enabled;
      sprite.hidden = !enabled;
      actionsButton.hidden = !enabled;
      if (!enabled) {
        if (avatar.dataset.src) avatar.src = avatar.dataset.src;
        closeActions(false);
        return;
      }
      try {
        const saved = JSON.parse(localStorage.getItem(storageKey));
        if (Number.isFinite(saved?.left) && Number.isFinite(saved?.top)) position = movePet(saved);
      } catch (_) {}
      positionOverlays();
      renderMotion();
    },
    positionOverlays: refreshLayout,
    closeActions,
    acceptClick(event) {
      if (!suppressClick || !event.detail) return true;
      suppressClick = false;
      return false;
    },
    setReplyState(status) {
      waiting = status === "waiting";
      if (!enabled) return;
      if (waiting) {
        clearTimeout(previewTimer);
        preview = null;
        renderMotion();
      } else {
        playOnce(status);
      }
    },
    updateRun({ run_id: runId, status }) {
      const previousRunId = activeRunId;
      activeRunId = ["starting", "running", "stopping"].includes(status) ? runId || "" : "";
      if (!enabled) return;
      if (previousRunId && previousRunId === runId && !activeRunId && status === "passed") playOnce("jumping");
      else if (previousRunId && previousRunId === runId && !activeRunId && status === "failed") playOnce("failed");
      else renderMotion();
    },
  };
}
