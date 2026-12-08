#!/usr/bin/env python3
"""
Local Blog Studio for isremy.github.io

Zero-dependency Python 3 local server + Noctua-inspired cell Markdown/LaTeX editor.
Uses the exact same renderer (/blog/blog.js, /blog/blog.css, /assets/css/main.css,
MathJax v3) as the live GitHub Pages site so previews match 1:1.

Usage:
  python3 scripts/blog_studio.py            # Start server & open editor in browser
  python3 scripts/blog_studio.py --port 8080
  python3 scripts/blog_studio.py --no-open  # Start server without opening browser
  python3 scripts/blog_studio.py --sync     # Rebuild blog/posts.json from blog/posts/*.md and exit
"""

from __future__ import annotations

import argparse
import base64
import datetime
import http.server
import json
import os
import re
import socketserver
import sys
import urllib.parse
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BLOG_DIR = ROOT / "blog"
POSTS_DIR = BLOG_DIR / "posts"
MEDIA_DIR = BLOG_DIR / "media"
POSTS_JSON = BLOG_DIR / "posts.json"
SITEMAP_XML = ROOT / "sitemap.xml"

SLUG_RE = re.compile(r"^[a-zA-Z0-9_-]+$")
SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def parse_frontmatter(raw: str) -> dict:
    """Extract YAML frontmatter fields from a blog .md file."""
    text = raw.replace("\r\n", "\n")
    meta = {
        "title": "Untitled",
        "date": "",
        "summary": "",
        "tags": [],
        "packages": [],
        "preamble": "",
        "draft": False,
    }
    if not text.startswith("---\n"):
        return meta
    end = text.find("\n---\n", 4)
    if end == -1 and text.endswith("\n---"):
        end = len(text) - 4
    if end == -1:
        return meta

    lines = text[4:end].split("\n")
    i = 0
    while i < len(lines):
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", lines[i])
        if not m:
            i += 1
            continue
        key, val = m.group(1).strip(), m.group(2).strip()
        if val in ("|", ">"):
            block = []
            i += 1
            indent = None
            while i < len(lines):
                l = lines[i]
                if l.strip() == "":
                    block.append("")
                    i += 1
                    continue
                lead = re.match(r"^(\s+)", l)
                if not lead:
                    break
                if indent is None:
                    indent = len(lead.group(1))
                block.append(l[min(indent, len(lead.group(1))):])
                i += 1
            meta[key] = "\n".join(block).rstrip()
            continue
        if val == "" and i + 1 < len(lines) and re.match(r"^\s+-\s+", lines[i + 1]):
            items = []
            i += 1
            while i < len(lines) and re.match(r"^\s+-\s+(.*)$", lines[i]):
                item = re.sub(r"^\s+-\s+", "", lines[i]).strip().strip("\"'")
                items.append(item)
                i += 1
            meta[key] = items
            continue
        if val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            meta[key] = [s.strip().strip("\"'") for s in inner.split(",") if s.strip()] if inner else []
        elif val in ("true", "false"):
            meta[key] = val == "true"
        else:
            meta[key] = val.strip("\"'")
        i += 1
    return meta


def sync_posts_index() -> list[dict]:
    """Scan blog/posts/*.md, regenerate blog/posts.json sorted newest-first, and update sitemap.xml."""
    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    all_posts = []
    for md_path in sorted(POSTS_DIR.glob("*.md")):
        slug = md_path.stem
        if not SLUG_RE.match(slug):
            continue
        raw = md_path.read_text(encoding="utf-8")
        meta = parse_frontmatter(raw)
        all_posts.append({
            "slug": slug,
            "title": meta.get("title") or slug,
            "date": meta.get("date") or "",
            "summary": meta.get("summary") or "",
            "tags": meta.get("tags") or [],
            "draft": bool(meta.get("draft", False)),
        })

    all_posts.sort(key=lambda p: (p["date"], p["slug"]), reverse=True)

    # Write only published posts to public blog/posts.json
    published = [
        {k: v for k, v in p.items() if k != "draft"}
        for p in all_posts
        if not p["draft"]
    ]
    POSTS_JSON.write_text(json.dumps(published, indent=2) + "\n", encoding="utf-8")
    update_sitemap(published)
    return all_posts


def update_sitemap(published_posts: list[dict]) -> None:
    """Keep sitemap.xml in sync with live pages and published blog posts."""
    today = datetime.date.today().isoformat()
    urls = [
        ("https://isremy.github.io/", today),
        ("https://isremy.github.io/publications/", today),
        ("https://isremy.github.io/blog/", today),
    ]
    for p in published_posts:
        lastmod = p["date"] if re.match(r"^\d{4}-\d{2}-\d{2}$", str(p.get("date", ""))) else today
        urls.append((f"https://isremy.github.io/blog/post.html?p={urllib.parse.quote(p['slug'])}", lastmod))

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for loc, lastmod in urls:
        lines.append("  <url>")
        lines.append(f"    <loc>{loc}</loc>")
        lines.append(f"    <lastmod>{lastmod}</lastmod>")
        lines.append("  </url>")
    lines.append("</urlset>")
    SITEMAP_XML.write_text("\n".join(lines) + "\n", encoding="utf-8")


