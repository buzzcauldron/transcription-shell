#!/usr/bin/env python3
"""Local side-by-side viewer: page image | transcription text.

Serves a pack of job folders (each with JPEGs and matching *_transcription.yaml).

Usage:
    python3 scripts/review_image_transcription.py --root data/error_review
    python3 scripts/review_image_transcription.py --root data/error_review --port 8766
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse


def extract_text(yaml_path: Path) -> str:
    raw = yaml_path.read_text(encoding="utf-8", errors="replace")
    try:
        import yaml

        data = yaml.safe_load(raw)
    except Exception:
        data = None
    if isinstance(data, dict):
        doc = data.get("transcriptionOutput") or data
        if isinstance(doc, dict):
            parts: list[str] = []
            for seg in doc.get("segments") or []:
                if not isinstance(seg, dict):
                    continue
                t = seg.get("normalizedLayer") or seg.get("normalizedText") or seg.get("text") or ""
                if isinstance(t, list):
                    t = " ".join(str(x) for x in t)
                t = str(t).strip()
                if t:
                    parts.append(t)
            if parts:
                return "\n\n".join(parts)
    return raw.strip() or "(empty transcription)"


def build_pages(root: Path) -> list[dict]:
    pages: list[dict] = []
    for job_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        label_f = job_dir / "label.txt"
        label = label_f.read_text(encoding="utf-8").strip() if label_f.is_file() else ""
        for img in sorted(job_dir.glob("*.jpg")) + sorted(job_dir.glob("*.jpeg")):
            stem = img.stem
            yml = job_dir / f"{stem}_transcription.yaml"
            pages.append(
                {
                    "job": job_dir.name,
                    "label": label,
                    "stem": stem,
                    "image": f"{job_dir.name}/{img.name}",
                    "yaml": f"{job_dir.name}/{yml.name}" if yml.is_file() else "",
                    "text": extract_text(yml) if yml.is_file() else "(no YAML)",
                }
            )
    return pages


_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Image + transcription</title>
<style>
  :root { --ink:#1c1814; --vellum:#f6f2eb; --pale:#e5dfd4; --red:#8c1f1f; --muted:#6b6358; }
  * { box-sizing: border-box; }
  html, body { margin:0; height:100%; background:var(--vellum); color:var(--ink);
    font-family: Georgia, "Times New Roman", serif; }
  header { display:flex; align-items:center; gap:1rem; padding:.6rem 1rem;
    background:#fff; border-bottom:1px solid var(--pale); }
  header h1 { font-size:1rem; font-weight:normal; margin:0; }
  header .meta { color:var(--muted); font-size:.85rem; }
  header .verdict { color:var(--red); }
  nav button { font:inherit; padding:.25rem .7rem; cursor:pointer; }
  main { display:grid; grid-template-columns: minmax(0,1fr) minmax(20rem,1fr);
    height:calc(100vh - 52px); }
  .pane { overflow:auto; padding:1rem; min-width:0; }
  .pane.img { background:#2a2622; display:flex; align-items:center; justify-content:center; }
  .pane.img img { max-width:100%; max-height:100%; width:auto; height:auto; object-fit:contain; }
  .pane.txt { white-space:pre-wrap; font-size:1.05rem; line-height:1.45; }
  kbd { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size:.8rem;
    background:var(--pale); padding:0 .3rem; }
</style>
</head>
<body>
<header>
  <nav>
    <button id="prev" type="button">← prev</button>
    <button id="next" type="button">next →</button>
  </nav>
  <h1 id="title"></h1>
  <div class="meta"><span id="counter"></span> · <span class="verdict" id="label"></span>
    · <kbd>j</kbd>/<kbd>k</kbd></div>
</header>
<main>
  <div class="pane img"><img id="folio" alt="folio"></div>
  <div class="pane txt" id="text"></div>
</main>
<script>
const PAGES = __PAGES__;
let i = 0;
function show(n) {
  i = (n + PAGES.length) % PAGES.length;
  const p = PAGES[i];
  document.getElementById("title").textContent = p.job + " / " + p.stem;
  document.getElementById("label").textContent = p.label;
  document.getElementById("counter").textContent = (i+1) + " / " + PAGES.length;
  document.getElementById("folio").src = "/file/" + p.image;
  document.getElementById("text").textContent = p.text;
}
document.getElementById("prev").onclick = () => show(i-1);
document.getElementById("next").onclick = () => show(i+1);
document.addEventListener("keydown", (e) => {
  if (e.key === "j" || e.key === "ArrowRight") show(i+1);
  if (e.key === "k" || e.key === "ArrowLeft") show(i-1);
});
show(0);
</script>
</body>
</html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=Path("data/error_review"))
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--no-open", action="store_true")
    args = ap.parse_args()
    root = args.root.resolve()
    if not root.is_dir():
        raise SystemExit(f"missing review pack: {root}")
    pages = build_pages(root)
    if not pages:
        raise SystemExit(f"no jpg+yaml pages under {root}")

    html = _HTML.replace("__PAGES__", json.dumps(pages, ensure_ascii=False))

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *a) -> None:
            return

        def do_GET(self) -> None:
            u = urlparse(self.path)
            if u.path in ("/", "/index.html"):
                body = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if u.path.startswith("/file/"):
                rel = Path(unquote(u.path[len("/file/") :]))
                dest = (root / rel).resolve()
                if root not in dest.parents and dest != root:
                    self.send_error(403)
                    return
                if not dest.is_file():
                    self.send_error(404)
                    return
                ctype = mimetypes.guess_type(dest.name)[0] or "application/octet-stream"
                data = dest.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            qs = parse_qs(u.query)
            if qs:
                self.send_error(404)
                return
            self.send_error(404)

    httpd = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"review {len(pages)} pages at {url}  (root={root})")
    if not args.no_open:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("stopped")


if __name__ == "__main__":
    main()
