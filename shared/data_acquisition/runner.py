"""Shared plumbing for the per-dataset download runners."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from shared.data_acquisition.manifest import ManifestStore, mtime_utc, utc_now
from shared.data_acquisition.readers import make_validator
from shared.data_acquisition.specs import FileSpec
from shared.utilities.download import (
    DEFAULT_USER_AGENT,
    DownloadResult,
    HttpSession,
    default_session,
    download_file,
)


@dataclass
class RunContext:
    """Everything a runner needs: config, root, options, HTTP session and manifests."""

    cfg: dict[str, Any]
    root: Path
    force: bool = False
    dry_run: bool = False
    session: HttpSession | None = None
    manifests: ManifestStore = field(init=False)

    def __post_init__(self) -> None:
        self.manifests = ManifestStore(self.root, self.cfg.get("manifests", {}))

    @property
    def dl(self) -> dict[str, Any]:
        return dict(self.cfg.get("download", {}))

    @property
    def user_agent(self) -> str:
        return str(self.dl.get("user_agent", DEFAULT_USER_AGENT))

    def http(self) -> HttpSession:
        if self.session is None:
            self.session = default_session(self.user_agent)
        return self.session

    def download_kwargs(self) -> dict[str, Any]:
        d = self.dl
        return {
            "timeout": float(d.get("timeout_seconds", 60)),
            "retries": int(d.get("retries", 3)),
            "backoff": float(d.get("backoff_seconds", 2.0)),
            "user_agent": self.user_agent,
        }

    def expected_sha(self, spec: FileSpec) -> str | None:
        return self.manifests.get(spec.module).sha256(spec.path)

    def record(self, spec: FileSpec, result: DownloadResult) -> None:
        """Write provenance for a downloaded (or newly seen) file into its manifest."""
        if self.dry_run or result.status not in ("ok", "skipped"):
            return
        manifest = self.manifests.get(spec.module)
        known = manifest.entries.get(spec.path)
        if result.status == "skipped" and known and known.get("sha256") == result.sha256:
            return
        target = spec.abs_path(self.root)
        manifest.upsert(
            spec.path,
            dataset=spec.dataset,
            required=spec.required,
            url=result.url,
            sha256=result.sha256,
            bytes=result.bytes,
            downloaded_at=utc_now() if result.status == "ok" else mtime_utc(target),
        )
        manifest.save()


def fetch(
    ctx: RunContext,
    spec: FileSpec,
    url: str | None = None,
    lmf_specs: dict[str, tuple[int, int]] | None = None,
) -> DownloadResult:
    """Download one spec with validation, checksum skip and manifest recording."""
    result = download_file(
        url or spec.url,
        spec.abs_path(ctx.root),
        expected_sha256=ctx.expected_sha(spec),
        validator=make_validator(spec, lmf_specs=lmf_specs),
        force=ctx.force,
        dry_run=ctx.dry_run,
        session=None if ctx.dry_run else ctx.http(),
        dataset=spec.dataset,
        required=spec.required,
        **ctx.download_kwargs(),
    )
    ctx.record(spec, result)
    return result
