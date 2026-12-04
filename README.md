# Novaload

A Windows app that downloads songs, albums and videos from YouTube and saves them with proper tags and cover art, ready for a music server like Jellyfin.

> Only download content you have the right to download. See [Responsible use](#responsible-use).

<p align="center"><img src="screenshot.png" width="700" alt="Novaload"></p>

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

For version 2.1.0 I used Claude (an AI assistant by Anthropic) as a coding partner. It wrote much of the code for the music metadata, cover art and album downloads, the redesigned interface, automatic window sizing, tool updates, the installer script, the build script and this README, based on my requests and feedback. I reviewed and tested the changes and decided what went into the release.

```mermaid
pie showData
    title Novaload 2.1.0: lines of code
    "From Novaload 2.0.0" : 987
    "Written with Claude for 2.1.0" : 1751
```

The chart counts lines of code (blank lines and comments excluded) in `Novaload.py`, `Novaload.iss` and `build.py`, compared with version 2.0.0. A line counts as new even if it was only slightly changed, and the chart doesn't show the design work, testing or two years of earlier development.

## Built with

[yt-dlp](https://github.com/yt-dlp/yt-dlp) · [FFmpeg](https://ffmpeg.org) · [Deno](https://deno.com) · [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) · [Mutagen](https://github.com/quodlibet/mutagen)
