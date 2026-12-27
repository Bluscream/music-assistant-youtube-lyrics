# Music Assistant YouTube Lyrics Metadata Provider

A metadata provider for [Music Assistant](https://github.com/music-assistant/server) that fetches the time-synced lyrics YouTube Music shows for a song.

## Features

- **Licensed, synced lyrics:** The same lyrics YouTube Music shows (from Musixmatch, LyricFind and others), without an account. Songs without timed lyrics get the plain ones.
- **Other sources too:** Optionally searches YouTube Music for tracks from files or other services. Only the same recording is accepted: title, artist, version and length (within 2 seconds) must match.
- **Captions as a last resort:** Optionally uses a video's captions. The provider is then asked after all other lyrics providers. Auto-generated captions have their own switch, and are only used for tracks without any other lyrics.

Requires Music Assistant 2.11 or newer.

## Installation

To deploy the provider plugin to your Music Assistant instance, copy the `youtube_lyrics` directory to your Music Assistant providers path, or run your deployment flow to place it under `/app/venv/lib/python3.14/site-packages/music_assistant/providers/youtube_lyrics/`.

### Persistent Installation (Docker / Unraid)

To prevent custom providers from being wiped when the Music Assistant Docker container is updated or restarted, you can use a startup hook script:

1. Create a `custom_providers` directory in your persistent appdata volume (e.g., `/mnt/user/appdata/music-assistant/custom_providers/`).
2. Place the provider folder (`youtube_lyrics`) inside that directory:
   `/mnt/user/appdata/music-assistant/custom_providers/youtube_lyrics`
3. Create an entrypoint hook script at `/mnt/user/appdata/music-assistant/entrypoint_hook.sh` with the following content:

```bash
#!/bin/sh

# Find site-packages directory
PROVIDERS_DIR=$(find /app/venv/lib/ -name "providers" -path "*/music_assistant/providers" | head -n 1)

if [ -n "${PROVIDERS_DIR}" ]; then
    # Copy custom providers from /data/custom_providers/
    if [ -d "/data/custom_providers" ]; then
        for provider in /data/custom_providers/*; do
            if [ -d "$provider" ]; then
                name=$(basename "$provider")
                rm -rf "${PROVIDERS_DIR}/${name}"
                cp -R "$provider" "${PROVIDERS_DIR}/${name}"
            fi
        done
    fi

fi

# Run the original entrypoint logic
for path in /usr/lib/*/libjemalloc.so.2; do
    [ -f "$path" ] && export LD_PRELOAD="$path" MALLOC_CONF="background_thread:true,dirty_decay_ms:5000,muzzy_decay_ms:5000" && break
done
exec mass "$@"
```

4. Make the script executable:
   ```bash
   chmod +x /mnt/user/appdata/music-assistant/entrypoint_hook.sh
   ```
5. Map this hook script in your Docker/Unraid container volume config:
   - **Host Path**: `/mnt/user/appdata/music-assistant/entrypoint_hook.sh`
   - **Container Path**: `/usr/local/bin/entrypoint.sh`
   - **Mode**: `Read/Write` (or `Read Only`)


## Configuration Settings

Once installed and activated in **Music Assistant -> Settings -> Integration / Plugins -> Add YouTube Lyrics**:

1. **Search YouTube Music for other tracks** (off)
2. **Use video captions** (off): captions somebody wrote for the video.
3. **Allow auto-generated captions** (off): speech recognition, often wrong.
4. **Preferred caption languages** (`en`): comma-separated, e.g. `en,es,de`.
5. **Translate captions to** (empty): a language code for machine translation.

## Development

`ruff format --check .`, `ruff check .`, `mypy` and `pytest`, in a virtualenv with Music Assistant 2.11
(see the [Guest Player README](https://github.com/Bluscream/music-assistant-guest-player#development-tests-and-lint)
for how to create one) plus the packages from `requirements-dev.txt` and `youtube_lyrics/manifest.json`.

## Support Disclaimer

> [!NOTE]
> This provider is maintained solely for personal use and is actively supported only as long as I personally use [Music Assistant](https://music-assistant.io).
> 
> If you are unhappy with reaction times, issue resolution, or feature prioritization, you are welcome and encouraged to fork this repository and continue development.

---

## License

This project is released into the public domain under [The Unlicense](LICENSE).
