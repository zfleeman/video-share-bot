import pytest

from bot import find_link


@pytest.mark.parametrize(
    "url",
    [
        "https://www.instagram.com/reel/Chunk8-jurw/",
        "https://www.instagram.com/reels/Cop84x6u7CP/",
        "https://instagram.com/p/BQ0eAlwhDrw/?igsh=abc",
        "https://www.instagram.com/someuser/reel/CWqAgUZgCku/",
        "https://www.tiktok.com/@hankgreen1/video/7047596209028074758?lang=en",
        "https://vm.tiktok.com/ZMabc123/",
        "https://www.tiktok.com/t/ZTabc123/",
        "https://www.facebook.com/reel/1195289147628387",
        "https://www.facebook.com/watch/?v=647537299265662",
        "https://www.facebook.com/share/r/1AbCdEf/",
        "https://www.facebook.com/somepage/videos/123456/",
        "https://fb.watch/abc123/",
        "https://www.reddit.com/r/videos/comments/6rrwyj/that_small_heart_attack/",
        "https://www.reddit.com/r/videos/s/AbC123",
        "https://v.redd.it/abc123",
        "https://x.com/captainamerica/status/719944021058060289",
        "https://twitter.com/BrooklynNets/status/1349794411333394432?s=20",
        "https://mobile.twitter.com/someone/status/1234567890",
        "https://x.com/CTVJLaidlaw/status/1600649710662213632/video/1",
        "https://twitter.com/i/web/status/1234567890",
    ],
)
def test_finds_supported_links(url):
    assert find_link(f"lol look at this {url}") == url


@pytest.mark.parametrize(
    "content",
    [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",  # Discord embeds these fine
        "https://www.instagram.com/someuser/",  # a profile, not a post
        "https://www.tiktok.com/@hankgreen1",
        "https://x.com/captainamerica",  # a profile, not a post
        "https://fxtwitter.com/someone/status/1234567890",  # fix-embed sites already play the video
        "https://vxtwitter.com/someone/status/1234567890",
        "https://fixupx.com/someone/status/1234567890",
        "no links here",
        "<https://www.instagram.com/reel/Chunk8-jurw/>",  # the poster turned off the embed
        "||https://www.instagram.com/reel/Chunk8-jurw/||",  # spoiler
        "https://www.instagram.com/reel/AAA/ and https://www.tiktok.com/@a/video/1",  # more than one
    ],
)
def test_skips(content):
    assert find_link(content) is None


def test_strips_trailing_punctuation():
    assert find_link("(https://fb.watch/abc123/).") == "https://fb.watch/abc123/"


def test_same_link_twice_counts_once():
    url = "https://v.redd.it/abc123"
    assert find_link(f"{url} {url}") == url
