"""Free GPU video on Kaggle: animate a whole day's scene images in one notebook run.

Flow: upload the images + prompts as a private Kaggle dataset version -> push the worker notebook
(kaggle_worker/worker.py, LTX-Video 2B distilled on Kaggle's free 2x T4) -> wait -> download the
clips. Kaggle gives ~30 free GPU hours a week; one day of 5 Shorts uses well under one hour.

Credentials: KAGGLE_USERNAME + KAGGLE_KEY environment variables (GitHub secrets), or
secrets/kaggle.json locally. Nothing here raises on Kaggle problems: run() returns the clips it got,
and the pipeline falls back to Hugging Face / animated stills for the rest.
"""

import json
import os
import shutil
import tempfile
import time
from pathlib import Path

from woww_autopilot import config  # noqa: F401  (loads .env)
from woww_autopilot.config import ROOT

WORKER = ROOT / "kaggle_worker" / "worker.py"
DATASET = "woww-video-jobs"
KERNEL = "woww-video-gpu"


def _api():
    secrets = ROOT / "secrets" / "kaggle.json"
    if not (os.getenv("KAGGLE_USERNAME") and os.getenv("KAGGLE_KEY")) and secrets.exists():
        os.environ.setdefault("KAGGLE_CONFIG_DIR", str(secrets.parent))
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    return api


def available() -> bool:
    return bool(os.getenv("KAGGLE_USERNAME") and os.getenv("KAGGLE_KEY")) or (ROOT / "secrets" / "kaggle.json").exists()


def _status(api, ref: str) -> str:
    try:
        result = api.kernels_status(ref)
        text = getattr(result, "status", None) or (result.get("status") if isinstance(result, dict) else result)
        return str(text).upper().rsplit(".", 1)[-1]
    except Exception as error:
        return f"UNKNOWN ({error})"


