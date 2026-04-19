#!/usr/bin/env python3
"""Parse PDFs with MinerU precise parsing API and store outputs in the vault.

Examples:
  python scripts/mineru_parse.py literature/pdfs/example.pdf
  python scripts/mineru_parse.py --all
  python scripts/mineru_parse.py --all --force

The script reads MinerU_Key from .env or the process environment, uploads PDFs
to MinerU, polls for completion, downloads result zip files, extracts them, and
updates literature/parsed/mineru/mapping.json. If a literature note can be
matched by source_pdf, its frontmatter is updated with parsed_* fields.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
import zipfile

import requests
import yaml


APPLY_URL = "https://mineru.net/api/v4/file-urls/batch"
RESULT_URL_TEMPLATE = "https://mineru.net/api/v4/extract-results/batch/{batch_id}"
MAPPING_SCHEMA_VERSION = 1


@dataclass
class PdfJob:
    pdf_path: Path
    rel_pdf: str
    slug: str
    data_id: str
    out_dir: Path
    extract_dir: Path
    note_path: Path | None


def find_vault_root() -> Path:
    return Path(__file__).resolve().parents[1]


def load_env_file(root: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    env_path = root / ".env"
    if not env_path.exists():
        return values
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def get_mineru_key(root: Path) -> str:
    key = os.environ.get("MinerU_Key") or os.environ.get("MINERU_KEY")
    if key:
        return key
    key = load_env_file(root).get("MinerU_Key")
    if key:
        return key
    raise RuntimeError("MinerU_Key not found in environment or .env")


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def rel_path(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root).as_posix()


def slugify(value: str) -> str:
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-")[:80] or "document"


def load_mapping(mapping_path: Path) -> dict:
    if not mapping_path.exists():
        return {
            "schema_version": MAPPING_SCHEMA_VERSION,
            "parser": "MinerU precise parsing API",
            "entries": [],
        }
    return json.loads(mapping_path.read_text(encoding="utf-8"))


def save_mapping(mapping_path: Path, mapping: dict) -> None:
    ensure_dir(mapping_path.parent)
    mapping_path.write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def is_done(mapping: dict, rel_pdf: str) -> bool:
    return any(
        entry.get("pdf") == rel_pdf and entry.get("parser") == "mineru" and entry.get("state") == "done"
        for entry in mapping.get("entries", [])
    )


def upsert_mapping_entry(mapping_path: Path, entry: dict) -> None:
    mapping = load_mapping(mapping_path)
    entries = [
        existing
        for existing in mapping.get("entries", [])
        if not (existing.get("pdf") == entry.get("pdf") and existing.get("parser") == entry.get("parser"))
    ]
    entries.append(entry)
    mapping["schema_version"] = MAPPING_SCHEMA_VERSION
    mapping["parser"] = "MinerU precise parsing API"
    mapping["entries"] = entries
    save_mapping(mapping_path, mapping)


def parse_frontmatter(text: str) -> tuple[dict, str] | None:
    if not text.startswith("---\n"):
        return None
    parts = text.split("---\n", 2)
    if len(parts) < 3:
        return None
    return yaml.safe_load(parts[1]) or {}, parts[2]


def find_matching_note(root: Path, rel_pdf: str, pdf_name: str) -> Path | None:
    notes_dir = root / "literature" / "notes"
    if not notes_dir.exists():
        return None
    for note_path in notes_dir.rglob("*.md"):
        parsed = parse_frontmatter(note_path.read_text(encoding="utf-8"))
        if not parsed:
            continue
        frontmatter, _body = parsed
        source_pdf = str(frontmatter.get("source_pdf", "")).strip()
        if source_pdf == rel_pdf or Path(source_pdf).name == pdf_name:
            return note_path
    return None


def update_note_frontmatter(note_path: Path, fields: dict) -> None:
    text = note_path.read_text(encoding="utf-8")
    parsed = parse_frontmatter(text)
    if not parsed:
        return
    frontmatter, body = parsed
    frontmatter.update(fields)
    dumped = yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False, default_flow_style=False).strip()
    note_path.write_text(f"---\n{dumped}\n---\n{body}", encoding="utf-8")


def safe_extract_zip(zip_path: Path, extract_dir: Path) -> None:
    extract_root = extract_dir.resolve()
    ensure_dir(extract_dir)
    with zipfile.ZipFile(zip_path, "r") as zip_file:
        for info in zip_file.infolist():
            target = (extract_dir / info.filename).resolve()
            if target == extract_root or str(target).startswith(str(extract_root) + os.sep):
                continue
            raise RuntimeError(f"Unsafe zip entry outside extraction directory: {info.filename}")
        zip_file.extractall(extract_dir)


def prepare_jobs(root: Path, pdf_paths: list[Path], force: bool, create_dirs: bool = True) -> list[PdfJob]:
    mapping_path = root / "literature" / "parsed" / "mineru" / "mapping.json"
    mapping = load_mapping(mapping_path)
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    jobs: list[PdfJob] = []
    for pdf_path in pdf_paths:
        pdf_path = pdf_path.resolve()
        if not pdf_path.exists():
            raise FileNotFoundError(pdf_path)
        if pdf_path.suffix.lower() != ".pdf":
            raise ValueError(f"Not a PDF: {pdf_path}")
        rel_pdf = rel_path(root, pdf_path)
        if is_done(mapping, rel_pdf) and not force:
            print(f"skip already parsed: {rel_pdf}")
            continue
        slug = slugify(pdf_path.stem)
        out_dir = root / "literature" / "parsed" / "mineru" / slug
        extract_dir = out_dir / "extracted"
        if force and out_dir.exists() and create_dirs:
            parsed_root = (root / "literature" / "parsed" / "mineru").resolve()
            resolved = out_dir.resolve()
            if resolved == parsed_root or not str(resolved).startswith(str(parsed_root) + os.sep):
                raise RuntimeError(f"Refusing to clear unexpected path: {out_dir}")
            shutil.rmtree(out_dir)
        if create_dirs:
            ensure_dir(extract_dir)
        jobs.append(
            PdfJob(
                pdf_path=pdf_path,
                rel_pdf=rel_pdf,
                slug=slug,
                data_id=f"{slug}-{timestamp}",
                out_dir=out_dir,
                extract_dir=extract_dir,
                note_path=find_matching_note(root, rel_pdf, pdf_path.name),
            )
        )
    return jobs


def request_upload_urls(key: str, jobs: list[PdfJob], args: argparse.Namespace) -> tuple[str, list[str]]:
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
    payload = {
        "files": [{"name": job.pdf_path.name, "data_id": job.data_id, "is_ocr": args.ocr} for job in jobs],
        "model_version": args.model_version,
        "enable_formula": not args.no_formula,
        "enable_table": not args.no_table,
        "language": args.language,
    }
    response = requests.post(APPLY_URL, headers=headers, json=payload, timeout=args.http_timeout)
    response.raise_for_status()
    data = response.json()
    if data.get("code") != 0:
        raise RuntimeError(f"MinerU upload-url request failed: {data.get('msg') or data}")
    urls = data["data"]["file_urls"]
    if len(urls) != len(jobs):
        raise RuntimeError(f"MinerU returned {len(urls)} upload URLs for {len(jobs)} files")
    return data["data"]["batch_id"], urls


def upload_files(jobs: list[PdfJob], upload_urls: list[str], args: argparse.Namespace) -> None:
    for job, upload_url in zip(jobs, upload_urls, strict=True):
        print(f"upload: {job.rel_pdf}")
        with job.pdf_path.open("rb") as file_handle:
            response = requests.put(upload_url, data=file_handle, timeout=args.upload_timeout)
        if response.status_code not in (200, 201, 204):
            raise RuntimeError(f"Upload failed for {job.rel_pdf}: HTTP {response.status_code} {response.text[:300]}")


def poll_results(key: str, batch_id: str, args: argparse.Namespace) -> dict:
    headers = {"Authorization": f"Bearer {key}", "Accept": "*/*"}
    result_url = RESULT_URL_TEMPLATE.format(batch_id=batch_id)
    deadline = time.time() + args.max_wait
    attempt = 0
    while time.time() < deadline:
        attempt += 1
        response = requests.get(result_url, headers=headers, timeout=args.http_timeout)
        response.raise_for_status()
        data = response.json()
        results = (data.get("data") or {}).get("extract_result") or []
        states = [result.get("state", "unknown") for result in results]
        print(f"poll {attempt}: {states or ['no-result-yet']}")
        if results and all(state in ("done", "failed") for state in states):
            return data
        time.sleep(args.poll_interval)
    raise TimeoutError(f"MinerU parsing did not finish within {args.max_wait} seconds")


def index_results_by_job(jobs: list[PdfJob], result_json: dict) -> dict[str, dict]:
    results = (result_json.get("data") or {}).get("extract_result") or []
    by_data_id = {result.get("data_id"): result for result in results if result.get("data_id")}
    by_name = {result.get("file_name"): result for result in results if result.get("file_name")}
    indexed: dict[str, dict] = {}
    for index, job in enumerate(jobs):
        result = by_data_id.get(job.data_id) or by_name.get(job.pdf_path.name)
        if not result and index < len(results):
            result = results[index]
        indexed[job.data_id] = result or {"state": "missing", "err_msg": "No result returned for file"}
    return indexed


def download_and_extract(root: Path, job: PdfJob, result: dict, args: argparse.Namespace) -> dict:
    zip_url = result.get("full_zip_url")
    if not zip_url:
        raise RuntimeError(f"No full_zip_url returned for {job.rel_pdf}")
    zip_path = job.out_dir / "mineru-result.zip"
    ensure_dir(job.out_dir)
    print(f"download: {job.rel_pdf}")
    response = requests.get(zip_url, timeout=args.download_timeout)
    response.raise_for_status()
    zip_path.write_bytes(response.content)
    safe_extract_zip(zip_path, job.extract_dir)
    files = [path for path in job.extract_dir.rglob("*") if path.is_file()]
    markdown_files = [path for path in files if path.suffix.lower() == ".md"]
    json_files = [path for path in files if path.suffix.lower() == ".json"]
    return {
        "zip_url": zip_url,
        "zip_path": rel_path(root, zip_path),
        "parsed_dir": rel_path(root, job.extract_dir),
        "markdown_files": [rel_path(root, path) for path in markdown_files],
        "json_files": [rel_path(root, path) for path in json_files],
    }


def process_results(root: Path, jobs: list[PdfJob], batch_id: str, result_json: dict, args: argparse.Namespace) -> None:
    mapping_path = root / "literature" / "parsed" / "mineru" / "mapping.json"
    indexed = index_results_by_job(jobs, result_json)
    today = datetime.now().date().isoformat()
    for job in jobs:
        result = indexed[job.data_id]
        state = result.get("state")
        entry = {
            "pdf": job.rel_pdf,
            "note": rel_path(root, job.note_path) if job.note_path else None,
            "parser": "mineru",
            "api": "precise_batch_upload",
            "model_version": args.model_version,
            "data_id": job.data_id,
            "batch_id": batch_id,
            "state": state,
            "updated": today,
        }
        if state == "done":
            entry.update(download_and_extract(root, job, result, args))
            if job.note_path:
                update_note_frontmatter(
                    job.note_path,
                    {
                        "parsed_source": "MinerU",
                        "parsed_dir": entry["parsed_dir"],
                        "parsed_markdown": entry["markdown_files"][0] if entry["markdown_files"] else "",
                        "parsed_mapping_id": job.data_id,
                        "parsed_updated": today,
                    },
                )
            print(f"done: {job.rel_pdf}")
        else:
            entry["err_msg"] = result.get("err_msg") or result.get("msg") or "MinerU parsing failed"
            print(f"failed: {job.rel_pdf}: {entry['err_msg']}")
        upsert_mapping_entry(mapping_path, entry)


def resolve_pdf_paths(root: Path, args: argparse.Namespace) -> list[Path]:
    if args.all:
        return sorted((root / "literature" / "pdfs").glob("*.pdf"))
    return [(root / pdf).resolve() if not Path(pdf).is_absolute() else Path(pdf).resolve() for pdf in args.pdfs]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Parse vault PDFs with MinerU and download results.")
    parser.add_argument("pdfs", nargs="*", help="PDF path(s) to parse. Use --all for all PDFs in literature/pdfs.")
    parser.add_argument("--all", action="store_true", help="Parse all PDFs in literature/pdfs that are not done.")
    parser.add_argument("--force", action="store_true", help="Re-parse PDFs even if mapping.json says they are done.")
    parser.add_argument("--dry-run", action="store_true", help="Show selected PDFs without calling MinerU.")
    parser.add_argument("--ocr", action="store_true", help="Enable OCR for scanned PDFs.")
    parser.add_argument("--model-version", default="vlm", help="MinerU model version. Default: vlm.")
    parser.add_argument("--language", default="en", help="Document language hint. Default: en.")
    parser.add_argument("--no-formula", action="store_true", help="Disable formula parsing.")
    parser.add_argument("--no-table", action="store_true", help="Disable table parsing.")
    parser.add_argument("--poll-interval", type=int, default=10, help="Seconds between result polls. Default: 10.")
    parser.add_argument("--max-wait", type=int, default=1800, help="Maximum seconds to wait. Default: 1800.")
    parser.add_argument("--http-timeout", type=int, default=60, help="HTTP timeout for API calls. Default: 60.")
    parser.add_argument("--upload-timeout", type=int, default=300, help="HTTP timeout for uploads. Default: 300.")
    parser.add_argument("--download-timeout", type=int, default=300, help="HTTP timeout for downloads. Default: 300.")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if not args.all and not args.pdfs:
        parser.error("provide PDF path(s), or use --all")
    root = find_vault_root()
    ensure_dir(root / "literature" / "parsed" / "mineru")
    pdf_paths = resolve_pdf_paths(root, args)
    if not pdf_paths:
        print("No PDFs selected.")
        return 0
    jobs = prepare_jobs(root, pdf_paths, args.force, create_dirs=not args.dry_run)
    if not jobs:
        print("No PDFs need parsing.")
        return 0
    print("selected PDFs:")
    for job in jobs:
        print(f"- {job.rel_pdf}")
    if args.dry_run:
        return 0
    key = get_mineru_key(root)
    batch_id, upload_urls = request_upload_urls(key, jobs, args)
    print(f"batch_id: {batch_id}")
    upload_files(jobs, upload_urls, args)
    result_json = poll_results(key, batch_id, args)
    process_results(root, jobs, batch_id, result_json, args)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        raise SystemExit(130)
