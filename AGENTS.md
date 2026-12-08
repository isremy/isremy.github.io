# Website Maintenance & Conventions (`isremy.github.io`)

This repository's live site is maintained directly as static HTML/CSS/assets on the `gh-pages` branch (originally generated from the Jekyll `al-folio` template on `main`).

## Publication Venue Badge Color Scheme

Every publication entry in `publications/index.html` and `index.html` MUST use one of the four semantic CSS classes defined in `assets/css/main.css` (do **not** use inline `background-color` styles on `<abbr>`):

| Publication Type | Class Name | Color | Hex | Examples |
|---|---|---|---|---|
| **Conference** | `badge-conference` | Teal | `#0e7c86` | ACC, ICRA, IROS, RSS, CoRL, CDC, NeurIPS (main track) |
| **Journal** | `badge-journal` | Purple | `#7b2cbf` | IEEE RA-L, TRO, IJRR, Automatica |
| **arXiv Preprint** | `badge-preprint` | Green | `#2e7d32` | arXiv Preprint |
| **Workshop** | `badge-workshop` | Orange | `#bf5000` | NeurIPS FMDM Workshop, RSS/ICRA workshops |

### Publication Entry Template

Use `col-sm-3 abbr` for the left column (venue badge + preview figure) and `col-sm-9` for the right column (metadata + links + expandable abstract):

```html
<li>
  <div class="row">
    <div class="col-sm-3 abbr">
      <abbr class="badge rounded w-100 badge-conference">
        <a href="https://venue-url.org/" rel="noopener" target="_blank">VENUE</a>
      </abbr>
      <figure class="mb-0">
        <a href="https://paper-or-project-url" rel="noopener" target="_blank">
          <img src="/assets/img/publication_preview/your_preview.webp" class="preview z-depth-1 rounded w-100" alt="Short figure description" loading="lazy">
        </a>
      </figure>
    </div>
    <div id="authorYYYYkeyword" class="col-sm-9">
      <div class="title">Paper Title</div>
      <div class="author">
        <em>I. Remy<sup>†</sup></em>,&nbsp;
        <a href="https://coauthor-url" rel="noopener" target="_blank">C. Author</a>
      </div>
      <div class="periodical">
        <em>YYYY Venue Name.</em>
      </div>
      <div class="periodical"></div>
      <div class="links">
        <a class="abstract btn btn-sm z-depth-0" role="button">Abs</a>
        <a href="https://arxiv.org/pdf/XXXX.XXXXX" class="btn btn-sm z-depth-0" role="button" rel="noopener" target="_blank">PDF</a>
      </div>
      <div class="abstract hidden">
        <p>Abstract text here.</p>
      </div>
    </div>
  </div>
</li>
```

## Preview Media Conventions

- **Static hero figures:** Save under `assets/img/publication_preview/` as WebP (or JPG), resized to ~800px wide for crisp Retina display and small file size.
- **Animated/video hero figures:** Save under `assets/video/` as web-optimized H.264 MP4 (~800px wide, 30 fps, `-movflags +faststart`, muted) with a matching poster image in `assets/img/publication_preview/`.

## SEO & Sitemap Checklist

- Keep `robots.txt` multi-line (with `Disallow: /blog/` until real blog posts are published).
- Update `<lastmod>` in `sitemap.xml` when making substantial updates to `/` or `/publications/` (and add new pages if launched).
- Keep `<meta name="google-site-verification" ...>` and the Schema.org `Person` JSON-LD block in `index.html`.
