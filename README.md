# ZensicalPWA

**ZensicalPWA** is a Progressive Web App (PWA) plugin for [Zensical](https://zensical.org/) – the modern static site generator built by the creators of Material for MkDocs. It turns a Zensical-powered documentation site into an installable, offline-capable PWA by generating a Web App Manifest, Service Worker, and the necessary HTML hooks at build time.

Zensical is designed to be compatible with existing MkDocs projects and plugins while gradually introducing its own module system. That means you can keep your docs-as-code workflow and MkDocs-style configuration, and layer ZensicalPWA on top for PWA support.

> **Status:** Experimental. ZensicalPWA is built against Zensical’s current MkDocs-compatible plugin layer and will evolve as Zensical’s native module system matures.

---

## Features

- 🔧 **Drop-in plugin** for Zensical (MkDocs-compatible configuration)
- 📦 **Generates a Web App Manifest** (`manifest.webmanifest` by default)
- ⚙️ **Generates a Service Worker** (`service-worker.js` by default)
- 💾 **Pre-caches your built site by default**
  - Walks the entire `site_dir` after `zensical build`
  - Pre-caches common web asset types (HTML, CSS, JS, images, fonts, JSON, etc.)
- 🧠 Multiple caching strategies:
  - `network_first` (default)
  - `offline_first`
  - `stale_while_revalidate`
- 📱 **Installable PWA**:
  - Hooks into `beforeinstallprompt`
  - Adds a floating “Install app” button using Material-style classes
- 🎨 Configurable **name, colors, display mode, scope, start URL, icons**, etc.
- 🔢 Versioned caches via a `version` string for easy cache busting

---

## How it works

Zensical currently keeps your MkDocs configuration and plugin setup working while it gradually replaces MkDocs internally. You use the same content and structure, but run the Zensical toolchain (`zensical serve`, `zensical build`) instead.

ZensicalPWA plugs into that flow:

1. **During `zensical build`**  
   Zensical builds your site into `site_dir` (e.g. `site/` or `www-data/`). ZensicalPWA then:
   - Walks the output directory.
   - Selects files whose extensions match a built-in list of “webby” types (HTML, CSS, JS, images, fonts, JSON, etc.).
   - Applies the `precache_glob` patterns (relative to `site_dir`) to further filter which files to include.
   - Writes:
     - `manifest.webmanifest` (or a custom `manifest_path`)
     - `service-worker.js` (or a custom `service_worker_path`)  
       with an inlined `PRECACHE_URLS` list.

2. **During HTML rendering**  
   For each rendered page, the plugin injects into the final HTML:
   - `<link rel="manifest" href="/manifest.webmanifest">`
   - `<meta name="theme-color" ...>` and basic iOS-compatible PWA meta tags
   - If `installable = true`, a small script that:
     - Registers the service worker.
     - Hooks into `beforeinstallprompt`.
     - Creates a floating “Install app” button (`md-button md-button--primary`).

3. **In the browser**  
   Once served over HTTPS (or `http://localhost` during development), the browser:
   - Reads the manifest to recognize your docs site as an app.
   - Registers the service worker, which:
     - Pre-caches configured assets on install.
     - Serves content according to your chosen caching strategy.
   - Shows the PWA install UI when conditions are met.

---

## Installation

### Option 1: Install from Git (recommended while in early development)

You can install the latest version directly from the GitHub repository:

```bash
pip install "git+https://github.com/KeithIMyers/ZensicalPWA.git@main"
```

or simply:

```bash
pip install "git+https://github.com/KeithIMyers/ZensicalPWA.git"
```

which uses the repository’s default branch (usually `main`).

Later, when tags are available (e.g. `v0.2.0`):

```bash
pip install "git+https://github.com/KeithIMyers/ZensicalPWA.git@v0.2.0"
```

### Option 2: Editable install (for local development)

```bash
git clone https://github.com/KeithIMyers/ZensicalPWA.git
cd ZensicalPWA

python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scriptsctivate

pip install -e .
```

### Option 3: PyPI (planned)

Once published:

```bash
pip install zensical-pwa
```

---

## Usage with Zensical

Zensical supports your existing `mkdocs.yml` configuration and provides `zensical build` / `zensical serve` commands.

If you’re using the newer `zensical.toml` configuration format, you configure the plugin under the `[project.plugins]` section.

### Basic `zensical.toml` example

```toml
[project]
site_name = "My Documentation Site"
site_dir  = "site"

[project.plugins.zensical_pwa]
enabled     = true
name        = "My Documentation Site"
short_name  = "Docs"
description = "Offline-capable documentation site"

# Appearance
background_color = "#ffffff"
theme_color      = "#3f51b5"
display          = "standalone"
start_url        = "/"
scope            = "/"

# Caching
cache_strategy = "stale_while_revalidate" # or "offline_first" / "network_first"
version        = "v1"

# File paths under site_dir
manifest_path       = "manifest.webmanifest"
service_worker_path = "service-worker.js"

# Install prompt UI
installable = true

# Pre-cache patterns (relative to site_dir)
# Defaults to ["**/*"] if omitted
precache_glob = ["**/*"]

# Icons (array of tables)
[[project.plugins.zensical_pwa.icons]]
src   = "assets/icons/icon-192x192.png"
sizes = "192x192"
type  = "image/png"

[[project.plugins.zensical_pwa.icons]]
src   = "assets/icons/icon-512x512.png"
sizes = "512x512"
type  = "image/png"
```

Make sure those icon files end up in your built site (e.g. place them under `docs/assets/icons/` so Zensical copies them into `site_dir/assets/icons/`).

### Building the site

From your project directory:

```bash
zensical build
```

This will:

- Render your documentation into `site_dir` (e.g. `site/`).
- Generate:
  - `site/manifest.webmanifest`
  - `site/service-worker.js`
- Inject PWA metadata and scripts into each HTML file.

Serve the built directory via any HTTPS-capable static server (or `http://localhost` for development) and test:

- **DevTools → Application → Manifest**: manifest recognized.
- **DevTools → Application → Service Workers**: SW registered.
- **Browser install UI**: “Install app” banner / prompt appears when conditions are met.

---

## Pre-caching & `precache_glob`

### What gets pre-cached by default?

By default, if you don’t set `precache_glob`, the plugin uses:

```toml
precache_glob = ["**/*"]
```

meaning “consider everything under `site_dir`”, but then **filters by file extension** to avoid caching obviously irrelevant content.

The built-in extension allowlist includes (typical static web assets):

```text
.html .htm
.css
.js .mjs .cjs
.json .xml .txt
.png .jpg .jpeg .jpe .webp .gif .svg .ico .avif
.woff .woff2 .ttf .otf .eot
.mp3 .ogg .wav .mp4 .webm .ogv
.pdf
```

The plugin:

1. Walks every file under `site_dir`.
2. Skips the manifest and service worker files themselves.
3. Keeps only files whose extension is in the allowlist.
4. Checks each file’s relative path against `precache_glob`.
5. Converts the path to a URL like `/assets/icons/icon-192x192.png` and adds it to `PRECACHE_URLS`.

The `start_url` (e.g. `/`) is always added to `PRECACHE_URLS` even if it doesn’t match a pattern.

### Customizing glob patterns

You can narrow or expand what gets pre-cached by changing `precache_glob`:

**Only HTML + core assets:**

```toml
[project.plugins.zensical_pwa]
precache_glob = [
  "**/*.html",
  "assets/stylesheets/**/*.css",
  "assets/javascripts/**/*.js",
]
```

**HTML + images only:**

```toml
[project.plugins.zensical_pwa]
precache_glob = [
  "**/*.html",
  "assets/images/**/*",
  "assets/icons/**/*",
]
```

If a file doesn’t match any pattern, it won’t be in `PRECACHE_URLS`, but it can still be cached later by the runtime caching strategy.

---

## Caching strategies

Set via `cache_strategy`:

```toml
[project.plugins.zensical_pwa]
cache_strategy = "offline_first"
```

Available options:

- `network_first` (default)  
  - Try the network first; fall back to cache on failure.
  - Useful for frequently updated docs where freshness matters.

- `offline_first`  
  - Try cache first; fall back to network if missing.
  - Great for mostly-static content and offline-first user experience.

- `stale_while_revalidate`  
  - Serve cached content immediately, then update the cache in the background.
  - Good balance between performance and freshness.

### Cache versioning

Set `version` to control the cache name:

```toml
[project.plugins.zensical_pwa]
version = "v2"
```

The plugin will use something like `zensical-pwa-v2` as `CACHE_NAME` and delete older `zensical-pwa-*` caches when activating the new service worker. If `version` is omitted, a timestamp is used by default.

---

## Installable PWA behavior

When `installable = true`, the injected script:

- Registers the service worker at `service_worker_path`.
- Listens for `beforeinstallprompt`:
  - Prevents the default mini-infobar.
  - Stores the event.
  - Reveals a floating button (`[data-zensical-pwa-install]`).
- When the button is clicked:
  - Calls `prompt()` on the stored event.
  - Logs whether the user accepted or dismissed.
  - Hides the button afterward.

You can style the button using CSS:

```css
[data-zensical-pwa-install] {
  /* override the default fixed position, colors, etc. */
}
```

If you don’t want any install UI (maybe your own theme already provides one), set:

```toml
installable = false
```

You still get the manifest and service worker.

---

## Known limitations

- **Service worker conflicts**  
  Browsers only allow one active service worker per scope. If you also use another plugin that generates a service worker (e.g. an “offline” plugin), you’ll get conflicts. Use **either** ZensicalPWA **or** other SW-based plugins for a given site, not both.

- **HTTPS is required in production**  
  Service workers and PWA install prompts require:
  - `https://` origin, or
  - `http://localhost` for local development.

- **MkDocs compatibility layer**  
  ZensicalPWA currently targets Zensical’s MkDocs-compatible plugin interface. As Zensical’s own module system stabilizes, this plugin may gain a native module implementation while keeping the compatibility path for existing projects.

- **Aggressive default pre-caching**  
  `["**/*"]` plus the extension allowlist is intentionally aggressive: it’s great for fully offline docs but might be heavy for very large sites. For huge media or rarely used files, consider narrowing your `precache_glob`.

---

## Development

Clone the repository:

```bash
git clone https://github.com/KeithIMyers/ZensicalPWA.git
cd ZensicalPWA
```

Create and activate a virtual environment (optional but recommended):

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scriptsctivate
```

Install in editable mode with dependencies:

```bash
pip install -e .
```

### Local testing with a Zensical project

1. Install Zensical:

   ```bash
   pip install zensical
   ```

2. In your project’s `zensical.toml`, enable the plugin:

   ```toml
   [project.plugins.zensical_pwa]
   enabled = true
   name    = "My Docs"
   ```

3. Build the site:

   ```bash
   zensical build
   ```

4. Serve `site_dir` (e.g. `site/`) via any static file server (or `zensical serve` while developing) and open it in your browser.

5. Verify:
   - Manifest + SW in the browser’s DevTools.
   - Install prompt behavior.
   - Offline navigation once assets are cached.

---

## Roadmap

Planned and potential enhancements:

- Native implementation using Zensical’s upcoming module system.
- Per-path or per-pattern caching strategies.
- Optional Workbox integration for more advanced caching.
- Deeper integration with Zensical’s own offline/search features.
- Automated tests across different Zensical configurations.

Contributions via issues and PRs are welcome.

---

## License

ZensicalPWA is licensed under the **GPL-3.0-or-later**.  
See [`LICENSE`](./LICENSE) for details.

---

## Links

- ZensicalPWA repository: <https://github.com/KeithIMyers/ZensicalPWA>
- Zensical documentation: <https://zensical.org/docs/get-started/>
- Zensical compatibility & plugin information: <https://zensical.org/compatibility/>
