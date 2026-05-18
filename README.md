# RobloxWave 🌊

Convert Spotify / YouTube / SoundCloud links to Roblox-ready MP3 audio.

## Cara Deploy ke Railway (Gratis)

### 1. Push ke GitHub
```bash
git init
git add .
git commit -m "first commit"
git branch -M main
git remote add origin https://github.com/USERNAME/robloxwave.git
git push -u origin main
```

### 2. Deploy di Railway
1. Buka https://railway.app dan login (bisa pake GitHub)
2. Klik **"New Project"** → **"Deploy from GitHub repo"**
3. Pilih repo `robloxwave`
4. Railway otomatis detect Dockerfile dan deploy
5. Klik **"Settings"** → **"Networking"** → **"Generate Domain"**
6. Done! Web lo live di `https://robloxwave-xxx.railway.app`

## Cara Pakai

1. Paste link Spotify / YouTube / SoundCloud
2. Klik **Convert**
3. Tunggu proses (biasanya 10-30 detik)
4. Download MP3
5. Upload ke Roblox
6. Di script Roblox, pakai `PlaybackSpeed = 0.4348`

## Tech Stack
- **Backend**: Python FastAPI
- **Audio Download**: yt-dlp
- **Audio Processing**: FFmpeg
- **Frontend**: HTML/CSS/JS (dark mode)

## Catatan
- Spotify links: diambil via YouTube search otomatis (judul yang sama)
- File output: MP3 mono 128kbps (optimal untuk Roblox)
- Max file size Roblox: 20MB
