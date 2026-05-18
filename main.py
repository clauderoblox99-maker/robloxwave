import os
import uuid
import time
import asyncio
import subprocess
import re
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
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

# Roblox optimal speed target (same as blokmarket logic)
ROBLOX_TARGET_SPEED = 2.3
ROBLOX_PLAYBACK_SPEED = round(1 / ROBLOX_TARGET_SPEED, 4)  # 0.4348


class ConvertRequest(BaseModel):
    url: str


def detect_platform(url: str) -> str:
    if "spotify.com" in url:
        return "spotify"
    elif "soundcloud.com" in url:
        return "soundcloud"
    elif "youtube.com" in url or "youtu.be" in url:
        return "youtube"
    return "unknown"


def get_search_query(url: str, platform: str) -> str:
    """For Spotify links, extract title and search YouTube"""
    if platform in ["youtube", "soundcloud"]:
        return url  # yt-dlp can handle these directly

    # For Spotify, get track info then search YouTube
    try:
        result = subprocess.run(
            ["yt-dlp", "--no-download", "--print", "%(title)s %(uploader)s", url],
            capture_output=True, text=True, timeout=30
        )
        if result.returncode == 0 and result.stdout.strip():
            title = result.stdout.strip().split("\n")[0]
            return f"ytsearch1:{title}"
    except Exception:
        pass

    # Fallback: extract from URL
    track_id = url.split("/track/")[-1].split("?")[0] if "/track/" in url else ""
    return f"ytsearch1:spotify track {track_id}"


async def process_job(job_id: str, url: str):
    job = JOBS[job_id]
    output_path = OUTPUT_DIR / f"{job_id}.mp3"
    raw_path = OUTPUT_DIR / f"{job_id}_raw.%(ext)s"

    try:
        platform = detect_platform(url)
        job["status"] = "downloading"
        job["progress"] = 10

        search_url = get_search_query(url, platform)

        # Download audio
        dl_result = subprocess.run([
            "yt-dlp",
            "-x", "--audio-format", "mp3",
            "--audio-quality", "0",
            "--no-playlist",
            "--max-filesize", "50m",
            "-o", str(raw_path),
            "--print", "%(title)s",
            search_url
        ], capture_output=True, text=True, timeout=120)

        if dl_result.returncode != 0:
            raise Exception(f"Download failed: {dl_result.stderr}")

        # Get title from output
        title_line = dl_result.stdout.strip().split("\n")[0] if dl_result.stdout.strip() else "Unknown Track"
        job["title"] = title_line
        job["progress"] = 50

        # Find downloaded file
        raw_files = list(OUTPUT_DIR.glob(f"{job_id}_raw.*"))
        if not raw_files:
            raise Exception("Downloaded file not found")
        raw_file = raw_files[0]

        job["status"] = "processing"
        job["progress"] = 60

        # FFmpeg: speed up + normalize volume for Roblox
        # Speed up audio by ROBLOX_TARGET_SPEED so PlaybackSpeed=0.43 sounds normal
        ffmpeg_result = subprocess.run([
            "ffmpeg", "-y",
            "-i", str(raw_file),
            "-filter:a", f"atempo={ROBLOX_TARGET_SPEED},volume=-4dB",
            "-ar", "44100",
            "-ac", "1",          # mono (Roblox prefers mono)
            "-b:a", "128k",
            str(output_path)
        ], capture_output=True, text=True, timeout=120)

        # Cleanup raw file
        raw_file.unlink(missing_ok=True)

        if ffmpeg_result.returncode != 0:
            raise Exception(f"FFmpeg failed: {ffmpeg_result.stderr}")

        job["progress"] = 100
        job["status"] = "done"
        job["files"] = [f"/download/{job_id}"]
        job["playback_speed"] = ROBLOX_PLAYBACK_SPEED
        job["file_size"] = os.path.getsize(output_path)

    except Exception as e:
        job["status"] = "error"
        job["error"] = str(e)
        # Cleanup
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
    path = OUTPUT_DIR / f"{job_id}.mp3"
    if not path.exists():
        raise HTTPException(404, "File not found")
    title = JOBS[job_id].get("title", "robloxwave_audio")
    safe_title = re.sub(r'[^\w\s-]', '', title).strip()[:50]
    return FileResponse(path, media_type="audio/mpeg", filename=f"{safe_title}_roblox.mp3")


@app.get("/")
async def root():
    return FileResponse("index.html")
