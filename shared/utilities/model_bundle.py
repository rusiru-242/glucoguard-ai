"""The trained-models bundle: package, verify and install ``models/`` (Phase 12 release).

Model binaries are git-ignored. A release ships them as one zip (``package``), and a deployment
downloads it, checks it and installs it (``install``) before the API starts. Nothing is trusted
on the way:

1. the zip's SHA-256 must equal the pinned value (configs/release.yaml);
2. the zip must hold exactly the files its ``MANIFEST.json`` lists, with safe relative paths,
   each with the listed SHA-256;
3. a JSON file in the bundle (``metadata.json``, ``xai_background.json``) must equal the
   committed one already in the target folder, so a bundle can never change thresholds,
   features or explanation backgrounds behind the code's back;
4. every ``model.joblib`` must match its metadata's ``model_sha256``, and every SHAP background
   record must match its metadata, model and cached parquet (``verify_tree``).

Text files (JSON, Markdown) are hashed with LF line endings (``sha256_text``) and stored with
LF in the zip; binaries are hashed as bytes. The zip is deterministic (sorted, uncompressed
entries with fixed timestamps and permissions; compressed output varies between zlib versions),
so packaging the same models anywhere gives the same SHA-256.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from shared.utilities.download import sha256_file, sha256_text

MANIFEST = "MANIFEST.json"
BUNDLE_FILES = ("model.joblib", "metadata.json", "xai_background.json", "xai_background.parquet")
TEXT_SUFFIXES = {".json", ".md"}
ZIP_TIME = (1980, 1, 1, 0, 0, 0)  # earliest zip timestamp: deterministic archives
MAX_UNPACKED_BYTES = 1024 * 1024 * 1024  # 1 GiB: far above the real bundle (about 20 MB)
HASH_RULE = "text files (.json, .md): SHA-256 of the UTF-8 text with LF line endings; others: bytes"


class BundleError(RuntimeError):
    """The bundle or an installed model failed a check; nothing is trusted after this."""


@dataclass(frozen=True)
class Packaged:
    zip_path: Path
    sha256: str
    files: int
    bytes: int


def file_sha256(path: Path) -> str:
    return sha256_text(path) if path.suffix.lower() in TEXT_SUFFIXES else sha256_file(path)


def _payload(path: Path) -> bytes:
    if path.suffix.lower() in TEXT_SUFFIXES:
        return path.read_text(encoding="utf-8").encode("utf-8")  # LF, whatever the checkout
    return path.read_bytes()


def model_dirs(models_dir: Path) -> list[Path]:
    """Every model folder (one holding a metadata.json), sorted."""
    return sorted(p.parent for p in models_dir.rglob("metadata.json"))


def verify_tree(models_dir: Path, require_parquet: bool = True) -> list[str]:
    """Problems with the installed models; an empty list means every check passed."""
    problems: list[str] = []
    dirs = model_dirs(models_dir)
    if not dirs:
        return [f"{models_dir}: no model folders (metadata.json) found"]
    for d in dirs:
        rel = d.relative_to(models_dir).as_posix()
        meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
        model = d / "model.joblib"
        if not model.is_file():
            problems.append(f"{rel}: model.joblib missing")
        elif sha256_file(model) != meta.get("model_sha256"):
            problems.append(f"{rel}: model.joblib does not match metadata.json (model_sha256)")
        bg = d / "xai_background.json"
        if not bg.is_file():
            continue  # models without explanations (survival, research variants)
        rec = json.loads(bg.read_text(encoding="utf-8"))
        if rec.get("metadata_sha256") != sha256_text(d / "metadata.json"):
            problems.append(f"{rel}: xai_background.json was built for another metadata.json")
        if rec.get("model_sha256") != meta.get("model_sha256"):
            problems.append(f"{rel}: xai_background.json was built for another model")
        parquet = d / "xai_background.parquet"
        if parquet.is_file():
            if sha256_file(parquet) != rec.get("parquet_sha256"):
                problems.append(f"{rel}: xai_background.parquet does not match its record")
        elif require_parquet:
            problems.append(f"{rel}: xai_background.parquet missing")
    return problems


def bundle_members(models_dir: Path) -> list[Path]:
    """The files a bundle carries, relative to ``models_dir``, sorted."""
    out = []
    for d in model_dirs(models_dir):
        out += [(d / n).relative_to(models_dir) for n in BUNDLE_FILES if (d / n).is_file()]
    return sorted(out, key=lambda p: p.as_posix())


def _zipinfo(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=ZIP_TIME)
    info.compress_type = zipfile.ZIP_STORED  # no compression: zlib versions differ in output
    info.external_attr = 0o644 << 16
    info.create_system = 3  # unix: the same bytes on every OS
    return info


def package(models_dir: Path, out_zip: Path, version: str) -> Packaged:
    """Check ``models_dir`` and write the deterministic bundle zip."""
    problems = verify_tree(models_dir)
    if problems:
        raise BundleError("refusing to package inconsistent models:\n  " + "\n  ".join(problems))
    members = bundle_members(models_dir)
    manifest: dict[str, Any] = {
        "name": "glucoguard-models",
        "version": version,
        "hash_rule": HASH_RULE,
        "files": {
            m.as_posix(): {
                "sha256": file_sha256(models_dir / m),
                "bytes": len(_payload(models_dir / m)),
            }
            for m in members
        },
    }
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_zip.with_suffix(".zip.tmp")
    with zipfile.ZipFile(tmp, "w") as zf:
        zf.writestr(_zipinfo(MANIFEST), json.dumps(manifest, indent=1, sort_keys=True) + "\n")
        for m in members:
            zf.writestr(_zipinfo(m.as_posix()), _payload(models_dir / m))
    _replace(tmp, out_zip)
    total = sum(f["bytes"] for f in manifest["files"].values())
    return Packaged(out_zip, sha256_file(out_zip), len(members), total)


def _replace(src: Path, dst: Path, attempts: int = 10) -> None:
    """os.replace, retried briefly: on Windows a virus scanner may hold a new file open."""
    for i in range(attempts):
        try:
            src.replace(dst)
            return
        except PermissionError:
            if i == attempts - 1:
                raise
            time.sleep(0.5)


def _safe_name(name: str) -> bool:
    p = PurePosixPath(name)
    return (
        bool(name)
        and not p.is_absolute()
        and ".." not in p.parts
        and "\\" not in name
        and ":" not in name
    )


def install(zip_path: Path, expected_sha256: str, dest: Path) -> list[str]:
    """Verify the bundle and install it into ``dest`` (see the module doc for the checks).

    Returns the installed paths. Raises BundleError (and leaves ``dest`` unchanged) on any
    failed check before the copy; after the copy, ``verify_tree`` must pass or BundleError.
    """
    actual = sha256_file(zip_path)
    if actual != expected_sha256.lower():
        raise BundleError(f"bundle SHA-256 {actual} != pinned {expected_sha256}")
    with tempfile.TemporaryDirectory(prefix="glucoguard_models_") as tmp_name:
        staging = Path(tmp_name)
        with zipfile.ZipFile(zip_path) as zf:
            infos = zf.infolist()
            names = [i.filename for i in infos]
            if len(names) != len(set(names)):
                raise BundleError("bundle has duplicate entries")
            if MANIFEST not in names:
                raise BundleError(f"bundle has no {MANIFEST}")
            if sum(i.file_size for i in infos) > MAX_UNPACKED_BYTES:
                raise BundleError("bundle unpacks to more than the size limit")
            manifest = json.loads(zf.read(MANIFEST).decode("utf-8"))
            listed = set(manifest.get("files", {}))
            present = set(names) - {MANIFEST}
            if listed != present:
                raise BundleError(
                    f"bundle contents differ from its manifest: missing {sorted(listed - present)}"
                    f", unlisted {sorted(present - listed)}"
                )
            for name in sorted(present):
                if not _safe_name(name) or PurePosixPath(name).name not in BUNDLE_FILES:
                    raise BundleError(f"unexpected bundle entry {name!r}")
                target = staging / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zf.read(name))
                if file_sha256(target) != manifest["files"][name]["sha256"]:
                    raise BundleError(f"{name}: SHA-256 differs from the bundle manifest")
        for name in sorted(present):
            committed = dest / name
            if (
                name.endswith(".json")
                and committed.is_file()
                and sha256_text(committed) != sha256_text(staging / name)
            ):
                raise BundleError(f"{name}: differs from the committed file")
        problems = verify_tree(staging)
        if problems:
            raise BundleError("bundle models fail their checks:\n  " + "\n  ".join(problems))
        installed = []
        for name in sorted(present):
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(staging / name, target.with_name(target.name + ".tmp"))
            _replace(target.with_name(target.name + ".tmp"), target)
            installed.append(name)
    problems = verify_tree(dest)
    if problems:
        raise BundleError("installed models fail their checks:\n  " + "\n  ".join(problems))
    return installed


__all__ = [
    "BUNDLE_FILES",
    "MANIFEST",
    "BundleError",
    "Packaged",
    "bundle_members",
    "file_sha256",
    "install",
    "model_dirs",
    "package",
    "verify_tree",
]
