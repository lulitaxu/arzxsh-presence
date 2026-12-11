# arzxsh-presence

Show what you are listening to in [arzxsh](https://arzxsh.arafatarzu.me) on Discord and as an Instagram Note, the way Spotify does it. Open source, MIT, anyone can run it for their own player too: anything that can POST JSON can drive it.

## Honest limitations, read first

- **Discord is official.** Rich Presence over Discord's local IPC socket, the same mechanism games and Spotify desktop use. Desktop only, because Discord mobile does not accept Rich Presence from other apps. Your profile shows "Listening to arzxsh" with song, artist, cover art and a progress timer.
- **Instagram is unofficial.** Instagram Notes has no official API. Meta has not opened Notes in the Graph API, and Spotify's real-time "Listening now" Note is a private partnership, not something third-party apps can use. This project uses the unofficial [instagrapi](https://github.com/subzeroid/instagrapi) library to post a **text** Note like `🎧 Song - Artist` (60 character cap). It is not a Spotify music attachment, there is no playable preview, and it updates at most once every few minutes by design.
- **Instagram ToS risk is real.** Automating Instagram through a private API violates Instagram's Terms of Service. Your account can be restricted, checkpointed, or banned. The adapter is opt-in, dry-run is ON by default, and it only ever uses a session file you create yourself. **Do not point this at a main account you cannot afford to lose.** You run it at your own risk; the authors take no responsibility for account actions.

## Architecture

```
arzxsh Android ──┐
arzxsh desktop ──┼── POST /now-playing ──> arzxsh-presence (127.0.0.1:8799)
arzxsh CLI ──────┘                              │
                                                ├──> Discord Rich Presence (local IPC socket)
                                                ├──> Instagram Note (instagrapi, opt-in, rate limited)
                                                └──> Last.fm scrobble (official API, optional)
```

The receiver is Python standard library only, zero dependencies. Adapters are independent: one failing never blocks the others, and every response reports each adapter's result.

### Event schema

```json
{
  "type": "playing",
  "title": "Song title",
  "artist": "Artist",
  "album": "Album",
  "cover_url": "https://example.com/cover.jpg",
  "started_at": 1700000000.0,
  "duration_ms": 180000,
  "source": "desktop"
}
```

`type` is `playing`, `paused`, or `stopped`. Pause/stop clears the Discord activity. `source` is `android`, `desktop`, `cli`, or `unknown`.

## Setup

Requires Python 3.10+.

```sh
git clone https://github.com/lulitaxu/arzxsh-presence
cd arzxsh-presence
python3 -m arzxsh_presence.server
```

Then POST a test event:

```sh
curl -X POST http://127.0.0.1:8799/now-playing \
  -H 'Content-Type: application/json' \
  -d '{"type":"playing","title":"Test Song","artist":"Test Artist","source":"cli"}'
curl http://127.0.0.1:8799/health
```

### Discord

1. Create an application at https://discord.com/developers/applications and copy its Application ID. Name it `arzxsh`, that name is what shows after "Listening to".
2. Run with `DISCORD_CLIENT_ID=<your application id> python3 -m arzxsh_presence.server`. Without an ID the bridge still runs; Discord stays disabled and the startup log and `GET /health` say why.
3. Discord desktop must be running on the same machine. The adapter finds the `discord-ipc-0..9` socket, handshakes, and reconnects automatically if Discord restarts.

### Instagram (opt-in, read the warning above)

1. `pip install instagrapi` (only needed for this adapter).
2. Create a session file yourself, once, interactively, on your own machine:

```sh
python3 scripts/setup_instagram_session.py
```

It reads your password with hidden input, uses it once to log in, never stores it, and saves only the session file (chmod 600). Never commit or share that file; it is a full login to your account.

3. Run with `ARZXSH_IG_SESSION_FILE=/path/to/ig-session.json`. Dry-run stays ON until you explicitly set `ARZXSH_IG_DRY_RUN=0`. In dry-run the adapter logs what it would post and touches nothing.
4. Safety rails, always on: minimum 180 seconds between Notes (configurable via `ARZXSH_IG_MIN_INTERVAL`, floor 60), only on track change, same track never re-posted, 60 character truncation. Fast skipping queues only the latest track; stale tracks are dropped and the queued one posts when the interval passes. Pause/stop clears the queue. If instagrapi is missing or the session file is missing, unloadable, or rejected, the adapter disables itself cleanly and the bridge keeps running; `GET /health` reports the reason. Notes expire on their own after 24 hours; pause/stop does not delete the Note, it just stops updating it.

### Android on your LAN

The phone cannot reach a bridge on your laptop's localhost. Run the bridge bound to your LAN with a token (`ARZXSH_PRESENCE_HOST=0.0.0.0 ARZXSH_PRESENCE_TOKEN=<long random>`), then set the bridge URL in arzxsh Android settings. Android blocks cleartext HTTP except to `*.local` hostnames and localhost, so use your laptop's mDNS name (for example `http://your-laptop.local:8799`) rather than a raw LAN IP, or put the bridge behind HTTPS. Always set a token for LAN binds; the bridge refuses a non-localhost bind without one.

### Last.fm (optional)

Set `LASTFM_API_KEY`, `LASTFM_API_SECRET`, `LASTFM_SESSION_KEY` from https://www.last.fm/api/account/create. Without them the adapter is disabled. Scrobble signing (MD5 `api_sig`) is implemented per the official API docs.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `ARZXSH_PRESENCE_HOST` | `127.0.0.1` | Bind address. Non-localhost requires a token. |
| `ARZXSH_PRESENCE_PORT` | `8799` | Bind port. |
| `ARZXSH_PRESENCE_TOKEN` | empty | If set, requests need `X-Presence-Token` header. |
| `DISCORD_CLIENT_ID` | empty | Discord application ID. Empty disables Discord. |
| `ARZXSH_IG_SESSION_FILE` | empty | Path to your instagrapi session file. |
| `ARZXSH_IG_DRY_RUN` | `1` | `0` enables real Note posting. |
| `ARZXSH_IG_MIN_INTERVAL` | `180` | Minimum seconds between Notes, floor 60. |
| `LASTFM_API_KEY` / `LASTFM_API_SECRET` / `LASTFM_SESSION_KEY` | empty | Last.fm credentials. |

## Security notes

- Binds localhost by default and refuses a non-localhost bind without a token.
- Request bodies are capped at 16 KB, events are validated field by field, cover URLs must be http(s).
- No credentials in this repo, ever. Session files and keys come from environment variables and are gitignored.
- The Instagram session file is equivalent to your password. Keep it chmod 600, outside the repo.

## Tests

```sh
python3 -m unittest discover tests -v
```

## License

MIT. See [LICENSE](LICENSE).
