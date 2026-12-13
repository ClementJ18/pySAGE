"""Publish a new BfMe Searcher build to its ModDB download page.

Logs in to ModDB with the `moddb` library (its session impersonates Chrome, which gets past
Cloudflare), opens the edit form of the download page, rewrites the version wherever it appears
in the title, summary and description, attaches the new build and submits the form. Every other
field (category, licence, ...) is sent back as the form already holds it.

The edit form's field names are found from the page, not hard-coded: the title is the text input
named `name` or `title`, the summary the field named `summary`, the description the textarea named
`description`, and the build goes into the form's file input. `--dry-run` prints every field the
form will send, and what changed, without submitting it; run it first after ModDB changes its
pages.

Credentials come from the environment: `MODDB_USERNAME` / `MODDB_PASSWORD`, or `MODDB_FREEMAN`
(the `freeman` cookie of a logged-in browser session). With 2FA on, the emailed code is asked for
on the console.

Usage:
  python tools/update_moddb_searcher.py --dry-run
  python tools/update_moddb_searcher.py
  python tools/update_moddb_searcher.py --zip --changelog "Faster search, BfME 1 support"
  python tools/update_moddb_searcher.py --no-upload        # text fields only
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import urljoin

import moddb
from bs4 import BeautifulSoup, Tag

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from sage_ui import __version__  # noqa: E402

PAGE_URL = (
    "https://www.moddb.com/games/battle-for-middle-earth-ii-rise-of-the-witch-king"
    "/downloads/bfme-searcher"
)
DEFAULT_BUILD = REPO / "dist" / "BfMe Searcher.exe"
VERSION_RE = re.compile(r"(?<![\d.])\d+\.\d+(?:\.\d+)?(?![\d.])")


def log_in() -> moddb.Client:
    """A logged-in client from the MODDB_* environment variables."""
    cookie = os.environ.get("MODDB_FREEMAN")
    if cookie:
        return moddb.Client(freeman_cookie=cookie)

    username = os.environ.get("MODDB_USERNAME")
    password = os.environ.get("MODDB_PASSWORD")
    if not username or not password:
        sys.exit("Set MODDB_USERNAME and MODDB_PASSWORD, or MODDB_FREEMAN.")

    client = moddb.Client(username, password)
    if not client.login():
        client.submit_2fa_code(input("ModDB 2FA code (sent by email): ").strip())
    return client


def fetch(client: moddb.Client, url: str) -> BeautifulSoup:
    response = client._request("GET", url)
    return BeautifulSoup(response.text, "html.parser")


def find_edit_url(page: BeautifulSoup, page_url: str) -> str:
    """The download's edit link, shown only to members who may edit it."""
    slug = page_url.rstrip("/").rsplit("/", 1)[-1]
    for link in page.find_all("a", href=True):
        href = link["href"]
        if "edit" in href and slug in href:
            return urljoin(page_url, href)
    sys.exit(
        f"No edit link for '{slug}' on {page_url}: is this account allowed to edit it? "
        "Pass --edit-url to give the link directly."
    )


def find_form(page: BeautifulSoup) -> Tag:
    """The POST form that edits the download: it has a description or a file input."""
    for form in page.find_all("form"):
        if (form.get("method") or "").lower() != "post":
            continue
        if form.find("input", type="file") or form.find(attrs={"name": "description"}):
            return form
    sys.exit("No edit form found on the edit page (see --dry-run --save-html).")


def form_fields(form: Tag) -> tuple[dict[str, str], str | None]:
    """The values the form submits as it stands, and the name of its file input."""
    fields: dict[str, str] = {}
    file_field = None
    for node in form.find_all(["input", "textarea", "select"]):
        name = node.get("name")
        if not name or node.has_attr("disabled"):
            continue
        if node.name == "textarea":
            fields[name] = node.get_text()
        elif node.name == "select":
            chosen = node.find("option", selected=True) or node.find("option")
            if chosen is not None:
                fields[name] = chosen.get("value", chosen.get_text())
        else:
            kind = (node.get("type") or "text").lower()
            if kind == "file":
                file_field = name
            elif kind in ("checkbox", "radio"):
                if node.has_attr("checked"):
                    fields[name] = node.get("value", "on")
            elif kind in ("submit", "button", "image", "reset"):
                continue
            else:
                fields[name] = node.get("value", "")

    # The submit button's own name/value is what some ModDB handlers key on.
    button = form.find(["input", "button"], type="submit")
    if button is not None and button.get("name"):
        fields[button["name"]] = button.get("value", "")
    return fields, file_field


