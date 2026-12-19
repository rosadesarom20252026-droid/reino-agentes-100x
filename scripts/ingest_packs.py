#!/usr/bin/env python3
"""
REINO DESIGN — MULTI-PACK LIGHTWEIGHT INGESTER (Packs 6, 7, 8 ... 500+ PSDs)
Downloads Google Drive ZIP packs one by one, extracts ONLY fast embedded previews
and binary PSD metadata (layers, fonts, colors, blend modes, effects), cleans up
raw heavy PSDs to save disk space, and merges all packs into dna_master_100x.json.

Usage:
  python3 ingest_packs.py "pack6=https://drive.google.com/file/d/FILE_ID/view" "pack7=..."
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from dissect_psds import aggregate_dna, _worker_dissect
from concurrent.futures import ProcessPoolExecutor, as_completed
import os

ROOT = Path("/home/antigravity/reino-agentes-100x")
DNA_DIR = ROOT / "dna"
PREVIEWS_DIR = ROOT / "previews"
TMP_DIR = Path("/tmp/reino_pack_ingest")


def extract_drive_id(url_or_id: str) -> str:
    m = re.search(r"/d/([a-zA-Z0-9_-]{15,})", url_or_id)
    if m:
        return m.group(1)
    m = re.search(r"id=([a-zA-Z0-9_-]{15,})", url_or_id)
    if m:
        return m.group(1)
    return url_or_id.strip()


def download_drive_zip(file_id: str, dest: Path):
    url = f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"
    subprocess.run(["curl", "-sS", "-L", "-C", "-", "-o", str(dest), url], check=True)


def main():
    if len(sys.argv) < 2:
        print("Usage: ingest_packs.py pack6=<drive_url> [pack7=<drive_url> ...]")
        sys.exit(1)

    DNA_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    dossier_path = DNA_DIR / "posters_dossier.json"
    existing = json.loads(dossier_path.read_text(encoding="utf-8")) if dossier_path.exists() else []
    seen_keys = {(d.get("pack", "pack_451_504"), d["filename"]) for d in existing}

    for arg in sys.argv[1:]:
        if "=" in arg:
            pack_name, raw_url = arg.split("=", 1)
        else:
            pack_name, raw_url = "pack_extra", arg
        fid = extract_drive_id(raw_url)
        pack_tmp = TMP_DIR / pack_name
        pack_tmp.mkdir(parents=True, exist_ok=True)
        zip_path = pack_tmp / f"{pack_name}.zip"
        ext_dir = pack_tmp / "extracted"
        ext_dir.mkdir(parents=True, exist_ok=True)

        print(f"\n=== [{pack_name}] Downloading Drive ID {fid} ===")
        download_drive_zip(fid, zip_path)
        print(f"=== [{pack_name}] Unzipping {zip_path.stat().st_size / (1024**3):.2f} GB ===")
        subprocess.run(["unzip", "-qo", str(zip_path), "-d", str(ext_dir)], check=True)

        psds = sorted([p for p in ext_dir.rglob("*") if p.is_file() and p.suffix.lower() in (".psd", ".psb") and "__MACOSX" not in str(p)])
        print(f"=== [{pack_name}] Dissecting {len(psds)} PSDs (lightweight preview + metadata) ===")

        workers = min(4, os.cpu_count() or 2)
        added = 0
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(_worker_dissect, (p, PREVIEWS_DIR)): p for p in psds}
            for fut in as_completed(futs):
                status, payload = fut.result()
                if status == "ok":
                    payload["pack"] = pack_name
                    key = (pack_name, payload["filename"])
                    if key not in seen_keys:
                        existing.append(payload)
                        seen_keys.add(key)
                        added += 1

        print(f"=== [{pack_name}] Added {added} PSDs! Cleaning temporary heavy files... ===")
        shutil.rmtree(pack_tmp, ignore_errors=True)

    existing.sort(key=lambda d: (d.get("pack", "pack_451_504"), d["art_id"]))
    dna_master = aggregate_dna(existing)
    dossier_path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    (DNA_DIR / "dna_master_100x.json").write_text(json.dumps(dna_master, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nALL DONE! Unified Super-DNA now has {len(existing)} dissected PSDs.")


if __name__ == "__main__":
    main()
