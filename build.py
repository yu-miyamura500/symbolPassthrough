"""Build script to compile translations, HTML manuals, and package symbolPassthrough.nvda-addon."""

from __future__ import annotations

import array
import ast
import html
import os
import re
import shutil
import struct
import subprocess
import zipfile
from pathlib import Path


def _compile_po_to_mo_python(po_path: Path, mo_path: Path) -> None:
	"""Minimal pure-Python gettext .po -> .mo compiler (UTF-8)."""
	entries: dict[bytes, bytes] = {}
	current_key: str | None = None
	msgid_parts: list[str] = []
	msgstr_parts: list[str] = []

	def flush() -> None:
		nonlocal msgid_parts, msgstr_parts, current_key
		if msgid_parts or msgstr_parts:
			mid = "".join(msgid_parts).encode("utf-8")
			mstr = "".join(msgstr_parts).encode("utf-8")
			if mstr:
				entries[mid] = mstr
		msgid_parts = []
		msgstr_parts = []
		current_key = None

	for raw_line in po_path.read_text(encoding="utf-8").splitlines():
		line = raw_line.strip()
		if not line or line.startswith("#"):
			if not line:
				flush()
			continue
		if line.startswith("msgid "):
			flush()
			current_key = "msgid"
			msgid_parts.append(ast.literal_eval(line[6:].strip()))
		elif line.startswith("msgstr "):
			current_key = "msgstr"
			msgstr_parts.append(ast.literal_eval(line[7:].strip()))
		elif line.startswith('"') and current_key == "msgid":
			msgid_parts.append(ast.literal_eval(line))
		elif line.startswith('"') and current_key == "msgstr":
			msgstr_parts.append(ast.literal_eval(line))
	flush()

	keys = sorted(entries.keys())
	offsets: list[tuple[int, int, int, int]] = []
	ids = b""
	strs = b""
	for k in keys:
		v = entries[k]
		offsets.append((len(ids), len(k), len(strs), len(v)))
		ids += k + b"\x00"
		strs += v + b"\x00"

	keystart = 7 * 4 + 16 * len(keys)
	valuestart = keystart + len(ids)
	koffsets: list[int] = []
	voffsets: list[int] = []
	for o1, l1, o2, l2 in offsets:
		koffsets += [l1, o1 + keystart]
		voffsets += [l2, o2 + valuestart]

	header = struct.pack(
		"Iiiiiii",
		0x950412DE,
		0,
		len(keys),
		7 * 4,
		7 * 4 + len(keys) * 8,
		0,
		0,
	)
	mo_path.parent.mkdir(parents=True, exist_ok=True)
	mo_bytes = header + array.array("i", koffsets).tobytes() + array.array("i", voffsets).tobytes() + ids + strs
	mo_path.write_bytes(mo_bytes)


def compile_translations(addon_dir: Path) -> None:
	msgfmt = shutil.which("msgfmt")
	if not msgfmt:
		nvda_repo = os.environ.get("NVDA_REPO")
		candidates = [Path(nvda_repo)] if nvda_repo else [Path.home() / "nvdajp", Path.home() / "nvda"]
		for repo in candidates:
			candidate = repo / "miscDeps" / "tools" / "msgfmt.exe"
			if candidate.exists():
				msgfmt = str(candidate)
				break

	for po_file in addon_dir.glob("locale/*/LC_MESSAGES/*.po"):
		mo_file = po_file.with_suffix(".mo")
		if msgfmt:
			subprocess.check_call([msgfmt, "-o", str(mo_file), str(po_file)])
		else:
			_compile_po_to_mo_python(po_file, mo_file)


def _render_inline_md(text: str) -> str:
	"""Minimal inline Markdown renderer used only if python-markdown is unavailable."""
	escaped = html.escape(text, quote=False)
	escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
	escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
	escaped = re.sub(
		r"\[([^\]]+)\]\((https?://[^)]+)\)",
		r'<a href="\2">\1</a>',
		escaped,
	)
	return escaped


