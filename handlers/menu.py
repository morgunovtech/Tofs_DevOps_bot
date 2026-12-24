"""The main screen: what waits for the owner first, numbered, then one line
per section — sites, bots, machines, copies, dates. Five sections and no
more: a new function goes into one of them, the screen does not grow.
Details are a tap away (handlers.blocks, handlers.sites, handlers.todo)."""

from collections.abc import Iterable

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, Update

from handlers import todo
from handlers.common import ack, render
from handlers.overview import Copy, View, checked_at, gather, mute_until_local
from services import maintenance, notifier, servers, settings
from services import todo as todo_marks
from utils.i18n import plural, t
from utils.text import day_words, esc

router = Router(name="menu")

HOME_THINGS = 5     # as many things on the main screen, the rest in «📋 Дела»
SECTION_NAMES = {"sites": "Сайты", "bots": "Боты", "machines": "Машины", "copies": "Копии", "ends": "Сроки"}


def _section_words(v: View, section: str) -> str:
    """The section when all is well in it."""
    if section == "sites":
        n, fine = len(v.pages), sum(i == "✅" for _, i, _ in v.pages)
        if fine < n:
            return t("открываются {fine} из {n}").format(fine=fine, n=n)
        return f"{n} {plural(n, 'открывается', 'открываются', 'открываются')}"
    if section == "bots":
        jobs = v.in_section("bots")
        n, fine = len(jobs), sum(j.icon == "✅" for j in jobs)
        if fine < n:
            return t("на связи {fine} из {n}").format(fine=fine, n=n)
        return t("{n} на связи").format(n=n) if n else t("пока нет")
    if section == "machines":
        names = [s.name for s in v.servers]
        return ", ".join(names[:4]) + (t(" и ещё {n}").format(n=len(names) - 4) if len(names) > 4 else "")
    if section == "copies":
        if all(c.icon == "✅" for c in v.copies):
            return t("все свежие")
        bad = _worst_copy(v)
        return f"{bad.name}: {bad.words}"
    first = next((e for e in v.ends if not e.auto and not e.quiet), None)
    return t("ближайший {date}").format(date=day_words(first.until)) if first else t("пока нет")


def _worst_copy(v: View) -> Copy:
    return min(v.copies, key=lambda c: servers.RANK.get(c.icon, 9))


def _waiting(v: View, section: str) -> bool:
    """Nothing in the section has been checked yet."""
    icons = {"sites": [i for _, i, _ in v.pages], "bots": [j.icon for j in v.in_section("bots")],
             "machines": [s.icon for s in v.servers], "copies": [c.icon for c in v.copies]}.get(section)
    return bool(icons) and all(i == "⏳" for i in icons)


def section_lines(v: View, things: list[todo_marks.Thing], aside: Iterable[todo_marks.Thing] = ()) -> list[str]:
    """A line per section: its worst level, and how much in it waits for the
    owner. What the owner has put aside is «💤», never «✅»."""
    lines = []
    for section, name in SECTION_NAMES.items():
        if (section == "sites" and not v.pages) or (section == "machines" and not v.servers):
            continue
        mine = [x.icon for x in things if x.section == section]
        asleep = 0 if mine else sum(x.section == section for x in aside)
        if section == "ends":
            words = _section_words(v, section)
        elif mine:
            words = t("требует внимания: {n}").format(n=len(mine))
        elif asleep:
            words = t("отложено: {n}").format(n=asleep)
        else:
            words = t("жду первой проверки") if _waiting(v, section) else _section_words(v, section)
        if mine:
            icon = servers.worst(mine)
        elif asleep:
            icon = "💤"
        elif _waiting(v, section):
            icon = "⏳"
        else:
            icon = _worst_copy(v).icon if section == "copies" else "✅"
        lines.append(f"{icon} {t(name)} · {esc(words)}")
    return lines


def home_head(v: View, things: list[todo_marks.Thing], aside: list[todo_marks.Thing]) -> str:
    if things:
        return (t("{icon} Нужно от тебя: {n}").format(icon=things[0].icon, n=len(things)) + checked_at(v.checked))
    if v.checked is None and not any(j.ago is not None for j in v.jobs):
        return t("⏳ Первая проверка через минуту") if v.sites else t("⏳ Жду первой связи")
    if aside:
        return t("✅ Новых дел нет · отложено: {n}").format(n=len(aside)) + checked_at(v.checked)
    return t("✅ Всё в порядке") + checked_at(v.checked)


async def build_main_menu() -> tuple[str, InlineKeyboardMarkup]:
    return (await _main_menu())[:2]


