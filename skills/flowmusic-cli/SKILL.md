---
name: flowmusic-cli
description: Use Google Flow Music and Lyria 4 from an agent to plan and generate songs from prompts, lyrics or reference recordings, edit exact time ranges, request lyric and arrangement changes, continue Producer conversations, recover jobs and deliver stems. Also use for local A/B listening, mixing, game loops, podcasts and short-video scores.
---

# Flow Music

## Account operations

Use the absolute executable recorded at the bottom of this managed Skill. From the source checkout use `uv run --locked --no-dev flowmusic`. Pass `--json` for automation. Use `--profile NAME` to select a dedicated Flow Music account.

1. Check `auth status`, `credits`, and `models` on the same profile before chargeable work. If a local session exists but the access token has expired, let `credits` attempt normal renewal first. For a missing profile check `auth list` before asking the user to sign in. Never switch accounts without their direction.
   - For `auth login`, tell the user to sign in personally. The dedicated Chrome window closes automatically. Allow the command to finish (default 600 seconds), then continue on success without waiting for a chat reply or a manual window close.
   - If Google blocks sign-in, offer `auth login --manual` on the same profile. Only this fallback needs the user to close the dedicated window after signing in. Respect cancellation and timeouts. Never loop login prompts or request passwords, cookies or tokens.
2. Confirm the user's intended budget if missing. Express the approved per-call limit with `--max-credits`. It checks estimates. Server prices and settlement can change. Compare raw token balances after each task. Gemini API billing is independent and requires separate authorization.
3. Use `plan "prompt" --length 45 --instrumental --out-file plan.json` to save a server plan. Use `generate --plan plan.json --format both --out-file cue.wav --max-credits 5` to render. The plan references a server ID. If the user wants different music, revise the prompt and plan again. Local text edits do not change the server plan.
4. For direct creation use `generate "prompt" --duration 45 --instrumental --format wav --out-file cue.wav`. Add `--ref path.wav` only for authorized uploads. Use `--lyrics-file lyrics.txt` instead of instrumental for vocals. Trim only when requested. Report actual duration. Short results remain short.
5. Use `edit CLIP "instruction" --start 8 --end 22` for a region or `edit CONVERSATION "instruction" --conversation` for producer chat. Use `stems CLIP --out-dir tracks` for separation. Some tracks can be silent. WAV stems may come from decoding M4A.
6. Default generation disables remix permission. Unlisted links can still be accessible. Do not publish or enable reuse without authorization.
7. On `charged=maybe`, interruptions, or pending settlement, inspect `data list`, `credits`, and use `data resume OPERATION` with the same format to recover. Do not resubmit. For existing assets prefer `clips download CLIP --out-file path.wav`. Never overwrite prior work or expose session data.

## Produce and review a take

- For an arrangement, get consent for the specific reference before uploading. Use `plan --ref riff.wav` with a prompt and an optional BPM, target length and title. Inspect focus, sound prompt and lyrics. Ask for creative approval when requested before rendering the server plan.
- For a localized change ask which source clip, which phrase, which elements to preserve and how to audition it. Confirm ambiguous timecodes. Use paired numeric seconds for `edit CLIP_ID "instruction" --start 8.25 --end 22`. Identify requested replacement instruments, lyric changes, groove and language in the instruction. The model may change timing and other material. Never promise sample-accurate inpainting or isolated stem replacement.
- For a thread, use the conversation ID with `--conversation` and omit the region. Confirm a new clip was actually delivered. Never infer a render from text alone.
- Download the source and save the revision separately. Use `audio audition original.wav take2.wav --start 8.25 --end 22 --context 2 --out-file review.html` to compare transitions. MCP tool `audio_audition` takes `file`, `revision`, `start`, `end`, `context` and `out_file`. Select up to 60 seconds present in both files. The HTML embeds both excerpts. No external sharing without permission.
- For stem handoff report actual file formats, any decoded WAVs and silent tracks. Keep the original mix. Use `audio loop` for game ambience and `audio cut` for podcast idents. Check the seam and measured loudness.
- MCP needs a dedicated media root. Enable `--allow-generation` only with authorization. Keep login and credentials outside the tool interface.

## Short-video soundtracks

- Start with `score styles` and choose a style for the edit. For local media use `score template trip.toml --style travel --source bed.wav --seconds 30`. Add `--voice narration.wav` for automatic ducking. Paths are relative to the manifest. Existing WAV, MP3, M4A, OGG and FLAC can be mixed without login. Local audio processing needs FFmpeg on PATH.
- Use `score export trip.toml` for one WAV and timeline or `score cuts trip.toml --lengths 15,30,60` for several lengths and a local HTML player. Share the preview with its WAV files. Short beds loop. Speech must fit the shortest cut. Beat hints come from target BPM. Check silence and levels with `audio inspect FILE`. These commands work offline.
- For new music omit source, add `--topic`, then preview with `score run FILE --dry-run`. Use `batch run FILE --dry-run` for tracks only. Report both new and total estimated credits. Check authorization before generating. The runs use Flow Music Lyria 4. Pass the approved total with `--max-credits N`. Keep project name, track IDs, output paths and profile stable across retries. Inspect pending operations before using `--resume`.
- For an intentionally different take on a single paid command use a distinct `--request-id` and output file. Never change IDs to retry uncertain submissions. Identical requests can return a prior delivery record.

## Local studio and delivery

- Use `audio beats FILE --out-file markers.csv` for transient detection and an estimated steady pulse. A null tempo means no reliable grid. Use `score align FILE --out-file aligned.toml` beside the original to adjust shared cuts. Use `--mode onsets` only for transient alignment. Always distinguish estimates from target BPM.
- Use `audio cut` for a hook, `audio loop` for crossfaded repetition, and `audio remix` with a TOML layers list for a stem mix. Each layer has source, gain_db, delay_ms, mute and solo. Use `audio normalize` and `audio validate` to measure actual LUFS and true peak. Inspect passed and issues.
- Use `library add FILE --title NAME --tags TAGS`, then `--parent ID` for a new revision. Search with `library list`, inspect versions with `library show ID`, audition with `library compare A B --out-dir review`. Reuse the ID via `score template edit.toml --asset ID`.
- Use `score pack FILE --lengths 15,30,60 --out-file delivery.zip` for mixes, markers, timelines, reports and a portable player. Choose `--music-only` to exclude narration. Use `--version v2` for a new local mix of the same tracks.
- Use `batch campaign series.toml --dry-run` for a projects array of score manifest paths. Get an approved total before submission. On uncertainty stop, inspect `data audit`, and resume only the original jobs. Use `data repair OPERATION` for missing completed deliveries. Never invent a charge or use manual reconciliation to clear an unknown debit.
