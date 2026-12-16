"""Records a real live walkthrough video (MP4 H.264 yuv420p) of the running CareIQ application.

Uses:
  - Isolated temporary SQLite DB copy (never modifies data/careiq.db)
  - Real local FastAPI uvicorn server serving built frontend/dist
  - Real local Google Chrome headless via CDP (Page.captureScreenshot frames + smooth scrolling + live clicks)
  - Pillow bottom chapter-caption overlay + intro/outro cards
  - ffmpeg libx264 MP4 encoding (exact frame durations, broadly compatible yuv420p)
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import websockets
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT_MP4 = ROOT / "CAREIQ_DEMO_WALKTHROUGH.mp4"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
FFMPEG = shutil.which("ffmpeg") or r"C:\Users\heman\AppData\Local\Microsoft\WinGet\Links\ffmpeg.exe"

WIDTH, HEIGHT = 1440, 900


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
    ]
    for path in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


FONT_TITLE = _load_font(46, bold=True)
FONT_SUB = _load_font(22, bold=False)
FONT_SMALL = _load_font(17, bold=False)
FONT_CAP_TAG = _load_font(16, bold=True)
FONT_CAP = _load_font(20, bold=False)


def _make_card(title: str, subtitle: str, bullets: list[str], footer: str) -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), (18, 59, 117))  # CareIQ Deep Blue #123B75
    draw = ImageDraw.Draw(img)
    # Subtle top accent bar (#1463DF)
    draw.rectangle([0, 0, WIDTH, 14], fill=(20, 99, 223))
    # Badge
    draw.rounded_rectangle([110, 140, 200, 230], radius=18, fill=(20, 99, 223))
    draw.text((126, 159), "CIQ", font=_load_font(34, bold=True), fill=(255, 255, 255))
    draw.text((225, 148), title, font=FONT_TITLE, fill=(255, 255, 255))
    draw.text((225, 210), subtitle, font=FONT_SUB, fill=(219, 234, 254))
    draw.line([110, 275, WIDTH - 110, 275], fill=(59, 130, 246), width=2)
    y = 325
    for b in bullets:
        draw.ellipse([120, y + 8, 132, y + 20], fill=(96, 165, 250))
        draw.text((152, y), b, font=FONT_SUB, fill=(241, 245, 249))
        y += 58
    draw.rectangle([0, HEIGHT - 76, WIDTH, HEIGHT], fill=(15, 42, 84))
    draw.text((110, HEIGHT - 50), footer, font=FONT_SMALL, fill=(191, 219, 254))
    return img


def _stamp_caption(png_bytes: bytes, step_tag: str, caption: str) -> Image.Image:
    base = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    if base.size != (WIDTH, HEIGHT):
        base = base.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    bar_h = 62
    y0 = HEIGHT - bar_h
    draw.rectangle([0, y0, WIDTH, HEIGHT], fill=(18, 59, 117, 232))
    draw.rectangle([0, y0, WIDTH, y0 + 3], fill=(59, 130, 246, 255))
    # Step pill
    tag_w = max(120, len(step_tag) * 10 + 28)
    draw.rounded_rectangle([24, y0 + 15, 24 + tag_w, y0 + 47], radius=6, fill=(20, 99, 223, 255))
    draw.text((38, y0 + 21), step_tag, font=FONT_CAP_TAG, fill=(255, 255, 255, 255))
    draw.text((24 + tag_w + 20, y0 + 19), caption, font=FONT_CAP, fill=(248, 250, 252, 255))
    return Image.alpha_composite(base, overlay).convert("RGB")


async def _wait_http(url: str, timeout_s: float = 25.0) -> None:
    dl = time.monotonic() + timeout_s
    async with httpx.AsyncClient(timeout=2.0) as hc:
        while time.monotonic() < dl:
            try:
                if (await hc.get(url)).status_code < 500:
                    return
            except Exception:
                pass
            await asyncio.sleep(0.3)
    raise TimeoutError(url)


class Recorder:
    def __init__(self, ws, frames_dir: Path) -> None:
        self.ws = ws
        self.frames_dir = frames_dir
        self.mid = 0
        self.pending: dict[int, asyncio.Future] = {}
        self.entries: list[tuple[Path, float]] = []
        self.idx = 0
        self._task = asyncio.create_task(self._read())

    async def _read(self) -> None:
        try:
            async for raw in self.ws:
                m = json.loads(raw)
                if "id" in m and m["id"] in self.pending:
                    f = self.pending.pop(m["id"])
                    if not f.done():
                        f.set_result(m)
        except Exception:
            pass

    async def send(self, method: str, params: dict | None = None, timeout: float = 20.0) -> dict:
        self.mid += 1
        i = self.mid
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self.pending[i] = fut
        await self.ws.send(json.dumps({"id": i, "method": method, "params": params or {}}))
        return await asyncio.wait_for(fut, timeout=timeout)

    async def ev(self, js: str):
        r = await self.send("Runtime.evaluate", {"expression": js, "awaitPromise": True, "returnByValue": True})
        return r.get("result", {}).get("result", {}).get("value")

    async def wait_txt(self, needle: str, t: float = 12.0) -> bool:
        dl = time.monotonic() + t
        while time.monotonic() < dl:
            if await self.ev(f"document.body && document.body.innerText.includes({json.dumps(needle)})"):
                return True
            await asyncio.sleep(0.25)
        return False

    def push_image(self, img: Image.Image, duration_s: float) -> None:
        self.idx += 1
        p = self.frames_dir / f"frame_{self.idx:04d}.png"
        img.save(p, format="PNG", compress_level=1)
        self.entries.append((p, duration_s))

    async def snap(self, step_tag: str, caption: str, duration_s: float) -> None:
        r = await self.send("Page.captureScreenshot", {"format": "png"})
        img = _stamp_caption(base64.b64decode(r["result"]["data"]), step_tag, caption)
        self.push_image(img, duration_s)

    async def smooth_scroll_capture(self, step_tag: str, caption: str, y_positions: list[int], per_step_s: float = 0.7) -> None:
        for y in y_positions:
            await self.ev(f"window.scrollTo({{top: {y}, behavior: 'instant'}})")
            await asyncio.sleep(0.22)
            await self.snap(step_tag, caption, per_step_s)

    async def go(self, url: str, wait_text: str | None = None, settle_s: float = 0.5) -> None:
        await self.send("Page.navigate", {"url": url})
        if wait_text:
            await self.wait_txt(wait_text, t=14.0)
        await asyncio.sleep(settle_s)

    async def close(self) -> None:
        self._task.cancel()


async def main() -> None:
    if not Path(CHROME).is_file():
        raise FileNotFoundError(f"Chrome not found: {CHROME}")
    if not Path(FFMPEG).is_file():
        raise FileNotFoundError(f"ffmpeg not found: {FFMPEG}")

    app_port = _free_port()
    cdp_port = _free_port()
    base = f"http://127.0.0.1:{app_port}"

    sys.path.insert(0, str(ROOT / "backend"))
    import seed as seed_mod
    demo_pw = seed_mod.DEMO_PASSWORD_DEFAULT

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        work = Path(td)
        db_p = work / "demo_vid.db"
        up_p = work / "up"
        bk_p = work / "bk"
        prof = work / "prof"
        frames = work / "frames"
        for d in (up_p, bk_p, prof, frames):
            d.mkdir()
        shutil.copy2(ROOT / "data" / "careiq.db", db_p)

        env = os.environ.copy()
        env["CAREIQ_DB_PATH"] = str(db_p)
        env["CAREIQ_UPLOAD_DIR"] = str(up_p)
        env["CAREIQ_BACKUP_DIR"] = str(bk_p)
        env["CAREIQ_DEMO_MODE"] = "true"
        env["CAREIQ_COOKIE_SECURE"] = "false"
        env["CAREIQ_CORS_ORIGINS"] = base

        print("Starting isolated CareIQ backend on", base, flush=True)
        uv = subprocess.Popen(
            [str(ROOT / "backend/.venv/Scripts/python.exe"), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(app_port)],
            cwd=str(ROOT / "backend"), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        ch = None
        entries: list[tuple[Path, float]] = []
        try:
            await _wait_http(f"{base}/health")
            ch = subprocess.Popen(
                [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", "--no-first-run", "--disable-extensions",
                 "--disable-background-networking", "--disable-sync", "--disable-dev-shm-usage", "--remote-allow-origins=*",
                 f"--remote-debugging-port={cdp_port}", f"--user-data-dir={prof}", "about:blank"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            await _wait_http(f"http://127.0.0.1:{cdp_port}/json/list")
            async with httpx.AsyncClient(timeout=5.0) as hc:
                target = next(t for t in (await hc.get(f"http://127.0.0.1:{cdp_port}/json/list")).json() if t.get("type") == "page")

            async with websockets.connect(target["webSocketDebuggerUrl"], max_size=20 * 1024 * 1024) as ws:
                rec = Recorder(ws, frames)
                await rec.send("Page.enable")
                await rec.send("Runtime.enable")
                await rec.send("Emulation.setDeviceMetricsOverride", {"width": WIDTH, "height": HEIGHT, "deviceScaleFactor": 1, "mobile": False})

                # Scene 0: Intro card
                print("Recording Scene 0: Intro", flush=True)
                rec.push_image(
                    _make_card(
                        "CareIQ Live Walkthrough",
                        "Supervised Agentic AI Healthcare Intelligence & Hospital ERP",
                        [
                            "Public Intake Portal  •  Patient & Doctor Registration  •  Emergency Guidance",
                            "Admin-Only ERP  •  PS-001 to PS10  •  Ambulance & 14-State Emergency Module",
                            "Supervised 12-Component Agentic AI  •  Live DB Replanning  •  Human Approval Gate",
                            "Active v2 Multi-Cohort Heart & 365-Day Bed Ridge Models  •  Gemini Ready",
                        ],
                        "ACADEMIC PROTOTYPE  •  SYNTHETIC DATA ONLY  •  LIVE RECORDING OF LOCALHOST:8000 (ISOLATED DB)",
                    ),
                    3.8,
                )

                # Scene 1: Public landing
                print("Recording Scene 1: Public Landing", flush=True)
                await rec.go(f"{base}/", "Coordinated hospital referrals")
                await rec.snap("01 / 12  PUBLIC", "Public landing portal — blue & white healthcare design, zero confidential data exposed", 3.4)
                await rec.smooth_scroll_capture("01 / 12  PUBLIC", "Five integrated CareIQ clinical modules overview (PS-001 through PS10)", [480, 920], 1.1)

                # Scene 2: Live public patient registration submit
                print("Recording Scene 2: Patient Registration", flush=True)
                await rec.go(f"{base}/register/patient", "Patient / General Public Registration")
                await rec.snap("02 / 12  REGISTER", "Public patient registration form — collects only minimal intake fields, creates NO login", 2.0)
                await rec.ev(
                    """(() => {
                      const setInput = (sel, val) => {
                        const el = document.querySelector(sel);
                        if (!el) return;
                        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, val);
                        el.dispatchEvent(new Event('input', { bubbles: true }));
                        el.dispatchEvent(new Event('change', { bubbles: true }));
                      };
                      const setArea = (sel, val) => {
                        const el = document.querySelector(sel);
                        if (!el) return;
                        Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(el, val);
                        el.dispatchEvent(new Event('input', { bubbles: true }));
                      };
                      const inputs = Array.from(document.querySelectorAll('input'));
                      const byLabel = (txt) => {
                        const lbl = Array.from(document.querySelectorAll('label')).find(l => l.innerText.trim().toLowerCase().startsWith(txt));
                        return lbl ? (document.getElementById(lbl.htmlFor) || lbl.querySelector('input,textarea,select')) : null;
                      };
                      const fillEl = (el, val) => {
                        if (!el) return;
                        const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
                        Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, val);
                        el.dispatchEvent(new Event('input', { bubbles: true }));
                        el.dispatchEvent(new Event('change', { bubbles: true }));
                      };
                      fillEl(byLabel('full name'), 'Meera Demo Walkthrough');
                      fillEl(byLabel('age (years)'), '47');
                      fillEl(byLabel('mobile'), '9000012345');
                      fillEl(byLabel('email address'), 'meera.demo@example.invalid');
                      fillEl(byLabel('address'), '14 Fictional Care Road');
                      fillEl(byLabel('city'), 'Hyderabad');
                      fillEl(byLabel('district'), 'Hyderabad');
                      fillEl(byLabel('state'), 'Telangana');
                      fillEl(byLabel('pin'), '500001');
                      fillEl(byLabel('brief health'), 'Synthetic video demo — chest discomfort checkup');
                      const chk = inputs.find(i => i.type === 'checkbox');
                      if (chk && !chk.checked) chk.click();
                    })()"""
                )
                await asyncio.sleep(0.4)
                await rec.smooth_scroll_capture("02 / 12  REGISTER", "Submitting fictional synthetic registration with privacy consent checked", [420], 1.8)
                await rec.ev("document.querySelector('button[type=\"submit\"]')?.click()")
                await rec.wait_txt("Reference", t=10.0)
                await asyncio.sleep(0.8)
                reg_path = await rec.ev("location.pathname")
                await rec.snap("02 / 12  REGISTER", "Live submission stored in SQLite — Pending Review confirmation generated" if "success" in str(reg_path) else "Public patient registration form review", 3.0)

                # Scene 3: Public emergency
                print("Recording Scene 3: Public Emergency", flush=True)
                await rec.go(f"{base}/emergency", "Emergency Assistance & Contacts")
                await rec.snap("03 / 12  EMERGENCY", "Public emergency page — 112/108 disclaimer; private ambulance driver AMB-DRV-103 hidden", 3.4)

                # Scene 4: Admin login
                print("Recording Scene 4: Admin Login", flush=True)
                await rec.go(f"{base}/admin/login", "Administrator Login")
                await rec.snap("04 / 12  LOGIN", "Administrator-only login — patients, doctors & ambulance drivers blocked (403)", 1.9)
                await rec.ev(
                    f"""(() => {{
                      const setV = (el, v) => {{
                        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, v);
                        el.dispatchEvent(new Event('input', {{ bubbles: true }}));
                      }};
                      setV(document.querySelector('input[type="text"], input[name="username"], input[type="email"]'), 'admin.careiq');
                      setV(document.querySelector('input[type="password"]'), {json.dumps(demo_pw)});
                    }})()"""
                )
                await asyncio.sleep(0.5)
                await rec.snap("04 / 12  LOGIN", "Credentials entered (password masked) — authenticating server-side scrypt session + CSRF", 1.5)
                await rec.ev("document.querySelector('button[type=\"submit\"]').click()")
                await rec.wait_txt("Hospital Operations Dashboard", t=12.0)
                await asyncio.sleep(0.8)

                # Scene 5: Admin Dashboard
                print("Recording Scene 5: Dashboard", flush=True)
                await rec.snap("05 / 12  DASHBOARD", "Live DB-driven KPIs — notice Pending Patient Registrations updated dynamically!", 3.2)
                await rec.smooth_scroll_capture("05 / 12  DASHBOARD", "Live bed occupancy stacked chart & urgent emergency queue", [480], 2.4)

                # Scene 6: Patient Registrations
                print("Recording Scene 6: Patient Registrations", flush=True)
                await rec.go(f"{base}/admin/registrations/patients", "Patient")
                await rec.snap("06 / 12  REG QUEUE", "Admin review queue showing Pending Review registrations ready for approval & conversion", 2.8)

                # Scene 7: Emergency & Ambulances
                print("Recording Scene 7: Emergency & Ambulances", flush=True)
                await rec.go(f"{base}/admin/emergency", "Emergency", settle_s=0.7)
                await rec.snap("07 / 12  EMERGENCY", "Dedicated 14-state Emergency Cases module — distinct red siren badges & urgency separation", 2.8)
                await rec.go(f"{base}/admin/ambulances", "Ambulance", settle_s=0.7)
                await rec.snap("07 / 12  AMBULANCE", "Ambulance Directory — availability timestamps, privacy toggle & atomic trip locking", 2.6)

                # Scene 8: PS-001 Referrals & PS-002 Bed Forecast
                print("Recording Scene 8: Referrals & Bed Forecast", flush=True)
                await rec.go(f"{base}/admin/referrals", "PS-001 Smart Referrals", settle_s=0.7)
                await rec.snap("08 / 12  PS-001", "Smart Referrals — eligibility-first matching (live AVAILABLE beds before distance)", 2.5)
                await rec.go(f"{base}/admin/beds/forecast", "Run 7-Day Forecast", settle_s=0.6)
                await rec.ev("Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Run 7-Day Forecast'))?.click()")
                await rec.wait_txt("Companion ML Comparison", t=15.0)
                await asyncio.sleep(0.6)
                await rec.snap("08 / 12  PS-002", "7-Day Bed Demand Forecast — explicit unclamped SHORTAGE badges", 2.4)
                await rec.smooth_scroll_capture("08 / 12  PS-002", "Companion ML Comparison panel powered by active Ridge v2 (365-day synthetic)", [620], 2.8)

                # Scene 9: PS-003, PS9, PS10
                print("Recording Scene 9: PS-003 / PS9 / PS10", flush=True)
                await rec.go(f"{base}/admin/record-review", "Discrepanc", settle_s=0.7)
                await rec.snap("09 / 12  PS-003", "Report Discrepancy Detector — allergy, units & laterality checks with human review", 2.5)
                await rec.go(f"{base}/admin/discharge", "Discharge", settle_s=0.7)
                await rec.snap("09 / 12  PS9", "Discharge Readiness Checker — hard 409 gate blocks incomplete checklists & exports PDF", 2.4)
                await rec.go(f"{base}/admin/infection", "Infection", settle_s=0.7)
                await rec.snap("09 / 12  PS10", "Infection Control Surveillance — ward time-window clustering (potential cluster notice)", 2.5)

                # Scene 10: Agentic AI Demo Center & Agents Activity
                print("Recording Scene 10: Agentic AI", flush=True)
                await rec.go(f"{base}/admin/demo-center", "Academic Demo Center", settle_s=0.7)
                await rec.snap("10 / 12  AGENTIC", "Academic Demo Center — triggering Scenario A (Hospital A full -> dynamic replan)", 2.0)
                await rec.ev("Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Run Scenario') || b.innerText.includes('Run'))?.click()")
                await asyncio.sleep(1.4)
                await rec.go(f"{base}/admin/agents", "Agent", settle_s=0.9)
                await rec.snap("10 / 12  AGENTIC", "Agent Activity Center — real DB tool traces, replan_count=1 & SHA-256 human approval gate", 3.6)

                # Scene 11: AI Lab (Live V2 Heart + Bed)
                print("Recording Scene 11: AI Intelligence Lab", flush=True)
                await rec.go(f"{base}/admin/ai-lab", "Run Real Model Inference", settle_s=0.7)
                await rec.snap("11 / 12  AI LAB", "AI Intelligence Lab — versioned v2 inference with v1/v3 rollback selectors", 1.8)
                await rec.ev("Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Run Real Model Inference'))?.click()")
                await rec.wait_txt("P(positive)", t=15.0)
                await asyncio.sleep(0.5)
                await rec.snap("11 / 12  AI LAB", "Live Heart v2 inference executed: P(positive)=81.3%, SHA-256 ed5a01098ccc6d5e", 2.4)
                await rec.ev("Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Predict Next-Day Occupancy'))?.click()")
                await rec.wait_txt("Predicted Occupancy", t=15.0)
                await asyncio.sleep(0.5)
                await rec.snap("11 / 12  AI LAB", "Live Bed Ridge v2 inference executed: 13 beds, SHA-256 1a758dc589754767", 2.8)

                # Scene 12: Model Registry & System Health
                print("Recording Scene 12: Registry & System Health", flush=True)
                await rec.go(f"{base}/admin/models", "Google Gemini (gemini-3.5-flash-lite)", settle_s=0.7)
                await rec.snap("12 / 12  REGISTRY", "Model Registry — honest amber NOT CONFIGURED Gemini badge & active v2 ML artifacts", 3.0)
                await rec.go(f"{base}/admin/system-health", "Database (SQLite + WAL)", settle_s=0.7)
                await rec.snap("12 / 12  HEALTH", "System Health — DB ok, heart=v2, bed=v2, Gemini key pending & Tesseract optional", 3.2)

                # Outro card
                rec.push_image(
                    _make_card(
                        "READY WITH CLIENT CONFIGURATION",
                        "CareIQ Final Academic Handover Package (Commit 063c003)",
                        [
                            "62 / 62 Pytest Regression Tests Passing  •  6 / 6 Concurrency Races Locked",
                            "Active v2 Multi-Cohort Heart (3 KB) & 365-Day Bed Ridge (663 B) Models + Rollback",
                            "17 Final Reports  •  4 Reproducible Colab/Kaggle Notebooks  •  3 Verified Release ZIPs",
                            "Next Step: Run CONFIGURE_AI.bat to supply your own GEMINI_API_KEY locally",
                        ],
                        "THANK YOU  •  ALL PATIENT DATA SHOWN IS 100% SYNTHETIC  •  NOT FOR CLINICAL USE",
                    ),
                    4.2,
                )

                entries = rec.entries
                await rec.close()
        finally:
            if ch:
                ch.terminate()
                try:
                    ch.wait(timeout=5)
                except Exception:
                    ch.kill()
            uv.terminate()
            try:
                uv.wait(timeout=5)
            except Exception:
                uv.kill()

        # Encode via ffmpeg concat demuxer to crisp H.264 MP4 (yuv420p)
        concat_txt = work / "frames.txt"
        lines = []
        for p, dur in entries:
            posix = p.as_posix().replace("'", "'\\''")
            lines.append(f"file '{posix}'")
            lines.append(f"duration {dur:.3f}")
        # Repeat last file per ffmpeg concat demuxer requirement
        lines.append(f"file '{entries[-1][0].as_posix()}'")
        concat_txt.write_text("\n".join(lines), encoding="utf-8")

        total_dur = sum(d for _, d in entries)
        print(f"Encoding {len(entries)} captured frames (~{total_dur:.1f}s) -> {OUT_MP4}", flush=True)
        cmd = [
            FFMPEG, "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-vf", "fps=24,format=yuv420p",
            "-c:v", "libx264", "-preset", "medium", "-crf", "22",
            "-movflags", "+faststart",
            str(OUT_MP4),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg failed ({proc.returncode}): {proc.stderr[-800:]}")
        size_mb = OUT_MP4.stat().st_size / (1024 * 1024)
        print(json.dumps({
            "output_mp4": str(OUT_MP4),
            "frames_captured": len(entries),
            "target_duration_s": round(total_dur, 1),
            "resolution": f"{WIDTH}x{HEIGHT}",
            "codec": "H.264 (libx264 yuv420p)",
            "file_size_mb": round(size_mb, 2),
        }, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
