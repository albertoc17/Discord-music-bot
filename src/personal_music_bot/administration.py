from __future__ import annotations

import asyncio
import logging
import re
from contextlib import suppress
from dataclasses import dataclass
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands

logger = logging.getLogger(__name__)

CLEANUP_PERMISSIONS = discord.Permissions(
    view_channel=True, read_message_history=True, manage_messages=True
)
CONTENT_REQUIRED = (
    "Para filtrar por texto o adjuntos, activa **Message Content Intent** "
    "en la sección **Bot** del Discord Developer Portal."
)
AUTHOR_REFERENCE = re.compile(
    r"(?:https://(?:(?:www|canary|ptb)\.)?discord(?:app)?\.com/channels/"
    r"(?P<guild>[0-9]{1,20})/(?P<channel>[0-9]{1,20})/)?(?P<id>[0-9]{1,20})"
)
CLEANUP_TIMEOUT = 12 * 60
PROGRESS_INTERVAL = 5


class InvalidAuthorReference(ValueError):
    pass


@dataclass(frozen=True)
class MessageQuery:
    text: str | None
    author_id: int | None
    bots: bool | None
    attachments: bool | None

    def matches(self, message: discord.Message) -> bool:
        return (
            not message.pinned
            and not message.is_system()
            and (self.text is None or self.text in message.content.casefold())
            and (self.author_id is None or self.author_id == message.author.id)
            and (self.bots is None or self.bots == message.author.bot)
            and (self.attachments is None or self.attachments == bool(message.attachments))
        )


def cleanup_permission_error(
    interaction: discord.Interaction, channel: discord.TextChannel
) -> str | None:
    if not isinstance(interaction.user, discord.Member) or interaction.guild_id != channel.guild.id:
        return "La limpieza solo funciona en canales de texto de este servidor."
    if not CLEANUP_PERMISSIONS.is_subset(channel.permissions_for(interaction.user)):
        return "Necesitas ver el canal, leer el historial y gestionar mensajes en el canal elegido."
    bot_member = channel.guild.me
    if bot_member is None or not CLEANUP_PERMISSIONS.is_subset(channel.permissions_for(bot_member)):
        return "Arturo necesita ver el canal, leer el historial y gestionar mensajes en ese canal."
    return None


async def author_from_reference(channel: discord.TextChannel, reference: str) -> int:
    match = AUTHOR_REFERENCE.fullmatch(reference.strip())
    if match is None:
        raise InvalidAuthorReference(
            "Pega un enlace de mensaje del canal elegido o el ID del autor."
        )
    reference_id = int(match["id"])
    if not 0 < reference_id < 2**64:
        raise InvalidAuthorReference("El identificador de Discord no es válido.")
    if match["channel"] is None:
        return reference_id
    if (int(match["guild"]), int(match["channel"])) != (channel.guild.id, channel.id):
        raise InvalidAuthorReference(
            "El enlace debe ser de un mensaje del canal que vas a limpiar."
        )
    try:
        message = await channel.fetch_message(reference_id)
    except discord.NotFound as error:
        raise InvalidAuthorReference(
            "Ese mensaje ya no está disponible. Usa otro enlace o el ID del autor."
        ) from error
    return message.author.id


