# Novaload

A Windows app that downloads songs, albums and videos from YouTube and saves them with proper tags and cover art, ready for a music server like Jellyfin.

> Only download content you have the right to download. See [Responsible use](#responsible-use).

<p align="center"><img src="screenshot.png" width="700" alt="Novaload"></p>
<sub>Screenshot: "Phoenix" by Netrum & Halvorsen, music provided by NoCopyrightSounds (NCS).</sub>

## Features

- **Correct music info.** Title, artists, album, album artist, track number and year come from YouTube Music when available, or are cleaned up from the video title ("Artist - Song (Official Video)" becomes artist *Artist*, title *Song*).
- **Cover art.** A square cover is embedded in every file, and a `cover.jpg` is saved in each album folder.
- **Whole albums and playlists.** Paste an album or playlist link and Novaload downloads every track, numbered and tagged as one album.
- **Jellyfin folders.** Optional layout: `Music/Artist/Album/01 - Title.opus`.
- **Formats.** Best Audio (original quality, no re-encoding), MP3, or MP4 video up to 8K.
- **Registry.** Save links to download later, or download a whole list at once.
- **Keeps itself working.** yt-dlp updates automatically once a day; the *Update tools* button updates yt-dlp and Deno on demand.

## Install

1. Download `Novaload-Setup-x.y.z.exe` from [Releases](https://github.com/TheFremaso/Novaload/releases/latest).
2. Run it. On first launch Novaload downloads its helper tools (yt-dlp, ffmpeg and Deno) into `%APPDATA%\Novaload\bin`.

**"Windows protected your PC"?** The installer isn't code-signed yet, so Windows doesn't recognise the publisher. Click **More info → Run anyway**.

## Build from source

Requirements: Windows 10/11, Python 3.10+, [Inno Setup 6](https://jrsoftware.org/isinfo.php).

```
pip install customtkinter mutagen pyinstaller
```

In Thonny: Tools > Manage packages. `build.py` also installs anything missing.

Then open `build.py` in Thonny and press F5 (or run `python build.py`). It builds in `%LOCALAPPDATA%\NovaloadBuild` and puts the installer in `Output\` next to `build.py`.

To run without building: `python Novaload.py`.

## Releasing a new version

1. Change `APP_VERSION` in `Novaload.py`.
2. Run `build.py`.
3. Create a GitHub release and attach `Output\Novaload-Setup-x.y.z.exe`.
4. Update `version.json` in this repo. Running copies of Novaload check it at startup and offer the update.

## Responsible use

Novaload is meant for content you have the right to download, for example:

- videos and music you made and uploaded yourself
- content the creator has published under a Creative Commons or other free license
- public-domain material
- content the copyright owner has given you permission to download

**Novaload does not support or encourage downloading copyrighted material without permission.** Downloading from YouTube may also be restricted by [YouTube's Terms of Service](https://www.youtube.com/t/terms). You are responsible for how you use this tool and for following the laws where you live.

## About this project and AI

Novaload is my own project, which I've worked on for about two years: the idea, the original app, the registry and the overall design are mine.

For version 2.1.0 I used Claude (an AI assistant by Anthropic) as a coding partner. It wrote much of the code for the music metadata, cover art and album downloads, the redesigned interface, automatic window sizing, tool updates, the installer script, the build script and this README, based on my requests and feedback.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"pie1": "#3FB5A8", "pie2": "#E5484D", "pieOpacity": "1", "pieStrokeColor": "#0B1211", "pieStrokeWidth": "2px", "pieOuterStrokeWidth": "0px", "pieSectionTextColor": "#FFFFFF", "pieSectionTextSize": "16px", "pieTitleTextColor": "#62807C", "pieTitleTextSize": "20px", "pieLegendTextColor": "#62807C", "pieLegendTextSize": "15px"}}}%%
pie showData
    title Novaload 2.1.0: lines of code
    "From Novaload 2.0.0" : 987
    "Written with Claude for 2.1.0" : 1751
```

The chart counts lines of code (blank lines and comments excluded) in `Novaload.py`, `Novaload.iss` and `build.py`, compared with version 2.0.0. A line counts as new even if it was only slightly changed, and the chart doesn't show the design work, testing or two years of earlier development.

## Credits

Novaload stands on the shoulders of these great open-source projects:

| Project | What Novaload uses it for | License |
|---|---|---|
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Downloading from YouTube and reading video info | Unlicense |
| [FFmpeg](https://ffmpeg.org) ([Gyan.dev builds](https://www.gyan.dev/ffmpeg/builds/)) | Converting audio, merging video and cropping cover art | GPL / LGPL |
| [Deno](https://deno.com) | JavaScript runtime that yt-dlp needs for YouTube | MIT |
| [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) | The modern user interface | MIT |
| [Mutagen](https://github.com/quodlibet/mutagen) | Writing tags and cover art into music files | GPL-2.0-or-later |
| [PyInstaller](https://pyinstaller.org) | Turning the Python code into a Windows app | GPL-2.0 with bootloader exception |
| [Inno Setup](https://jrsoftware.org/isinfo.php) | Building the installer | Inno Setup License |
| [Python](https://www.python.org) | The language Novaload is written in | PSF License |

yt-dlp, FFmpeg and Deno are not included in the installer. Novaload downloads them from their official sources on first launch.
