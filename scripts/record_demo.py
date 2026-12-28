"""Record a genuine end-to-end browser walkthrough of CohortGuard into CohortGuard_Demo.mp4."""

from __future__ import annotations

import subprocess
import tempfile
import time
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

TARGET_URL = "https://cohortguard.vercel.app/"


def record_walkthrough(output_mp4: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="cg_rec_") as tmp_dir:
        video_dir = Path(tmp_dir)
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            context = browser.new_context(
                viewport={"width": 1280, "height": 800},
                record_video_dir=str(video_dir),
                record_video_size={"width": 1280, "height": 800},
            )
            page = context.new_page()

            # 1. Open live deployed app (Research & Proof)
            page.goto(TARGET_URL, wait_until="networkidle")
            time.sleep(5)

            # Click Re-Run Research Query & scroll to Research Proof Card
            page.click("#run-research-btn")
            time.sleep(5)
            page.evaluate("window.scrollTo({top: 420, behavior: 'smooth'})")
            time.sleep(6)
            page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
            time.sleep(2)

            # 2. Cohort Explorer: allowed multi-filter AND query
            page.click("button[data-tab='explorer']")
            time.sleep(3)
            page.click("button[data-preset='combo']")
            time.sleep(3)
            page.click("#cohort-form button[type='submit']")
            time.sleep(6)

            # Small cohort (<10) suppression test -> HTTP 403 COHORT_TOO_SMALL
            page.click("button[data-preset='small']")
            time.sleep(3)
            page.click("#cohort-form button[type='submit']")
            time.sleep(6)

            # 3. Data Quality & 4-table row conservation
            page.click("button[data-tab='quality']")
            time.sleep(8)

            # 4. Privacy & Bad-Input Lab (all 5 scenarios)
            page.click("button[data-tab='privacy']")
            time.sleep(3)
            for scen in ("wrong_unit", "impossible_date", "orphan_patient", "small_cohort", "sql_injection"):
                page.click(f"button[data-scenario='{scen}']")
                page.locator("#demo-result code", has_text=scen).wait_for(timeout=15000)
                time.sleep(4)

            # 5. Methodology & Threat Model
            page.click("button[data-tab='methodology']")
            time.sleep(7)

            # Return to Research & Proof for closing frame
            page.click("button[data-tab='research']")
            time.sleep(4)

            video_path = page.video.path()
            context.close()
            browser.close()

        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run(
            [
                ffmpeg_exe,
                "-y",
                "-i",
                str(video_path),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(output_mp4),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    out = root / "CohortGuard_Demo.mp4"
    record_walkthrough(out)
    print(f"Saved {out} ({out.stat().st_size} bytes)")
