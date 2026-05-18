import os
import uuid
import time
import asyncio
import subprocess
import re
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

JOBS = {}
OUTPUT_DIR = Path("outputs")
OUTPUT_DIR.mkdir(exist_ok=True)

ROBLOX_TARGET_SPEED = 2.3
ROBLOX_PLAYBACK_SPEED = round(1 / ROBLOX_TARGET_SPEED, 4)  # 0.4348

# atempo max 2.0 per filter, jadi chain: 2.0 * 1.15 = 2.3
ATEMPO_CHAIN = "atempo=2.0,atempo=1.15,volume=-4dB"


class ConvertRequest(BaseModel):
    url: str


def detect_platform(url: str) -> str:
    if "spotify.com" in url:
        return "spotify"
    if "soundcloud.com" in url:
        return "soundcloud"
    if "youtube.com" in url or "youtu.be" in url:
        return "youtube"
    return "unknown"


def get_title_from_url(url: str) -> str:
    try:
        result = subprocess.run(
            ["yt-dlp", "--no-download", "--print", "%(artist)s - %(title)s", url],
            capture_output=True, text=True, timeout=30
        )
        if result.returncode == 0:
            line = result.stdout.strip().split("\n")[0]
            if line and "NA - NA" not in line:
                return line.replace("NA - ", "")
    except Exception:
        pass
    return ""


async def process_job(job_id: str, url: str):
    job = JOBS[job_id]
    output_path = OUTPUT_DIR / f"{job_id}.ogg"
    raw_path = OUTPUT_DIR / f"{job_id}_raw.%(ext)s"

    try:
        platform = detect_platform(url)
        job["status"] = "downloading"
        job["progress"] = 10

        if platform == "spotify":
            job["progress"] = 15
            title = get_title_from_url(url)
            if not title:
                title = url.split("/track/")[-1].split("?")[0]
            search_url = f"ytsearch1:{title}"
            job["title"] = title
        else:
            search_url = url

        dl_result = subprocess.run([
            "yt-dlp",
            "-x", "--audio-format", "mp3",
            "--audio-quality", "0",
            "--no-playlist",
            "--max-filesize", "50m",
            "-o", str(raw_path),
            "--print", "before_dl:%(title)s",
            "--default-search", "ytsearch",
            search_url
        ], capture_output=True, text=True, timeout=180)

        if dl_result.returncode != 0:
            raise Exception(f"Download failed: {dl_result.stderr[:300]}")

        lines = [l.strip() for l in dl_result.stdout.strip().split("\n") if l.strip()]
        if lines:
            job["title"] = lines[0]

        job["progress"] = 50

        raw_files = list(OUTPUT_DIR.glob(f"{job_id}_raw.*"))
        if not raw_files:
            raise Exception("Downloaded file not found")
        raw_file = raw_files[0]

        job["status"] = "processing"
        job["progress"] = 65

        # FFmpeg: chain atempo 2.0*1.15=2.3x + output OGG
        ffmpeg_result = subprocess.run([
            "ffmpeg", "-y",
            "-i", str(raw_file),
            "-filter:a", ATEMPO_CHAIN,
            "-ar", "44100",
            "-ac", "2",           # stereo untuk OGG
            "-c:a", "libvorbis",  # OGG codec
            "-q:a", "4",          # kualitas OGG (0-10, 4 = ~128kbps)
            str(output_path)
        ], capture_output=True, text=True, timeout=180)

        raw_file.unlink(missing_ok=True)

        if ffmpeg_result.returncode != 0:
            raise Exception(f"FFmpeg failed: {ffmpeg_result.stderr[:200]}")

        job["progress"] = 100
        job["status"] = "done"
        job["files"] = [f"/download/{job_id}"]
        job["playback_speed"] = ROBLOX_PLAYBACK_SPEED
        job["file_size"] = os.path.getsize(output_path)

    except Exception as e:
        job["status"] = "error"
        job["error"] = str(e)
        for f in OUTPUT_DIR.glob(f"{job_id}*"):
            f.unlink(missing_ok=True)


@app.post("/api/convert")
async def convert(req: ConvertRequest):
    url = req.url.strip()
    if not url:
        raise HTTPException(400, "URL is required")

    platform = detect_platform(url)
    if platform == "unknown":
        raise HTTPException(400, "Unsupported platform. Use Spotify, YouTube, or SoundCloud.")

    job_id = uuid.uuid4().hex[:8]
    JOBS[job_id] = {
        "job_id": job_id,
        "status": "queued",
        "progress": 0,
        "title": None,
        "files": [],
        "error": None,
        "created_at": time.time(),
        "playback_speed": ROBLOX_PLAYBACK_SPEED,
        "platform": platform,
    }

    asyncio.create_task(process_job(job_id, url))
    return JOBS[job_id]


@app.get("/api/job/{job_id}")
async def get_job(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(404, "Job not found")
    return JOBS[job_id]


@app.get("/download/{job_id}")
async def download(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(404, "Job not found")
    path = OUTPUT_DIR / f"{job_id}.ogg"
    if not path.exists():
        raise HTTPException(404, "File not found")
    title = JOBS[job_id].get("title", "robloxwave_audio")
    safe_title = re.sub(r'[^\w\s-]', '', title).strip()[:50]
    return FileResponse(path, media_type="audio/ogg", filename=f"{safe_title}_roblox.ogg")


@app.get("/")
async def root():
    return FileResponse("index.html")
