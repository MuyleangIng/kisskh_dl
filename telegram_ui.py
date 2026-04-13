#!/usr/bin/env python3
"""Local web UI for browsing and downloading Telegram media."""

import argparse
import asyncio
import threading
import uuid
from pathlib import Path
from typing import Callable, Optional

from flask import Flask, jsonify, render_template_string, request

import telegram_downloader as tg


app = Flask(__name__)
PENDING_LOGINS = {}
JOBS: dict[str, dict] = {}
JOB_LOCK = threading.Lock()
MAX_JOB_LOG_LINES = 2000

INDEX_HTML = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Telegram Media Desk</title>
  <style>
    :root {
      --bg: #f4efe6;
      --paper: rgba(255, 252, 247, 0.86);
      --ink: #1e2d2f;
      --muted: #5c6d6f;
      --line: rgba(30, 45, 47, 0.12);
      --accent: #c65f31;
      --accent-dark: #97431d;
      --accent-soft: rgba(198, 95, 49, 0.12);
      --sage: #2f6b66;
      --shadow: 0 24px 60px rgba(31, 39, 39, 0.12);
      --radius: 24px;
    }

    * {
      box-sizing: border-box;
    }

    body {
      margin: 0;
      color: var(--ink);
      font-family: "Avenir Next", "Segoe UI", sans-serif;
      background:
        radial-gradient(circle at top left, rgba(198, 95, 49, 0.16), transparent 34%),
        radial-gradient(circle at top right, rgba(47, 107, 102, 0.18), transparent 28%),
        linear-gradient(180deg, #f7f3ec 0%, #efe7db 100%);
      min-height: 100vh;
    }

    .shell {
      width: min(1240px, calc(100% - 32px));
      margin: 28px auto 40px;
    }

    .hero {
      background: linear-gradient(135deg, rgba(255,255,255,0.74), rgba(255,255,255,0.36));
      backdrop-filter: blur(14px);
      border: 1px solid rgba(255,255,255,0.6);
      border-radius: 34px;
      box-shadow: var(--shadow);
      padding: 32px;
      position: relative;
      overflow: hidden;
    }

    .hero::after {
      content: "";
      position: absolute;
      inset: auto -120px -120px auto;
      width: 260px;
      height: 260px;
      border-radius: 999px;
      background: rgba(198, 95, 49, 0.1);
      filter: blur(4px);
    }

    h1, h2 {
      margin: 0;
      font-family: "Iowan Old Style", "Palatino Linotype", Georgia, serif;
      letter-spacing: -0.03em;
    }

    h1 {
      font-size: clamp(2rem, 4vw, 3.7rem);
      line-height: 0.96;
      max-width: 12ch;
    }

    .hero p {
      margin: 14px 0 0;
      max-width: 60ch;
      color: var(--muted);
      font-size: 1rem;
      line-height: 1.6;
    }

    .grid {
      display: grid;
      grid-template-columns: repeat(12, minmax(0, 1fr));
      gap: 20px;
      margin-top: 22px;
    }

    .card {
      grid-column: span 12;
      background: var(--paper);
      backdrop-filter: blur(12px);
      border: 1px solid rgba(255,255,255,0.72);
      border-radius: var(--radius);
      box-shadow: var(--shadow);
      padding: 24px;
    }

    .card h2 {
      font-size: 1.5rem;
      margin-bottom: 6px;
    }

    .card .eyebrow {
      color: var(--muted);
      font-size: 0.94rem;
      margin-bottom: 18px;
    }

    .field-grid {
      display: grid;
      grid-template-columns: repeat(12, minmax(0, 1fr));
      gap: 14px;
    }

    .field {
      grid-column: span 12;
    }

    .field.half {
      grid-column: span 6;
    }

    .field.third {
      grid-column: span 4;
    }

    label {
      display: block;
      font-size: 0.86rem;
      font-weight: 700;
      color: var(--muted);
      margin-bottom: 7px;
      letter-spacing: 0.03em;
      text-transform: uppercase;
    }

    input, select, textarea {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 16px;
      padding: 14px 15px;
      font: inherit;
      color: var(--ink);
      background: rgba(255,255,255,0.85);
      outline: none;
      transition: border-color 120ms ease, box-shadow 120ms ease, transform 120ms ease;
    }

    textarea {
      min-height: 112px;
      resize: vertical;
    }

    input:focus, select:focus, textarea:focus {
      border-color: rgba(198, 95, 49, 0.55);
      box-shadow: 0 0 0 4px rgba(198, 95, 49, 0.12);
      transform: translateY(-1px);
    }

    .actions {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      margin-top: 18px;
    }

    button {
      appearance: none;
      border: 0;
      border-radius: 999px;
      padding: 13px 18px;
      font: inherit;
      font-weight: 700;
      cursor: pointer;
      transition: transform 120ms ease, opacity 120ms ease, box-shadow 120ms ease;
    }

    button:hover {
      transform: translateY(-1px);
    }

    button:disabled {
      opacity: 0.55;
      cursor: wait;
      transform: none;
    }

    .primary {
      color: white;
      background: linear-gradient(135deg, var(--accent), var(--accent-dark));
      box-shadow: 0 12px 28px rgba(198, 95, 49, 0.24);
    }

    .secondary {
      color: var(--ink);
      background: rgba(255,255,255,0.84);
      border: 1px solid var(--line);
    }

    .status-bar {
      margin-top: 16px;
      border-radius: 18px;
      padding: 14px 16px;
      background: rgba(47, 107, 102, 0.1);
      color: var(--sage);
      font-weight: 600;
      min-height: 52px;
    }

    .status-bar.error {
      background: rgba(198, 95, 49, 0.12);
      color: var(--accent-dark);
    }

    .results-meta {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-top: 18px;
    }

    .pill {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 8px 12px;
      border-radius: 999px;
      background: var(--accent-soft);
      color: var(--accent-dark);
      font-weight: 700;
    }

    .summary-grid {
      display: grid;
      grid-template-columns: repeat(12, minmax(0, 1fr));
      gap: 12px;
      margin-top: 16px;
    }

    .summary-card {
      grid-column: span 4;
      border-radius: 18px;
      padding: 14px 16px;
      background: rgba(255,255,255,0.82);
      border: 1px solid var(--line);
    }

    .summary-card .label {
      color: var(--muted);
      font-size: 0.76rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
    }

    .summary-card .value {
      margin-top: 6px;
      font-size: 1.55rem;
      font-weight: 800;
    }

    .ranking-list {
      margin-top: 14px;
      border-radius: 18px;
      background: rgba(255,255,255,0.82);
      border: 1px solid var(--line);
      overflow: hidden;
    }

    .ranking-row {
      display: grid;
      grid-template-columns: 68px 1fr auto;
      gap: 12px;
      padding: 12px 14px;
      border-bottom: 1px solid var(--line);
      align-items: center;
    }

    .ranking-row:last-child {
      border-bottom: 0;
    }

    .rank-no {
      color: var(--accent-dark);
      font-weight: 800;
      font-size: 0.84rem;
      text-transform: uppercase;
      letter-spacing: 0.06em;
    }

    .rank-month {
      font-weight: 700;
    }

    .rank-meta {
      color: var(--muted);
      font-size: 0.88rem;
    }

    .rank-count {
      font-weight: 800;
      color: var(--sage);
    }

    .table-shell {
      margin-top: 16px;
      overflow: auto;
      border-radius: 20px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.84);
      max-height: 560px;
    }

    table {
      width: 100%;
      border-collapse: collapse;
    }

    th, td {
      padding: 14px 12px;
      border-bottom: 1px solid var(--line);
      vertical-align: top;
      text-align: left;
      font-size: 0.95rem;
    }

    th {
      color: var(--muted);
      font-size: 0.78rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      background: rgba(244, 239, 230, 0.82);
      position: sticky;
      top: 0;
      z-index: 1;
    }

    tr:last-child td {
      border-bottom: 0;
    }

    .kind-badge {
      display: inline-block;
      border-radius: 999px;
      padding: 6px 10px;
      font-size: 0.75rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      background: rgba(47, 107, 102, 0.12);
      color: var(--sage);
    }

    .kind-badge.photo {
      background: rgba(198, 95, 49, 0.12);
      color: var(--accent-dark);
    }

    .muted {
      color: var(--muted);
    }

    pre {
      margin: 16px 0 0;
      padding: 16px;
      background: #182125;
      color: #f7f2e8;
      border-radius: 18px;
      overflow: auto;
      font: 0.88rem/1.55 "SFMono-Regular", Menlo, monospace;
      min-height: 110px;
      max-height: 240px;
    }

    .range-grid {
      display: grid;
      grid-template-columns: repeat(12, minmax(0, 1fr));
      gap: 12px;
      margin-top: 16px;
    }

    .range-card {
      grid-column: span 6;
      border-radius: 18px;
      padding: 14px 16px;
      background: rgba(255,255,255,0.82);
      border: 1px solid var(--line);
    }

    .range-card h3 {
      margin: 0 0 10px;
      font-size: 1rem;
      font-family: "Avenir Next", "Segoe UI", sans-serif;
    }

    .stack {
      display: flex;
      flex-direction: column;
      gap: 10px;
    }

    .range-note {
      margin: 0;
      color: var(--muted);
      font-size: 0.9rem;
      line-height: 1.5;
    }

    /* Simple flat layout override */
    :root {
      --bg: #ffffff;
      --paper: #ffffff;
      --ink: #111111;
      --muted: #555555;
      --line: #d9d9d9;
      --accent: #111111;
      --accent-dark: #111111;
      --accent-soft: #f2f2f2;
      --sage: #111111;
      --shadow: none;
      --radius: 0px;
    }

    body {
      background: #ffffff;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }

    .hero {
      background: transparent;
      border: 0;
      border-radius: 0;
      box-shadow: none;
      padding: 0 0 8px;
    }

    .hero::after {
      display: none;
    }

    h1, h2 {
      font-family: inherit;
      letter-spacing: 0;
    }

    h1 {
      font-size: 2rem;
      line-height: 1.2;
      max-width: none;
    }

    .hero p {
      margin-top: 8px;
      max-width: none;
      font-size: 0.98rem;
    }

    .grid {
      grid-template-columns: 1fr;
      gap: 16px;
    }

    .card {
      background: #ffffff;
      border: 1px solid var(--line);
      border-radius: 0;
      box-shadow: none;
      backdrop-filter: none;
      padding: 20px;
    }

    input, select, textarea,
    button,
    .status-bar,
    .pill,
    .summary-card,
    .ranking-list,
    .range-card,
    .table-shell,
    .kind-badge,
    pre {
      border-radius: 0 !important;
      box-shadow: none !important;
      backdrop-filter: none !important;
    }

    input, select, textarea {
      background: #ffffff;
      padding: 10px 12px;
    }

    input:focus, select:focus, textarea:focus {
      border-color: #999999;
      box-shadow: none;
      transform: none;
    }

    button {
      padding: 10px 14px;
    }

    button:hover {
      transform: none;
    }

    .primary {
      background: #111111;
      color: #ffffff;
    }

    .secondary {
      background: #ffffff;
      color: #111111;
      border: 1px solid var(--line);
    }

    .status-bar,
    .summary-card,
    .ranking-list,
    .range-card,
    .table-shell {
      background: #f7f7f7;
      border: 1px solid var(--line);
    }

    .summary-card .value,
    .rank-count {
      color: #111111;
    }

    .ranking-row {
      background: #ffffff;
    }

    .pill,
    .kind-badge,
    .kind-badge.photo {
      background: #f2f2f2;
      color: #111111;
      border: 1px solid var(--line);
    }

    th {
      background: #f7f7f7;
    }

    pre {
      background: #f7f7f7;
      color: #111111;
      border: 1px solid var(--line);
    }

    @media (min-width: 900px) {
      .card.login-card {
        grid-column: span 12;
      }

      .card.browser-card {
        grid-column: span 12;
      }
    }

    @media (max-width: 720px) {
      .field.half, .field.third {
        grid-column: span 12;
      }

      .shell {
        width: min(100% - 20px, 1240px);
      }

      .summary-card {
        grid-column: span 12;
      }

      .range-card {
        grid-column: span 12;
      }

      th:nth-child(6), td:nth-child(6),
      th:nth-child(7), td:nth-child(7) {
        display: none;
      }
    }
  </style>
</head>
<body>
  <div class="shell">
    <section class="hero">
      <h1>Telegram Media Desk</h1>
      <p>Log in with your Telegram account, scan a channel or group, review every photo and video message, then download selected media or the whole visible list to any folder on your computer.</p>
    </section>

    <div class="grid">
      <section class="card login-card">
        <h2>Session</h2>
        <div class="eyebrow">Save API credentials once, then sign in with your Telegram phone number.</div>
        <div class="field-grid">
          <div class="field">
            <label for="apiId">API ID</label>
            <input id="apiId" value="{{ saved_api_id }}" placeholder="31491929">
          </div>
          <div class="field">
            <label for="apiHash">API Hash</label>
            <input id="apiHash" type="password" placeholder="Paste your Telegram app hash">
          </div>
          <div class="field">
            <label for="phone">Phone Number</label>
            <input id="phone" placeholder="+85512345678">
          </div>
          <div class="field half">
            <label for="code">Login Code</label>
            <input id="code" placeholder="Telegram code">
          </div>
          <div class="field half">
            <label for="password">2FA Password</label>
            <input id="password" type="password" placeholder="Only if enabled">
          </div>
          <div class="field">
            <label for="sessionPath">Session Path</label>
            <input id="sessionPath" value="{{ default_session }}">
          </div>
        </div>
        <div class="actions">
          <button class="primary" id="saveCredsBtn">Save Credentials</button>
          <button class="secondary" id="sendCodeBtn">Send Login Code</button>
          <button class="secondary" id="verifyBtn">Verify Login</button>
        </div>
        <div class="status-bar" id="authStatus">Checking session status...</div>
      </section>

      <section class="card browser-card">
        <h2>Browse Media</h2>
        <div class="eyebrow">Scan a public channel, private group you can access, or a chat username. Refresh the list any time to catch new uploads.</div>
        <div class="field-grid">
          <div class="field">
            <label for="chat">Channel or Group</label>
            <input id="chat" placeholder="@channel_name or https://t.me/channel_name">
          </div>
          <div class="field">
            <label for="outputDir">Download Folder</label>
            <input id="outputDir" value="{{ default_output }}">
          </div>
          <div class="field third">
            <label for="mediaFilter">Media Filter</label>
            <select id="mediaFilter">
              <option value="all">All media</option>
              <option value="video">Videos only</option>
              <option value="photo">Photos only</option>
            </select>
          </div>
          <div class="field third">
            <label for="scanLimit">Scan Limit</label>
            <input id="scanLimit" type="number" min="0" value="0">
          </div>
          <div class="field third">
            <label for="since">From Date</label>
            <input id="since" type="text" placeholder="2026-01-01">
          </div>
          <div class="field third">
            <label for="until">To Date</label>
            <input id="until" type="text" placeholder="2026-01-10">
          </div>
        </div>
        <div class="actions">
          <button class="primary" id="scanBtn">Refresh Media List</button>
          <button class="secondary" id="selectRangeBtn">Select From-To</button>
          <button class="secondary" id="downloadRangeBtn">Download From-To</button>
          <button class="secondary" id="downloadSelectedBtn">Download Selected</button>
          <button class="secondary" id="downloadAllBtn">Download All Listed</button>
        </div>
        <div class="status-bar" id="scanStatus">Nothing scanned yet.</div>

        <div class="results-meta">
          <div class="pill" id="resultsCount">0 items</div>
          <label class="muted"><input id="selectAll" type="checkbox"> Select visible items</label>
        </div>

        <div class="status-bar" id="scanHint">Example: From 2026-01-01 to 2026-01-10. Scan Limit = 0 scans the whole chat. Live scan and download logs also mirror into the browser console.</div>

        <div class="range-grid">
          <div class="range-card">
            <h3>Download From-To</h3>
            <p class="range-note">Uses the current visible list order below. Item 1 is the first row in the table.</p>
            <div class="field-grid">
              <div class="field half">
                <label for="rangeStart">From Item</label>
                <input id="rangeStart" type="number" min="1" placeholder="1">
              </div>
              <div class="field half">
                <label for="rangeEnd">To Item</label>
                <input id="rangeEnd" type="number" min="1" placeholder="100">
              </div>
            </div>
          </div>

          <div class="range-card">
            <h3>Slow Download Pace</h3>
            <div class="field-grid">
              <div class="field third">
                <label for="delaySeconds">Delay Each</label>
                <input id="delaySeconds" type="number" min="0" step="0.1" value="0.8">
              </div>
              <div class="field third">
                <label for="pauseEvery">Pause Every</label>
                <input id="pauseEvery" type="number" min="0" step="1" value="20">
              </div>
              <div class="field third">
                <label for="pauseSeconds">Pause Time</label>
                <input id="pauseSeconds" type="number" min="0" step="0.5" value="6">
              </div>
            </div>
          </div>
        </div>

        <div class="summary-grid">
          <div class="summary-card">
            <div class="label">Total Media</div>
            <div class="value" id="totalCount">0</div>
          </div>
          <div class="summary-card">
            <div class="label">Photos</div>
            <div class="value" id="photoCount">0</div>
          </div>
          <div class="summary-card">
            <div class="label">Videos</div>
            <div class="value" id="videoCount">0</div>
          </div>
        </div>

        <div class="ranking-list" id="monthRanking">
          <div class="ranking-row">
            <div class="rank-no">Rank</div>
            <div class="rank-month muted">Month ranking will appear after a scan.</div>
            <div class="rank-count">0</div>
          </div>
        </div>

        <div class="table-shell">
          <table>
            <thead>
              <tr>
                <th>No.</th>
                <th></th>
                <th>Type</th>
                <th>Message</th>
                <th>Date</th>
                <th>Name</th>
                <th>Caption</th>
              </tr>
            </thead>
            <tbody id="resultsBody">
              <tr>
                <td colspan="7" class="muted">Scan a chat to list photo and video messages here.</td>
              </tr>
            </tbody>
          </table>
        </div>

        <pre id="scanLog">Live scan log will appear here.</pre>
        <pre id="downloadLog">Live download log will appear here.</pre>
      </section>
    </div>
  </div>

  <script>
    let scanItems = [];
    let activeScanJobId = "";
    let activeDownloadJobId = "";
    const browserConsoleOffsets = {};

    function payloadBase() {
      return {
        api_id: document.getElementById("apiId").value.trim(),
        api_hash: document.getElementById("apiHash").value.trim(),
        session_path: document.getElementById("sessionPath").value.trim(),
      };
    }

    function setStatus(elementId, message, isError = false) {
      const el = document.getElementById(elementId);
      el.textContent = message;
      el.classList.toggle("error", isError);
    }

    async function postJson(url, payload) {
      const response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await response.json();
      if (!response.ok || !data.ok) {
        throw new Error(data.error || "Request failed");
      }
      return data;
    }

    async function getJson(url) {
      const response = await fetch(url);
      const data = await response.json();
      if (!response.ok || !data.ok) {
        throw new Error(data.error || "Request failed");
      }
      return data;
    }

    function sleep(ms) {
      return new Promise((resolve) => window.setTimeout(resolve, ms));
    }

    function flushJobLogsToBrowserConsole(job) {
      const lines = job.log || [];
      const previousCount = browserConsoleOffsets[job.job_id] || 0;
      for (const line of lines.slice(previousCount)) {
        console.log(`[${job.kind} ${job.job_id.slice(0, 8)}] ${line}`);
      }
      browserConsoleOffsets[job.job_id] = lines.length;
    }

    async function watchJob(jobId, slot, { onProgress, onComplete, onError }) {
      if (slot === "scan") {
        activeScanJobId = jobId;
      } else {
        activeDownloadJobId = jobId;
      }

      try {
        while (true) {
          const isActive = slot === "scan" ? activeScanJobId === jobId : activeDownloadJobId === jobId;
          if (!isActive) {
            return;
          }

          let job;
          try {
            job = await getJson(`/api/jobs/${jobId}`);
          } catch (error) {
            onError({ error: error.message, log: [error.message] });
            break;
          }

          flushJobLogsToBrowserConsole(job);
          onProgress(job);

          if (job.status === "completed") {
            onComplete(job);
            break;
          }

          if (job.status === "error") {
            onError(job);
            break;
          }

          await sleep(900);
        }
      } finally {
        if (slot === "scan" && activeScanJobId === jobId) {
          activeScanJobId = "";
        }
        if (slot === "download" && activeDownloadJobId === jobId) {
          activeDownloadJobId = "";
        }
      }
    }

    function escapeHtml(value) {
      return String(value || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
    }

    function renderResults(items) {
      scanItems = items || [];
      const body = document.getElementById("resultsBody");
      const count = document.getElementById("resultsCount");
      const selectAll = document.getElementById("selectAll");
      selectAll.checked = false;
      count.textContent = `${scanItems.length} item${scanItems.length === 1 ? "" : "s"}`;
      if (scanItems.length) {
        if (!document.getElementById("rangeStart").value) {
          document.getElementById("rangeStart").value = "1";
        }
        document.getElementById("rangeEnd").value = String(scanItems.length);
      } else {
        document.getElementById("rangeStart").value = "";
        document.getElementById("rangeEnd").value = "";
      }

      if (!scanItems.length) {
        body.innerHTML = '<tr><td colspan="7" class="muted">No matching media found for this scan.</td></tr>';
        return;
      }

      body.innerHTML = "";
      for (const [index, item] of scanItems.entries()) {
        const row = document.createElement("tr");
        const caption = item.caption || "";
        const shortCaption = caption.length > 100 ? `${caption.slice(0, 100)}...` : caption;
        row.innerHTML = `
          <td class="muted">${index + 1}</td>
          <td><input type="checkbox" class="message-check" value="${item.message_id}"></td>
          <td><span class="kind-badge ${item.media_kind === "photo" ? "photo" : ""}">${item.media_kind}</span></td>
          <td>#${item.message_id}</td>
          <td>${escapeHtml(item.date || "")}</td>
          <td><div>${escapeHtml(item.file_name)}</div><div class="muted">${escapeHtml(item.target_path)}</div></td>
          <td>${shortCaption ? escapeHtml(shortCaption) : '<span class="muted">No caption</span>'}</td>
        `;
        body.appendChild(row);
      }
    }

    function renderScanLog(lines) {
      const log = document.getElementById("scanLog");
      log.textContent = (lines && lines.length) ? lines.join("\\n") : "Live scan log will appear here.";
    }

    function renderDownloadLog(lines) {
      const log = document.getElementById("downloadLog");
      log.textContent = (lines && lines.length) ? lines.join("\\n") : "Live download log will appear here.";
    }

    function renderSummary(summary) {
      const safeSummary = summary || {};
      document.getElementById("totalCount").textContent = safeSummary.total_items || 0;
      document.getElementById("photoCount").textContent = safeSummary.photo_count || 0;
      document.getElementById("videoCount").textContent = safeSummary.video_count || 0;

      const ranking = document.getElementById("monthRanking");
      const rows = safeSummary.month_ranking || [];
      if (!rows.length) {
        ranking.innerHTML = `
          <div class="ranking-row">
            <div class="rank-no">Rank</div>
            <div class="rank-month muted">No monthly ranking yet.</div>
            <div class="rank-count">0</div>
          </div>
        `;
        return;
      }

      ranking.innerHTML = rows.map((row, index) => `
        <div class="ranking-row">
          <div class="rank-no">#${index + 1}</div>
          <div>
            <div class="rank-month">${escapeHtml(row.month)}</div>
            <div class="rank-meta">${row.photo_count} photos • ${row.video_count} videos</div>
          </div>
          <div class="rank-count">${row.count}</div>
        </div>
      `).join("");
    }

    function selectedMessageIds() {
      return Array.from(document.querySelectorAll(".message-check:checked")).map((input) => Number(input.value));
    }

    function rangeBounds() {
      const total = scanItems.length;
      const startRaw = Number(document.getElementById("rangeStart").value || 1);
      const endRaw = Number(document.getElementById("rangeEnd").value || total);
      const start = Math.max(1, Math.min(startRaw || 1, total || 1));
      const end = Math.max(start, Math.min(endRaw || total || start, total || start));
      return { start, end, total };
    }

    function syncRangeInputs() {
      const bounds = rangeBounds();
      document.getElementById("rangeStart").value = String(bounds.start);
      document.getElementById("rangeEnd").value = String(bounds.end);
      return bounds;
    }

    function messageIdsFromRange() {
      if (!scanItems.length) {
        return [];
      }
      const { start, end } = syncRangeInputs();
      return scanItems.slice(start - 1, end).map((item) => item.message_id);
    }

    function selectRangeInTable() {
      const ids = new Set(messageIdsFromRange());
      if (!ids.size) {
        setStatus("scanStatus", "Scan a chat first before selecting a range.", true);
        return;
      }

      document.querySelectorAll(".message-check").forEach((input) => {
        input.checked = ids.has(Number(input.value));
      });
      const { start, end } = syncRangeInputs();
      setStatus("scanStatus", `Selected visible items ${start}-${end}.`);
    }

    function rememberForm() {
      localStorage.setItem("tg_ui_chat", document.getElementById("chat").value);
      localStorage.setItem("tg_ui_output", document.getElementById("outputDir").value);
      localStorage.setItem("tg_ui_phone", document.getElementById("phone").value);
      localStorage.setItem("tg_ui_since", document.getElementById("since").value);
      localStorage.setItem("tg_ui_until", document.getElementById("until").value);
      localStorage.setItem("tg_ui_scan_limit", document.getElementById("scanLimit").value);
      localStorage.setItem("tg_ui_range_start", document.getElementById("rangeStart").value);
      localStorage.setItem("tg_ui_range_end", document.getElementById("rangeEnd").value);
      localStorage.setItem("tg_ui_delay_seconds", document.getElementById("delaySeconds").value);
      localStorage.setItem("tg_ui_pause_every", document.getElementById("pauseEvery").value);
      localStorage.setItem("tg_ui_pause_seconds", document.getElementById("pauseSeconds").value);
    }

    function restoreForm() {
      document.getElementById("chat").value = localStorage.getItem("tg_ui_chat") || "";
      document.getElementById("outputDir").value = localStorage.getItem("tg_ui_output") || document.getElementById("outputDir").value;
      document.getElementById("phone").value = localStorage.getItem("tg_ui_phone") || "";
      document.getElementById("since").value = localStorage.getItem("tg_ui_since") || "";
      document.getElementById("until").value = localStorage.getItem("tg_ui_until") || "";
      document.getElementById("scanLimit").value = localStorage.getItem("tg_ui_scan_limit") || document.getElementById("scanLimit").value;
      document.getElementById("rangeStart").value = localStorage.getItem("tg_ui_range_start") || "";
      document.getElementById("rangeEnd").value = localStorage.getItem("tg_ui_range_end") || "";
      document.getElementById("delaySeconds").value = localStorage.getItem("tg_ui_delay_seconds") || document.getElementById("delaySeconds").value;
      document.getElementById("pauseEvery").value = localStorage.getItem("tg_ui_pause_every") || document.getElementById("pauseEvery").value;
      document.getElementById("pauseSeconds").value = localStorage.getItem("tg_ui_pause_seconds") || document.getElementById("pauseSeconds").value;
    }

    async function refreshSessionStatus() {
      try {
        const data = await getJson("/api/session/status");
        if (data.authorized) {
          setStatus("authStatus", "Telegram session is logged in and ready.");
        } else if (data.has_saved_credentials) {
          setStatus("authStatus", "API credentials are saved. Finish Telegram login with your phone and code.");
        } else {
          setStatus("authStatus", "No saved Telegram credentials yet.");
        }
      } catch (error) {
        setStatus("authStatus", error.message, true);
      }
    }

    async function saveCredentials() {
      setStatus("authStatus", "Saving credentials...");
      try {
        const data = await postJson("/api/save-credentials", payloadBase());
        setStatus("authStatus", data.message);
        await refreshSessionStatus();
      } catch (error) {
        setStatus("authStatus", error.message, true);
      }
    }

    async function sendCode() {
      rememberForm();
      setStatus("authStatus", "Requesting Telegram login code...");
      try {
        const data = await postJson("/api/login/send-code", {
          ...payloadBase(),
          phone: document.getElementById("phone").value.trim(),
        });
        setStatus("authStatus", data.message);
      } catch (error) {
        setStatus("authStatus", error.message, true);
      }
    }

    async function verifyLogin() {
      rememberForm();
      setStatus("authStatus", "Verifying login...");
      try {
        const data = await postJson("/api/login/verify", {
          ...payloadBase(),
          phone: document.getElementById("phone").value.trim(),
          code: document.getElementById("code").value.trim(),
          password: document.getElementById("password").value,
        });
        setStatus("authStatus", data.message);
        document.getElementById("code").value = "";
        document.getElementById("password").value = "";
        await refreshSessionStatus();
      } catch (error) {
        setStatus("authStatus", error.message, true);
      }
    }

    async function scanChat() {
      rememberForm();
      setStatus("scanStatus", "Scanning Telegram chat with live log...");
      renderScanLog(["Starting scan job..."]);
      renderDownloadLog([]);
      try {
        const data = await postJson("/api/scan/start", {
          ...payloadBase(),
          chat: document.getElementById("chat").value.trim(),
          output_dir: document.getElementById("outputDir").value.trim(),
          media: document.getElementById("mediaFilter").value,
          scan_limit: Number(document.getElementById("scanLimit").value || 0),
          since: document.getElementById("since").value || "",
          until: document.getElementById("until").value || "",
        });
        await watchJob(data.job_id, "scan", {
          onProgress: (job) => {
            renderScanLog(job.log || []);
            setStatus("scanStatus", "Scanning Telegram chat with live log...");
          },
          onComplete: (job) => {
            const result = job.result || {};
            renderResults(result.items);
            renderSummary(result.summary);
            renderScanLog(job.log || result.scan_log || []);
            const scanned = Number(result.scanned || 0);
            const matched = Number(result.matched || 0);
            const chatName = result.chat_name || "the chat";
            setStatus(
              "scanStatus",
              `Scanned ${scanned} messages. Found ${matched} matching media items in ${chatName}.`,
            );
          },
          onError: (job) => {
            renderResults([]);
            renderSummary(null);
            renderScanLog(job.log && job.log.length ? job.log : [job.error || "Scan failed."]);
            setStatus("scanStatus", job.error || "Scan failed.", true);
          },
        });
      } catch (error) {
        renderResults([]);
        renderSummary(null);
        renderScanLog([error.message]);
        setStatus("scanStatus", error.message, true);
      }
    }

    async function downloadMessages(ids, statusMessage = "") {
      if (!ids.length) {
        setStatus("scanStatus", "Select at least one media item first.", true);
        return;
      }

      rememberForm();
      setStatus(
        "scanStatus",
        statusMessage || `Downloading ${ids.length} item${ids.length === 1 ? "" : "s"}...`,
      );
      renderDownloadLog(["Starting download job..."]);

      try {
        const data = await postJson("/api/download/start", {
          ...payloadBase(),
          chat: document.getElementById("chat").value.trim(),
          output_dir: document.getElementById("outputDir").value.trim(),
          media: document.getElementById("mediaFilter").value,
          overwrite: false,
          message_ids: ids,
          delay_seconds: Number(document.getElementById("delaySeconds").value || 0),
          pause_every: Number(document.getElementById("pauseEvery").value || 0),
          pause_seconds: Number(document.getElementById("pauseSeconds").value || 0),
        });
        await watchJob(data.job_id, "download", {
          onProgress: (job) => {
            renderDownloadLog(job.log || []);
            setStatus(
              "scanStatus",
              statusMessage || `Downloading ${ids.length} item${ids.length === 1 ? "" : "s"} with live log...`,
            );
          },
          onComplete: (job) => {
            const result = job.result || {};
            const lines = job.log && job.log.length
              ? job.log
              : (result.results || []).map((item) => `${item.status.toUpperCase()}  #${item.message_id}  ${item.path}`);
            renderDownloadLog(lines);
            const handled = Number(result.handled || 0);
            const chatName = result.chat_name || "the chat";
            setStatus(
              "scanStatus",
              `Handled ${handled} download item${handled === 1 ? "" : "s"} for ${chatName}.`,
            );
          },
          onError: (job) => {
            renderDownloadLog(job.log && job.log.length ? job.log : [job.error || "Download failed."]);
            setStatus("scanStatus", job.error || "Download failed.", true);
          },
        });
      } catch (error) {
        renderDownloadLog([error.message]);
        setStatus("scanStatus", error.message, true);
      }
    }

    document.getElementById("saveCredsBtn").addEventListener("click", saveCredentials);
    document.getElementById("sendCodeBtn").addEventListener("click", sendCode);
    document.getElementById("verifyBtn").addEventListener("click", verifyLogin);
    document.getElementById("scanBtn").addEventListener("click", scanChat);
    document.getElementById("selectRangeBtn").addEventListener("click", selectRangeInTable);
    document.getElementById("downloadRangeBtn").addEventListener("click", () => {
      const ids = messageIdsFromRange();
      if (!ids.length) {
        downloadMessages(ids);
        return;
      }
      const { start, end } = syncRangeInputs();
      downloadMessages(ids, `Downloading visible items ${start}-${end}...`);
    });
    document.getElementById("downloadSelectedBtn").addEventListener("click", () => downloadMessages(selectedMessageIds()));
    document.getElementById("downloadAllBtn").addEventListener("click", () => downloadMessages(scanItems.map((item) => item.message_id)));
    document.getElementById("selectAll").addEventListener("change", (event) => {
      const checked = event.target.checked;
      document.querySelectorAll(".message-check").forEach((input) => {
        input.checked = checked;
      });
    });

    restoreForm();
    refreshSessionStatus();
  </script>
</body>
</html>
"""


def json_error(message: str, status_code: int = 400):
    return jsonify({"ok": False, "error": message}), status_code


def payload() -> dict:
    return request.get_json(silent=True) or {}


def session_path_from(data: dict) -> str:
    return str(Path(data.get("session_path") or tg.DEFAULT_SESSION_PATH).expanduser())


def save_credentials_from(data: dict) -> None:
    api_id = str(data.get("api_id", "")).strip()
    api_hash = str(data.get("api_hash", "")).strip()
    if api_id and api_hash:
        tg.save_api_credentials(api_id, api_hash, session_path_from(data))


def create_job(kind: str) -> str:
    job_id = uuid.uuid4().hex
    with JOB_LOCK:
        JOBS[job_id] = {
            "kind": kind,
            "status": "pending",
            "log": [],
            "result": None,
            "error": "",
        }
    return job_id


def append_job_log(job_id: str, line: str) -> None:
    with JOB_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return
        job["log"].append(line)
        if len(job["log"]) > MAX_JOB_LOG_LINES:
            job["log"] = job["log"][-MAX_JOB_LOG_LINES:]


def finish_job(
    job_id: str,
    *,
    status: str,
    result: Optional[dict] = None,
    error: str = "",
) -> None:
    with JOB_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return
        job["status"] = status
        job["result"] = result
        job["error"] = error


def start_job(kind: str, runner: Callable[[Callable[[str], None]], dict]) -> str:
    job_id = create_job(kind)

    def worker() -> None:
        finish_job(job_id, status="running")
        try:
            result = runner(lambda line: append_job_log(job_id, line))
        except Exception as exc:
            append_job_log(job_id, f"ERROR: {exc}")
            finish_job(job_id, status="error", error=str(exc))
            return
        finish_job(job_id, status="completed", result=result)

    threading.Thread(target=worker, daemon=True).start()
    return job_id


def get_job_snapshot(job_id: str) -> Optional[dict]:
    with JOB_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return None
        return {
            "job_id": job_id,
            "kind": job["kind"],
            "status": job["status"],
            "log": list(job["log"]),
            "result": job["result"],
            "error": job["error"],
        }


@app.get("/")
def index():
    saved_api_id, _ = tg.load_saved_api_credentials(tg.DEFAULT_SESSION_PATH)
    default_output = str((Path.home() / "Downloads" / "telegram_media").expanduser())
    return render_template_string(
        INDEX_HTML,
        saved_api_id=saved_api_id,
        default_output=default_output,
        default_session=str(tg.DEFAULT_SESSION_PATH),
    )


@app.get("/api/session/status")
def session_status():
    try:
        saved_api_id, saved_api_hash = tg.load_saved_api_credentials(tg.DEFAULT_SESSION_PATH)
        has_saved_credentials = bool(saved_api_id and saved_api_hash)
        authorized = False
        if has_saved_credentials:
            authorized = asyncio.run(
                tg.is_session_authorized(session_path=tg.DEFAULT_SESSION_PATH)
            )
        return jsonify(
            {
                "ok": True,
                "has_saved_credentials": has_saved_credentials,
                "authorized": authorized,
            }
        )
    except Exception as exc:
        return json_error(str(exc), 500)


@app.post("/api/save-credentials")
def save_credentials():
    try:
        data = payload()
        save_credentials_from(data)
        return jsonify({"ok": True, "message": "Telegram API credentials saved."})
    except Exception as exc:
        return json_error(str(exc))


@app.post("/api/login/send-code")
def login_send_code():
    try:
        data = payload()
        save_credentials_from(data)
        phone = str(data.get("phone", "")).strip()
        if not phone:
            return json_error("Phone number is required.")

        result = asyncio.run(
            tg.send_login_code(
                phone,
                session_path=session_path_from(data),
                api_id=data.get("api_id"),
                api_hash=data.get("api_hash"),
            )
        )
        if result["status"] == "authorized":
            return jsonify({"ok": True, "message": "Telegram session is already logged in."})

        PENDING_LOGINS[session_path_from(data)] = {
            "phone": phone,
            "phone_code_hash": result["phone_code_hash"],
        }
        return jsonify({"ok": True, "message": f"Login code sent to {phone}."})
    except Exception as exc:
        return json_error(str(exc))


@app.post("/api/login/verify")
def login_verify():
    try:
        data = payload()
        save_credentials_from(data)
        session_path = session_path_from(data)
        pending = PENDING_LOGINS.get(session_path, {})
        phone = str(data.get("phone") or pending.get("phone", "")).strip()
        code = str(data.get("code", "")).strip() or None
        password = str(data.get("password", "")).strip() or None

        if not phone:
            return json_error("Phone number is required.")
        if not code and not password:
            return json_error("Provide the Telegram login code or your 2FA password.")

        result = asyncio.run(
            tg.complete_login(
                phone,
                code=code,
                password=password,
                phone_code_hash=pending.get("phone_code_hash"),
                session_path=session_path,
                api_id=data.get("api_id"),
                api_hash=data.get("api_hash"),
            )
        )

        if result["status"] == "password_required":
            return jsonify(
                {
                    "ok": True,
                    "message": "Telegram asked for your 2FA password. Enter it and click Verify Login again.",
                }
            )

        PENDING_LOGINS.pop(session_path, None)
        return jsonify({"ok": True, "message": "Telegram session is now logged in."})
    except Exception as exc:
        return json_error(str(exc))


@app.get("/api/jobs/<job_id>")
def get_job(job_id: str):
    snapshot = get_job_snapshot(job_id)
    if snapshot is None:
        return json_error("Job not found.", 404)
    return jsonify({"ok": True, **snapshot})


@app.post("/api/scan/start")
def start_scan_job():
    try:
        data = payload()
        save_credentials_from(data)
        chat = str(data.get("chat", "")).strip()
        if not chat:
            return json_error("Channel or group is required.")

        since = tg.parse_since(data.get("since") or None)
        until = tg.parse_until(data.get("until") or None)
        tg.validate_date_window(since, until)

        job_id = start_job(
            "scan",
            lambda log: asyncio.run(
                tg.scan_chat_media(
                    chat,
                    output_dir=data.get("output_dir") or tg.DEFAULT_OUTPUT_DIR,
                    session_path=session_path_from(data),
                    api_id=data.get("api_id"),
                    api_hash=data.get("api_hash"),
                    media=data.get("media") or "all",
                    scan_limit=int(data.get("scan_limit") or 0),
                    since=since,
                    until=until,
                    reverse=False,
                    log=log,
                )
            ),
        )
        return jsonify({"ok": True, "job_id": job_id})
    except Exception as exc:
        return json_error(str(exc))


@app.post("/api/scan")
def scan_chat():
    try:
        data = payload()
        save_credentials_from(data)
        chat = str(data.get("chat", "")).strip()
        if not chat:
            return json_error("Channel or group is required.")

        result = asyncio.run(
            tg.scan_chat_media(
                chat,
                output_dir=data.get("output_dir") or tg.DEFAULT_OUTPUT_DIR,
                session_path=session_path_from(data),
                api_id=data.get("api_id"),
                api_hash=data.get("api_hash"),
                media=data.get("media") or "all",
                scan_limit=int(data.get("scan_limit") or 0),
                since=tg.parse_since(data.get("since") or None),
                until=tg.parse_until(data.get("until") or None),
                reverse=False,
            )
        )
        return jsonify({"ok": True, **result})
    except Exception as exc:
        return json_error(str(exc))


@app.post("/api/download/start")
def start_download_job():
    try:
        data = payload()
        save_credentials_from(data)
        chat = str(data.get("chat", "")).strip()
        message_ids = [int(message_id) for message_id in data.get("message_ids", [])]
        if not chat:
            return json_error("Channel or group is required.")
        if not message_ids:
            return json_error("Choose at least one media item to download.")

        job_id = start_job(
            "download",
            lambda log: asyncio.run(
                tg.download_specific_messages(
                    chat,
                    message_ids=message_ids,
                    output_dir=data.get("output_dir") or tg.DEFAULT_OUTPUT_DIR,
                    session_path=session_path_from(data),
                    api_id=data.get("api_id"),
                    api_hash=data.get("api_hash"),
                    media=data.get("media") or "all",
                    overwrite=bool(data.get("overwrite")),
                    show_progress=False,
                    delay_seconds=float(data.get("delay_seconds") or 0),
                    pause_every=int(data.get("pause_every") or 0),
                    pause_seconds=float(data.get("pause_seconds") or 0),
                    log=log,
                )
            ),
        )
        return jsonify({"ok": True, "job_id": job_id})
    except Exception as exc:
        return json_error(str(exc))


@app.post("/api/download")
def download_media():
    try:
        data = payload()
        save_credentials_from(data)
        chat = str(data.get("chat", "")).strip()
        message_ids = [int(message_id) for message_id in data.get("message_ids", [])]
        download_log = []
        if not chat:
            return json_error("Channel or group is required.")
        if not message_ids:
            return json_error("Choose at least one media item to download.")

        result = asyncio.run(
            tg.download_specific_messages(
                chat,
                message_ids=message_ids,
                output_dir=data.get("output_dir") or tg.DEFAULT_OUTPUT_DIR,
                session_path=session_path_from(data),
                api_id=data.get("api_id"),
                api_hash=data.get("api_hash"),
                media=data.get("media") or "all",
                overwrite=bool(data.get("overwrite")),
                show_progress=False,
                delay_seconds=float(data.get("delay_seconds") or 0),
                pause_every=int(data.get("pause_every") or 0),
                pause_seconds=float(data.get("pause_seconds") or 0),
                log=download_log.append,
            )
        )
        return jsonify({"ok": True, **result, "download_log": download_log})
    except Exception as exc:
        return json_error(str(exc))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the Telegram Media Desk UI.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host. Default: 127.0.0.1")
    parser.add_argument("--port", type=int, default=5080, help="Bind port. Default: 5080")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    print("Telegram Media Desk")
    print(f"Open http://{args.host}:{args.port} in your browser")
    app.run(host=args.host, port=args.port, debug=False)


if __name__ == "__main__":
    main()
