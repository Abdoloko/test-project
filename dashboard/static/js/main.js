/**
 * main.js — SmartAttend Dashboard
 * Shared JS: animated counters, flash auto-dismiss, row stagger
 */

"use strict";

/* ── Animated number counter ───────────────────────────────────── */
function animateCounter(el, targetVal, duration = 600) {
  if (!el) return;
  const start   = parseInt(el.textContent) || 0;
  const delta   = targetVal - start;
  const startTs = performance.now();

  function step(ts) {
    const elapsed  = ts - startTs;
    const progress = Math.min(elapsed / duration, 1);
    const eased    = 1 - Math.pow(1 - progress, 3); // ease-out cubic
    el.textContent = Math.round(start + delta * eased);
    if (progress < 1) requestAnimationFrame(step);
  }
  requestAnimationFrame(step);
}

/* ── Auto-dismiss flash messages ───────────────────────────────── */
function initFlashMessages() {
  document.querySelectorAll(".flash-msg").forEach(el => {
    setTimeout(() => {
      el.style.transition = "opacity 0.5s ease, transform 0.5s ease";
      el.style.opacity    = "0";
      el.style.transform  = "translateY(-4px)";
      setTimeout(() => el.remove(), 500);
    }, 4000);
  });
}

/* ── Stagger fade-in for table rows ────────────────────────────── */
function staggerRows() {
  document.querySelectorAll(".data-table tbody tr").forEach((row, i) => {
    row.style.opacity        = "0";
    row.style.transform      = "translateY(6px)";
    row.style.transition     = `opacity 0.25s ease ${i * 30}ms, transform 0.25s ease ${i * 30}ms`;
    requestAnimationFrame(() => {
      row.style.opacity   = "1";
      row.style.transform = "translateY(0)";
    });
  });
}

/* ── Animate KPI counters on page load ─────────────────────────── */
function initCounters() {
  ["val-present", "val-late", "val-absent", "val-total", "val-alerts", "val-alerts2"].forEach(id => {
    const el = document.getElementById(id);
    if (el) {
      const val     = parseInt(el.textContent) || 0;
      el.textContent = "0";
      animateCounter(el, val, 800);
    }
  });
}

/* ── HTML escape helper ─────────────────────────────────────────── */
function escHtml(s) {
  return String(s || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/* ── Init ───────────────────────────────────────────────────────── */
document.addEventListener("DOMContentLoaded", () => {
  initFlashMessages();
  staggerRows();
  initCounters();
});