class KaggleVideoBatch:
    def __init__(self, queue_timeout_min: float = 5, run_timeout_min: float = 70, log=print):
        self.api = _api()
        self.user = self.api.get_config_value("username") or os.getenv("KAGGLE_USERNAME")
        self.queue_timeout = queue_timeout_min * 60
        self.run_timeout = run_timeout_min * 60
        self.log = log

    # ------------------------------------------------------------------ dataset
    def _upload_dataset(self, folder: Path) -> None:
        ref = f"{self.user}/{DATASET}"
        (folder / "dataset-metadata.json").write_text(json.dumps(
            {"title": DATASET, "id": ref, "licenses": [{"name": "CC0-1.0"}]}))
        exists = True
        try:
            self.api.dataset_status(ref)
        except Exception:
            exists = False
        if exists:
            self.api.dataset_create_version(str(folder), "daily jobs", quiet=True, delete_old_versions=True)
        else:
            self.api.dataset_create_new(str(folder), public=False, quiet=True)
        deadline = time.time() + 600
        while time.time() < deadline:
            status = str(self.api.dataset_status(ref)).lower()
            if "ready" in status:
                return
            time.sleep(10)
        raise RuntimeError("Kaggle dataset did not become ready")

    # ------------------------------------------------------------------ kernel
    def _push(self, slug: str, folder: Path) -> str:
        ref = f"{self.user}/{slug}"
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy(WORKER, folder / "run.py")
        (folder / "kernel-metadata.json").write_text(json.dumps({
            "id": ref, "title": slug, "code_file": "run.py", "language": "python",
            "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_internet": True,
            "dataset_sources": [f"{self.user}/{DATASET}"], "competition_sources": [], "kernel_sources": [],
        }))
        self.api.kernels_push(str(folder))
        return ref

    def _wait_for_start(self, ref: str) -> str:
        start = time.time()
        while time.time() - start < self.queue_timeout:
            status = _status(self.api, ref)
            if "QUEUED" not in status:
                return status
            time.sleep(20)
        return "QUEUED"

    def _wait_for_end(self, ref: str) -> str:
        start = time.time()
        while time.time() - start < self.run_timeout:
            status = _status(self.api, ref)
            if any(s in status for s in ("COMPLETE", "ERROR", "CANCEL")):
                return status
            time.sleep(30)
        return "TIMEOUT"

    # ------------------------------------------------------------------ public
    def run(self, jobs: list[dict]) -> dict[str, Path]:
        """jobs: [{"id", "image": Path, "prompt", "output": Path}] -> {id: clip path} for clips made."""
        self.summary = {"jobs": len(jobs), "made": 0, "status": "not started"}
        if not jobs:
            return {}
        work = Path(tempfile.mkdtemp(prefix="kaggle_video_"))
        try:
            data = work / "data"
            data.mkdir()
            spec = []
            for job in jobs:
                name = f"{job['id']}{Path(job['image']).suffix}"
                shutil.copy(job["image"], data / name)
                spec.append({"id": job["id"], "image": name, "prompt": job["prompt"],
                             "width": job.get("width", 480), "height": job.get("height", 832),
                             "frames": job.get("frames", 97)})
            (data / "jobs.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
            shutil.copy(WORKER, data / "worker.py")   # the notebook runs each Short's clips in a fresh process of it
            self.log(f"  Kaggle: uploading {len(jobs)} jobs ...")
            self._upload_dataset(data)

            # A new version of a notebook whose last run just finished can sit in Kaggle's queue for
            # a long time, while a brand-new notebook starts at once: use a fresh name per run and
            # delete it afterwards.
            # A queued run can stay stuck for hours, while deleting it and pushing a fresh one
            # usually starts at once: retry a few times.
            # A notebook pushed right after a new dataset version can start before the data is
            # mounted and die at once (Dec 14, 16, 18): give Kaggle a minute first.
            time.sleep(60)
            pushed: list[str] = []
            self._pushed = pushed
            for run_no in range(2):   # a second, fresh run if the first died without any result
                ref, status = None, "QUEUED"
                for attempt in range(4):
                    slug = f"{KERNEL}-{time.strftime('%Y%m%d-%H%M%S')}"
                    ref = self._push(slug, work / f"kernel{run_no}{attempt}")
                    pushed.append(ref)
                    self.log(f"  Kaggle: pushed {ref}, waiting for a GPU ...")
                    status = self._wait_for_start(ref)
                    if status != "QUEUED":
                        break
                    self.log("  Kaggle: still queued; deleting it and trying a fresh notebook ...")
                    try:
                        self.api.kernels_delete(ref, no_confirm=True)
                    except Exception:
                        pass
                if status == "QUEUED":
                    raise RuntimeError("Kaggle GPU queue did not start")
                self.log(f"  Kaggle: running ({ref}) ...")
                status = self._wait_for_end(ref)
                self.log(f"  Kaggle: {status}")
                self.summary["status"] = status

                out = work / f"out{run_no}"
                out.mkdir()
                self.api.kernels_output(ref, str(out), quiet=True)
                report_file = next(out.rglob("report.json"), None)
                report = json.loads(report_file.read_text()) if report_file else {}
                if report.get("jobs") or "ERROR" not in status or run_no:
                    break
                self.log("  [yellow]Kaggle: the notebook died before making any clip; trying once more ...[/yellow]")
                self.summary["first_run_log"] = "".join(
                    f.read_text(encoding="utf-8", errors="replace") for f in out.rglob("*.log"))[-800:]
            log_dir = ROOT / "outputs" / "kaggle_logs"          # kept for debugging (git-ignored)
            log_dir.mkdir(parents=True, exist_ok=True)
            for f in out.rglob("*.log"):
                shutil.copy(f, log_dir / f"{ref.split('/')[-1]}.log")
                # The runner's files are lost after the job: keep the end of the log in the day's state.
                self.summary["log_tail"] = f.read_text(encoding="utf-8", errors="replace")[-1500:]
            for job_id, info in report.get("jobs", {}).items():
                if not info.get("ok"):
                    self.log(f"  [yellow]Kaggle job {job_id} failed: {info.get('error', '')[:300]}[/yellow]")
            made = {}
            for job in jobs:
                clip = next(out.rglob(f"{job['id']}.mp4"), None)
                if clip and clip.stat().st_size > 10_000:
                    Path(job["output"]).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(clip, job["output"])
                    made[job["id"]] = Path(job["output"])
            self.summary.update(made=len(made), gpu_seconds=report.get("total_seconds"),
                                failed={k: v.get("error", "")[:160] for k, v in report.get("jobs", {}).items() if not v.get("ok")})
            self.log(f"  Kaggle: {len(made)}/{len(jobs)} clips "
                     f"(total {report.get('total_seconds', '?')} s on GPU)")
            return made
        except Exception as error:
            self.log(f"  [yellow]Kaggle video failed: {error}[/yellow]")
            self.summary["error"] = str(error)[:300]
            return {}
        finally:
            for ref in getattr(self, "_pushed", []):   # keep the Kaggle account tidy
                try:
                    self.api.kernels_delete(ref, no_confirm=True)
                except Exception:
                    pass
            shutil.rmtree(work, ignore_errors=True)
