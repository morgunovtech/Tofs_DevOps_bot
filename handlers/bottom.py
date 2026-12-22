"""The row of buttons that sat under the input field until 4.0. It is gone,
but a phone may still show it: a tap answers as before and takes the row
away. The labels are kept in both languages as they were sent."""

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, ReplyKeyboardRemove

from handlers import about
from handlers.commands import GONE
from handlers.menu import send_main_menu
from utils.i18n import t

router = Router(name="bottom")

OLD_HOME = ("🏠 Главная", "🏠 Home")
OLD_HELP = ("📖 Что я умею", "❓ Значки", "📖 What I do", "❓ Icons")


async def take_away(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(t(GONE), reply_markup=ReplyKeyboardRemove())


@router.message(F.text.in_(OLD_HOME))
async def on_home(message: Message, state: FSMContext):
    await take_away(message, state)
    await send_main_menu(message)


@router.message(F.text.in_(OLD_HELP))
async def on_help(message: Message, state: FSMContext):
    await take_away(message, state)
    await message.answer(about.how_text(), reply_markup=about.how_keyboard())
