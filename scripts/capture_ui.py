"""Capture de la page et des planches construites dans dist/.

Sert dist/ sur un port local libre, puis produit pour chaque langue, avec Chrome headless et
pdftoppm : la page en bureau et en mobile, une carte agrandie, l'impression du navigateur et les
planches du PDF à télécharger.

Exemple : python3 scripts/capture_ui.py --card coconut-030 --out /tmp/captures
"""

import argparse
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

ROOT = Path(__file__).resolve().parent.parent
CHROMES = ("google-chrome", "chromium", "chromium-browser")
PDFS = {"fr": "planches-a4.pdf", "en": "planches-a4-en.pdf"}
PAGE_HEIGHT = 5100
PARALLEL = 4
TIMEOUT = 40

# Toutes les images sont chargées, même hors de l'écran, et la carte demandée est ouverte.
INJECTION = """<script>
  document.querySelectorAll('img').forEach(image => { image.loading = 'eager'; });
  const verifyCard = new URLSearchParams(location.search).get('carte');
  if (verifyCard) document.querySelector(`.card[data-id="${verifyCard}"]`).click();
</script></body>"""

# Chrome charge une page à 500 px au moins : un cadre impose la vraie largeur mobile.
FRAME = """<!doctype html><meta charset="utf-8"><body style="margin:0">
<iframe src="/?{query}" style="border:0;width:100vw;max-width:{width}px;height:100vh"></iframe>"""


class Handler(SimpleHTTPRequestHandler):
    """Fichiers de dist/ ; note chaque fichier introuvable."""

    def __init__(self, *args, missing: list[str], **kwargs):
        self.missing = missing
        super().__init__(*args, **kwargs)

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        if url.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        elif url.path == "/__cadre":
            query = parse_qs(url.query)
            width = int(query.pop("largeur")[0])
            self._html(FRAME.format(query=urlencode(query, doseq=True), width=width))
        elif url.path == "/":
            page = (Path(self.directory) / "index.html").read_text(encoding="utf-8")
            self._html(page.replace("</body>", INJECTION, 1))
        else:
            super().do_GET()

    def _html(self, text: str) -> None:
        body = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_error(self, code, message=None, explain=None) -> None:
        self.missing.append(f"{code} {self.path}")
        super().send_error(code, message, explain)

    def log_message(self, *args) -> None:
        """Silence : les fichiers introuvables sont affichés à la fin."""


def run_chrome(chrome: str, url: str, target: Path, options: list[str]) -> list[str]:
    """Lance Chrome et renvoie les erreurs, dont les messages de la console."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        command = [
            chrome, "--headless=new", "--no-first-run", "--hide-scrollbars",
            # Sans cette option, Chrome attend le trousseau de la session et peut ne jamais finir.
            "--password-store=basic",
            "--enable-logging=stderr", f"--user-data-dir={profile}",
            "--virtual-time-budget=8000", *options, url,
        ]
        try:
            result = subprocess.run(command, capture_output=True, text=True, errors="replace",
                                    timeout=TIMEOUT, check=False)
        except subprocess.TimeoutExpired:
            return [f"délai de {TIMEOUT} s dépassé"]
    errors = [line for line in result.stderr.splitlines() if "CONSOLE" in line]
    return errors if target.is_file() else [*errors, "aucun fichier produit"]


def render_pdf(pdf: Path, prefix: Path) -> list[str]:
    result = subprocess.run(["pdftoppm", "-r", "80", "-png", str(pdf), str(prefix)],
                            capture_output=True, text=True, check=False)
    return [result.stderr.strip() or "pdftoppm a échoué"] if result.returncode else []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--out", type=Path, required=True, help="dossier des captures, hors dépôt")
    parser.add_argument("--card", default="coconut-002", help="carte à agrandir, ex. coconut-030")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    args = parser.parse_args()

    dist, out = args.dist.resolve(), args.out.resolve()
    if not (dist / "images" / "en" / f"{args.card}.jpg").is_file():
        print(f"{args.card} absente de {dist} : construire le site ou corriger l'identifiant.", file=sys.stderr)
        return 1
    chrome = next((path for name in CHROMES if (path := shutil.which(name))), None)
    if chrome is None or shutil.which("pdftoppm") is None:
        print("Chrome (ou Chromium) et pdftoppm (poppler-utils) sont nécessaires.", file=sys.stderr)
        return 1

    out.mkdir(parents=True, exist_ok=True)
    # Une capture d'un essai précédent ne doit pas passer pour un résultat de celui-ci.
    for language in PDFS:
        for pattern in ("page", "carte", "impression", "pdf"):
            for old in out.glob(f"{pattern}-{language}*.p[nd][gf]"):
                old.unlink()

    missing: list[str] = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(dist), missing=missing))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"

    def screenshot(name: str, path: str, width: int, height: int) -> list[str]:
        target = out / f"{name}.png"
        return run_chrome(chrome, base + path, target,
                          [f"--window-size={width},{height}", f"--screenshot={target}"])

    def printed(language: str) -> list[str]:
        target = out / f"impression-{language}.pdf"
        errors = run_chrome(chrome, f"{base}/?lang={language}", target,
                            ["--no-pdf-header-footer", f"--print-to-pdf={target}"])
        return errors or render_pdf(target, target.with_suffix(""))

    jobs = {}
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        for language, pdf in PDFS.items():
            page, card = f"lang={language}", f"lang={language}&carte={args.card}"
            jobs |= {
                f"page-{language}-bureau": pool.submit(
                    screenshot, f"page-{language}-bureau", f"/?{page}", 1280, PAGE_HEIGHT),
                f"page-{language}-mobile": pool.submit(
                    screenshot, f"page-{language}-mobile", f"/__cadre?{page}&largeur=390", 500, PAGE_HEIGHT),
                f"carte-{language}-bureau": pool.submit(
                    screenshot, f"carte-{language}-bureau", f"/?{card}", 1280, 1000),
                f"carte-{language}-mobile": pool.submit(
                    screenshot, f"carte-{language}-mobile", f"/__cadre?{card}&largeur=390", 500, 844),
                f"impression-{language}": pool.submit(printed, language),
                f"pdf-{language}": pool.submit(render_pdf, dist / pdf, out / f"pdf-{language}"),
            }
    server.shutdown()

    failures = [f"{name} : {error}" for name, job in jobs.items() for error in job.result()]
    failures += [f"fichier introuvable : {path}" for path in sorted(set(missing))]
    for path in sorted(out.glob("*.png")):
        print(path)
    for failure in failures:
        print(f"ÉCHEC {failure}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
