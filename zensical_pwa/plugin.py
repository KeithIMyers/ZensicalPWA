"""
ZensicalPWA - MkDocs-compatible PWA generator plugin.

This plugin:
  * Generates a Web App Manifest (manifest.webmanifest by default)
  * Generates a Service Worker (service-worker.js by default)
  * Injects the appropriate tags and registration script into built HTML

Designed to work as a standard MkDocs plugin and should be usable
with MkDocs Material. Once Zensical exposes a proper plugin/module
API, the same core logic can be reused there as well.
"""

from __future__ import annotations

import json
import logging
import re
import time
from fnmatch import fnmatch
from pathlib import Path
from typing import Any, Dict, List

from mkdocs.config import config_options
from mkdocs.plugins import BasePlugin

log = logging.getLogger("mkdocs.plugins.zensical_pwa")


class ZensicalPWAPlugin(BasePlugin):
    """
    MkDocs plugin that turns the built site into a Progressive Web App (PWA).
    """

    config_scheme = (
        ("enabled", config_options.Type(bool, default=True)),
        ("name", config_options.Type(str, default="My Documentation Site")),
        ("short_name", config_options.Type(str, default="Docs")),
        ("description", config_options.Type(str, default="Offline-capable documentation site")),
        ("background_color", config_options.Type(str, default="#ffffff")),
        ("theme_color", config_options.Type(str, default="#3f51b5")),
        ("display", config_options.Type(str, default="standalone")),
        ("start_url", config_options.Type(str, default="/")),
        ("scope", config_options.Type(str, default="/")),
        ("cache_strategy", config_options.Choice(
            ["network_first", "offline_first", "stale_while_revalidate"],
            default="network_first",
        )),
        ("version", config_options.Type(str, default="")),
        ("manifest_path", config_options.Type(str, default="manifest.webmanifest")),
        ("service_worker_path", config_options.Type(str, default="service-worker.js")),
        ("installable", config_options.Type(bool, default=True)),
        # List of glob patterns relative to site_dir
        ("precache_glob", config_options.Type(list, default=["**/*"])),
        # List of icon dicts: {src, sizes, type, purpose?}
        ("icons", config_options.Type(list, default=[])),
    )

    # -------------------------------------------------------------------------
    # MkDocs hook
    # -------------------------------------------------------------------------

    def on_post_build(self, config: dict) -> None:
        """
        Called after the site is fully rendered into site_dir.
        """
        if not self.config.get("enabled", True):
            log.info("ZensicalPWA: plugin disabled; skipping PWA generation.")
            return

        site_dir = Path(config["site_dir"]).resolve()
        if not site_dir.is_dir():
            log.warning("ZensicalPWA: site_dir %s does not exist; skipping.", site_dir)
            return

        version = self.config.get("version") or f"v{int(time.time())}"
        cache_strategy = self.config.get("cache_strategy", "network_first")
        manifest_rel = self.config.get("manifest_path", "manifest.webmanifest")
        sw_rel = self.config.get("service_worker_path", "service-worker.js")
        precache_glob: List[str] = self.config.get("precache_glob") or ["**/*"]

        log.info(
            "ZensicalPWA: generating PWA (site_dir=%s, strategy=%s, version=%s)",
            site_dir,
            cache_strategy,
            version,
        )

        manifest_path = site_dir / manifest_rel
        sw_path = site_dir / sw_rel

        precache_urls = self._collect_precache_urls(
            site_dir=site_dir,
            precache_glob=precache_glob,
            manifest_rel=manifest_rel,
            sw_rel=sw_rel,
        )

        self._write_manifest(site_dir=site_dir, manifest_rel=manifest_rel)
        self._write_service_worker(
            site_dir=site_dir,
            sw_rel=sw_rel,
            cache_name=f"zensical-pwa-{version}",
            precache_urls=precache_urls,
            strategy=cache_strategy,
        )
        self._inject_html(
            site_dir=site_dir,
            manifest_rel=manifest_rel,
            sw_rel=sw_rel,
            theme_color=self.config.get("theme_color", "#3f51b5"),
            installable=self.config.get("installable", True),
        )

        log.info(
            "ZensicalPWA: wrote manifest to %s and service worker to %s "
            "(%d URLs in pre-cache).",
            manifest_path,
            sw_path,
            len(precache_urls),
        )

    # -------------------------------------------------------------------------
    # Internal helpers
    # -------------------------------------------------------------------------

    def _collect_precache_urls(
        self,
        site_dir: Path,
        precache_glob: List[str],
        manifest_rel: str,
        sw_rel: str,
    ) -> List[str]:
        """
        Walk site_dir and select files to pre-cache based on extension and glob
        patterns. Paths are returned as web-style absolute URLs ("/...").
        """
        allowed_ext = {
            ".html", ".htm",
            ".css",
            ".js", ".mjs", ".cjs",
            ".json", ".xml", ".txt",
            ".png", ".jpg", ".jpeg", ".jpe", ".webp", ".gif", ".svg", ".ico", ".avif",
            ".woff", ".woff2", ".ttf", ".otf", ".eot",
            ".mp3", ".ogg", ".wav", ".mp4", ".webm", ".ogv",
            ".pdf",
        }

        manifest_rel_posix = manifest_rel.replace("\\", "/")
        sw_rel_posix = sw_rel.replace("\\", "/")

        urls: List[str] = []

        for path in site_dir.rglob("*"):
            if not path.is_file():
                continue

            rel = path.relative_to(site_dir)
            rel_posix = rel.as_posix()

            # Skip the manifest and service worker themselves
            if rel_posix == manifest_rel_posix or rel_posix == sw_rel_posix:
                continue

            ext = path.suffix.lower()
            if ext not in allowed_ext:
                continue

            if not any(fnmatch(rel_posix, pattern) for pattern in precache_glob):
                continue

            url = "/" + rel_posix
            urls.append(url)

        # Add start_url explicitly so it is always present
        start_url = self.config.get("start_url", "/") or "/"
        if not start_url.startswith("/"):
            start_url = "/" + start_url
        if start_url not in urls:
            urls.insert(0, start_url)

        return sorted(set(urls))

    def _write_manifest(self, site_dir: Path, manifest_rel: str) -> None:
        """
        Generate manifest.webmanifest based on plugin config.
        """
        manifest_path = site_dir / manifest_rel
        manifest_path.parent.mkdir(parents=True, exist_ok=True)

        icons_cfg: List[Dict[str, Any]] = self.config.get("icons") or []
        icons: List[Dict[str, Any]] = []

        for icon in icons_cfg:
            if not isinstance(icon, dict):
                log.warning("ZensicalPWA: ignoring non-dict icon config: %r", icon)
                continue
            src = icon.get("src")
            sizes = icon.get("sizes")
            if not src or not sizes:
                log.warning("ZensicalPWA: icon missing src or sizes: %r", icon)
                continue
            icon_entry: Dict[str, Any] = {
                "src": src,
                "sizes": sizes,
                "type": icon.get("type", "image/png"),
            }
            if "purpose" in icon:
                icon_entry["purpose"] = icon["purpose"]
            icons.append(icon_entry)

        manifest: Dict[str, Any] = {
            "name": self.config.get("name"),
            "short_name": self.config.get("short_name"),
            "description": self.config.get("description"),
            "start_url": self.config.get("start_url", "/"),
            "scope": self.config.get("scope", "/"),
            "display": self.config.get("display", "standalone"),
            "background_color": self.config.get("background_color", "#ffffff"),
            "theme_color": self.config.get("theme_color", "#3f51b5"),
        }

        if icons:
            manifest["icons"] = icons

        with manifest_path.open("w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)

    def _write_service_worker(
        self,
        site_dir: Path,
        sw_rel: str,
        cache_name: str,
        precache_urls: List[str],
        strategy: str,
    ) -> None:
        """
        Generate service-worker.js with a simple runtime caching strategy.
        """
        sw_path = site_dir / sw_rel
        sw_path.parent.mkdir(parents=True, exist_ok=True)

        strategy = strategy or "network_first"
        if strategy not in {"network_first", "offline_first", "stale_while_revalidate"}:
            log.warning("ZensicalPWA: unknown cache_strategy %r, falling back to network_first", strategy)
            strategy = "network_first"

        precache_json = json.dumps(sorted(set(precache_urls)), ensure_ascii=False, indent=2)

        # Basic SW template implementing the three strategies
        sw_source = f"""
const CACHE_NAME = {json.dumps(cache_name)};
const PRECACHE_URLS = {precache_json};

self.addEventListener('install', (event) => {{
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(PRECACHE_URLS))
  );
}});

self.addEventListener('activate', (event) => {{
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(
      keys.map((key) => {{
        if (key !== CACHE_NAME && key.startsWith('zensical-pwa-')) {{
          return caches.delete(key);
        }}
      }})
    ))
  );
}});

async function networkFirst(request) {{
  try {{
    const response = await fetch(request);
    const cache = await caches.open(CACHE_NAME);
    cache.put(request, response.clone());
    return response;
  }} catch (error) {{
    const cache = await caches.open(CACHE_NAME);
    const cached = await cache.match(request);
    if (cached) {{
      return cached;
    }}
    throw error;
  }}
}}

async function offlineFirst(request) {{
  const cache = await caches.open(CACHE_NAME);
  const cached = await cache.match(request);
  if (cached) {{
    return cached;
  }}
  const response = await fetch(request);
  cache.put(request, response.clone());
  return response;
}}

async function staleWhileRevalidate(request) {{
  const cache = await caches.open(CACHE_NAME);
  const cached = await cache.match(request);
  const networkPromise = fetch(request).then((response) => {{
    cache.put(request, response.clone());
    return response;
  }}).catch(() => cached);
  return cached || networkPromise;
}}

self.addEventListener('fetch', (event) => {{
  const request = event.request;

  if (request.method !== 'GET') {{
    return;
  }}

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) {{
    return;
  }}

  const strategies = {{
    "network_first": networkFirst,
    "offline_first": offlineFirst,
    "stale_while_revalidate": staleWhileRevalidate,
  }};

  const handler = strategies[{json.dumps(strategy)}] || networkFirst;
  event.respondWith(handler(request));
}});
        """.strip() + "\n"

        with sw_path.open("w", encoding="utf-8") as f:
            f.write(sw_source)

    def _inject_html(
        self,
        site_dir: Path,
        manifest_rel: str,
        sw_rel: str,
        theme_color: str,
        installable: bool,
    ) -> None:
        """
        Inject <meta> + <link rel='manifest'> + SW registration + optional
        install prompt UI into all HTML files under site_dir.
        """
        manifest_href = "/" + manifest_rel.replace("\\", "/").lstrip("/")
        sw_src = "/" + sw_rel.replace("\\", "/").lstrip("/")

        head_snippet = f"""
  <!-- ZensicalPWA: manifest & PWA meta -->
  <meta name="theme-color" content="{theme_color}">
  <link rel="manifest" href="{manifest_href}">
""".rstrip() + "\n"

        install_script = ""
        if installable:
            install_script = f"""
  // ZensicalPWA: simple install prompt UI
  (function() {{
    let deferredPrompt = null;
    const buttonId = 'zensical-pwa-install-button';

    function createInstallButton() {{
      if (document.getElementById(buttonId)) {{
        return;
      }}
      const btn = document.createElement('button');
      btn.id = buttonId;
      btn.type = 'button';
      btn.textContent = 'Install app';
      btn.className = 'md-button md-button--primary';
      btn.style.position = 'fixed';
      btn.style.right = '1.5rem';
      btn.style.bottom = '1.5rem';
      btn.style.zIndex = '9999';
      btn.setAttribute('data-zensical-pwa-install', 'true');
      btn.addEventListener('click', async () => {{
        if (!deferredPrompt) {{
          return;
        }}
        deferredPrompt.prompt();
        const {{ outcome }} = await deferredPrompt.userChoice;
        deferredPrompt = null;
        if (outcome !== 'accepted') {{
          console.log('[ZensicalPWA] Install dismissed');
        }} else {{
          console.log('[ZensicalPWA] Install accepted');
        }}
        btn.remove();
      }});
      document.body.appendChild(btn);
    }}

    window.addEventListener('beforeinstallprompt', (event) => {{
      event.preventDefault();
      deferredPrompt = event;
      createInstallButton();
    }});
  }})();
""".rstrip() + "\n"

        sw_script = f"""
  // ZensicalPWA: service worker registration
  if ('serviceWorker' in navigator) {{
    window.addEventListener('load', () => {{
      navigator.serviceWorker.register('{sw_src}')
        .then((registration) => {{
          console.log('[ZensicalPWA] Service worker registered', registration.scope);
        }})
        .catch((error) => {{
          console.error('[ZensicalPWA] Service worker registration failed', error);
        }});
    }});
  }}
""".rstrip() + "\n"

        body_snippet = (
            "\n  <!-- ZensicalPWA: install prompt & SW registration -->\n"
            "<script>\n"
            f"{sw_script}"
            f"{install_script if installable else ''}"
            "</script>\n"
        )

        head_pattern = re.compile(r"</head>", re.IGNORECASE)
        body_pattern = re.compile(r"</body>", re.IGNORECASE)

        for html_path in site_dir.rglob("*.html"):
            text = html_path.read_text(encoding="utf-8")

            # Inject into <head>
            if "</head>" in text or "</HEAD>" in text:
                text_new = head_pattern.sub(head_snippet + "</head>", text, count=1)
            else:
                log.debug("ZensicalPWA: no </head> in %s; prepending head snippet", html_path)
                text_new = head_snippet + text

            # Inject before </body>
            if "</body>" in text_new or "</BODY>" in text_new:
                text_new = body_pattern.sub(body_snippet + "</body>", text_new, count=1)
            else:
                log.debug("ZensicalPWA: no </body> in %s; appending body snippet", html_path)
                text_new = text_new + body_snippet

            html_path.write_text(text_new, encoding="utf-8")