def _markdown_to_html_fallback(md_text: str) -> str:
	"""Fallback Markdown -> HTML converter for headings, paragraphs, and lists."""
	lines = md_text.splitlines()
	out: list[str] = []
	list_tag: str | None = None
	para_buf: list[str] = []

	def flush_para() -> None:
		nonlocal para_buf
		if para_buf:
			out.append(f"<p>{' '.join(_render_inline_md(p) for p in para_buf)}</p>")
			para_buf = []

	def close_list() -> None:
		nonlocal list_tag
		if list_tag:
			out.append(f"</{list_tag}>")
			list_tag = None

	for raw in lines:
		stripped = raw.strip()
		if not stripped:
			flush_para()
			close_list()
			continue

		m_h = re.match(r"^(#{1,4})\s+(.+)$", stripped)
		if m_h:
			flush_para()
			close_list()
			level = len(m_h.group(1))
			out.append(f"<h{level}>{_render_inline_md(m_h.group(2))}</h{level}>")
			continue

		m_ul = re.match(r"^[*-]\s+(.+)$", stripped)
		if m_ul:
			flush_para()
			if list_tag != "ul":
				close_list()
				list_tag = "ul"
				out.append("<ul>")
			out.append(f"<li>{_render_inline_md(m_ul.group(1))}</li>")
			continue

		m_ol = re.match(r"^\d+\.\s+(.+)$", stripped)
		if m_ol:
			flush_para()
			if list_tag != "ol":
				close_list()
				list_tag = "ol"
				out.append("<ol>")
			out.append(f"<li>{_render_inline_md(m_ol.group(1))}</li>")
			continue

		close_list()
		para_buf.append(stripped)

	flush_para()
	close_list()
	return "\n".join(out)


def compile_docs(addon_dir: Path) -> None:
	"""Convert addon/doc/<lang>/readme.md files into HTML5 readme.html manuals."""
	try:
		import markdown as md_lib  # type: ignore[import-untyped]
	except ImportError:
		md_lib = None

	for md_file in addon_dir.glob("doc/*/readme.md"):
		lang = md_file.parent.name
		md_text = md_file.read_text(encoding="utf-8")
		title_match = re.search(r"^#\s+(.+)$", md_text, re.MULTILINE)
		title = title_match.group(1).strip() if title_match else "Symbol Passthrough"

		if md_lib is not None:
			body_html = md_lib.markdown(md_text, extensions=["tables", "fenced_code"])
		else:
			body_html = _markdown_to_html_fallback(md_text)

		full_html = (
			"<!DOCTYPE html>\n"
			f'<html lang="{html.escape(lang, quote=True)}">\n'
			"<head>\n"
			'<meta charset="utf-8">\n'
			'<meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
			'<link rel="stylesheet" type="text/css" href="../style.css" media="screen">\n'
			f"<title>{html.escape(title)}</title>\n"
			"</head>\n"
			"<body>\n"
			f"{body_html}\n"
			"</body>\n"
			"</html>\n"
		)
		html_file = md_file.with_suffix(".html")
		html_file.write_text(full_html, encoding="utf-8")


def read_manifest_version(manifest_path: Path) -> str:
	text = manifest_path.read_text(encoding="utf-8")
	m = re.search(r"^version\s*=\s*(.+)$", text, re.MULTILINE)
	if not m:
		raise ValueError("version not found in manifest.ini")
	return m.group(1).strip().strip('"').strip("'")


def build() -> Path:
	root = Path(__file__).resolve().parent
	addon_dir = root / "addon"
	compile_translations(addon_dir)
	compile_docs(addon_dir)

	version = read_manifest_version(addon_dir / "manifest.ini")
	out_file = root / f"symbolPassthrough-{version}.nvda-addon"
	if out_file.exists():
		out_file.unlink()

	with zipfile.ZipFile(out_file, "w", compression=zipfile.ZIP_DEFLATED) as zf:
		for dirpath, dirnames, filenames in os.walk(addon_dir):
			dirnames[:] = [d for d in dirnames if d != "__pycache__"]
			for fn in filenames:
				if fn.endswith((".pyc", ".pyo")):
					continue
				fp = Path(dirpath) / fn
				arcname = fp.relative_to(addon_dir).as_posix()
				if arcname.startswith("doc/") and fn.endswith(".md"):
					continue
				zf.write(fp, arcname)

	print(f"Built: {out_file}")
	return out_file


if __name__ == "__main__":
	build()
