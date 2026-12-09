from personal_music_bot.media import MediaResolver, Track, format_duration


def test_format_duration() -> None:
    assert format_duration(None) == "duracion desconocida"
    assert format_duration(65) == "1:05"
    assert format_duration(3661) == "1:01:01"


async def test_stream_for_preserves_http_headers(monkeypatch) -> None:
    resolver = MediaResolver(max_playlist_items=10)
    track = Track("Song", "https://example.com/watch", 60, 1, "Listener")
    info = {
        "url": "https://cdn.example.com/audio",
        "title": "Resolved song",
        "http_headers": {
            "User-Agent": "Mozilla/5.0",
            "Referer": "https://example.com/",
        },
        "available_at": 1_800_000_005,
    }
    monkeypatch.setattr(resolver, "_extract", lambda _query, _options: info)

    stream = await resolver.stream_for(track)

    assert stream.url == info["url"]
    assert stream.title == info["title"]
    assert stream.http_headers == info["http_headers"]
    assert stream.available_at == info["available_at"]