EDITOR_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex, nofollow">
  <title>Blog Studio — Isaac Remy</title>
  <link rel="stylesheet" href="/assets/css/bootstrap.min.css">
  <link rel="stylesheet" href="/assets/css/main.css?v=20261208b">
  <link rel="stylesheet" href="/blog/blog.css?v=20261208b">
  <link rel="stylesheet" href="/assets/css/jekyll-pygments-themes-github.css" id="highlight_theme_light">
  <link rel="stylesheet" href="/assets/css/jekyll-pygments-themes-native.css" media="none" id="highlight_theme_dark">
  <script src="/assets/js/theme.js?v=20261208b"></script>
  <script>initTheme();</script>
  <script>
    window.MathJax = {
      loader: { load: ['[tex]/ams', '[tex]/require', '[tex]/newcommand', '[tex]/configmacros', '[tex]/tagformat', '[tex]/noerrors', '[tex]/noundefined'] },
      tex: {
        inlineMath: [['$', '$'], ['\\(', '\\)']],
        displayMath: [['$$', '$$'], ['\\[', '\\]']],
        processEscapes: true,
        processEnvironments: true,
        tags: 'ams',
        packages: { '[+]': ['ams', 'require', 'newcommand', 'configmacros', 'tagformat', 'noerrors', 'noundefined'] }
      },
      options: { skipHtmlTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code'] },
      startup: { typeset: false }
    };
  </script>
  <script defer src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-chtml.js"></script>
  <script defer src="https://cdn.jsdelivr.net/npm/marked@12/marked.min.js"></script>
  <script defer src="https://cdn.jsdelivr.net/gh/highlightjs/cdn-release@11/build/highlight.min.js"></script>
  <script defer src="/blog/blog.js?v=20261208b"></script>
  <style>
    body { padding-top: 0 !important; padding-bottom: 0 !important; }
    .studio-shell { display: flex; min-height: 100vh; }
    .studio-sidebar {
      width: 270px; flex-shrink: 0;
      border-right: 1px solid var(--global-divider-color);
      padding: 1rem; display: flex; flex-direction: column; gap: 0.75rem;
      position: sticky; top: 0; height: 100vh; overflow-y: auto;
      background: var(--global-bg-color);
    }
    .studio-brand { font-size: 1.05rem; font-weight: 700; display: flex; align-items: center; justify-content: space-between; }
    .studio-post-list { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 0.35rem; }
    .studio-post-btn {
      width: 100%; text-align: left; border: 1px solid transparent; background: transparent;
      color: var(--global-text-color); padding: 0.5rem 0.65rem; border-radius: 6px; cursor: pointer;
    }
    .studio-post-btn:hover { background: rgba(127,127,127,0.1); }
    .studio-post-btn.active { border-color: var(--global-theme-color); background: rgba(127,127,127,0.12); }
    .studio-post-btn .sp-title { font-weight: 600; font-size: 0.92rem; display: block; }
    .studio-post-btn .sp-meta { font-size: 0.76rem; color: var(--global-text-color-light); }
    .draft-pill {
      display: inline-block; font-size: 0.68rem; padding: 0.05rem 0.35rem;
      border-radius: 3px; background: #bf5000; color: #fff; margin-left: 0.35rem; vertical-align: middle;
    }

    .studio-main { flex: 1; display: flex; flex-direction: column; min-width: 0; }
    .studio-topbar {
      position: sticky; top: 0; z-index: 20;
      background: var(--global-bg-color);
      border-bottom: 1px solid var(--global-divider-color);
      padding: 0.6rem 1.25rem;
      display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; flex-wrap: wrap;
    }
    .studio-btn {
      border: 1px solid var(--global-divider-color); background: transparent;
      color: var(--global-text-color); padding: 0.3rem 0.7rem; border-radius: 5px;
      font-size: 0.85rem; cursor: pointer;
    }
    .studio-btn:hover { border-color: var(--global-theme-color); color: var(--global-theme-color); }
    .studio-btn-primary {
      background: var(--global-theme-color); border-color: var(--global-theme-color); color: #fff;
    }
    .studio-btn-primary:hover { opacity: 0.9; color: #fff; }
    .studio-btn-danger { color: #d9534f; border-color: rgba(217,83,79,0.4); }
    .studio-btn-danger:hover { border-color: #d9534f; color: #d9534f; }
    .studio-status { font-size: 0.82rem; color: var(--global-text-color-light); }

    .studio-canvas {
      max-width: 860px; width: 100%; margin: 1.5rem auto 5rem auto; padding: 0 1.5rem;
    }
    .meta-panel {
      border: 1px solid var(--global-divider-color); border-radius: 8px;
      padding: 1rem 1.15rem; margin-bottom: 1.5rem;
    }
    .meta-grid { display: grid; grid-template-columns: 1fr 180px; gap: 0.65rem; }
    .meta-field label { display: block; font-size: 0.76rem; color: var(--global-text-color-light); margin-bottom: 0.2rem; }
    .meta-field input, .meta-field textarea {
      width: 100%; padding: 0.4rem 0.6rem; border-radius: 5px;
      border: 1px solid var(--global-divider-color);
      background: var(--global-bg-color); color: var(--global-text-color);
      font-size: 0.92rem; font-family: inherit;
    }
    .meta-title-input { font-size: 1.35rem !important; font-weight: 700; }

    .preamble-drawer {
      border: 1px solid var(--global-divider-color); border-radius: 8px;
      padding: 0.9rem 1.1rem; margin-bottom: 1.5rem; display: none;
    }
    .preamble-drawer.open { display: block; }
    .pkg-chips { display: flex; flex-wrap: wrap; gap: 0.4rem; margin: 0.5rem 0 0.75rem 0; }
    .pkg-chip {
      font-size: 0.78rem; padding: 0.2rem 0.55rem; border-radius: 999px;
      border: 1px solid var(--global-divider-color); cursor: pointer;
      background: transparent; color: var(--global-text-color);
    }
    .pkg-chip.active {
      background: #0e7c86; border-color: #0e7c86; color: #fff;
    }
    .code-textarea {
      width: 100%; min-height: 110px; padding: 0.65rem 0.8rem;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 0.88rem; line-height: 1.5; border-radius: 6px;
      border: 1px solid var(--global-divider-color);
      background: rgba(127,127,127,0.06); color: var(--global-text-color);
      resize: vertical;
    }

    /* Noctua-style cells */
    .cell-card {
      position: relative; border: 1px solid transparent; border-radius: 8px;
      padding: 0.65rem 0.9rem; margin: 0.35rem 0; transition: border-color 0.12s ease;
    }
    .cell-card:hover { border-color: var(--global-divider-color); }
    .cell-card.editing { border-color: var(--global-theme-color); background: rgba(127,127,127,0.03); }
    .cell-toolbar {
      position: absolute; top: 0.35rem; right: 0.5rem; display: flex; gap: 0.25rem;
      opacity: 0; transition: opacity 0.12s ease; z-index: 5;
      background: var(--global-bg-color); padding: 0.15rem; border-radius: 5px;
    }
    .cell-card:hover .cell-toolbar, .cell-card.editing .cell-toolbar { opacity: 1; }
    .cell-mini-btn {
      border: 1px solid var(--global-divider-color); background: var(--global-bg-color);
      color: var(--global-text-color); font-size: 0.74rem; padding: 0.12rem 0.42rem;
      border-radius: 4px; cursor: pointer;
    }
    .cell-mini-btn:hover { border-color: var(--global-theme-color); color: var(--global-theme-color); }
    .cell-rendered { cursor: text; min-height: 1.8rem; }
    .cell-rendered.empty-hint { color: var(--global-text-color-light); font-style: italic; }
    .cell-editor-wrap { display: none; }
    .cell-card.editing .cell-editor-wrap { display: block; }
    .cell-card.editing .cell-rendered.hide-when-editing { display: none; }
    .cell-live-preview {
      margin-top: 0.65rem; padding-top: 0.65rem;
      border-top: 1px dashed var(--global-divider-color);
    }
    .cell-editor-hint {
      font-size: 0.75rem; color: var(--global-text-color-light);
      display: flex; justify-content: space-between; margin-top: 0.3rem; flex-wrap: wrap; gap: 0.5rem;
    }

    .cell-insert-bar {
      display: flex; align-items: center; justify-content: center; gap: 0.5rem;
      padding: 0.2rem 0; opacity: 0.28; transition: opacity 0.12s ease;
    }
    .cell-insert-bar:hover, .cell-insert-bar.always-visible { opacity: 1; }
    .cell-insert-bar::before, .cell-insert-bar::after {
      content: ""; flex: 1; height: 1px; background: var(--global-divider-color);
    }

    @media (max-width: 820px) {
      .studio-shell { flex-direction: column; }
      .studio-sidebar { width: 100%; height: auto; position: static; border-right: none; border-bottom: 1px solid var(--global-divider-color); }
      .meta-grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="studio-shell">
    <aside class="studio-sidebar">
      <div class="studio-brand">
        <span>Blog Studio</span>
        <button id="light-toggle" title="Toggle light/dark mode" aria-label="Toggle light/dark mode" style="font-size:1.15rem;cursor:pointer;">
          <i class="ti ti-moon-filled" id="light-toggle-dark" style="padding:0;"></i>
          <i class="ti ti-sun-filled" id="light-toggle-light" style="padding:0;"></i>
        </button>
      </div>
      <button class="studio-btn studio-btn-primary" id="btn-new-post">+ New Post</button>
      <ul class="studio-post-list" id="sidebar-posts"></ul>
      <div style="margin-top:auto;padding-top:0.75rem;border-top:1px solid var(--global-divider-color);font-size:0.82rem;display:flex;flex-direction:column;gap:0.35rem;">
        <a href="/blog/" target="_blank">Open /blog/ landing page &rarr;</a>
        <a id="link-preview-post" href="/blog/" target="_blank" style="display:none;">Preview this post live &rarr;</a>
      </div>
    </aside>

    <main class="studio-main">
      <div class="studio-topbar">
        <div style="display:flex;align-items:center;gap:0.5rem;flex-wrap:wrap;">
          <button class="studio-btn studio-btn-primary" id="btn-save">Save (&#8984;S)</button>
          <button class="studio-btn" id="btn-toggle-preamble">LaTeX Packages &amp; Preamble</button>
          <label style="font-size:0.84rem;margin:0 0 0 0.35rem;display:inline-flex;align-items:center;gap:0.3rem;cursor:pointer;">
            <input type="checkbox" id="chk-draft"> Draft (hide from /blog/)
          </label>
        </div>
        <div style="display:flex;align-items:center;gap:0.6rem;">
          <span class="studio-status" id="studio-status">Ready</span>
          <button class="studio-btn studio-btn-danger" id="btn-delete-post" style="display:none;">Delete Post</button>
        </div>
      </div>

      <div class="studio-canvas" id="editor-workspace" style="display:none;">
        <section class="meta-panel">
          <div class="meta-grid">
            <div class="meta-field">
              <label for="inp-title">Title</label>
              <input id="inp-title" class="meta-title-input" type="text" placeholder="Post title">
            </div>
            <div class="meta-field">
              <label for="inp-date">Date</label>
              <input id="inp-date" type="date">
            </div>
          </div>
          <div class="meta-grid" style="margin-top:0.65rem;">
            <div class="meta-field">
              <label for="inp-summary">Summary (shown on /blog/ list)</label>
              <input id="inp-summary" type="text" placeholder="One-line summary of the essay">
            </div>
            <div class="meta-field">
              <label for="inp-slug">Filename Slug</label>
              <input id="inp-slug" type="text" placeholder="my-post-slug">
            </div>
          </div>
          <div class="meta-field" style="margin-top:0.65rem;">
            <label for="inp-tags">Tags (comma-separated)</label>
            <input id="inp-tags" type="text" placeholder="robotics, control, essays">
          </div>
        </section>

        <section class="preamble-drawer" id="preamble-drawer">
          <div style="font-weight:600;font-size:0.95rem;">LaTeX Packages (MathJax v3)</div>
          <div style="font-size:0.8rem;color:var(--global-text-color-light);">
            Click packages to import, or write <code>\usepackage{...}</code> directly in the preamble below.
          </div>
          <div class="pkg-chips" id="pkg-chips"></div>
          <label for="inp-preamble" style="display:block;font-size:0.82rem;font-weight:600;margin-bottom:0.25rem;">
            Custom Preamble (<code>\newcommand</code>, <code>\DeclareMathOperator</code>, <code>\usepackage</code>)
          </label>
          <textarea id="inp-preamble" class="code-textarea" placeholder="\newcommand{\R}{\mathbb{R}}&#10;\DeclareMathOperator*{\argmin}{arg\,min}"></textarea>
        </section>

        <div id="cells-container" class="blog-content"></div>
      </div>

      <div class="studio-canvas" id="empty-workspace" style="text-align:center;margin-top:5rem;color:var(--global-text-color-light);">
        <h2>Essays &amp; Opinions Studio</h2>
        <p>Create a new post or pick one from the left sidebar.<br>
        Write in cells with full Markdown, native LaTeX + packages, theorems/proofs, and drag-and-drop images, GIFs, or videos.</p>
        <button class="studio-btn studio-btn-primary" onclick="document.getElementById('btn-new-post').click()">+ Create Your First Post</button>
      </div>
    </main>
  </div>

  <input type="file" id="hidden-media-input" accept="image/*,video/*" style="display:none;">

  <script>
    const AVAILABLE_PACKAGES = [
      'physics', 'mathtools', 'boldsymbol', 'cancel', 'braket', 'mhchem',
      'color', 'empheq', 'upgreek', 'cases', 'gensymb', 'extpfeil', 'enclose', 'textmacros'
    ];

    let postsList = [];
    let activeSlug = null;
    let state = {
      title: '', slug: '', date: '', summary: '', tags: [], draft: false,
      packages: [], preamble: '', cells: ['']
    };
    let editingIdx = -1;
    let pendingUploadInsertIdx = null;
    let dirty = false;
    let renderTimer = null;

    function setStatus(msg) {
      document.getElementById('studio-status').textContent = msg;
    }

    function slugify(str) {
      return String(str || '').toLowerCase().trim()
        .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') || 'untitled-post';
    }

    function todayIso() {
      const d = new Date();
      return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
    }

    function serializePost() {
      const escYaml = (s) => '"' + String(s || '').replace(/\\/g, '\\\\').replace(/"/g, '\\"') + '"';
      const lines = [
        '---',
        'title: ' + escYaml(state.title || 'Untitled'),
        'date: ' + (state.date || todayIso()),
        'summary: ' + escYaml(state.summary || ''),
        'tags: [' + state.tags.map(escYaml).join(', ') + ']',
        'packages: [' + state.packages.join(', ') + ']',
        'draft: ' + (state.draft ? 'true' : 'false'),
      ];
      if (state.preamble.trim()) {
        lines.push('preamble: |');
        for (const l of state.preamble.replace(/\r\n/g, '\n').split('\n')) {
          lines.push('  ' + l);
        }
      }
      lines.push('---', '');
      const body = state.cells.map((c) => c.trim()).filter(Boolean).join(BlogEngine.CELL_SEPARATOR);
      return lines.join('\n') + body + '\n';
    }

    async function loadSidebar() {
      const res = await fetch('/api/posts');
      postsList = await res.json();
      const ul = document.getElementById('sidebar-posts');
      ul.innerHTML = postsList.map((p) => (
        '<li><button class="studio-post-btn' + (p.slug === activeSlug ? ' active' : '') + '" data-slug="' + BlogEngine.escapeHtml(p.slug) + '">' +
          '<span class="sp-title">' + BlogEngine.escapeHtml(p.title || p.slug) + (p.draft ? '<span class="draft-pill">DRAFT</span>' : '') + '</span>' +
          '<span class="sp-meta">' + BlogEngine.escapeHtml(p.date || 'No date') + ' &middot; ' + BlogEngine.escapeHtml(p.slug) + '.md</span>' +
        '</button></li>'
      )).join('');
      ul.querySelectorAll('.studio-post-btn').forEach((btn) => {
        btn.addEventListener('click', () => openPost(btn.dataset.slug));
      });
    }

    async function openPost(slug) {
      if (dirty && !confirm('You have unsaved changes. Switch posts anyway?')) return;
      const res = await fetch('/api/post?slug=' + encodeURIComponent(slug));
      if (!res.ok) { alert('Could not load post'); return; }
      const raw = await res.text();
      const parsed = BlogEngine.parsePost(raw);
      activeSlug = slug;
      state = {
        title: parsed.meta.title || '',
        slug,
        date: parsed.meta.date || todayIso(),
        summary: parsed.meta.summary || '',
        tags: parsed.meta.tags || [],
        draft: Boolean(parsed.meta.draft),
        packages: parsed.packages || [],
        preamble: parsed.meta.preamble || '',
        cells: parsed.cells.length ? parsed.cells : [''],
      };
      editingIdx = -1;
      dirty = false;
      syncFormFromState();
      renderWorkspace();
      await loadSidebar();
      setStatus('Loaded ' + slug + '.md');
    }

    function createNewPost() {
      if (dirty && !confirm('You have unsaved changes. Create a new post anyway?')) return;
      activeSlug = null;
      state = {
        title: 'New Essay',
        slug: 'new-essay-' + todayIso(),
        date: todayIso(),
        summary: '',
        tags: [],
        draft: true,
        packages: ['physics', 'mathtools'],
        preamble: '\\newcommand{\\R}{\\mathbb{R}}\n\\DeclareMathOperator*{\\argmin}{arg\\,min}',
        cells: [
          'Start writing here. Inline math like $x \\in \\R^n$ and display equations work out of the box:\n\n\\begin{equation}\\label{eq:example}\n\\dot{x} = f(x, u)\n\\end{equation}\n\nRefer back to \\eqref{eq:example} anywhere in the post.'
        ],
      };
      editingIdx = 0;
      dirty = true;
      syncFormFromState();
      renderWorkspace();
      loadSidebar();
      setStatus('Unsaved new post');
    }

    function syncFormFromState() {
      document.getElementById('empty-workspace').style.display = 'none';
      document.getElementById('editor-workspace').style.display = '';
      document.getElementById('inp-title').value = state.title;
      document.getElementById('inp-slug').value = state.slug;
      document.getElementById('inp-date').value = state.date;
      document.getElementById('inp-summary').value = state.summary;
      document.getElementById('inp-tags').value = state.tags.join(', ');
      document.getElementById('chk-draft').checked = state.draft;
      document.getElementById('inp-preamble').value = state.preamble;
      document.getElementById('btn-delete-post').style.display = activeSlug ? '' : 'none';
      const previewLink = document.getElementById('link-preview-post');
      if (activeSlug) {
        previewLink.href = '/blog/post.html?p=' + encodeURIComponent(activeSlug);
        previewLink.style.display = '';
      } else {
        previewLink.style.display = 'none';
      }
      renderPkgChips();
    }

    function renderPkgChips() {
      const wrap = document.getElementById('pkg-chips');
      wrap.innerHTML = AVAILABLE_PACKAGES.map((pkg) => (
        '<button type="button" class="pkg-chip' + (state.packages.includes(pkg) ? ' active' : '') + '" data-pkg="' + pkg + '">' + pkg + '</button>'
      )).join('');
      wrap.querySelectorAll('.pkg-chip').forEach((chip) => {
        chip.addEventListener('click', () => {
          const pkg = chip.dataset.pkg;
          if (state.packages.includes(pkg)) {
            state.packages = state.packages.filter((p) => p !== pkg);
          } else {
            state.packages.push(pkg);
          }
          markDirty();
          renderPkgChips();
          renderWorkspace();
        });
      });
    }

    function markDirty() {
      dirty = true;
      setStatus('Unsaved changes');
    }

    function getAllPackagesAndCleanPreamble() {
      const parsed = BlogEngine.parsePost(serializePost());
      return { packages: parsed.packages, preamble: parsed.preamble };
    }

    async function renderWorkspace() {
      const container = document.getElementById('cells-container');
      const { packages, preamble } = getAllPackagesAndCleanPreamble();
      const counters = {};
      const pkgSet = new Set(packages);

      let html = BlogEngine.buildPreambleHtml(packages, preamble);
      html += insertBarHtml(0, state.cells.length === 0);

      state.cells.forEach((cellSrc, idx) => {
        const isEditing = idx === editingIdx;
        const rendered = cellSrc.trim()
          ? BlogEngine.renderCellHtml(cellSrc, { mediaBase: '/blog/', counters, pkgSet })
          : '<p>Click to edit this cell (Markdown + LaTeX)...</p>';
        const emptyCls = cellSrc.trim() ? '' : ' empty-hint';

        html +=
          '<div class="cell-card' + (isEditing ? ' editing' : '') + '" data-idx="' + idx + '">' +
            '<div class="cell-toolbar">' +
              '<button class="cell-mini-btn" data-act="toggle">' + (isEditing ? 'Done (&#8679;&#8629;)' : 'Edit') + '</button>' +
              '<button class="cell-mini-btn" data-act="up" title="Move up">&uarr;</button>' +
              '<button class="cell-mini-btn" data-act="down" title="Move down">&darr;</button>' +
              '<button class="cell-mini-btn" data-act="media" title="Insert image/GIF/video">Media</button>' +
              '<button class="cell-mini-btn" data-act="delete" title="Delete cell">&times;</button>' +
            '</div>' +
            '<div class="cell-rendered hide-when-editing' + emptyCls + '">' + rendered + '</div>' +
            '<div class="cell-editor-wrap">' +
              '<textarea class="code-textarea cell-textarea" rows="5" placeholder="Markdown + LaTeX ($, $$, \\begin{equation}, \\begin{theorem}, ![caption](media/...))">' + BlogEngine.escapeHtml(cellSrc) + '</textarea>' +
              '<div class="cell-editor-hint">' +
                '<span>Shift+Enter to render &middot; Drop/paste image, GIF, or MP4 directly into cell</span>' +
                '<span>Cell ' + (idx + 1) + ' of ' + state.cells.length + '</span>' +
              '</div>' +
              '<div class="cell-live-preview">' + rendered + '</div>' +
            '</div>' +
          '</div>' +
          insertBarHtml(idx + 1, idx === state.cells.length - 1);
      });

      container.innerHTML = html;
      bindCellEvents(container);
      await BlogEngine.typesetElement(container, Array.from(pkgSet));

      if (editingIdx >= 0) {
        const ta = container.querySelector('.cell-card[data-idx="' + editingIdx + '"] .cell-textarea');
        if (ta) {
          ta.focus();
          ta.setSelectionRange(ta.value.length, ta.value.length);
        }
      }
    }

    function insertBarHtml(insertIdx, alwaysVisible) {
      return (
        '<div class="cell-insert-bar' + (alwaysVisible ? ' always-visible' : '') + '" data-insert="' + insertIdx + '">' +
          '<button class="cell-mini-btn" data-add="text">+ Text / LaTeX Cell</button>' +
          '<button class="cell-mini-btn" data-add="media">+ Image / GIF / Video</button>' +
        '</div>'
      );
    }

    function bindCellEvents(container) {
      container.querySelectorAll('.cell-insert-bar').forEach((bar) => {
        const idx = Number(bar.dataset.insert);
        bar.querySelector('[data-add="text"]').addEventListener('click', () => {
          state.cells.splice(idx, 0, '');
          editingIdx = idx;
          markDirty();
          renderWorkspace();
        });
        bar.querySelector('[data-add="media"]').addEventListener('click', () => {
          pendingUploadInsertIdx = idx;
          document.getElementById('hidden-media-input').click();
        });
      });

      container.querySelectorAll('.cell-card').forEach((card) => {
        const idx = Number(card.dataset.idx);
        const rendered = card.querySelector('.cell-rendered');
        const ta = card.querySelector('.cell-textarea');
        const livePreview = card.querySelector('.cell-live-preview');

        rendered.addEventListener('click', () => {
          editingIdx = idx;
          renderWorkspace();
        });

        card.querySelectorAll('[data-act]').forEach((btn) => {
          btn.addEventListener('click', (e) => {
            e.stopPropagation();
            const act = btn.dataset.act;
            if (act === 'toggle') {
              editingIdx = editingIdx === idx ? -1 : idx;
              renderWorkspace();
            } else if (act === 'up' && idx > 0) {
              [state.cells[idx - 1], state.cells[idx]] = [state.cells[idx], state.cells[idx - 1]];
              if (editingIdx === idx) editingIdx = idx - 1;
              markDirty();
              renderWorkspace();
            } else if (act === 'down' && idx < state.cells.length - 1) {
              [state.cells[idx + 1], state.cells[idx]] = [state.cells[idx], state.cells[idx + 1]];
              if (editingIdx === idx) editingIdx = idx + 1;
              markDirty();
              renderWorkspace();
            } else if (act === 'media') {
              pendingUploadInsertIdx = idx;
              document.getElementById('hidden-media-input').click();
            } else if (act === 'delete') {
              if (state.cells.length === 1) {
                state.cells[0] = '';
              } else {
                state.cells.splice(idx, 1);
                if (editingIdx === idx) editingIdx = -1;
                else if (editingIdx > idx) editingIdx--;
              }
              markDirty();
              renderWorkspace();
            }
          });
        });

        ta.addEventListener('input', () => {
          state.cells[idx] = ta.value;
          markDirty();
          clearTimeout(renderTimer);
          renderTimer = setTimeout(async () => {
            const { packages, preamble } = getAllPackagesAndCleanPreamble();
            const pkgSet = new Set(packages);
            livePreview.innerHTML =
              BlogEngine.buildPreambleHtml(packages, preamble) +
              BlogEngine.renderCellHtml(ta.value, { mediaBase: '/blog/', pkgSet });
            await BlogEngine.typesetElement(livePreview, Array.from(pkgSet));
          }, 220);
        });

        ta.addEventListener('keydown', (e) => {
          if (e.key === 'Enter' && e.shiftKey) {
            e.preventDefault();
            editingIdx = -1;
            renderWorkspace();
          }
        });

        // Drag-and-drop or paste image/GIF/video directly into a cell!
        ta.addEventListener('paste', async (e) => {
          const files = Array.from(e.clipboardData?.files || []);
          if (files.length > 0) {
            e.preventDefault();
            await uploadAndInsertMedia(files[0], idx, true);
          }
        });
        card.addEventListener('dragover', (e) => { e.preventDefault(); });
        card.addEventListener('drop', async (e) => {
          const files = Array.from(e.dataTransfer?.files || []);
          if (files.length > 0) {
            e.preventDefault();
            await uploadAndInsertMedia(files[0], idx, true);
          }
        });
      });
    }

    async function uploadAndInsertMedia(file, targetIdx, appendToCell) {
      const slug = slugify(state.slug || state.title || 'post');
      state.slug = slug;
      document.getElementById('inp-slug').value = slug;
      setStatus('Uploading ' + file.name + '...');

      const dataUrl = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });

      const res = await fetch('/api/upload', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ slug, filename: file.name, dataUrl }),
      });
      if (!res.ok) {
        alert('Upload failed');
        setStatus('Upload failed');
        return;
      }
      const { path } = await res.json();
      const isVideo = /\.(mp4|webm|mov|m4v|ogv)$/i.test(path);
      const caption = file.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ');
      const snippet = isVideo
        ? '![' + caption + ' | autoplay loop muted](' + path + ')'
        : '![' + caption + '](' + path + ')';

      if (appendToCell && targetIdx < state.cells.length) {
        state.cells[targetIdx] = (state.cells[targetIdx] ? state.cells[targetIdx] + '\n\n' : '') + snippet;
        editingIdx = targetIdx;
      } else {
        state.cells.splice(targetIdx, 0, snippet);
        editingIdx = -1;
      }
      markDirty();
      await renderWorkspace();
      setStatus('Inserted ' + path);
    }

    async function savePost() {
      const slug = slugify(state.slug || state.title);
      state.slug = slug;
      document.getElementById('inp-slug').value = slug;
      const content = serializePost();
      setStatus('Saving...');
      const res = await fetch('/api/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ slug, oldSlug: activeSlug, content }),
      });
      if (!res.ok) {
        const err = await res.text();
        alert('Save failed: ' + err);
        setStatus('Save failed');
        return;
      }
      activeSlug = slug;
      dirty = false;
      syncFormFromState();
      await loadSidebar();
      setStatus('Saved blog/posts/' + slug + '.md & synced posts.json');
    }

    async function deleteCurrentPost() {
      if (!activeSlug) return;
      if (!confirm('Delete blog/posts/' + activeSlug + '.md?')) return;
      const res = await fetch('/api/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ slug: activeSlug }),
      });
      if (res.ok) {
        activeSlug = null;
        dirty = false;
        document.getElementById('editor-workspace').style.display = 'none';
        document.getElementById('empty-workspace').style.display = '';
        await loadSidebar();
        setStatus('Post deleted');
      }
    }

    window.addEventListener('DOMContentLoaded', async () => {
      document.getElementById('btn-new-post').addEventListener('click', createNewPost);
      document.getElementById('btn-save').addEventListener('click', savePost);
      document.getElementById('btn-delete-post').addEventListener('click', deleteCurrentPost);
      document.getElementById('btn-toggle-preamble').addEventListener('click', () => {
        document.getElementById('preamble-drawer').classList.toggle('open');
      });

      document.getElementById('inp-title').addEventListener('input', (e) => {
        state.title = e.target.value;
        if (!activeSlug) {
          state.slug = slugify(state.title);
          document.getElementById('inp-slug').value = state.slug;
        }
        markDirty();
      });
      document.getElementById('inp-slug').addEventListener('input', (e) => { state.slug = e.target.value; markDirty(); });
      document.getElementById('inp-date').addEventListener('input', (e) => { state.date = e.target.value; markDirty(); });
      document.getElementById('inp-summary').addEventListener('input', (e) => { state.summary = e.target.value; markDirty(); });
      document.getElementById('inp-tags').addEventListener('input', (e) => {
        state.tags = e.target.value.split(',').map((s) => s.trim()).filter(Boolean);
        markDirty();
      });
      document.getElementById('chk-draft').addEventListener('change', (e) => { state.draft = e.target.checked; markDirty(); });
      document.getElementById('inp-preamble').addEventListener('input', (e) => {
        state.preamble = e.target.value;
        markDirty();
        clearTimeout(renderTimer);
        renderTimer = setTimeout(() => renderWorkspace(), 350);
      });

      document.getElementById('hidden-media-input').addEventListener('change', async (e) => {
        const file = e.target.files?.[0];
        e.target.value = '';
        if (!file || pendingUploadInsertIdx === null) return;
        const idx = pendingUploadInsertIdx;
        pendingUploadInsertIdx = null;
        await uploadAndInsertMedia(file, idx, false);
      });

      window.addEventListener('keydown', (e) => {
        if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') {
          e.preventDefault();
          if (document.getElementById('editor-workspace').style.display !== 'none') {
            savePost();
          }
        }
      });

      await loadSidebar();
      if (postsList.length > 0) {
        await openPost(postsList[0].slug);
      }
    });
  </script>
