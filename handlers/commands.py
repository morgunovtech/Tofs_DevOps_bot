"""Telegram's ☰ menu: two doors, «🏠 Главная» and «📖 Как я работаю» — the
only buttons outside the messages."""

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand, BotCommandScopeChat, MenuButtonCommands, ReplyKeyboardRemove

from db.database import get_state, set_state
from handlers.common import HOME, HOW
from services import runtime
from utils.i18n import t

logger = logging.getLogger(__name__)

# Left by versions before 4.0: the chat still has the row under the input field.
BOTTOM_SHOWN = "ui:bottom_keyboard"
GONE = ("Кнопок под полем ввода больше нет: всё — на главном экране. Открыть его можно из ☰ Меню слева от поля "
        "ввода или кнопкой «🏠 Главная» под любым моим сообщением.")


async def publish_commands(bot: Bot):
    """Telegram's ☰ menu, for the owner's chats alone — a stranger who finds
    the bot is offered nothing. Sent again when the language changes."""
    await bot.delete_my_commands()
    if not runtime.admin_chat_id():
        return
    await bot.set_chat_menu_button(menu_button=MenuButtonCommands())
    for chat_id in dict.fromkeys(filter(None, (runtime.admin_chat_id(), runtime.owner_private_chat()))):
        try:
            await bot.set_my_commands([BotCommand(command="menu", description=t(HOME)),
                                       BotCommand(command="how", description=t(HOW))],
                                      scope=BotCommandScopeChat(chat_id=chat_id))
        except TelegramAPIError as e:       # the owner of a group's bot may never have opened their own chat with it
            logger.warning("Could not publish the commands to a chat: %s", type(e).__name__)


async def try_publish_commands(bot: Bot | None):
    """The ☰ menu is a convenience: Telegram refusing it must not break a tap."""
    if bot is None:
        return
    try:
        await publish_commands(bot)
    except TelegramAPIError as e:
        logger.warning("Could not publish the commands: %s", type(e).__name__)


async def take_old_keyboard_away(bot: Bot):
    """Once, at the first start of 4.0: only a message can remove the row."""
    if not await get_state(BOTTOM_SHOWN) or not runtime.admin_chat_id():
        return
    await bot.send_message(chat_id=runtime.admin_chat_id(), text=t(GONE), reply_markup=ReplyKeyboardRemove(),
                           disable_notification=True)
    await set_state(BOTTOM_SHOWN, None)
