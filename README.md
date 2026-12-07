# video-share-bot

A Discord bot for people who don't have Instagram, TikTok, Facebook, Reddit, or X accounts. When someone posts a video link from one of those sites, the bot replies to the message with the video as a file, so everyone can watch it right in Discord.

## How it works

1. Someone posts a message with one supported link. The bot reacts with ⏳.
2. The bot updates [yt-dlp](https://github.com/yt-dlp/yt-dlp) to the latest nightly build and downloads the video, preferring H.264 up to 1080p so it plays on phones too.
3. If the file is over Discord's upload limit (`UPLOAD_LIMIT_MB`, 20 by default), the bot reacts with 🗜️ and shrinks it with [ffmpeg4discord](https://github.com/zfleeman/ffmpeg4discord). Videos longer than `MAX_COMPRESS_SECONDS` (3 minutes by default) are skipped, and an encode still running after `MAX_ENCODE_SECONDS` (5 minutes by default) is stopped. Either way the bot reacts with ❌.
4. The bot replies to the message with only the video file. The reply doesn't ping the poster.

The bot's reactions stay on the original message afterward, as a record of what it did. If the post turns out to have no video (a text tweet, a photo post), the bot takes its ⏳ back off and does nothing else. If any step fails, it also reacts with ❌, and the log says why. If the poster deletes their link message, the bot deletes its video reply too (unless the bot restarted in between, since it only remembers replies in memory).

The bot skips messages with more than one supported link, spoilered links (`||link||`), and links in angle brackets (`<link>`), since that's how people turn off an embed on purpose.

## Supported sites

| Site | Login needed? |
|---|---|
| Instagram reels and posts | No, for public posts. Add cookies if Instagram starts asking for a login. |
| TikTok | No |
| Facebook reels and videos | No, for public posts |
| X (Twitter) | No, for public posts. Age-restricted posts need cookies. |
| Reddit | **Yes.** Reddit blocks anonymous downloads, so the bot needs a `cookies.txt` (see below). |

YouTube isn't included, since Discord already embeds it.

## Setting up the Discord bot

You only do this once. All of it happens in the [Discord Developer Portal](https://discord.com/developers/applications).

### 1. Create the application and bot

1. Click **New Application** and name it (the name is what shows up in the member list, e.g. "Video Share").
2. Open the **Bot** tab.
3. Click **Reset Token** and copy the token. This is the bot's password: keep it in an environment variable or `.env` file, never in the code. If it ever leaks, reset it here.
4. Turn **off** "Public Bot", so only you can add it to servers.
5. Under "Privileged Gateway Intents", turn **on** "Message Content Intent". Without it, the bot sees that messages were sent but not what they say, so it can't find links. Bots in fewer than 100 servers don't need Discord's approval for this.

### 2. Invite it to your server

Discord permissions come in two layers. The invite link asks for **server-wide** permissions, which Discord gives to a role it creates for the bot. Then each **channel** can override that role. The invite is the easy part; overrides are what usually make a bot "not work" in one channel.

Open this link, with your application ID (from the **General Information** tab) in place of `APP_ID`:

```
https://discord.com/oauth2/authorize?client_id=APP_ID&scope=bot&permissions=274878008384
```

Pick your server and click **Authorize**. That number is these permissions added together:

| Permission | Why the bot needs it |
|---|---|
| View Channels | See the channels people post in. |
| Send Messages, Send Messages in Threads | Reply with the video, in channels and in threads. |
| Attach Files | Upload the video. |
| Add Reactions, Read Message History | Show ⏳ and 🗜️ while it works. Discord also requires Read Message History to reply to a message. |

You can also check boxes in the portal's **OAuth2 > URL Generator** instead (scope `bot`, then the permissions above). It builds the same link.

### 3. Check channel overrides

If the bot works in one channel but not another, that channel has an override. Open **Edit Channel > Permissions** for it and either add the bot's role with the permissions above, or check that no override denies them. Private channels need the bot's role added explicitly, or the bot can't see them at all.

## Reddit cookies

Reddit needs a logged-in session. Use a throwaway Reddit account if you'd rather not tie the bot to yours.

1. Log in to Reddit in your browser.
2. Export the cookies for `reddit.com` only, in Netscape `cookies.txt` format, with an extension like "Get cookies.txt LOCALLY". Don't export every site's cookies: the file is a login for whatever's in it.
3. Save it as `cookies.txt` in the bot's data folder (`DATA_DIR`). No restart is needed.

The same file can hold Instagram or Facebook cookies later. Cookies expire, so if Reddit links stop working after a few months, export them again.

## Settings

Set these in the container's `environment:`. Only the token is required.

| Variable | Default | What it does |
|---|---|---|
| `DISCORD_BOT_TOKEN` | none | The bot's token. Keep it in `.env`. |
| `UPLOAD_LIMIT_MB` | `20` | Discord's upload limit for your server. Level 2 boosts raise it to 50, Level 3 to 100. |
| `MAX_COMPRESS_SECONDS` | `180` | Longer videos that are over the limit are left as links instead of shrunk. |
| `MAX_ENCODE_SECONDS` | `300` | Compression that runs longer than this is stopped, and the bot reacts with ❌. |
| `MAX_DOWNLOAD_SECONDS` | `600` | Longer videos aren't downloaded at all. |
| `DATA_DIR` | `/data` in Docker | Holds the yt-dlp binary and `cookies.txt`. |

