'use strict';

/**
 * Shared Blog Renderer for isremy.github.io
 *
 * Used identically by:
 *   - /blog/post.html (public reader on GitHub Pages)
 *   - scripts/blog_studio.py (local Noctua-style cell Markdown + LaTeX editor)
 *
 * Supports:
 *   - YAML frontmatter (title, date, summary, tags, packages, preamble, draft)
 *   - Cell-based Markdown (`<!-- cell -->` separators) OR plain Markdown
 *   - Native LaTeX via MathJax v3 with dynamic package loading (\usepackage{...} & frontmatter packages)
 *   - Custom \newcommand / \renewcommand / \def / \DeclareMathOperator in preamble
 *   - Numbered equations (\begin{equation}\label{...}), \eqref{...}, \ref{...}
 *   - Noctua-style theorem/lemma/proposition/corollary/definition/assumption/remark/example/proof environments
 *   - Embedded images, GIFs, HTML5 videos (![caption](file.mp4), \includegraphics, \includevideo), and YouTube links
 */
window.BlogEngine = (() => {
  // Official MathJax v3 TeX extensions (with common LaTeX package aliases)
  const PACKAGE_ALIASES = {
    amsmath: 'ams',
    amssymb: 'ams',
    amsfonts: 'ams',
    amsthm: 'ams',
    bm: 'boldsymbol',
    boldsymbol: 'boldsymbol',
    braket: 'braket',
    cancel: 'cancel',
    cases: 'cases',
    centernot: 'centernot',
    color: 'color',
    xcolor: 'color',
    colortbl: 'colortbl',
    empheq: 'empheq',
    enclose: 'enclose',
    extpfeil: 'extpfeil',
    gensymb: 'gensymb',
    mathtools: 'mathtools',
    mhchem: 'mhchem',
    physics: 'physics',
    setoptions: 'setoptions',
    textcomp: 'textcomp',
    textmacros: 'textmacros',
    unicode: 'unicode',
    upgreek: 'upgreek',
    verb: 'verb',
    bbox: 'bbox',
    html: 'html',
    newcommand: 'newcommand',
  };

  // Packages already loaded by default in MathJax config
  const BUILTIN_PACKAGES = new Set(['base', 'ams', 'newcommand', 'configmacros', 'tagformat', 'noerrors', 'noundefined']);

  const THEOREM_ENVS = {
    theorem: { label: 'Theorem', style: 'plain' },
    lemma: { label: 'Lemma', style: 'plain' },
    proposition: { label: 'Proposition', style: 'plain' },
    corollary: { label: 'Corollary', style: 'plain' },
    conjecture: { label: 'Conjecture', style: 'plain' },
    claim: { label: 'Claim', style: 'plain' },
    definition: { label: 'Definition', style: 'definition' },
    assumption: { label: 'Assumption', style: 'definition' },
    example: { label: 'Example', style: 'definition' },
    problem: { label: 'Problem', style: 'definition' },
    remark: { label: 'Remark', style: 'remark' },
    note: { label: 'Note', style: 'remark' },
  };

  const VIDEO_EXT_RE = /\.(mp4|webm|mov|m4v|ogv)(\?.*)?$/i;
  const CELL_SPLIT_RE = /\n[ \t]*<!--\s*cell\s*-->[ \t]*\n/i;

  function escapeHtml(str) {
    return String(str ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    }[c]));
  }

  /**
   * Parse YAML frontmatter + body from a .md post string.
   */
  function parsePost(raw) {
    const text = String(raw || '').replace(/\r\n/g, '\n');
    const meta = {
      title: 'Untitled',
      date: '',
      summary: '',
      tags: [],
      packages: [],
      preamble: '',
      draft: false,
    };

    let body = text;
    if (text.startsWith('---\n')) {
      const endIdx = text.indexOf('\n---\n', 4);
      const endIdxEof = endIdx === -1 && text.endsWith('\n---') ? text.length - 4 : endIdx;
      if (endIdxEof !== -1) {
        const yamlStr = text.slice(4, endIdxEof);
        body = text.slice(endIdxEof + 5).replace(/^\n+/, '');
        parseYamlBlock(yamlStr, meta);
      }
    }

    // Split into cells if <!-- cell --> markers are present
    const cells = body.trim()
      ? body.split(CELL_SPLIT_RE).map((c) => c.trim()).filter((c) => c.length > 0)
      : [];

    // Extract \usepackage{...} from preamble as well
    const pkgSet = new Set();
    for (const p of meta.packages) {
      const mapped = mapPackageName(p);
      if (mapped) pkgSet.add(mapped);
    }
    const cleanPreamble = extractUsePackages(meta.preamble, pkgSet);

    return {
      meta,
      packages: Array.from(pkgSet),
      preamble: cleanPreamble,
      body,
      cells,
    };
  }

  function parseYamlBlock(yamlStr, meta) {
    const lines = yamlStr.split('\n');
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      const m = /^([A-Za-z0-9_-]+)\s*:\s*(.*)$/.exec(line);
      if (!m) {
        i++;
        continue;
      }
      const key = m[1].trim();
      let val = m[2].trim();

      // Multiline block scalar (| or >)
      if (val === '|' || val === '>') {
        const blockLines = [];
        i++;
        let indent = null;
        while (i < lines.length) {
          const l = lines[i];
          if (l.trim() === '') {
            blockLines.push('');
            i++;
            continue;
          }
          const leading = /^(\s+)/.exec(l);
          if (!leading) break;
          if (indent === null) indent = leading[1].length;
          blockLines.push(l.slice(Math.min(indent, leading[1].length)));
          i++;
        }
        meta[key] = blockLines.join('\n').trimEnd();
        continue;
      }

      // YAML list on following indented lines
      if (val === '' && i + 1 < lines.length && /^\s+-\s+/.test(lines[i + 1])) {
        const items = [];
        i++;
        while (i < lines.length && /^\s+-\s+(.*)$/.test(lines[i])) {
          items.push(unquote(lines[i].replace(/^\s+-\s+/, '').trim()));
          i++;
        }
        meta[key] = items;
        continue;
      }

      // Inline array [a, b, c]
      if (val.startsWith('[') && val.endsWith(']')) {
        const inner = val.slice(1, -1).trim();
        meta[key] = inner
          ? inner.split(',').map((s) => unquote(s.trim())).filter(Boolean)
          : [];
      } else if (val === 'true' || val === 'false') {
        meta[key] = val === 'true';
      } else {
        meta[key] = unquote(val);
      }
      i++;
    }
  }

  function unquote(s) {
    if ((s.startsWith('"') && s.endsWith('"')) || (s.startsWith("'") && s.endsWith("'"))) {
      return s.slice(1, -1);
    }
    return s;
  }

  function mapPackageName(name) {
    const clean = String(name || '').trim().toLowerCase();
    if (!clean) return null;
    if (PACKAGE_ALIASES[clean]) return PACKAGE_ALIASES[clean];
    // Allow direct MathJax TeX extension names
    if (/^[a-z0-9-]+$/.test(clean)) return clean;
    return null;
  }

  function extractUsePackages(text, pkgSet) {
    return String(text || '').replace(/\\usepackage(?:\[[^\]]*\])?\{([^}]+)\}/g, (_, list) => {
      for (const item of list.split(',')) {
        const mapped = mapPackageName(item);
        if (mapped) pkgSet.add(mapped);
      }
      return '';
    }).trim();
  }

  /**
   * Resolve media path relative to /blog/ unless already absolute or external.
   */
  function resolveMediaUrl(src, basePrefix = '/blog/') {
    const s = String(src || '').trim();
    if (!s) return '';
    if (/^(https?:|data:|\/)/i.test(s)) return s;
    return basePrefix + s.replace(/^\.\//, '');
  }

  /**
   * Render a single Markdown + LaTeX cell (or full post body) into HTML,
   * preserving all math expressions untouched for MathJax v3.
   */
  function renderCellHtml(source, options = {}) {
    const basePrefix = options.mediaBase || '/blog/';
    const counters = options.counters || {};
    const extraPkgs = options.pkgSet || new Set();

    let text = String(source || '').replace(/\r\n/g, '\n');

    // Allow \usepackage{...} inside a cell as well
    text = extractUsePackages(text, extraPkgs);

    // Protect fenced code blocks & inline code first so we never touch code examples
    const codeTokens = [];
    text = text.replace(/```[\s\S]*?```/g, (match) => {
      const idx = codeTokens.length;
      codeTokens.push(match);
      return `@@CODEBLOCK_${idx}@@`;
    });
    text = text.replace(/`[^`\n]+`/g, (match) => {
      const idx = codeTokens.length;
      codeTokens.push(match);
      return `@@CODEINLINE_${idx}@@`;
    });

    // Protect all LaTeX math expressions BEFORE Markdown runs
    const mathTokens = [];
    const stashMath = (m) => {
      const idx = mathTokens.length;
      mathTokens.push(m);
      return `@@MATH_${idx}@@`;
    };

    // 1) Top-level LaTeX math environments (\begin{equation}...\end{equation}, align, gather, multline, etc.)
    text = text.replace(
      /\\begin\{(equation\*?|align\*?|alignat\*?|gather\*?|multline\*?|flalign\*?|eqnarray\*?|displaymath)\}[\s\S]*?\\end\{\1\}/g,
      stashMath
    );
    // 2) Display math $$...$$ and \[...\]
    text = text.replace(/\$\$[\s\S]+?\$\$/g, stashMath);
    text = text.replace(/\\\[[\s\S]+?\\\]/g, stashMath);
    // 3) Inline math \(...\) and $...$ (avoid matching currency like $5 and $10 on separate lines)
    text = text.replace(/\\\([\s\S]+?\\\)/g, stashMath);
    text = text.replace(/(^|[^\\$])\$(?!\s)([^$\n]+?)(?<!\s)\$/g, (full, prefix, inner) => {
      return prefix + stashMath(`$${inner}$`);
    });

    // Protect generated HTML blocks so neither Marked nor fallback escaping alters them
    const htmlBlocks = [];
    const stashHtml = (h) => {
      const idx = htmlBlocks.length;
      htmlBlocks.push(h);
      return `\n\n@@HTMLBLOCK_${idx}@@\n\n`;
    };

    // 4) Noctua-style \includegraphics[width=...]{path} and \includevideo[width=...]{path}
    text = text.replace(/\\includegraphics(?:\[([^\]]*)\])?\{([^}]+)\}/g, (_, optsStr, path) => {
      const style = parseTexWidthStyle(optsStr);
      const url = resolveMediaUrl(path, basePrefix);
      return stashHtml(`<figure class="blog-figure"><img src="${escapeHtml(url)}" alt="" loading="lazy"${style}></figure>`);
    });
    text = text.replace(/\\includevideo(?:\[([^\]]*)\])?\{([^}]+)\}/g, (_, optsStr, path) => {
      const style = parseTexWidthStyle(optsStr);
      const url = resolveMediaUrl(path, basePrefix);
      return stashHtml(`<figure class="blog-figure"><video controls playsinline${style}><source src="${escapeHtml(url)}"></video></figure>`);
    });

    // 5) Standalone YouTube links on their own line
    text = text.replace(
      /^[ \t]*(?:https?:\/\/)?(?:www\.)?(?:youtube\.com\/watch\?v=|youtu\.be\/)([A-Za-z0-9_-]{11})(?:[^\s]*)[ \t]*$/gm,
      (_, id) =>
        stashHtml(`<div class="blog-youtube"><iframe src="https://www.youtube-nocookie.com/embed/${id}" title="YouTube video" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen loading="lazy"></iframe></div>`)
    );

    // 6) Noctua-style theorem/lemma/definition/remark/proof environments
    const envNames = Object.keys(THEOREM_ENVS).join('|');
    const envRe = new RegExp(`\\\\begin\\{(${envNames})\\}(?:\\[([^\\]]*)\\])?([\\s\\S]*?)\\\\end\\{\\1\\}`, 'g');
    text = text.replace(envRe, (_, env, optTitle, inner) => {
      const def = THEOREM_ENVS[env];
      counters[env] = (counters[env] || 0) + 1;
      const num = counters[env];
      const titleSuffix = optTitle ? ` (${optTitle.trim()})` : '';
      const innerHtml = parseMarkdownInlineOrBlock(inner.trim(), basePrefix);
      return stashHtml(`<div class="blog-env blog-env-${def.style}"><span class="blog-env-title">${def.label} ${num}${titleSuffix}.</span><div class="blog-env-body">${innerHtml}</div></div>`);
    });

    text = text.replace(/\\begin\{proof\}(?:\[([^\]]*)\])?([\s\S]*?)\\end\{proof\}/g, (_, optTitle, inner) => {
      const label = optTitle ? optTitle.trim() : 'Proof';
      const innerHtml = parseMarkdownInlineOrBlock(inner.trim(), basePrefix);
      return stashHtml(`<div class="blog-proof"><span class="blog-proof-label">${label}.</span> ${innerHtml}<span class="blog-proof-qed">&#9633;</span><div style="clear:both;"></div></div>`);
    });

    // Restore code tokens before running Marked so Marked highlights code properly
    text = text.replace(/@@CODEBLOCK_(\d+)@@/g, (_, i) => codeTokens[Number(i)]);
    text = text.replace(/@@CODEINLINE_(\d+)@@/g, (_, i) => codeTokens[Number(i)]);

    // Render Markdown with custom media handling (images, GIFs, MP4/WebM videos)
    let html = parseMarkdownWithMedia(text, basePrefix);

    // Restore stashed HTML blocks (unwrapping any <p> Marked added around the token)
    html = html.replace(/<p>\s*@@HTMLBLOCK_(\d+)@@\s*<\/p>/g, (_, i) => htmlBlocks[Number(i)]);
    html = html.replace(/@@HTMLBLOCK_(\d+)@@/g, (_, i) => htmlBlocks[Number(i)]);

    // Restore stashed math tokens untouched
    html = html.replace(/@@MATH_(\d+)@@/g, (_, i) => mathTokens[Number(i)]);

    return html;
  }

  function parseTexWidthStyle(optsStr) {
    if (!optsStr) return '';
    const m = /width\s*=\s*([0-9.]+)\s*(%|px|\\textwidth|\\linewidth)?/i.exec(optsStr);
    if (!m) return '';
    const num = parseFloat(m[1]);
    const unit = (m[2] || '').toLowerCase();
    if (unit === '\\textwidth' || unit === '\\linewidth') {
      return ` style="width:${Math.min(100, Math.round(num * 100))}%;"`;
    }
    if (unit === '%' || unit === 'px') {
      return ` style="width:${num}${unit};"`;
    }
    return '';
  }

  function parseMarkdownInlineOrBlock(md, basePrefix) {
    const html = parseMarkdownWithMedia(md, basePrefix).trim();
    // Unwrap single <p>...</p> for tidy inline theorem headers
    if (/^<p>[\s\S]*<\/p>$/.test(html) && (html.match(/<p>/g) || []).length === 1) {
      return html.slice(3, -4);
    }
    return html;
  }

  function parseMarkdownWithMedia(md, basePrefix) {
    if (typeof window.marked === 'undefined') {
      return `<p>${escapeHtml(md).replace(/\n\n+/g, '</p><p>').replace(/\n/g, '<br>')}</p>`;
    }

    const renderer = new window.marked.Renderer();

    // Custom image renderer that auto-upgrades video extensions (.mp4/.webm/.mov) to <video>
    // Supports alt-text flags after `|`, e.g. ![Simulation | autoplay loop muted width=80%](media/sim.mp4)
    renderer.image = function (tokenOrHref, maybeTitle, maybeText) {
      let href, title, text;
      if (typeof tokenOrHref === 'object' && tokenOrHref !== null) {
        href = tokenOrHref.href;
        title = tokenOrHref.title;
        text = tokenOrHref.text;
      } else {
        href = tokenOrHref;
        title = maybeTitle;
        text = maybeText;
      }

      const rawAlt = String(text || '');
      const parts = rawAlt.split('|');
      const caption = parts[0].trim();
      const flags = (parts[1] || '').trim();
      const url = resolveMediaUrl(href, basePrefix);

      let widthStyle = '';
      const wm = /width\s*=\s*([0-9]+(?:%|px))/i.exec(flags);
      if (wm) widthStyle = ` style="width:${wm[1]};"`;

      if (VIDEO_EXT_RE.test(url)) {
        const autoplay = /\bautoplay\b/i.test(flags) ? ' autoplay' : '';
        const loop = /\bloop\b/i.test(flags) ? ' loop' : '';
        const muted = /\bmuted\b/i.test(flags) || autoplay ? ' muted' : '';
        const noControls = /\bnocontrols\b/i.test(flags);
        const controls = noControls ? '' : ' controls';
        const capHtml = caption ? `<figcaption>${escapeHtml(caption)}</figcaption>` : '';
        return `<figure class="blog-figure"><video${controls}${autoplay}${loop}${muted} playsinline${widthStyle}><source src="${escapeHtml(url)}">Your browser does not support HTML5 video.</video>${capHtml}</figure>`;
      }

      const titleAttr = title ? ` title="${escapeHtml(title)}"` : '';
      const capHtml = caption ? `<figcaption>${escapeHtml(caption)}</figcaption>` : '';
      return `<figure class="blog-figure"><img src="${escapeHtml(url)}" alt="${escapeHtml(caption)}" loading="lazy"${titleAttr}${widthStyle}>${capHtml}</figure>`;
    };

    const html = window.marked.parse(md, {
      renderer,
      gfm: true,
      breaks: false,
    });

    // Marked wraps standalone <figure> inside <p>...</p>; unwrap for valid HTML
    return html.replace(/<p>(\s*<figure class="blog-figure">[\s\S]*?<\/figure>\s*)<\/p>/g, '$1');
  }

  /**
   * Build hidden MathJax preamble container for \require{...} and custom macros.
   */
  function buildPreambleHtml(packages, preamble) {
    const reqs = packages
      .filter((p) => !BUILTIN_PACKAGES.has(p))
      .map((p) => `\\require{${p}}`)
      .join('\n');
    const combined = [reqs, preamble].filter(Boolean).join('\n').trim();
    if (!combined) return '';
    return `<div class="blog-preamble-hidden">\\(${combined}\\)</div>`;
  }

  /**
   * Load requested MathJax v3 TeX packages and typeset the given DOM element.
   */
  async function typesetElement(el, packages = []) {
    if (!el || !window.MathJax) return;
    try {
      if (window.MathJax.startup && window.MathJax.startup.promise) {
        await window.MathJax.startup.promise;
      }
      // Dynamically load requested MathJax v3 TeX packages
      const toLoad = packages
        .filter((p) => !BUILTIN_PACKAGES.has(p))
        .map((p) => `[tex]/${p}`);
      if (toLoad.length > 0 && window.MathJax.loader && window.MathJax.loader.load) {
        await Promise.all(
          toLoad.map((pkg) => window.MathJax.loader.load(pkg).catch(() => null))
        );
      }
      if (window.MathJax.texReset) {
        window.MathJax.texReset();
      }
      if (window.MathJax.typesetClear) {
        window.MathJax.typesetClear([el]);
      }
      if (window.MathJax.typesetPromise) {
        await window.MathJax.typesetPromise([el]);
      }
    } catch (err) {
      console.error('MathJax typeset error:', err);
    }

    // Syntax highlight code blocks if highlight.js is present
    if (window.hljs) {
      el.querySelectorAll('pre code').forEach((block) => {
        window.hljs.highlightElement(block);
      });
    }
  }

  /**
   * Render a full parsed post into a target container element.
   */
  async function renderPostInto(container, rawMarkdown, options = {}) {
    const parsed = parsePost(rawMarkdown);
    const counters = {};
    const pkgSet = new Set(parsed.packages);
    const cellsHtml = parsed.cells.length
      ? parsed.cells.map((cell) => renderCellHtml(cell, { ...options, counters, pkgSet })).join('\n')
      : '';

    const allPackages = Array.from(pkgSet);
    const preambleHtml = buildPreambleHtml(allPackages, parsed.preamble);
    container.innerHTML = preambleHtml + cellsHtml;
    await typesetElement(container, allPackages);
    return parsed;
  }

  function formatDate(isoDate) {
    if (!isoDate) return '';
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(isoDate);
    if (!m) return isoDate;
    const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
    return d.toLocaleDateString('en-US', { year: 'numeric', month: 'long', day: 'numeric' });
  }

  return {
    parsePost,
    renderCellHtml,
    buildPreambleHtml,
    typesetElement,
    renderPostInto,
    formatDate,
    escapeHtml,
    PACKAGE_ALIASES,
    CELL_SEPARATOR: '\n\n<!-- cell -->\n\n',
  };
})();
