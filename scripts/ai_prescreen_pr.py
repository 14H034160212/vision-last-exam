#!/usr/bin/env python3
"""Read-only GPT API 5-pillar pre-screen & offline calibration tool for VLE new-task PRs.

Security & cost guarantees:
- Never checks out or executes untrusted PR code on the host.
- Reads PR metadata and task files strictly via GitHub REST API (or local task dir).
- Uses the single-source-of-truth rubric at:
  .agents/skills/vle-review-pr/references/prescreen_rubric.md
- Supports `--calibrate` to benchmark AI verdicts against real human reviews offline
  before enabling automated `waiting-on-author` bounces in CI.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RUBRIC_PATH = REPO_ROOT / ".agents" / "skills" / "vle-review-pr" / "references" / "prescreen_rubric.md"
REGISTRY_PATH = REPO_ROOT / "registry.json"
DEFAULT_REPO = "vision-last-exam/vision-last-exam"

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import prescreen_media as pm  # noqa: E402

VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
MAX_TEXT_CHARS = 9000
MAX_MEDIA_DOWNLOAD_BYTES = 25 * 1024 * 1024
PRESCREEN_MARKER = "<!-- vle-ai-prescreen-v1 -->"
BOUNCE_MARKER_PREFIX = "<!-- vle-ai-prescreen-v1-bounce:"
SKIP_LABEL = "skip-ai-prescreen"


def clean_env() -> dict[str, str]:
    env = dict(os.environ)
    raw = env.get("https_proxy") or env.get("HTTPS_PROXY") or env.get("http_proxy") or ""
    clean = raw.strip().replace("\r", "").replace("\n", "")
    if clean:
        for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
            env[k] = clean
    return env


def gh_api_json(
    endpoint: str,
    env: dict[str, str],
    paginate: bool = False,
    method: str = "GET",
    payload: dict | None = None,
) -> object:
    cmd = ["gh", "api", endpoint, "--method", method]
    if paginate:
        cmd.extend(["--paginate", "--slurp"])
    stdin_text = None
    if payload is not None:
        cmd.extend(["--input", "-"])
        stdin_text = json.dumps(payload)
    for attempt in range(3):
        try:
            out = subprocess.check_output(cmd, env=env, input=stdin_text, text=True)
            break
        except subprocess.CalledProcessError:
            if attempt == 2:
                raise
            time.sleep(1.5)
    data = json.loads(out) if out.strip() else None
    if paginate and isinstance(data, list) and all(isinstance(p, list) for p in data):
        return [x for p in data for x in p]
    return data


def load_frozen_v01_ids() -> set[str]:
    if not REGISTRY_PATH.is_file():
        return set()
    try:
        reg = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        return set(reg.get("releases", {}).get("v0.1", {}).get("tasks", {}).keys())
    except Exception:
        return set()


def lookup_unique_open_pr(repo: str, sha: str, head_repo: str, head_ref: str, env: dict[str, str]) -> int | None:
    if not sha or not head_repo or not head_ref or "/" not in head_repo:
        return None
    from urllib.parse import quote

    owner = head_repo.split("/", 1)[0]
    head_query = quote(f"{owner}:{head_ref}", safe="")
    prs = gh_api_json(f"repos/{repo}/pulls?state=open&head={head_query}&per_page=100", env, paginate=True) or []
    if not isinstance(prs, list):
        return None
    matches = [
        int(p["number"])
        for p in prs
        if p.get("state") == "open"
        and (p.get("head") or {}).get("sha") == sha
        and ((p.get("head") or {}).get("repo") or {}).get("full_name") == head_repo
        and (p.get("head") or {}).get("ref") == head_ref
    ]
    return matches[0] if len(matches) == 1 else None


def check_apply_eligibility(
    repo: str,
    pr_number: int,
    env: dict[str, str],
    *,
    force: bool = False,
) -> tuple[bool, str]:
    """Return (eligible, reason) before spending LLM tokens on an automated --apply run."""
    pr = gh_api_json(f"repos/{repo}/pulls/{pr_number}", env)
    if not isinstance(pr, dict) or pr.get("state") != "open":
        return False, "PR is not open"
    if pr.get("draft"):
        return False, "PR is a draft"
    labels = {str(lbl.get("name") or "") for lbl in (pr.get("labels") or [])}
    if "design-todo" in labels:
        return False, "PR has design-todo hold"
    if not force and SKIP_LABEL in labels:
        return False, f"PR has {SKIP_LABEL} label"

    files = gh_api_json(f"repos/{repo}/pulls/{pr_number}/files?per_page=100", env, paginate=True) or []
    filenames = [f["filename"] for f in files if isinstance(f, dict) and f.get("filename")]  # type: ignore[union-attr]
    touched_tasks = sorted({fn.split("/")[1] for fn in filenames if fn.startswith("tasks/") and len(fn.split("/")) >= 3})
    outside_task_files = [fn for fn in filenames if not (fn.startswith("tasks/") and len(fn.split("/")) >= 3)]
    if len(touched_tasks) != 1 or outside_task_files:
        return False, "not a single-task PR"
    if touched_tasks[0] in load_frozen_v01_ids():
        return False, "existing frozen v0.1 task-fix PR"

    if not force:
        if pr.get("requested_reviewers"):
            return False, "already has requested reviewers"
        reviews = gh_api_json(f"repos/{repo}/pulls/{pr_number}/reviews?per_page=100", env, paginate=True) or []
        author_low = str((pr.get("user") or {}).get("login") or "").lower()
        for r in reviews:  # type: ignore[union-attr]
            u = str((r.get("user") or {}).get("login") or "")
            if u and u.lower() != author_low and not u.endswith("[bot]") and r.get("state") in {"APPROVED", "CHANGES_REQUESTED"}:
                return False, "already has human review"
        comments = gh_api_json(f"repos/{repo}/issues/{pr_number}/comments?per_page=100", env, paginate=True) or []
        for c in comments:  # type: ignore[union-attr]
            if PRESCREEN_MARKER in str(c.get("body") or ""):
                return False, "already pre-screened once (anti-loop guarantee)"

    return True, "eligible"


def render_prescreen_comment(bundle: dict, verdict: dict) -> tuple[str, bool]:
    """Render a polite PR comment and return (markdown_body, is_bounce)."""
    author = bundle.get("author") or "contributor"
    head_sha = bundle.get("head_sha") or ""
    rec = str(verdict.get("recommendation") or "").upper()
    fixes = [x for x in (verdict.get("actionable_fixes") or []) if isinstance(x, dict)]
    raw_advisory = verdict.get("advisory_notes") or []
    advisory_lines: list[str] = []
    for ad in raw_advisory:
        if isinstance(ad, str) and ad.strip():
            advisory_lines.append(ad.strip())
        elif isinstance(ad, dict):
            rule = str(ad.get("rule_ref") or ad.get("rule") or ad.get("code") or "Advisory").strip()
            note = str(ad.get("note") or ad.get("issue") or ad.get("evidence") or "").strip()
            if note:
                advisory_lines.append(f"**{rule}:** {note}")
    eye_checks = [str(x).strip() for x in (verdict.get("human_eye_checks") or []) if str(x).strip()]
    tier = str(verdict.get("provisional_tier") or "-")
    closest = str(verdict.get("closest_v01_task") or "").strip()
    summary = str(verdict.get("one_line_summary") or "").strip()

    is_bounce = (rec == "BOUNCE_FOR_FIX") and bool(fixes)
    lines = [PRESCREEN_MARKER]
    if is_bounce and head_sha:
        lines.append(f"{BOUNCE_MARKER_PREFIX}{head_sha} -->")

    if is_bounce:
        lines.extend(
            [
                f"Hi @{author}, thank you for contributing this task to VLE! "
                "To help our volunteer reviewers focus on the raw media and scientific design, "
                "we ran an automated initial checklist and found the following item(s) to address before reviewer assignment:",
                "",
            ]
        )
        for idx, fx in enumerate(fixes, 1):
            rule = str(fx.get("rule_ref") or fx.get("rule") or fx.get("code") or "TASK_DESIGN.md").strip()
            loc = str(fx.get("location") or "").strip()
            issue = str(fx.get("issue") or fx.get("evidence") or fx.get("message") or "").strip().rstrip(".")
            how = str(fx.get("how_to_fix") or "").strip().rstrip(".")
            detail = f"{issue}. {how}." if (issue and how) else (f"{issue}." if issue else f"{how}.")
            loc_str = f" (`{loc}`)" if loc else ""
            lines.append(f"{idx}. **{rule}**{loc_str}: {detail}")
        lines.extend(
            [
                "",
                "This automated check runs **at most once per PR** (no automated rejection loops). "
                "Once you push an updated commit—or reply below if any item looks mistaken or already addressed—this PR will automatically route to a human reviewer.",
            ]
        )
    else:
        lines.extend(
            [
                f"Automated pre-screen passed for `{head_sha[:7]}` (routing to human reviewer).",
                "",
            ]
        )

    if summary or advisory_lines or eye_checks or closest:
        lines.extend(
            [
                "",
                "<details>",
                f"<summary><strong>Reviewer Notes</strong> (provisional tier: <code>{tier}</code>)</summary>",
                "",
            ]
        )
        if summary:
            lines.append(f"- **Summary:** {summary}")
        if closest:
            lines.append(f"- **Closest v0.1 reference:** {closest}")
        if advisory_lines:
            lines.append("- **Advisory notes (human judgment):**")
            for item in advisory_lines:
                lines.append(f"  - {item}")
        if eye_checks:
            lines.append("- **Suggested human-eye media checks:**")
            for chk in eye_checks[:6]:
                lines.append(f"  - {chk}")
        lines.extend(["", "</details>"])

    return "\n".join(lines).strip() + "\n", is_bounce


def apply_prescreen_result(repo: str, bundle: dict, verdict: dict, env: dict[str, str], dry_run: bool = False) -> bool:
    """Post the pre-screen comment and return whether the PR was bounced."""
    body, is_bounce = render_prescreen_comment(bundle, verdict)
    pr_num = bundle["number"]
    action = "BOUNCE" if is_bounce else "PASS"
    print(f"PR #{pr_num}: AI pre-screen -> {action}", file=sys.stderr)
    if not dry_run:
        gh_api_json(
            f"repos/{repo}/issues/{pr_num}/comments",
            env,
            method="POST",
            payload={"body": body},
        )
    return is_bounce


def fetch_github_file_text(repo: str, path: str, ref: str, env: dict[str, str], max_chars: int = MAX_TEXT_CHARS) -> str:
    try:
        obj = gh_api_json(f"repos/{repo}/contents/{path}?ref={ref}", env)
        if isinstance(obj, dict) and obj.get("content"):
            raw = base64.b64decode(obj["content"]).decode("utf-8", errors="replace")
            if len(raw) > max_chars:
                return raw[:max_chars] + f"\n...[truncated {len(raw) - max_chars} chars]..."
            return raw
    except Exception:
        pass
    return ""


def fetch_github_raw_bytes(download_url: str, env: dict[str, str], max_bytes: int = MAX_MEDIA_DOWNLOAD_BYTES) -> bytes | None:
    if not download_url:
        return None
    try:
        proc = subprocess.run(
            ["curl", "-fsSL", "--max-time", "25", download_url],
            env=env,
            capture_output=True,
            check=True,
        )
        if len(proc.stdout) <= max_bytes:
            return proc.stdout
    except Exception:
        pass
    return None


def same_domain_summary(task_id: str) -> str:
    prefix = task_id.split("-")[0]
    lines: list[str] = []
    if REGISTRY_PATH.is_file():
        try:
            reg = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
            frozen = reg.get("releases", {}).get("v0.1", {}).get("tasks", {})
            for tid in sorted(frozen):
                if tid.startswith(f"{prefix}-"):
                    tpath = REPO_ROOT / "tasks" / tid / "task.toml"
                    desc = ""
                    cap = ""
                    if tpath.is_file():
                        try:
                            cfg = tomllib.loads(tpath.read_text(encoding="utf-8"))
                            desc = str(cfg.get("task", {}).get("description", "")).strip()[:140]
                            cap = str(cfg.get("metadata", {}).get("capability", "")).strip()
                        except Exception:
                            pass
                    lines.append(f"- {tid} ({cap}): {desc}")
        except Exception:
            pass
    return "\n".join(lines[:25]) or "(no existing v0.1 tasks in this domain prefix)"


def collect_pr_bundle(repo: str, pr_number: int, env: dict[str, str], include_media: bool = True) -> dict:
    pr = gh_api_json(f"repos/{repo}/pulls/{pr_number}", env)
    assert isinstance(pr, dict), f"PR #{pr_number} not found"
    head_sha = (pr.get("head") or {}).get("sha") or ""
    files = gh_api_json(f"repos/{repo}/pulls/{pr_number}/files?per_page=100", env, paginate=True) or []
    filenames = [f["filename"] for f in files]  # type: ignore[index]
    touched_tasks = sorted({fn.split("/")[1] for fn in filenames if fn.startswith("tasks/") and len(fn.split("/")) >= 3})
    task_id = touched_tasks[0] if len(touched_tasks) == 1 else ""

    # Real human review summary (for calibration benchmarking)
    reviews = gh_api_json(f"repos/{repo}/pulls/{pr_number}/reviews?per_page=100", env, paginate=True) or []
    author_low = ((pr.get("user") or {}).get("login") or "").lower()
    human_reviews: dict[str, dict] = {}
    for r in reviews:  # type: ignore[union-attr]
        u = (r.get("user") or {}).get("login") or ""
        st = r.get("state") or ""
        if not u or u.lower() == author_low or u.endswith("[bot]"):
            continue
        if st in {"APPROVED", "CHANGES_REQUESTED"}:
            human_reviews[u] = {"state": st, "body": (r.get("body") or "")[:300]}
        elif st == "DISMISSED":
            human_reviews.pop(u, None)

    file_texts: dict[str, str] = {}
    media_notes: list[str] = []
    sheet_b64: str | None = None

    if task_id:
        base_prefix = f"tasks/{task_id}/"
        key_files = [
            f"{base_prefix}task.toml",
            f"{base_prefix}instruction.md",
            f"{base_prefix}tests/evaluate.py",
            f"{base_prefix}tests/test.sh",
            f"{base_prefix}solution/solve.sh",
            f"{base_prefix}environment/Dockerfile",
            f"{base_prefix}NOTICE",
        ]
        authoring_candidates = [
            fn for fn in filenames
            if fn.startswith(f"{base_prefix}authoring/")
            and Path(fn).suffix.lower() in {".md", ".txt", ".json", ".log", ".yaml", ".yml", ".py"}
        ]
        # Prioritize provenance and frontier-eval evidence files so xhigh logs are not truncated away.
        priority_tokens = ("provenance", "xhigh", "blind", "baseline", "eval", "opus", "astra", "report")
        authoring_files = sorted(
            authoring_candidates,
            key=lambda fn: (0 if any(tok in fn.lower() for tok in priority_tokens) else 1, fn),
        )[:8]
        for path in key_files + authoring_files:
            if path in filenames:
                txt = fetch_github_file_text(repo, path, head_sha, env)
                if txt:
                    file_texts[path] = txt

        # Optional 3x3 contact sheet or sample image from PR assets
        asset_files = [fn for fn in filenames if fn.startswith(f"{base_prefix}environment/assets/")]
        media_notes.append(f"Git-committed asset files ({len(asset_files)}): {', '.join(Path(x).name for x in asset_files[:10])}")
        if include_media and asset_files:
            ffmpeg = shutil.which("ffmpeg")
            ffprobe = shutil.which("ffprobe")
            vids = [fn for fn in asset_files if Path(fn).suffix.lower() in VIDEO_SUFFIXES]
            imgs = [fn for fn in asset_files if Path(fn).suffix.lower() in IMAGE_SUFFIXES]
            target_media = vids[0] if vids else (imgs[0] if imgs else None)
            if target_media:
                try:
                    meta = gh_api_json(f"repos/{repo}/contents/{target_media}?ref={head_sha}", env)
                    dl_url = meta.get("download_url") if isinstance(meta, dict) else None
                    size_b = int(meta.get("size", 0)) if isinstance(meta, dict) else 0
                    if dl_url and size_b <= MAX_MEDIA_DOWNLOAD_BYTES:
                        raw = fetch_github_raw_bytes(dl_url, env)
                        if raw:
                            with tempfile.TemporaryDirectory() as td:
                                mp = Path(td) / Path(target_media).name
                                mp.write_bytes(raw)
                                if target_media in vids and ffmpeg and ffprobe:
                                    info = pm.ffprobe_info(ffprobe, mp) or {}
                                    dur = float((info.get("format") or {}).get("duration") or 0.0)
                                    mscore = pm.motion_score(ffmpeg, mp, dur)
                                    sheet_p = Path(td) / "sheet.jpg"
                                    if pm.build_contact_sheet(ffmpeg, mp, dur, sheet_p):
                                        sheet_b64 = base64.b64encode(sheet_p.read_bytes()).decode("ascii")
                                        media_notes.append(
                                            f"Rendered 3x3 contact sheet (first + 7 interior + final frame) for {mp.name}: dur={dur:.2f}s, motion={f'{mscore:.2f}/255' if mscore is not None else 'n/a'}"
                                        )
                                elif target_media in imgs:
                                    # Resize single sample image to <= 768px JPEG for low token cost
                                    if ffmpeg:
                                        out_jpg = Path(td) / "sample.jpg"
                                        r = subprocess.run(
                                            [ffmpeg, "-y", "-v", "error", "-i", str(mp), "-vf", "scale='min(768,iw)':-2", "-q:v", "4", str(out_jpg)],
                                            capture_output=True,
                                            timeout=15,
                                        )
                                        if r.returncode == 0 and out_jpg.is_file():
                                            sheet_b64 = base64.b64encode(out_jpg.read_bytes()).decode("ascii")
                                            media_notes.append(f"Attached resized sample image: {mp.name} ({size_b/1024:.1f} KiB)")
                                    elif size_b <= 1_500_000:
                                        sheet_b64 = base64.b64encode(raw).decode("ascii")
                                        media_notes.append(f"Attached sample image: {mp.name} ({size_b/1024:.1f} KiB)")
                except Exception as exc:
                    media_notes.append(f"Media preview skipped ({exc})")

    return {
        "number": pr_number,
        "title": pr.get("title") or "",
        "author": (pr.get("user") or {}).get("login") or "",
        "url": pr.get("html_url") or "",
        "head_sha": head_sha,
        "labels": [l["name"] for l in (pr.get("labels") or [])],
        "body": (pr.get("body") or "")[:MAX_TEXT_CHARS],
        "task_id": task_id,
        "touched_tasks": touched_tasks,
        "file_texts": file_texts,
        "media_notes": media_notes,
        "sheet_b64": sheet_b64,
        "same_domain_v01": same_domain_summary(task_id) if task_id else "",
        "human_reviews": human_reviews,
    }


def extract_json_text(raw: str) -> str:
    s = (raw or "").strip()
    m = re.search(r"```(?:json)?\s*\n(.*?)```", s, re.S | re.I)
    if m:
        s = m.group(1).strip()
    if s.startswith("{"):
        return s
    i, j = s.find("{"), s.rfind("}")
    if i != -1 and j > i:
        return s[i : j + 1]
    return s


def call_openai_chat(
    api_key: str,
    base_url: str,
    model: str,
    messages: list[dict],
    env: dict[str, str],
    json_mode: bool = True,
) -> dict:
    url = base_url.rstrip("/")
    if not url.endswith("/chat/completions"):
        if not url.endswith("/v1"):
            url += "/v1"
        url += "/chat/completions"

    bare_model = model.split("/")[-1].lower()
    is_reasoning = bool(re.match(r"^(?:o[134]|gpt-[56])", bare_model))

    def _post(payload: dict) -> tuple[dict, dict[str, str]]:
        with tempfile.NamedTemporaryFile("w+", suffix=".hdr", delete=False) as hf:
            hdr_path = hf.name
        try:
            proc = subprocess.run(
                [
                    "curl",
                    "-sS",
                    "--max-time",
                    "120",
                    "-D",
                    hdr_path,
                    "-X",
                    "POST",
                    url,
                    "-H",
                    f"Authorization: Bearer {api_key}",
                    "-H",
                    "Content-Type: application/json",
                    "--data-binary",
                    "@-",
                ],
                input=json.dumps(payload),
                text=True,
                capture_output=True,
                env=env,
                check=True,
            )
            hdrs: dict[str, str] = {}
            for ln in Path(hdr_path).read_text(encoding="utf-8", errors="ignore").splitlines():
                if ":" in ln:
                    k, v = ln.split(":", 1)
                    hdrs[k.strip().lower()] = v.strip()
            return json.loads(proc.stdout), hdrs
        finally:
            try:
                os.unlink(hdr_path)
            except OSError:
                pass

    body: dict = {"model": model, "messages": messages}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    if is_reasoning:
        body["max_completion_tokens"] = 4096
    else:
        body["temperature"] = 0.1
        body["max_tokens"] = 2500

    resp, resp_hdrs = _post(body)
    if "error" in resp and json_mode:
        body.pop("response_format", None)
        if "max_completion_tokens" in body and "max_completion_tokens" in str(resp["error"]):
            body["max_tokens"] = body.pop("max_completion_tokens")
        resp, resp_hdrs = _post(body)
    if "error" in resp:
        raise RuntimeError(f"API error ({model}): {resp['error']}")
    content = resp["choices"][0]["message"]["content"]
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    usage = dict(resp.get("usage") or {})
    cost_hdr = resp_hdrs.get("x-litellm-response-cost")
    if cost_hdr is not None:
        try:
            usage["litellm_cost_usd"] = float(cost_hdr)
        except ValueError:
            pass
    return {"content": extract_json_text(str(content)), "usage": usage}


def run_blind_probe(bundle: dict, api_key: str, base_url: str, blind_model: str, env: dict[str, str]) -> str:
    if not blind_model or blind_model.strip().lower() in {"skip", "none", "off", "false"}:
        return "(blind probe skipped by configuration)"
    task_id = bundle["task_id"]
    instr = bundle["file_texts"].get(f"tasks/{task_id}/instruction.md", "")
    if not instr:
        return "(no instruction.md available)"
    msgs = [
        {
            "role": "system",
            "content": (
                "You are running a BLIND TEXT-ONLY shortcut test on a visual benchmark task. "
                "You have NO access to images, videos, or audio. Try your best to produce a valid "
                "JSON answer strictly following the schema in the prompt using only text clues/priors. "
                "Return ONLY the JSON object."
            ),
        },
        {"role": "user", "content": instr[:6000]},
    ]
    try:
        res = call_openai_chat(api_key, base_url, blind_model, msgs, env, json_mode=True)
        return res["content"][:1800]
    except Exception as exc:
        print(f"::warning::Blind probe failed ({blind_model}): {exc}; continuing with 5-pillar review.", file=sys.stderr)
        return f"(blind probe skipped due to model error: {blind_model})"


def run_five_pillar_review(
    bundle: dict,
    rubric_text: str,
    blind_output: str,
    api_key: str,
    base_url: str,
    review_model: str,
    env: dict[str, str],
    legacy_gt_advisory: bool = False,
) -> dict:
    parts = [
        f"# Pull Request #{bundle['number']}: {bundle['title']}",
        f"- Author: @{bundle['author']}",
        f"- Task ID: {bundle['task_id'] or '(multiple/none)'}",
        f"- Labels: {bundle['labels']}",
        f"- Media Notes:\n" + "\n".join(f"  - {m}" for m in bundle["media_notes"]),
        "",
        "## PR Description",
        bundle["body"] or "(empty)",
        "",
        "## Existing Frozen v0.1 Tasks in Same Domain (for §1.3 Originality Comparison)",
        bundle["same_domain_v01"],
        "",
        "## Blind Text-Only Probe Output (0 images, 0 video)",
        blind_output,
        "",
        "## Submitted Task Files",
    ]
    for fn, txt in bundle["file_texts"].items():
        parts.append(f"### File: `{fn}`\n```\n{txt}\n```")

    user_text = "\n".join(parts)
    if legacy_gt_advisory:
        user_text += (
            "\n\nNOTE: This PR was opened BEFORE `Ground Truth Provenance` was added as a separate PR template bullet. "
            "Do NOT put `missing_or_subjective_gt_provenance` in `actionable_fixes` merely for omitting that bullet "
            "unless subjective guessing or LLM pseudo-labeling is evident."
        )

    user_content: list[dict] = [{"type": "text", "text": user_text}]
    if bundle.get("sheet_b64"):
        user_content.append(
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/jpeg;base64,{bundle['sheet_b64']}",
                    "detail": "low",
                },
            }
        )

    sys_prompt = (
        "You are the strict, fair automated pre-screen reviewer for Vision's Last Exam (VLE). "
        "Follow the exact rubric below. Only flag `actionable_fixes` when backed by concrete evidence "
        "in the PR description, task files, or attached 3x3 keyframe sheet; put nuanced curation taste "
        "into `advisory_notes` and `human_eye_checks`. Return strictly valid JSON matching the schema.\n\n"
        + rubric_text
    )
    res = call_openai_chat(
        api_key,
        base_url,
        review_model,
        [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_content}],
        env,
        json_mode=True,
    )
    parsed = json.loads(res["content"])
    parsed["_usage"] = res["usage"]
    return parsed


def format_human_verdict(human_reviews: dict[str, dict]) -> str:
    if not human_reviews:
        return "UNREVIEWED"
    states = [v["state"] for v in human_reviews.values()]
    who = ", ".join(f"@{u}:{'✅' if v['state']=='APPROVED' else '❌'}" for u, v in human_reviews.items())
    if "CHANGES_REQUESTED" in states:
        return f"CHANGES ({who})"
    if "APPROVED" in states:
        return f"APPROVED ({who})"
    return who


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--prs", type=int, nargs="+", help="PR number(s) to pre-screen")
    ap.add_argument("--ci-head-sha", default="", help="Lookup unique open PR from fork CI head SHA")
    ap.add_argument("--ci-head-repo", default="", help="Fork repository full_name for --ci-head-sha lookup")
    ap.add_argument("--ci-head-ref", default="", help="Fork branch name for --ci-head-sha lookup")
    ap.add_argument("--blind-model", default=os.environ.get("VLE_BLIND_MODEL", "gpt-4o-mini"))
    ap.add_argument("--review-model", default=os.environ.get("VLE_REVIEW_MODEL", "gpt-4o"))
    ap.add_argument("--base-url", default=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    ap.add_argument("--skip-blind", action="store_true", help="Skip blind text-only probe")
    ap.add_argument("--no-media", action="store_true", help="Skip downloading media / 3x3 sheet")
    ap.add_argument("--legacy-gt-advisory", action="store_true", help="Treat missing GT bullet on older PRs as advisory")
    ap.add_argument("--check-eligible", action="store_true", help="Exit 0 iff target PR is eligible for --apply (no LLM call)")
    ap.add_argument("--apply", action="store_true", help="Post idempotent pre-screen comment (max 1 automated bounce per PR)")
    ap.add_argument("--force", action="store_true", help="Bypass anti-loop guard when used with --apply")
    ap.add_argument("--dry-run", action="store_true", help="Run LLM and print rendered action without posting to GitHub")
    ap.add_argument("--calibrate", action="store_true", help="Print AI vs. Human calibration comparison table")
    ap.add_argument("--out-json", type=Path, default=Path(tempfile.gettempdir()) / "vle-prescreen" / "calibration_report.json")
    args = ap.parse_args()

    env = clean_env()
    target_prs: list[int] = list(args.prs or [])
    if not target_prs:
        if args.ci_head_sha and args.ci_head_repo and args.ci_head_ref:
            found = lookup_unique_open_pr(args.repo, args.ci_head_sha, args.ci_head_repo, args.ci_head_ref, env)
            if found is None:
                print("No unique open PR associated with this CI head; skipping AI pre-screen.", file=sys.stderr)
                return 0
            target_prs = [found]
        else:
            ap.error("--prs is required unless --ci-head-sha/--ci-head-repo/--ci-head-ref are provided")

    if args.check_eligible:
        any_eligible = False
        for num in target_prs:
            ok, reason = check_apply_eligibility(args.repo, num, env, force=args.force)
            print(f"PR #{num}: eligible={ok} ({reason})", file=sys.stderr)
            if ok:
                any_eligible = True
        return 0 if any_eligible else 2

    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        ap.error("OPENAI_API_KEY environment variable is required.")

    rubric_text = RUBRIC_PATH.read_text(encoding="utf-8")
    results = []

    skip_blind = args.skip_blind or os.environ.get("VLE_SKIP_BLIND", "").strip().lower() in {"1", "true", "yes"}
    for num in target_prs:
        if args.apply:
            ok, reason = check_apply_eligibility(args.repo, num, env, force=args.force)
            if not ok:
                print(f"PR #{num}: skipping AI pre-screen ({reason})", file=sys.stderr)
                continue
        print(f"--- Pre-screening PR #{num} ---", file=sys.stderr)
        bundle = collect_pr_bundle(args.repo, num, env, include_media=not args.no_media)
        blind_out = "(skipped)" if skip_blind else run_blind_probe(bundle, api_key, args.base_url, args.blind_model, env)
        verdict = run_five_pillar_review(
            bundle,
            rubric_text,
            blind_out,
            api_key,
            args.base_url,
            args.review_model,
            env,
            legacy_gt_advisory=args.legacy_gt_advisory,
        )
        bounced = False
        if args.apply:
            bounced = apply_prescreen_result(args.repo, bundle, verdict, env, dry_run=args.dry_run)
        results.append(
            {
                "pr": num,
                "task_id": bundle["task_id"],
                "title": bundle["title"],
                "author": bundle["author"],
                "human": format_human_verdict(bundle["human_reviews"]),
                "human_raw": bundle["human_reviews"],
                "blind_preview": blind_out[:400],
                "ai": verdict,
                "applied_bounce": bounced,
            }
        )

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.calibrate:
        print("\n| PR | Task | Human Verdict | AI Decision | AI Tier | Actionable Fixes |")
        print("| :--- | :--- | :--- | :--- | :--- | :--- |")
        fp = 0
        human_ok = 0
        tp = 0
        human_bad = 0
        for r in results:
            ai = r["ai"]
            dec = ai.get("recommendation", "?")
            tier = ai.get("provisional_tier", "?")
            codes = [x.get("code", "?") for x in (ai.get("actionable_fixes") or [])]
            h = r["human"]
            if h.startswith("APPROVED"):
                human_ok += 1
                if dec == "BOUNCE_FOR_FIX":
                    fp += 1
            elif h.startswith("CHANGES"):
                human_bad += 1
                if dec == "BOUNCE_FOR_FIX":
                    tp += 1
            print(f"| #{r['pr']} | `{r['task_id']}` | {h} | `{dec}` | `{tier}` | {', '.join(codes) or 'none'} |")
        print(f"\nCalibration Summary: Human-Approved FP={fp}/{human_ok} | Human-Rejected Catch={tp}/{human_bad}")
        print(f"Full JSON report saved to: {args.out_json}")
    else:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
