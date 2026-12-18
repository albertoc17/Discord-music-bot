import asyncio
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

import discord
import pytest

from personal_music_bot import administration
from personal_music_bot.administration import Administration
from personal_music_bot.bot import create_bot
from personal_music_bot.config import Settings


@pytest.fixture
def cleanup():
    member = MagicMock(spec=discord.Member, id=1)
    channel = MagicMock(spec=discord.TextChannel, id=2, mention="<#2>")
    guild = SimpleNamespace(id=3, me=MagicMock(spec=discord.Member))
    guild.get_channel = Mock(return_value=channel)
    channel.guild = guild
    channel.permissions_for.return_value = discord.Permissions(
        view_channel=True, read_message_history=True, manage_messages=True
    )
    channel.delete_messages = AsyncMock()
    interaction = SimpleNamespace(
        user=member,
        channel=channel,
        guild=guild,
        guild_id=guild.id,
        response=SimpleNamespace(
            defer=AsyncMock(), send_message=AsyncMock(), edit_message=AsyncMock()
        ),
        edit_original_response=AsyncMock(),
    )
    flags = discord.ApplicationFlags(gateway_message_content_limited=True)
    bot = SimpleNamespace(application_info=AsyncMock(return_value=SimpleNamespace(flags=flags)))
    return Administration(bot), interaction, channel, flags


def message(message_id, *, days_old=1, **attributes):
    data = dict(
        id=message_id,
        pinned=False,
        is_system=Mock(return_value=False),
        author=SimpleNamespace(id=4, bot=False),
        content="El AVISO",
        attachments=[],
        jump_url=f"https://discord.com/channels/3/2/{message_id}",
        created_at=discord.utils.utcnow() - timedelta(days=days_old),
        delete=AsyncMock(),
    )
    return SimpleNamespace(**(data | attributes))


async def history(*messages):
    for item in messages:
        yield item


async def test_admin_group_is_registered_for_guild_sync(monkeypatch, tmp_path) -> None:
    settings = Settings("test", guild_id=3, stats_database_path=str(tmp_path / "stats.sqlite3"))
    async with create_bot(settings) as bot:
        sync = AsyncMock(return_value=[])
        monkeypatch.setattr(bot.tree, "sync", sync)
        await bot.setup_hook()

        guild = discord.Object(id=3)
        sync.assert_awaited_once_with(guild=guild)
        group = bot.tree.get_command("admin", guild=guild)
        assert group.guild_only and group.default_permissions.manage_messages
        assert group.get_command("limpiar") is not None


async def test_confirm_revalidates_only_previewed_matches(cleanup) -> None:
    admin, interaction, channel, _ = cleanup
    edited, pinned_later = message(20), message(19)
    recent = [message(18), message(17)]
    old, outside_limit = message(16, days_old=20), message(15, days_old=20)
    already_pinned = message(23, pinned=True)
    bot_message = message(22, author=SimpleNamespace(id=5, bot=True))
    with_attachment = message(21, attachments=[object()])
    edited_after_preview = message(20, content="otro texto")
    pinned_after_preview = message(19, pinned=True)
    channel.history = Mock(
        side_effect=[
            history(
                already_pinned, bot_message, with_attachment, edited, pinned_later,
                *recent, old, outside_limit,
            ),
            history(edited_after_preview, pinned_after_preview, *recent, old, outside_limit),
        ]
    )

    await admin.clean.callback(
        admin, interaction, texto=" aviso ", bots=False, adjuntos=False, maximo=5
    )

    interaction.response.defer.assert_awaited_once_with(ephemeral=True)
    channel.delete_messages.assert_not_awaited()
    old.delete.assert_not_awaited()
    view = interaction.edit_original_response.call_args.kwargs["view"]
    assert "**6** coincidencias" in interaction.edit_original_response.call_args.kwargs["content"]

    await view.confirm.callback(interaction)
    await view.confirm.callback(interaction)

    channel.history.assert_called_with(before=discord.Object(id=21), limit=100, oldest_first=False)
    channel.delete_messages.assert_awaited_once_with(
        recent, reason="/admin limpiar solicitado por 1"
    )
    old.delete.assert_awaited_once()
    for excluded in (edited_after_preview, pinned_after_preview, outside_limit):
        excluded.delete.assert_not_awaited()
    result = interaction.edit_original_response.call_args.kwargs["content"]
    assert "**3** mensajes" in result
    assert "**2** dejaron de coincidir" in result