</body>
</html>
"""


class StudioHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send_json(self, obj, status=200):
        data = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path in ("/editor", "/editor/"):
            body = EDITOR_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path == "/api/posts":
            posts = sync_posts_index()
            self._send_json(posts)
            return

        if parsed.path == "/api/post":
            qs = urllib.parse.parse_qs(parsed.query)
            slug = (qs.get("slug") or [""])[0].strip()
            if not SLUG_RE.match(slug):
                self._send_json({"error": "invalid slug"}, 400)
                return
            path = POSTS_DIR / f"{slug}.md"
            if not path.exists():
                self._send_json({"error": "not found"}, 404)
                return
            data = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/markdown; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        try:
            payload = self._read_json_body()
        except Exception as exc:
            self._send_json({"error": f"bad json: {exc}"}, 400)
            return

        if parsed.path == "/api/save":
            slug = str(payload.get("slug") or "").strip()
            old_slug = payload.get("oldSlug")
            content = str(payload.get("content") or "")
            if not SLUG_RE.match(slug):
                self._send_json({"error": "Invalid slug (use letters, numbers, - and _)"}, 400)
                return
            POSTS_DIR.mkdir(parents=True, exist_ok=True)
            (POSTS_DIR / f"{slug}.md").write_text(content, encoding="utf-8")
            if old_slug and old_slug != slug and SLUG_RE.match(str(old_slug)):
                old_path = POSTS_DIR / f"{old_slug}.md"
                if old_path.exists():
                    old_path.unlink()
            posts = sync_posts_index()
            self._send_json({"ok": True, "slug": slug, "posts": posts})
            return

        if parsed.path == "/api/delete":
            slug = str(payload.get("slug") or "").strip()
            if not SLUG_RE.match(slug):
                self._send_json({"error": "invalid slug"}, 400)
                return
            path = POSTS_DIR / f"{slug}.md"
            if path.exists():
                path.unlink()
            posts = sync_posts_index()
            self._send_json({"ok": True, "posts": posts})
            return

        if parsed.path == "/api/upload":
            slug = str(payload.get("slug") or "general").strip()
            if not SLUG_RE.match(slug):
                slug = "general"
            raw_name = str(payload.get("filename") or "asset.bin")
            safe_name = SAFE_FILENAME_RE.sub("_", Path(raw_name).name)
            data_url = str(payload.get("dataUrl") or "")
            if "," not in data_url:
                self._send_json({"error": "invalid dataUrl"}, 400)
                return
            raw_bytes = base64.b64decode(data_url.split(",", 1)[1])
            target_dir = MEDIA_DIR / slug
            target_dir.mkdir(parents=True, exist_ok=True)
            target_path = target_dir / safe_name
            target_path.write_bytes(raw_bytes)
            rel_path = f"media/{slug}/{safe_name}"
            self._send_json({"ok": True, "path": rel_path})
            return

        self._send_json({"error": "unknown endpoint"}, 404)


def main():
    parser = argparse.ArgumentParser(description="Local Blog Studio for isremy.github.io")
    parser.add_argument("--port", type=int, default=8000, help="Port to serve on (default: 8000)")
    parser.add_argument("--no-open", action="store_true", help="Do not open browser automatically")
    parser.add_argument("--sync", action="store_true", help="Rebuild blog/posts.json and sitemap.xml, then exit")
    args = parser.parse_args()

    posts = sync_posts_index()
    if args.sync:
        print(f"Synced {len(posts)} post(s) -> {POSTS_JSON.relative_to(ROOT)} & sitemap.xml")
        return

    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", args.port), StudioHandler) as httpd:
        url = f"http://127.0.0.1:{args.port}/editor"
        print(f"Blog Studio running at {url}")
        print(f"Site preview running at http://127.0.0.1:{args.port}/")
        print("Press Ctrl+C to stop.")
        if not args.no_open:
            webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")


if __name__ == "__main__":
    main()