async def _main_menu() -> tuple[str, InlineKeyboardMarkup, list[todo_marks.Thing]]:
    """(text, keyboard, the things it names)"""
    v = await gather()
    if not v.sites and not v.jobs:
        ends = [e for e in v.ends if not e.auto]
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=t("➕ Добавить первый сайт"), callback_data="site_add")],
            *([[InlineKeyboardButton(text=t("📅 Сроки"), callback_data="blk:ends")]] if ends else []),
            [InlineKeyboardButton(text=t("⚙️ Настройки"), callback_data="menu_settings")]])
        return (t("👋 Пока ни за чем не слежу. Добавь первый сайт — и я начну проверять его каждые "
                  "{minutes} мин и напишу, только если что-то сломается. Там же "
                  "можно добавить бота или задачу по расписанию: скажу, если замолчит.")
                .format(minutes=settings.check_interval_minutes())
                + (f"\n\n📅 {t('Сроки')} · {_section_words(v, 'ends')}" if ends else ""), kb, [])

    things, aside = await todo.folded(v)
    shown = things[:HOME_THINGS]
    lines = [home_head(v, things, aside), ""]
    lines += [f"{i}. {todo_marks.line(x)}" for i, x in enumerate(shown, 1)]
    if len(things) > len(shown):
        lines.append(t("… и ещё {n}").format(n=len(things) - len(shown)))
    lines += [*([""] if things else []), *section_lines(v, things, aside)]

    chips = []
    mute_until = await mute_until_local()
    if mute_until:
        chips.append(t("🔕 Молчу до {time}").format(time=mute_until))
    if maintenance.maintenance_now(None):
        chips.append(t("плановые работы"))
    if notifier.in_quiet_hours():
        chips.append(t("тихие часы"))
    if chips:
        lines += ["", " · ".join(chips)]

    rows = []
    if things:
        rows.append([InlineKeyboardButton(text=t("{icon} Разобрать дела ({n})").format(icon=things[0].icon, n=len(things)),
                                          callback_data=todo.PAGE)])
    elif aside:
        rows.append([InlineKeyboardButton(text=t("💤 Отложено: {n}").format(n=len(aside)), callback_data="todo:aside")])
    first = [InlineKeyboardButton(text=t("🌐 Сайты"), callback_data="blk:sites") if v.pages else
             InlineKeyboardButton(text=t("➕ Сайт"), callback_data="site_add"),      # the way to the first one
             InlineKeyboardButton(text=t("🤖 Боты"), callback_data="blk:bots")]
    if v.servers:
        first.append(InlineKeyboardButton(text=t("🖥 Машины"), callback_data="blk:servers"))
    rows += [first,
             [InlineKeyboardButton(text=t("💾 Копии"), callback_data="blk:copies"),
              InlineKeyboardButton(text=t("📅 Сроки"), callback_data="blk:ends")],
             # Silence is one tap away: before the owner starts working on something, and out of it after.
             [InlineKeyboardButton(text=t("🔔 Снова писать"), callback_data="mute:off") if mute_until
              else InlineKeyboardButton(text=t("🔕 Помолчать"), callback_data="menu_mute"),
              InlineKeyboardButton(text=t("⚙️ Настройки"), callback_data="menu_settings")]]
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), shown


@router.callback_query(F.data == notifier.HOME_NEW)
async def cb_home_below(call: CallbackQuery):
    """Under an alert: the main screen comes below, the alert stays."""
    await ack(call)
    if call.message:
        text, kb, shown = await _main_menu()
        await call.message.answer(text=text, reply_markup=kb)
        await todo_marks.remember(todo_marks.seen(shown))


async def send_main_menu(target: Message | CallbackQuery):
    header, kb, shown = await _main_menu()
    await render(target, header, kb)
    await todo_marks.remember(todo_marks.seen(shown))       # seen once Telegram has taken the screen


@router.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext):
    await state.clear()  # a menu tap always aborts any pending input flow
    await send_main_menu(message)


# Old buttons from earlier layouts still land somewhere sensible: the
# «🌍 Сайты» list and «⏰ Контроль задач» are the main screen now.
_LEGACY_MAIN = {"menu_main", "menu_more", "menu_health", "menu_connections", "menu_sites", "menu_check_site",
                "menu_hb", "menu_uptime", "menu_ssl", "menu_domains", "menu_links", "menu_seo", "menu_status",
                "run_full_check"}   # «🔎 Проверить всё сейчас» — the main screen is never older than a minute or two


@router.callback_query(F.data.in_(_LEGACY_MAIN))
async def cb_main_menu(call: CallbackQuery, state: FSMContext):
    await ack(call)
    await state.clear()
    await send_main_menu(call)


@router.callback_query(F.data.startswith("fsm_cancel"))
async def cb_fsm_cancel(call: CallbackQuery, state: FSMContext, dispatcher: Dispatcher, bot: Bot):
    """«✖️ Отмена» under an input step: back to the screen the step was
    opened from (fsm_cancel:<its callback>, drawn by its own handler through
    the dispatcher), else the main screen. On a prompt whose step is already
    closed (a bottom button, another tap, a restart) the way back is the
    same — only the toast differs."""
    closed = await state.get_state() is None
    await state.clear()
    back = call.data.partition(":")[2]
    if not back or back == "menu_main":
        await ack(call, t("Нечего отменять — этот шаг уже закрыт") if closed else t("Отменено"))
        await send_main_menu(call)
        return
    if closed:
        await ack(call, t("Нечего отменять — этот шаг уже закрыт"))
    await dispatcher.feed_update(bot, Update(update_id=0, callback_query=call.model_copy(update={"data": back})))