@app_commands.guild_only()
@app_commands.default_permissions(manage_messages=True)
class Administration(
    commands.GroupCog, group_name="admin", group_description="Administración del servidor"
):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.cleaning_channels: set[int] = set()

    async def can_read_content(self, query: MessageQuery) -> bool:
        if query.text is None and query.attachments is None:
            return True
        # REST access depends on the current application flags, not the Gateway configuration.
        flags = (await self.bot.application_info()).flags
        return flags.gateway_message_content or flags.gateway_message_content_limited

    @app_commands.command(
        name="limpiar", description="Busca mensajes y permite confirmar su borrado"
    )
    @app_commands.describe(
        texto="Texto literal que debe aparecer en el mensaje, sin distinguir mayúsculas",
        autor="Usuario que escribió el mensaje",
        referencia_autor="Enlace a un mensaje del autor en este canal o su ID de usuario",
        bots="Sí para mensajes de bots, No para mensajes de personas",
        adjuntos="Sí para mensajes con archivos adjuntos, No para mensajes sin adjuntos",
        canal="Canal de texto que quieres limpiar. Por defecto, el canal actual",
        revisar="Cantidad de mensajes recientes que se revisarán. Por defecto, 100",
        maximo="Cantidad máxima de coincidencias que se podrán borrar. Por defecto, 100",
    )
    async def clean(
        self,
        interaction: discord.Interaction,
        texto: app_commands.Range[str, 1, 200] | None = None,
        autor: discord.User | None = None,
        referencia_autor: app_commands.Range[str, 1, 256] | None = None,
        bots: bool | None = None,
        adjuntos: bool | None = None,
        canal: discord.TextChannel | None = None,
        revisar: app_commands.Range[int, 1, 1000] = 100,
        maximo: app_commands.Range[int, 1, 100] = 100,
    ) -> None:
        channel = canal or interaction.channel
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("Elige un canal de texto.", ephemeral=True)
            return
        error = cleanup_permission_error(interaction, channel)
        if error:
            await interaction.response.send_message(error, ephemeral=True)
            return

        text = texto.strip().casefold() if texto is not None else None
        filters = (text, autor, referencia_autor, bots, adjuntos)
        if text == "" or all(value is None for value in filters):
            await interaction.response.send_message(
                "Indica un filtro como `texto`, `autor`, `referencia_autor`, `bots` o `adjuntos`.",
                ephemeral=True,
            )
            return
        if autor is not None and referencia_autor is not None:
            await interaction.response.send_message(
                "Elige solo una opción para indicar el autor, `autor` o `referencia_autor`.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        try:
            author_id = autor.id if autor else None
            if referencia_autor is not None:
                author_id = await author_from_reference(channel, referencia_autor)
            query = MessageQuery(text, author_id, bots, adjuntos)
            if not await self.can_read_content(query):
                await interaction.edit_original_response(content=CONTENT_REQUIRED)
                return
            matches = []
            scanned = 0
            async for message in channel.history(limit=revisar, oldest_first=False):
                scanned += 1
                if query.matches(message):
                    matches.append(message)
        except InvalidAuthorReference as error:
            await interaction.edit_original_response(content=str(error))
            return
        except discord.HTTPException:
            logger.warning("No se pudo leer el historial del canal %s", channel.id, exc_info=True)
            await interaction.edit_original_response(
                content="Discord no permitió revisar el historial."
            )
            return

        summary = (
            f"En {channel.mention} revisé **{scanned}** mensajes y encontré "
            f"**{len(matches)}** coincidencias."
        )
        if not matches:
            await interaction.edit_original_response(content=summary)
            return

        selected = matches[:maximo]
        examples = " · ".join(
            f"[Mensaje {index}]({message.jump_url})"
            for index, message in enumerate(selected[:5], start=1)
        )
        view = CleanupPreview(self, interaction, channel.id, query, selected, revisar)
        await interaction.edit_original_response(
            content=(
                f"{summary}\nSe borrarán hasta **{len(selected)}** mensajes, empezando por los "
                f"más recientes. Los fijados se conservan.\n{examples}\n"
                "La confirmación vence en 60 segundos."
            ),
            view=view,
            allowed_mentions=discord.AllowedMentions.none(),
        )


class CleanupPreview(discord.ui.View):
    def __init__(
        self,
        admin: Administration,
        preview: discord.Interaction,
        channel_id: int,
        query: MessageQuery,
        selected: list[discord.Message],
        history_limit: int,
    ) -> None:
        super().__init__(timeout=60)
        self.admin = admin
        self.preview = preview
        self.channel_id = channel_id
        self.query = query
        self.message_ids = {message.id for message in selected}
        self.history_limit = history_limit

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.preview.user.id and not self.is_finished():
            return True
        await interaction.response.send_message(
            "Esta confirmación ya no está disponible para ti.", ephemeral=True
        )
        return False

    async def on_timeout(self) -> None:
        with suppress(discord.HTTPException):
            await self.preview.edit_original_response(
                content="La confirmación expiró. Vuelve a ejecutar `/admin limpiar`.", view=None
            )

    @discord.ui.button(label="Cancelar", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.is_finished():
            return
        self.stop()
        await interaction.response.edit_message(content="Limpieza cancelada.", view=None)

    async def show_progress(
        self, interaction: discord.Interaction, processed: int, total: int, *, individual: bool
    ) -> None:
        content = (
            f"Limpieza en curso. Discord aceptó el borrado de **{processed} de {total}** mensajes."
        )
        if individual:
            content += "\nDiscord borra los mensajes antiguos uno por uno. Esto puede tardar."
        with suppress(discord.HTTPException):
            await interaction.edit_original_response(content=content)

    @discord.ui.button(label="Confirmar borrado", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.is_finished():
            return
        channel = interaction.guild.get_channel(self.channel_id) if interaction.guild else None
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message(
                "El canal ya no está disponible.", ephemeral=True
            )
            return
        error = cleanup_permission_error(interaction, channel)
        if error:
            await interaction.response.send_message(error, ephemeral=True)
            return
        if self.channel_id in self.admin.cleaning_channels:
            await interaction.response.send_message(
                "Ya hay una limpieza en este canal. Intenta confirmar de nuevo en unos segundos.",
                ephemeral=True,
            )
            return

        self.admin.cleaning_channels.add(self.channel_id)
        self.stop()
        processed = 0
        try:
            await interaction.response.edit_message(content="Comprobando coincidencias…", view=None)
            # Leave time to report the result before the Discord interaction token expires.
            async with asyncio.timeout(CLEANUP_TIMEOUT):
                if not await self.admin.can_read_content(self.query):
                    await interaction.edit_original_response(content=CONTENT_REQUIRED)
                    return

                # Reread the selected range to catch edits, pins and deletes since the preview.
                before = discord.Object(id=max(self.message_ids) + 1)
                matches = [
                    message
                    async for message in channel.history(
                        before=before, limit=self.history_limit, oldest_first=False
                    )
                    if message.id in self.message_ids and self.query.matches(message)
                ]
                cutoff = discord.utils.utcnow() - timedelta(days=14) + timedelta(minutes=1)
                recent = [message for message in matches if message.created_at > cutoff]
                individual = len(recent) < len(matches)
                if matches:
                    await self.show_progress(
                        interaction, processed, len(matches), individual=individual
                    )
                if len(recent) > 1:
                    await channel.delete_messages(
                        recent, reason=f"/admin limpiar solicitado por {interaction.user.id}"
                    )
                    processed = len(recent)

                loop = asyncio.get_running_loop()
                next_progress = loop.time()
                for message in matches[processed:]:
                    if processed and loop.time() >= next_progress:
                        await self.show_progress(
                            interaction, processed, len(matches), individual=individual
                        )
                        next_progress = loop.time() + PROGRESS_INTERVAL
                    try:
                        await message.delete()
                    except discord.NotFound as error:
                        if error.code != 10008:  # Unknown Message
                            raise
                    else:
                        processed += 1
        except TimeoutError:
            logger.warning("Se agotó el tiempo de limpieza del canal %s", channel.id)
            result = (
                f"Se agotó el tiempo de limpieza. Discord aceptó el borrado de **{processed}** "
                "mensajes. Ejecuta `/admin limpiar` para revisar los que queden."
            )
        except (discord.HTTPException, discord.RateLimited):
            logger.warning("Falló la limpieza del canal %s", channel.id, exc_info=True)
            result = (
                "La limpieza se interrumpió. Discord aceptó el borrado de "
                f"**{processed}** mensajes."
            )
        else:
            skipped = len(self.message_ids) - processed
            result = (
                f"Limpieza terminada en {channel.mention}. Discord aceptó el borrado de "
                f"**{processed}** mensajes. **{skipped}** dejaron de coincidir o ya no estaban."
            )
        finally:
            self.admin.cleaning_channels.remove(self.channel_id)

        logger.info("Limpieza de %s por %s: %s", channel.id, interaction.user.id, processed)
        if self.query.author_id is not None:
            result += f"\nPara repetir el filtro, usa `referencia_autor:{self.query.author_id}`."
        await interaction.edit_original_response(
            content=result, allowed_mentions=discord.AllowedMentions.none()
        )