def bump_versions(fields: dict[str, str], version: str, changelog: str | None) -> list[str]:
    """Rewrite the old version in the text fields; return the names of those changed."""
    title_key = next((k for k in ("name", "title") if k in fields), None)
    if title_key is None:
        sys.exit(f"No title field in the form; its fields are: {', '.join(fields)}")

    found = VERSION_RE.search(fields[title_key])
    old = found.group(0) if found else None
    changed = []
    for key in (title_key, "summary", "description"):
        if key not in fields:
            continue
        before = fields[key]
        if old is not None:
            fields[key] = re.sub(rf"(?<![\d.]){re.escape(old)}(?![\d.])", version, before)
        elif key == title_key:
            fields[key] = f"{before} v{version}"
        if key == "description" and changelog:
            fields[key] = f"<p><b>v{version}</b>: {changelog}</p>\n{fields[key]}"
        if fields[key] != before:
            changed.append(key)
    return changed


def zipped(build: Path, version: str) -> Path:
    archive = Path(tempfile.gettempdir()) / f"{build.stem} v{version}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as out:
        out.write(build, build.name)
    return archive


def report_errors(response_html: str) -> list[str]:
    page = BeautifulSoup(response_html, "html.parser")
    return [
        node.get_text(" ", strip=True)
        for node in page.select(".errors, .error, .tooltip.error, #errors")
        if node.get_text(strip=True)
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--page", default=PAGE_URL, help="the ModDB download page")
    parser.add_argument("--edit-url", help="the edit form's URL, if it is not linked on the page")
    parser.add_argument("--build", type=Path, default=DEFAULT_BUILD, help="the file to upload")
    parser.add_argument("--version", default=__version__, help="defaults to sage_ui.__version__")
    parser.add_argument("--zip", action="store_true", help="upload the build inside a .zip")
    parser.add_argument("--no-upload", action="store_true", help="only update the text fields")
    parser.add_argument("--changelog", help="a line put at the top of the description")
    parser.add_argument("--dry-run", action="store_true", help="show the form, submit nothing")
    parser.add_argument("--save-html", type=Path, help="write the edit page's HTML here")
    args = parser.parse_args()

    if not args.no_upload and not args.build.is_file():
        sys.exit(f"No build at {args.build}; run: pyinstaller sage_ui/sage-ui.spec")

    client = log_in()
    edit_url = args.edit_url or find_edit_url(fetch(client, args.page), args.page)
    edit_page = fetch(client, edit_url)
    if args.save_html:
        args.save_html.write_text(str(edit_page), encoding="utf-8")

    form = find_form(edit_page)
    action = urljoin(edit_url, form.get("action") or edit_url)
    fields, file_field = form_fields(form)
    changed = bump_versions(fields, args.version, args.changelog)

    upload = None
    if not args.no_upload:
        if file_field is None:
            sys.exit("The edit form has no file input: use --no-upload, replace the file by hand.")
        upload = zipped(args.build, args.version) if args.zip else args.build

    print(f"Edit form: {action}")
    for key, value in fields.items():
        mark = "*" if key in changed else " "
        shown = value if len(value) <= 100 else value[:97] + "..."
        print(f" {mark} {key} = {shown!r}")
    if upload is not None:
        size = upload.stat().st_size / 1_048_576
        print(f" * {file_field} <- {upload.name} ({size:.1f} MB)")

    if args.dry_run:
        print("Dry run: nothing submitted.")
        return

    files = None
    handle = None
    if upload is not None:
        handle = upload.open("rb")
        files = {file_field: (upload.name, handle, "application/octet-stream")}
    try:
        headers = {"Referer": edit_url}
        response = client._session.post(action, data=fields, files=files, headers=headers)
    finally:
        if handle is not None:
            handle.close()

    errors = report_errors(response.text)
    if response.status_code >= 400 or errors:
        print(f"ModDB refused the update (HTTP {response.status_code}):")
        for error in errors:
            print(f"  {error}")
        sys.exit(1)
    print(f"Submitted v{args.version}: {args.page}")
    print("ModDB may hold the new file for authorisation before it goes live.")


if __name__ == "__main__":
    main()
