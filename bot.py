"""
A Discord bot that replies to social media links with the video as a file, so people without accounts can watch it.

When someone posts a supported link, the bot downloads the video with yt-dlp, shrinks it with ffmpeg4discord if
it's over Discord's upload limit, and replies to the message with the video. If anything fails, it reacts with ❌.
"""

import asyncio
import contextlib
import logging
import os
import platform
import re
import signal
import tempfile
import urllib.request
from pathlib import Path

import discord

log = logging.getLogger("video-share-bot")

DATA_DIR = Path(os.environ.get("DATA_DIR", "data"))
YTDLP = DATA_DIR / "yt-dlp"
COOKIES = DATA_DIR / "cookies.txt"  # optional Netscape cookie file, needed for Reddit

# Discord's limit is 20 MB without Level 2 boosts. Decimal megabytes keep us safely under it either way.
UPLOAD_LIMIT_BYTES = int(float(os.environ.get("UPLOAD_LIMIT_MB", "20")) * 1_000_000)
# Videos longer than these are left as links: too long to download, or too long to shrink and still look okay.
MAX_DOWNLOAD_SECONDS = int(os.environ.get("MAX_DOWNLOAD_SECONDS", "600"))
MAX_COMPRESS_SECONDS = int(os.environ.get("MAX_COMPRESS_SECONDS", "180"))
# Give up on an encode that runs longer than this, so one slow video can't hold up the queue.
MAX_ENCODE_SECONDS = int(os.environ.get("MAX_ENCODE_SECONDS", "300"))

# yt-dlp's standalone builds, by `platform.machine()` / `sys.platform`. The nightly channel gets site fixes first.
YTDLP_RELEASES = "https://github.com/yt-dlp/yt-dlp-nightly-builds/releases/latest/download/"
YTDLP_BUILDS = {"x86_64": "yt-dlp_linux", "aarch64": "yt-dlp_linux_aarch64", "arm64": "yt-dlp_macos"}

# Links to posts that hold a video. A link wrapped in <angle brackets> is skipped, since that's how people say
# "don't embed this".
LINK_PATTERN = re.compile(
    r"(?<!<)https?://(?:[\w-]+\.)*(?:"
    r"instagram\.com/(?:[\w.]+/)?(?:reels?|p|tv)/[\w-]+"
    r"|(?:vm|vt)\.tiktok\.com/\w+"
    r"|tiktok\.com/(?:@[\w.-]+/video/\d+|t/\w+)"
    r"|facebook\.com/(?:reel/\d+|watch/?\?v=\d+|share/[rv]/\w+|[\w.]+/videos/)"
    r"|fb\.watch/\w+"
    r"|reddit\.com/(?:r/\w+/(?:comments|s)/\w+|comments/\w+)"
    r"|redd\.it/\w+"
    r"|(?:twitter|x)\.com/(?:i/web|\w+)/status/\d+"
    r")[^\s<>|]*",
    re.IGNORECASE,
)


def find_link(content: str) -> str | None:
    """Returns the message's one supported link, or None when it has none, several, or a spoiler."""
    if "||" in content:  # reposting would show the video without the spoiler
        return None
    links = {m.rstrip(".,!?)'\"*_~") for m in LINK_PATTERN.findall(content)}
    return links.pop() if len(links) == 1 else None


# How yt-dlp says a post has no video at all (a text tweet, a photo post), as opposed to a download failing.
NO_VIDEO = re.compile(r"no video|no media", re.IGNORECASE)


class NoVideoError(Exception):
    """The post has no video, so there's nothing to share."""


