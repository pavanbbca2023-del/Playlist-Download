# YouTube Playlist Downloader (GUI)

Simple, fast playlist downloader using `yt-dlp` with a lightweight `PySimpleGUI` UI.

Quick start

1. Install Python 3.10+.
2. Install requirements:

```powershell
python -m pip install -r requirements.txt
```
3. If you want MP3 output, install `ffmpeg` and ensure it's on PATH.

4. Run the app:

```powershell
python playlist_download.py
```

Notes
- Enter a playlist URL, choose folder and format (mp4 or mp3), then click `Download`.
- `yt-dlp` performs the downloads; `ffmpeg` is required for MP3 conversion.
- This tool is for personal use and respects creators' rights and platform terms.
Additional GUI features

- Skip items: in the GUI you can now enter a comma-separated list or ranges of playlist indices to skip, e.g. `1-3,5`.
- Improved UI: darker theme, multiline log, progress bar, and Stop button.
This repository now includes two web UI options:

- Flask app: run `web_app.py` (single-file Flask example).
- Django site: run the Django project under `downloader_site`.

Django quick start

```powershell
python -m pip install -r requirements.txt
cd downloader_site
python manage.py migrate
python manage.py runserver
```

Open http://127.0.0.1:8000/ and submit a playlist URL. Downloads are saved to the `downloads/` folder.

Notes: running downloads on a public server may expose copyrighted content; use responsibly.