async def test_confirm_checks_target_permissions_again(cleanup) -> None:
    admin, interaction, channel, _ = cleanup
    channel.history = Mock(return_value=history(message(5)))
    await admin.clean.callback(admin, interaction, autor=SimpleNamespace(id=4))
    view = interaction.edit_original_response.call_args.kwargs["view"]
    channel.permissions_for.return_value = discord.Permissions(view_channel=True)

    await view.confirm.callback(interaction)

    channel.history.assert_called_once()
    channel.delete_messages.assert_not_awaited()
    assert "gestionar mensajes" in interaction.response.send_message.call_args.args[0]


async def test_without_message_content_never_matches_empty_attachment_data(cleanup) -> None:
    admin, interaction, channel, flags = cleanup
    flags.gateway_message_content_limited = False

    await admin.clean.callback(admin, interaction, adjuntos=False)

    channel.history.assert_not_called()
    result = interaction.edit_original_response.call_args.kwargs["content"]
    assert "Message Content Intent" in result


@pytest.mark.parametrize("use_link", [True, False], ids=["message-link", "user-id"])
async def test_cleanup_filters_author_who_left_the_guild(cleanup, use_link) -> None:
    admin, interaction, channel, flags = cleanup
    flags.gateway_message_content_limited = False
    departing_bot = SimpleNamespace(id=123456789012345678, bot=True)
    reference = message(12, days_old=40, author=departing_bot)
    another_bot = message(13, author=SimpleNamespace(id=5, bot=True))
    channel.fetch_message = AsyncMock(return_value=reference)
    channel.history = Mock(side_effect=[history(another_bot, reference), history(reference)])

    author_reference = reference.jump_url if use_link else str(departing_bot.id)
    await admin.clean.callback(admin, interaction, referencia_autor=author_reference)

    if use_link:
        channel.fetch_message.assert_awaited_once_with(reference.id)
    else:
        channel.fetch_message.assert_not_awaited()
    admin.bot.application_info.assert_not_awaited()
    view = interaction.edit_original_response.call_args.kwargs["view"]
    await view.confirm.callback(interaction)

    reference.delete.assert_awaited_once()
    another_bot.delete.assert_not_awaited()
    assert f"referencia_autor:{departing_bot.id}" in (
        interaction.edit_original_response.call_args.kwargs["content"]
    )


async def test_author_reference_must_link_to_the_selected_channel(cleanup) -> None:
    admin, interaction, channel, _ = cleanup
    channel.fetch_message = AsyncMock()

    await admin.clean.callback(
        admin, interaction, referencia_autor="https://discord.com/channels/3/99/12"
    )

    channel.fetch_message.assert_not_awaited()
    channel.history.assert_not_called()
    assert "del canal que vas a limpiar" in (
        interaction.edit_original_response.call_args.kwargs["content"]
    )


async def test_slow_deletion_reports_progress_and_times_out(cleanup, monkeypatch) -> None:
    admin, interaction, channel, _ = cleanup
    older = message(13, days_old=20)
    waiting = message(12, days_old=20, delete=AsyncMock(side_effect=asyncio.Event().wait))
    channel.history = Mock(side_effect=[history(older, waiting), history(older, waiting)])
    await admin.clean.callback(admin, interaction, autor=SimpleNamespace(id=4))
    view = interaction.edit_original_response.call_args.kwargs["view"]
    monkeypatch.setattr(administration, "CLEANUP_TIMEOUT", 0.05)

    await view.confirm.callback(interaction)

    older.delete.assert_awaited_once()
    waiting.delete.assert_awaited_once()
    assert channel.id not in admin.cleaning_channels
    edits = interaction.edit_original_response.call_args_list
    responses = [call.kwargs["content"] for call in edits]
    assert "uno por uno" in responses[1]
    assert "**1 de 2**" in responses[2]
    assert "Se agotó el tiempo" in responses[3]
    assert "**1** mensajes" in responses[3]