async def run(*args: str | Path, timeout: float = 300) -> tuple[int, str]:
    """Runs a command and returns its exit code and combined output. On timeout, kills it and anything it started."""
    proc = await asyncio.create_subprocess_exec(
        *map(str, args), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, start_new_session=True
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except TimeoutError:
        # Its own session makes it a process group leader, so this also stops the ffmpeg it launched.
        os.killpg(proc.pid, signal.SIGKILL)
        await proc.wait()
        return 1, f"timed out after {timeout} seconds"
    return proc.returncode, out.decode(errors="replace")


async def update_ytdlp() -> None:
    """Downloads yt-dlp the first time, then updates it before every download, since site changes break it often."""
    if not YTDLP.exists():
        build = YTDLP_BUILDS[platform.machine()]
        log.info("Downloading %s", build)
        await asyncio.to_thread(urllib.request.urlretrieve, YTDLP_RELEASES + build, YTDLP)
        YTDLP.chmod(0o755)
    code, out = await run(YTDLP, "--update-to", "nightly", timeout=120)
    log.info("yt-dlp update: %s", out.strip().splitlines()[-1] if out.strip() else code)


async def download(link: str, folder: Path) -> Path | None:
    """Downloads the link's video into `folder`, preferring H.264 up to 1080p so it plays everywhere."""
    args = [
        YTDLP,
        "--quiet",
        "--no-warnings",
        "--playlist-items", "1",  # a carousel post's first video
        "-S", "vcodec:h264,res:1080,acodec:aac",
        "--merge-output-format", "mp4",
        "--match-filter", f"duration<=?{MAX_DOWNLOAD_SECONDS}",  # the ? lets videos without a duration through
        "-o", folder / "video.%(ext)s",
    ]  # fmt: skip
    if COOKIES.exists():
        args += ["--cookies", COOKIES]
    code, out = await run(*args, link)
    if code != 0:
        if NO_VIDEO.search(out):
            raise NoVideoError(out.strip())
        log.warning("yt-dlp failed for %s: %s", link, out.strip())
    return next(folder.glob("video.*"), None)


async def compress(video: Path) -> Path | None:
    """Shrinks the video under the upload limit with ffmpeg4discord. Returns None if it's too long or too slow."""
    _, out = await run("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video)
    duration = float(out.strip() or 0)
    if duration > MAX_COMPRESS_SECONDS:
        log.info("%.0f-second video is too long to compress", duration)
        return None

    small = video.parent / "small.mp4"
    target_mib = UPLOAD_LIMIT_BYTES / 1024**2 * 0.95
    args = ["ff4d", video, "-s", f"{target_mib:.2f}", "-a", "96", "-o", small, "--no-config"]
    code, out = await run(*args, timeout=MAX_ENCODE_SECONDS)
    if code != 0:
        log.warning("ff4d failed: %s", out.strip()[-1000:])
        return None
    return small


class VideoShareBot(discord.Client):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.message_content = True  # privileged: turn it on in the Developer Portal's Bot tab
        super().__init__(intents=intents)
        self.lock = asyncio.Lock()  # one video at a time, so two encodes don't compete for the CPU
        # Link message ID -> the bot's video reply, so deleting the link deletes the video. Forgotten on restart.
        self.replies: dict[int, discord.Message] = {}

    async def on_ready(self) -> None:
        log.info("Logged in as %s", self.user)

    async def on_message(self, message: discord.Message) -> None:
        if not message.guild or message.author.bot:
            return
        if not (link := find_link(message.content)):
            return

        async with self.lock:
            await message.add_reaction("⏳")
            try:
                shared = await self.reply_with_video(message, link)
            except NoVideoError as e:
                log.info("No video in %s: %s", link, e)
                with contextlib.suppress(discord.NotFound):  # not a failure, so just take the ⏳ back off
                    await message.remove_reaction("⏳", self.user)
                return
            except Exception:  # e.g. a 413 from Discord when the file is still too big
                log.exception("Couldn't share %s", link)
                shared = False
            if not shared:
                with contextlib.suppress(discord.NotFound):  # the link message was deleted while we worked
                    await message.add_reaction("❌")

    async def reply_with_video(self, message: discord.Message, link: str) -> bool:
        """Downloads the video, shrinks it if needed, and replies with it. Returns False if it gave up."""
        with tempfile.TemporaryDirectory(prefix="video-share-") as tmp:
            await update_ytdlp()
            if not (video := await download(link, Path(tmp))):
                return False

            if video.stat().st_size > UPLOAD_LIMIT_BYTES:
                await message.add_reaction("🗜️")  # ffmpeg4discord at work
                video = await compress(video)
                if not video or video.stat().st_size > UPLOAD_LIMIT_BYTES:
                    return False

            reply = await message.reply(file=discord.File(video, filename=f"video{video.suffix}"), mention_author=False)
        self.replies[message.id] = reply
        log.info("Shared %s for %s", link, message.author)
        return True

    async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent) -> None:
        """Deletes the video reply when its link message is deleted, so it isn't left replying to nothing."""
        if reply := self.replies.pop(payload.message_id, None):
            await reply.delete()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    VideoShareBot().run(os.environ["DISCORD_BOT_TOKEN"], log_handler=None)


if __name__ == "__main__":
    main()
