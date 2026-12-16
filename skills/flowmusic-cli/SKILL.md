---
name: flowmusic-cli
description: Use the local flowmusic CLI for short-video soundtracks, background music for narration, product videos, travel, gaming highlights and drama, multi-length edits, voice ducking, audio QC, or Flow Music and Lyria generation, editing, stems, downloads and recovery. Includes offline workflows for existing audio.
---

# Flow Music

## Short-video soundtracks

- Start with `score styles` and choose a style for the edit. For local media use `score template trip.toml --style travel --source bed.wav --seconds 30`. Add `--voice narration.wav` for automatic ducking. Paths are relative to the manifest. Existing WAV, MP3, M4A, OGG and FLAC can be mixed without login. Local audio processing needs FFmpeg.
- Use `score export trip.toml` for one WAV and timeline or `score cuts trip.toml --lengths 15,30,60` for several lengths and a local HTML player. Share the preview with its WAV files. Short beds loop. Speech must fit the shortest cut. Beat hints come from target BPM. Check silence and levels with `audio inspect FILE`. These commands work offline.
- For new music omit source, add `--topic`, then preview with `score run FILE --dry-run`. Use `batch run FILE --dry-run` for tracks only. Report both new and total estimated credits. Check authorization before generating. The runs use Flow Music Lyria 4. Pass the approved total with `--max-credits N`. Keep project name, track IDs, output paths and profile stable across retries. Inspect pending operations before using `--resume`.
- For an intentionally different take on a single paid command use a distinct `--request-id` and output file. Never change IDs to retry uncertain submissions. Identical requests can return a prior delivery record.

## Local studio and delivery

- Use `audio beats FILE --out-file markers.csv` for transient detection and an estimated steady pulse. A null tempo means no reliable grid. Use `score align FILE --out-file aligned.toml` beside the original to adjust shared cuts. Use `--mode onsets` only for transient alignment. Always distinguish estimates from target BPM.
- Use `audio cut` for a hook, `audio loop` for crossfaded repetition, and `audio remix` with a TOML layers list for a stem mix. Each layer has source, gain_db, delay_ms, mute and solo. Use `audio normalize` and `audio validate` to measure actual LUFS and true peak. Inspect passed and issues.
- Use `library add FILE --title NAME --tags TAGS`, then `--parent ID` for a new revision. Search with `library list`, inspect versions with `library show ID`, audition with `library compare A B --out-dir review`. Reuse the ID via `score template edit.toml --asset ID`.
- Use `score pack FILE --lengths 15,30,60 --out-file delivery.zip` for mixes, markers, timelines, reports and a portable player. Choose `--music-only` to exclude narration. Use `--version v2` for a new local mix of the same tracks.
- Use `batch campaign series.toml --dry-run` for a projects array of score manifest paths. Get an approved total before submission. On uncertainty stop, inspect `data audit`, and resume only the original jobs. Use `data repair OPERATION` for missing completed deliveries. Never invent a charge or use manual reconciliation to clear an unknown debit.

## Account operations

Use the executable named in the installed copy below, or `uv run flowmusic` from the repository root. Pass `--json` for automation. Use `--profile NAME` to select a dedicated Flow Music account.

1. Check `auth status`, `credits`, and `models` before chargeable work. If login is required, have the user sign in personally in the isolated Chrome window opened by `auth login` and then close it. Do not ask for pasted credentials.
2. Confirm the user's intended budget if missing. Express the approved per-call limit with `--max-credits`. It checks estimates. Server prices and settlement can change. Compare raw token balances after each task. Gemini API billing is independent and requires separate authorization.
3. Use `plan "prompt" --length 45 --instrumental --out-file plan.json` to save a server plan. Use `generate --plan plan.json --format both --out-file cue.wav --max-credits 5` to render. The plan references a server ID. If the user wants different music, revise the prompt and plan again. Local text edits do not change the server plan.
4. For direct creation use `generate "prompt" --duration 45 --instrumental --format wav --out-file cue.wav`. Add `--ref path.wav` only for authorized uploads. Use `--lyrics-file lyrics.txt` instead of instrumental for vocals. Trim only when requested. Report actual duration. Short results remain short.
5. Use `edit CLIP "instruction" --start 8 --end 22` for a region or `edit CONVERSATION "instruction" --conversation` for producer chat. Use `stems CLIP --out-dir tracks` for separation. Some tracks can be silent. WAV stems may come from decoding M4A.
6. Default generation disables remix permission. Unlisted links can still be accessible. Do not publish or enable reuse without authorization.
7. On `charged=maybe`, interruptions, or pending settlement, inspect `data list`, `credits`, and use `data resume OPERATION` with the same format to recover. Do not resubmit. For existing assets prefer `clips download CLIP --out-file path.wav`. Never overwrite prior work or expose session data.
