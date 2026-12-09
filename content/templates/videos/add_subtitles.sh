#!/usr/bin/env bash
# Baut die von manim erzeugten Untertitel (.srt aus subcaption=...) in die Videos ein.
#
# Pro Szene entstehen zwei Varianten neben dem Original:
#   <Szene>_subtitles.mp4       Untertitel eingebrannt (immer sichtbar)
#   <Szene>_with_subtitles.mp4  Untertitel als abschaltbare Spur (mov_text)
#
# Aufruf:
#   ./add_subtitles.sh [-m MODUL] [-q QUALITAET] [-d VERZEICHNIS] [-l SPRACHE] [SZENE ...]
#
#   -m MODUL        Name der manim-Quelldatei ohne .py, relativ zum aktuellen
#                   Verzeichnis (Pflicht, wenn -d fehlt)
#   -q QUALITAET    Unterordner von media/videos/MODUL   (Standard: 1080p60)
#   -d VERZEICHNIS  Videoverzeichnis direkt angeben (überschreibt -m und -q)
#   -l SPRACHE      ISO-639-2-Code der Untertitelspur (Standard: eng)
#   SZENE ...       Szenen, die bearbeitet werden sollen
#                   (Standard: alle Szenen, zu denen es eine .srt-Datei gibt)
#
# Beispiele:
#   ./add_subtitles.sh -m raft
#   ./add_subtitles.sh -m raft LogReplication
#   ./add_subtitles.sh -d media/videos/raft/480p15

set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
module=""
quality="1080p60"
video_dir=""
lang="eng"

usage() { sed -n '2,22p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

while getopts "m:q:d:l:h" opt; do
    case "$opt" in
        m) module="$OPTARG" ;;
        q) quality="$OPTARG" ;;
        d) video_dir="$OPTARG" ;;
        l) lang="$OPTARG" ;;
        h) usage 0 ;;
        *) usage 1 ;;
    esac
done
shift $((OPTIND - 1))

if [[ -z "$video_dir" ]]; then
    [[ -n "$module" ]] || { echo "Bitte -m MODUL oder -d VERZEICHNIS angeben" >&2; usage 1; }
    video_dir="$PWD/media/videos/$module/$quality"  # aus dem videos-Ordner des Kapitels aufrufen
fi
if [[ ! -d "$video_dir" ]]; then
    echo "Verzeichnis nicht gefunden: $video_dir" >&2
    exit 1
fi

command -v ffmpeg >/dev/null || { echo "ffmpeg nicht gefunden" >&2; exit 1; }
# Ausgabe erst einsammeln: mit pipefail würde "ffmpeg | grep -q" durch SIGPIPE scheitern.
ffmpeg_filters="$(ffmpeg -hide_banner -filters 2>/dev/null)"
if ! grep -qw subtitles <<<"$ffmpeg_filters"; then
    echo "ffmpeg ohne libass (Filter 'subtitles' fehlt); Einbrennen nicht möglich" >&2
    exit 1
fi

# Im Videoverzeichnis arbeiten: der subtitles-Filter verträgt keine Pfade
# mit Doppelpunkten, Kommas oder Anführungszeichen.
cd "$video_dir"

if [[ $# -eq 0 ]]; then
    shopt -s nullglob
    srts=(*.srt)
    shopt -u nullglob
    if [[ ${#srts[@]} -eq 0 ]]; then
        echo "Keine .srt-Dateien in $video_dir" >&2
        exit 1
    fi
    scenes=("${srts[@]%.srt}")
else
    scenes=("$@")
fi

status=0
for scene in "${scenes[@]}"; do
    video="$scene.mp4"
    srt="$scene.srt"
    if [[ ! -f "$video" || ! -f "$srt" ]]; then
        echo "Übersprungen: $scene (fehlt $video oder $srt)" >&2
        status=1
        continue
    fi

    echo "== $scene: Untertitel einbrennen -> ${scene}_subtitles.mp4"
    ffmpeg -hide_banner -loglevel error -y \
        -i "$video" \
        -vf "subtitles=$srt:charenc=UTF-8" \
        -c:v libx264 -crf 18 -preset medium -pix_fmt yuv420p \
        -c:a copy \
        "${scene}_subtitles.mp4"

    echo "== $scene: Untertitelspur anhängen -> ${scene}_with_subtitles.mp4"
    ffmpeg -hide_banner -loglevel error -y \
        -i "$video" -i "$srt" \
        -map 0 -map 1 \
        -c copy -c:s mov_text \
        -metadata:s:s:0 language="$lang" \
        "${scene}_with_subtitles.mp4"
done

exit $status
