"""Optional ClamAV malware scanning hook that degrades gracefully when absent."""

import shutil
import subprocess
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class VirusScanResult:
    """Outcome of optional virus scan."""

    status: Literal["clean", "infected", "skipped"]
    detail: str


def scan_bytes_with_clamav(data: bytes, *, enabled: bool) -> VirusScanResult:
    """Scan uploaded bytes via ClamAV CLI if enabled and installed."""
    if not enabled:
        return VirusScanResult(status="skipped", detail="ClamAV scanning disabled.")

    scanner = shutil.which("clamdscan") or shutil.which("clamscan")
    if scanner is None:
        return VirusScanResult(
            status="skipped",
            detail="ClamAV binary not installed; scan skipped.",
        )

    try:
        proc = subprocess.run(
            [scanner, "--no-summary", "-"],
            input=data,
            capture_output=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return VirusScanResult(
            status="skipped",
            detail="ClamAV execution unavailable; scan skipped.",
        )

    if proc.returncode == 0:
        return VirusScanResult(status="clean", detail="No malware detected.")
    if proc.returncode == 1:
        return VirusScanResult(status="infected", detail="Malware signature detected.")

    return VirusScanResult(
        status="skipped",
        detail=f"ClamAV returned status {proc.returncode}; scan skipped.",
    )
