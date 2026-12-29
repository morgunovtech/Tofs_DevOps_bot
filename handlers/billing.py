"""💳 Оплаты («⚙️ Настройки»): what is paid, how much and when —
the list, a card per service, the five-step form and the checks of the
server. The reminders and the renewal are services.billing.

«📄 Список из GitHub» keeps the list as a file in the owner's repository
(services.register): where the file is, how the last read went, «🔄
Прочитать снова», another file, switching it off. The list screen then
has two groups — the entries with reminders (cards, as before) and
«Списываются сами», one line each with no buttons — and under them the
file's own lines: where it is, ⚠️ when it cannot be read, 🟠 what was
skipped. A card of an entry of the file has no «🗑 Убрать»: it is changed
in the file, and a button leads there."""

from datetime import date

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from db.database import get_all_sites
from handlers.common import CANCEL, STALE_TAP, ack, cancel_kb, cb_args, cb_int, mark, render
from services import billing, integrations, register
from services.billing import Service
from utils import validate
from utils.i18n import t
from utils.text import day_words, esc
from utils.urls import host_of, site_label

router = Router(name="billing")

LIST = "bill:list"
FILE = "bill:reg"
BELLS = "bill:bells"
BELLS_PAGE = 12
# The room of one message for the list: the group of entries charged by
# themselves is cut to it («… и ещё N»), the rest always fits.
ROOM = 3900
INTRO = ("Хостинг без API не скажет, что на балансе кончаются деньги, — сервер просто перестанет отвечать. "
         "Запиши сюда, сколько и когда списывается: напомню 🟠 за 3 дня, а о сервере, который за неоплату отключат, — ещё и 🔴 в день списания.")


class BillingForm(StatesGroup):
    name = State()
    amount = State()
    due = State()
    period = State()
    panel = State()


class RegisterForm(StatesGroup):
    address = State()


def _back_to_list() -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton(text=t("← Оплаты"), callback_data=LIST)]


def _file_lines(state: dict) -> list[str]:
    """Under the list: where it comes from, ⚠️ when the file cannot be read, 🟠 what was skipped."""
    if not register.configured():
        return []
    addr, read = esc(state.get("addr") or integrations.billing_register()), register.read_words(state)
    lines = [t("📄 Из файла <code>{addr}</code>, прочитан {when}.").format(addr=addr, when=read) if read else
             t("📄 Из файла <code>{addr}</code> — ещё не прочитан.").format(addr=addr)]
    return lines + [x for x in (register.fail_line(state), register.skipped_line(state)) if x]


async def list_screen() -> tuple[str, InlineKeyboardMarkup]:
    now = billing.today()
    known = await billing.services()
    state = await register.cache() if register.configured() else {}
    quiet = await billing.quiet()
    silent, tail = register.silent_lines(state, now, quiet), _file_lines(state)
    lines = [t("💳 Оплаты"), ""]
    if silent:
        lines.append(t("<b>С напоминанием</b>"))
    lines += [billing.line(s, now, billing.key(s.name) in quiet) for s in known] or [t("Записей с напоминанием нет.") if tail else t(INTRO)]
    if silent:
        head = t("<b>Списываются сами</b> — скажу один раз, за {n} дня").format(n=register.SILENT_STEP)
        more = t("… и ещё {n} — весь список в файле")
        room = ROOM - len("\n".join([*lines, "", head, more, "", *tail]))
        shown = []
        for row in silent:
            if (room := room - len(row) - 1) < 0:
                break
            shown.append(row)
        lines += ["", head, *shown]
        if len(shown) < len(silent):
            lines.append(more.format(n=len(silent) - len(shown)))
    lines += ["", *tail] if tail else []
    rows = [[InlineKeyboardButton(text=f"⚙️ {s.name}"[:40], callback_data=f"bill:show:{s.id}")] for s in known]
    if len(known) < billing.MAX_SERVICES:
        rows.append([InlineKeyboardButton(text=t("➕ Сервер или подписка"), callback_data="bill:add")])
    if known or silent:
        rows.append([InlineKeyboardButton(text=t("🔔 О чём напоминать"), callback_data=BELLS)])
    rows.append([InlineKeyboardButton(text=t("📄 Список из GitHub"), callback_data=FILE)])
    rows.append([InlineKeyboardButton(text=t("← Сроки"), callback_data="blk:ends"),
                 InlineKeyboardButton(text=t("← Настройки"), callback_data="menu_settings")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def summary() -> str:
    """For the «⚙️ Настройки» hub: the nearest charge, or «нет»."""
    known = await billing.services()
    if not known:
        return t("нет")
    first = known[0]
    return t("{name} — {date}").format(name=first.name, date=day_words(first.due_date)) + (
        t(" и ещё {n}").format(n=len(known) - 1) if len(known) > 1 else "")


async def card(s: Service) -> tuple[str, InlineKeyboardMarkup]:
    now = billing.today()
    labels = await billing.tied_labels(s)
    charge = (t("{icon} Следующее списание — {date} ({when}), {amount}, {period}.") if s.amount else
              t("{icon} Следующее списание — {date} ({when}), {period}."))
    lines = [f"💳 {esc(s.name)}", "",
             charge.format(icon=billing.icon(s, now), date=day_words(s.due_date, year=True),
                           when=billing.when_words(s.due_date, now), amount=esc(s.amount),
                           period=billing.period_words(s.months)),
             t("Панель: {host}").format(host=esc(host_of(s.panel))) if s.panel else t("Панель не задана.")]
    if s.note:
        lines.append(f"📝 {esc(s.note)}")
    lines.append("")
    if labels:
        lines += [t("Проверки этого сервера: {labels}.").format(labels=esc(", ".join(labels))),
                  t("Если после даты списания перестанут отвечать все — назову в тревоге причину: похоже на "
                    "неоплату. Отвечают на следующий день после списания — сам сдвину дату на период вперёд.")]
    else:
        lines.append(t("Проверки сервера не выбраны: я не узнаю, что его заблокировали, и сам дату не сдвину — "
                       "после оплаты нажми «✅ Оплачено»."))
    quiet = billing.key(s.name) in await billing.quiet()
    if quiet:
        lines.append(t("🔕 Об этой оплате не напоминаю."))
    bell = (InlineKeyboardButton(text=t("🔔 Напоминать"), callback_data=f"bill:ring:{billing.hush_id(s.name)}") if quiet
            else billing.hush_button(s.name))
    nxt = billing.shift(s.due_date, s.day, s.months)
    second = [InlineKeyboardButton(text=t("🔗 Проверки сервера"), callback_data=f"bill:chk:{s.id}")]
    if s.source:
        # Its name, sum, period and panel are the file's: no «🗑 Убрать» and nothing to edit here.
        addr = register.address()
        lines += ["", t("📄 Запись из файла{file} — название, сумма, период и ссылка меняются там. Дату веду сам; "
                        "из файла беру её, когда она там изменилась.").format(
            file=f" <code>{esc(addr)}</code>" if addr else "")]
        if addr:
            second.append(InlineKeyboardButton(text=t("↗️ Файл на GitHub"), url=register.file_url(addr)))
    else:
        second.append(InlineKeyboardButton(text=t("🗑 Убрать"), callback_data=f"bill:del:{s.id}"))
    rows = [billing.pay_row(s.panel, f"↗️ {host_of(s.panel)}" if s.panel else "",
                            t("✅ Оплачено — следующее {date}").format(date=day_words(nxt)), billing.paid_cb(s)),
            second, [bell], _back_to_list()]
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


GONE = "Такой записи больше нет"


async def _service(call: CallbackQuery, arg: str | None) -> Service | None:
    s = await billing.get(cb_int(arg)) if cb_int(arg) is not None else None
    if s is None:
        await ack(call, t(GONE), show_alert=True)
    return s


async def _to_change(call: CallbackQuery, arg: str | None) -> Service | None:
    """The service a tap is about to change: answered first — a tap queued
    while the bot was down changes nothing — and read after the answer.
    The change itself goes through billing.update, mark_paid or remove:
    they read the row once more under the lock every writer takes."""
    if not await _service(call, arg):
        return None
    if not await ack(call):
        await call.message.answer(t(STALE_TAP))
        return None
    return await billing.get(cb_int(arg))


@router.callback_query(F.data == LIST)
async def cb_list(call: CallbackQuery):
    await ack(call)
    await render(call, *await list_screen())


@router.callback_query(F.data.startswith("bill:show:"))
async def cb_show(call: CallbackQuery):
    if s := await _service(call, call.data.split(":")[2]):
        await ack(call)
        await render(call, *await card(s))


@router.callback_query(F.data.startswith("bill:paid:"))
async def cb_paid(call: CallbackQuery):
    """From the card — the card again; from a reminder («:a») — one line in
    its place: the reminder has done its job. Only the charge the button was
    shown for moves the date: an old one finds it moved already."""
    args = call.data.split(":")
    if not (s := await _to_change(call, args[2])):
        return
    if len(args) > 3 and args[3] == s.due.replace("-", ""):
        s = await billing.mark_paid(s)
    if s is None:
        await call.message.answer(t(GONE))
        return
    when = day_words(s.due_date, year=True)
    if args[-1] == "a":
        words = (t("✅ {name}: записал оплату. Следующее списание — {date}, {amount}.") if s.amount else
                 t("✅ {name}: записал оплату. Следующее списание — {date}."))
        await render(call, words.format(name=esc(s.name), date=when, amount=esc(s.amount)))
    else:
        await render(call, *await card(s))


# ── Reminders on and off, for every payment alike ────────────────────────────

async def _names() -> list[str]:
    """Every payment that has a date: those with reminders, then those charged by themselves."""
    state = await register.cache() if register.configured() else {}
    found = [s.name for s in await billing.services()] + [c.name for c in register.charges(state, billing.today()) if c.due]
    return list({billing.key(n): n for n in reversed(found)}.values())[::-1]


async def bells_screen(wanted: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    names, quiet = await _names(), await billing.quiet()
    pages = max(1, -(-len(names) // BELLS_PAGE))
    page = min(max(wanted, 0), pages - 1)
    rows = []
    for name in names[page * BELLS_PAGE:(page + 1) * BELLS_PAGE]:
        off = billing.key(name) in quiet
        rows.append([InlineKeyboardButton(text=f"{'🔕' if off else '🔔'} {name}"[:60],
                                          callback_data=f"bill:{'ring' if off else 'hush'}:{billing.hush_id(name)}:p{page}")])
    nav = [InlineKeyboardButton(text=arrow, callback_data=f"{BELLS}:{n}")
           for arrow, n in (("◀", page - 1), ("▶", page + 1)) if 0 <= n < pages]
    rows += [*([nav] if nav else []), [InlineKeyboardButton(text=t("← Сроки"), callback_data="blk:ends")]]
    text = t("🔔 О чём напоминать\n\nНажми на оплату, чтобы включить или выключить напоминания о ней. "
             "В «📅 Сроки» она останется в любом случае.") if names else t("🔔 О чём напоминать\n\nОплат с датой пока нет.")
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data.startswith(BELLS))
async def cb_bells(call: CallbackQuery):
    await ack(call)
    await render(call, *await bells_screen(cb_int(call.data.removeprefix(BELLS).lstrip(":")) or 0))


@router.callback_query(F.data.startswith(("bill:hush:", "bill:ring:")))
async def cb_bell(call: CallbackQuery):
    """Under a reminder («:a») the message stays and a line comes below; on
    the list («:p<page>») the list again; on a card the card."""
    _, what, tag, *tail = call.data.split(":")
    name = next((n for n in await _names() if billing.hush_id(n) == tag), None)
    if name is None:
        await ack(call, t(GONE), show_alert=True)
        return
    if not await ack(call):
        await call.message.answer(t(STALE_TAP))
        return
    await billing.set_quiet(name, what == "hush")
    if tail == ["a"]:
        await call.message.answer(t("🔕 {name}: больше не напоминаю. Вернуть — «📅 Сроки → 🔔 О чём напоминать».")
                                  .format(name=esc(name)))
    elif tail:
        await render(call, *await bells_screen(cb_int(tail[0][1:]) or 0))
    elif s := next((s for s in await billing.services() if s.name == name), None):
        await render(call, *await card(s))


async def _from_file(call: CallbackQuery, s: Service) -> bool:
    """An entry of the file is removed in the file: here it would come back with the next read."""
    if s.source:
        await ack(call, t("Эта запись из файла — убери её там, и она исчезнет здесь."), show_alert=True)
    return bool(s.source)


@router.callback_query(F.data.startswith("bill:del:"))
async def cb_del(call: CallbackQuery):
    if (s := await _service(call, call.data.split(":")[2])) and not await _from_file(call, s):
        await ack(call)
        await render(call, t("🗑 Убрать «{name}»? Напоминаний об оплате больше не будет.").format(name=esc(s.name)),
                     InlineKeyboardMarkup(inline_keyboard=[
                         [InlineKeyboardButton(text=t("🗑 Да, убрать"), callback_data=f"bill:rm:{s.id}")],
                         [InlineKeyboardButton(text=t(CANCEL), callback_data=f"bill:show:{s.id}")]]))


@router.callback_query(F.data.startswith("bill:rm:"))
async def cb_rm(call: CallbackQuery):
    if (s := await _service(call, call.data.split(":")[2])) is None or await _from_file(call, s):
        return
    if s := await _to_change(call, call.data.split(":")[2]):
        if await billing.remove(s.id, typed_only=True):
            await render(call, *await list_screen())
        else:       # the file took the entry over between the question and this tap: its card says so
            await render(call, *await card(await billing.get(s.id) or s))


# ── The checks of the server ─────────────────────────────────────────────────

async def checks_screen(s: Service) -> tuple[str, InlineKeyboardMarkup]:
    sites = await get_all_sites()
    rows = [[InlineKeyboardButton(text=mark(site["url"] in s.checks, site_label(site["url"]))[:60],
                                  callback_data=f"bill:tog:{s.id}:{site['id']}")] for site in sites]
    rows.append([InlineKeyboardButton(text=t("Готово"), callback_data=f"bill:show:{s.id}")])
    text = t("🔗 Проверки сервера «{name}»\n\nВыбери, что работает на этом сервере, — например, его порты "
             "tcp://. Если после даты списания перестанут отвечать все, в тревоге будет причина: похоже на "
             "неоплату. Отвечают на следующий день после списания — сам сдвину дату на период вперёд.").format(
        name=esc(s.name))
    if not sites:
        text += "\n\n" + t("Пока выбирать не из чего: добавь сервер в сайты — например, tcp://адрес:порт.")
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data.startswith("bill:chk:"))
async def cb_checks(call: CallbackQuery):
    if s := await _service(call, call.data.split(":")[2]):
        await ack(call)
        await render(call, *await checks_screen(s))


@router.callback_query(F.data.startswith("bill:tog:"))
async def cb_toggle(call: CallbackQuery):
    args = cb_args(call, 3) or [None] * 3
    site = next((x for x in await get_all_sites() if x["id"] == cb_int(args[2])), None)
    if site is None:
        await ack(call, t("Такого сайта больше нет"), show_alert=True)
        return
    if not (s := await _to_change(call, args[1])):
        return
    url = site["url"]

    def toggle(x: Service):
        x.checks = [u for u in x.checks if u != url] if url in x.checks else [*x.checks, url]

    if s := await billing.update(s.id, toggle):
        await render(call, *await checks_screen(s))
    else:
        await call.message.answer(t(GONE))


# ── The form ─────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "bill:add")
async def cb_add(call: CallbackQuery, state: FSMContext):
    await ack(call)
    if len(await billing.services()) >= billing.MAX_SERVICES:
        await render(call, *await list_screen())
        return
    await state.set_state(BillingForm.name)
    await render(call, t("💳 Сервер или подписка\n\n{intro}\n\nКак назвать? Например: <code>justhost VPN</code>.").format(
        intro=t(INTRO)), cancel_kb(LIST))


@router.message(BillingForm.name)
async def msg_name(message: Message, state: FSMContext):
    name = " ".join((message.text or "").split())
    if not name or len(name) > billing.MAX_NAME:
        await message.answer(t("Нужно название до {n} символов. Попробуй ещё раз:").format(n=billing.MAX_NAME),
                             reply_markup=cancel_kb(LIST))
        return
    await state.update_data(bill_name=name)
    await state.set_state(BillingForm.amount)
    await message.answer(t("Сколько списывается? С валютой, как в счёте: <code>¥62.60</code>, <code>$5</code>, "
                           "<code>450 ₽</code>."), reply_markup=cancel_kb(LIST))


@router.message(BillingForm.amount)
async def msg_amount(message: Message, state: FSMContext):
    amount = billing.parse_amount(message.text or "")
    if amount is None:
        await message.answer(t("Нужна сумма с цифрами, до {n} символов. Например: <code>¥62.60</code>.").format(
            n=billing.MAX_AMOUNT), reply_markup=cancel_kb(LIST))
        return
    await state.update_data(bill_amount=amount)
    await state.set_state(BillingForm.due)
    await message.answer(t("Когда следующее списание? Дата — <code>06.01.2027</code> — или день месяца — "
                           "<code>6</code>."), reply_markup=cancel_kb(LIST))


@router.message(BillingForm.due)
async def msg_due(message: Message, state: FSMContext):
    found = billing.parse_due(message.text or "", billing.today())
    if found is None:
        await message.answer(t("Не понял дату. Нужна дата не в прошлом и не дальше года: <code>06.01.2027</code> "
                               "или день месяца — <code>6</code>."), reply_markup=cancel_kb(LIST))
        return
    await state.update_data(bill_due=found[0].isoformat(), bill_day=found[1])
    await state.set_state(BillingForm.period)
    labels = [InlineKeyboardButton(text=t(words), callback_data=f"billf:per:{months}")
              for months, words in billing.PERIODS.items()]
    await message.answer(t("Как часто списывается?"), reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        labels[:2], labels[2:], [InlineKeyboardButton(text=t(CANCEL), callback_data=f"fsm_cancel:{LIST}")]]))


@router.callback_query(BillingForm.period, F.data.startswith("billf:per:"))
async def cb_period(call: CallbackQuery, state: FSMContext):
    months = cb_int(call.data.split(":")[2], 1, 12)
    if months not in billing.PERIODS:
        await ack(call)
        return
    await ack(call)
    await state.update_data(bill_months=months)
    await state.set_state(BillingForm.panel)
    await render(call, t("Где пополняется баланс? Пришли адрес панели хостинга — <code>https://…</code> — я "
                         "поставлю на него кнопку в напоминаниях."), InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("Без ссылки"), callback_data="billf:skip")],
        [InlineKeyboardButton(text=t(CANCEL), callback_data=f"fsm_cancel:{LIST}")]]))


@router.message(BillingForm.panel)
async def msg_panel(message: Message, state: FSMContext):
    panel = billing.valid_panel(message.text or "")
    if panel is None:
        await message.answer(t("Нужен адрес, который начинается с https://. Или нажми «Без ссылки»."),
                             reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                                 [InlineKeyboardButton(text=t("Без ссылки"), callback_data="billf:skip")],
                                 [InlineKeyboardButton(text=t(CANCEL), callback_data=f"fsm_cancel:{LIST}")]]))
        return
    await _finish(message, state, panel)


@router.callback_query(BillingForm.panel, F.data == "billf:skip")
async def cb_skip_panel(call: CallbackQuery, state: FSMContext):
    if not await ack(call):
        await call.message.answer(t(STALE_TAP))
        return
    await _finish(call, state, None)


async def _finish(target: Message | CallbackQuery, state: FSMContext, panel: str | None):
    data = await state.get_data()
    await state.clear()
    try:
        s = await billing.add(data["bill_name"], data["bill_amount"], date.fromisoformat(data["bill_due"]),
                              data["bill_day"], data["bill_months"], panel)
    except KeyError:      # the step outlived a restart: the earlier answers are gone
        await render(target, t("Шаги прервались — начни заново."), InlineKeyboardMarkup(inline_keyboard=[
            _back_to_list()]))
        return
    if s is None:         # the payments file filled the list while the form was open
        await render(target, t("Не записал «{name}» ({date}, {amount}): оплат с напоминанием уже {n} — больше не веду. "
                               "Убери одну из них — здесь или в файле — и добавь снова.").format(
            name=esc(data["bill_name"]), date=day_words(date.fromisoformat(data["bill_due"]), year=True),
            amount=esc(data["bill_amount"]), n=billing.MAX_SERVICES),
            InlineKeyboardMarkup(inline_keyboard=[_back_to_list()]))
        return
    await billing.set_quiet(s.name, False)       # the form has just promised reminders: not behind an old «Не напоминать»
    text, kb = await checks_screen(s)
    await render(target, t("✅ Записал «{name}».").format(name=esc(s.name)) + "\n\n" + text, kb)


# ── The list as a file in GitHub ─────────────────────────────────────────────

FILE_INTRO = ("Список оплат можно вести файлом в своём репозитории GitHub — я читаю его раз в час. Записи с "
              "<code>remind = true</code> становятся обычными: 🟠 за 3 дня, у сервера с проверками ещё 🔴 в день списания, «✅ Оплачено» и "
              "проверки сервера. Записи с <code>remind = false</code> списываются сами — они идут "
              "отдельным списком, о каждой скажу один раз, за 3 дня.")
FILE_EXAMPLE = ("<pre>[[subscription]]\n"
                "name = \"Example VPS\"\n"
                "amount = \"€5.00\"\n"
                "period = \"month\"   # quarter, half-year, year\n"
                "next_charge = 2027-01-06\n"
                "panel = \"https://panel.example.com\"\n"
                "remind = true\n"
                "note = \"...\"</pre>")
FILE_FIELDS = ("Обязательно только <code>name</code>; для напоминаний нужна и дата <code>next_charge</code>. "
               "Закрытый репозиторий читаю токеном GitHub из «🔌 Подключения» — ему нужен доступ на чтение "
               "Contents этого репозитория; открытый читается без токена.")
FILE_ASK = ("📄 Пришли адрес файла: <code>владелец/репозиторий:путь/к/файлу.toml</code> — или ссылку на файл на "
            "GitHub. Читаю основную ветку репозитория. Ветку из ссылки отбрасываю — если в её названии есть «/», "
            "пришли адрес в первом виде.")


def _file_button(label: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=t(label), callback_data=data)


async def file_screen() -> tuple[str, InlineKeyboardMarkup]:
    """«📄 Список из GitHub»: where the file is and how the last read went — or how to start."""
    source, back = integrations.source("billing_register"), [_back_to_list()]
    if not register.configured():
        lines = [t("📄 Список из GitHub"), "", t(FILE_INTRO), "", FILE_EXAMPLE, "", t(FILE_FIELDS)]
        rows = [[_file_button("📄 Указать файл", "bill:reg:set")]]
        if source == "off" and integrations.env_value("billing_register"):
            lines += ["", t("Отключено здесь — значение из .env не использую.")]
            rows.append([_file_button("↩️ Брать из .env", "bill:reg:env")])
        return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows + back)
    state, addr = await register.cache(), register.address()
    lines = [t("📄 Список из GitHub"), "",
             t("Файл: <code>{addr}</code>").format(addr=esc(addr or integrations.billing_register()))
             + (t(" (из .env)") if source == "env" else "")]
    read, fail = register.read_words(state), register.fail_words(state)
    counts = t("с напоминанием — {reminded}, списываются сами — {silent}").format(
        reminded=state.get("reminded") or 0, silent=len(state.get("silent") or []))
    if fail:
        lines += [register.fail_line(state), fail[1]]
        if read:
            lines.append(t("Показываю то, что прочитал {when}: {counts}.").format(when=read, counts=counts))
    elif read:
        lines.append(t("✅ Прочитан {when}: {counts}.").format(when=read, counts=counts))
    else:
        lines.append(t("Ещё не прочитан — нажми «🔄 Прочитать снова»."))
    if skipped := register.skipped_line(state):
        lines.append(skipped)
    lines += ["", t("Читаю раз в час. Название, сумма, период, ссылка и заметка записи — всегда из файла. Дату "
                    "двигаю сам — по «✅ Оплачено» и когда сервер отвечает после списания; из файла беру её, "
                    "когда она там изменилась.")]
    rows = [[_file_button("🔄 Прочитать снова", "bill:reg:sync")]]
    if addr:
        rows[0].append(InlineKeyboardButton(text=t("↗️ Файл на GitHub"), url=register.file_url(addr)))
    if fail and (state.get("fail") or {}).get("kind") in register.TOKEN_FAILS:
        rows.append([_file_button("🐙 GitHub", "setup:gh")])
    rows.append([_file_button("✏️ Другой файл", "bill:reg:set"), _file_button("🗑 Отключить", "bill:reg:off")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows + back)


@router.callback_query(F.data == FILE)
async def cb_file(call: CallbackQuery):
    await ack(call)
    await render(call, *await file_screen())


@router.callback_query(F.data == "bill:reg:set")
async def cb_file_set(call: CallbackQuery, state: FSMContext):
    await ack(call)
    await state.set_state(RegisterForm.address)
    await render(call, t(FILE_ASK), cancel_kb(FILE))


@router.message(RegisterForm.address)
async def msg_file_address(message: Message, state: FSMContext):
    """A well-formed address is saved and read at once: the answer is the
    screen with the result — how many entries, or what went wrong and what
    to do. The hourly read tries again by itself."""
    addr = validate.github_file(message.text or "")
    if addr is None:
        await message.answer(t("Не похоже на адрес файла. Нужно <code>владелец/репозиторий:путь/к/файлу.toml</code> "
                               "или ссылка вида <code>https://github.com/…/blob/…</code>. Попробуй ещё раз:"),
                             reply_markup=cancel_kb(FILE))
        return
    await state.clear()
    await integrations.set_value("billing_register", addr)
    await register.sync()
    text, kb = await file_screen()
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data == "bill:reg:sync")
async def cb_file_sync(call: CallbackQuery):
    if not await ack(call, t("Читаю файл…")):
        await call.message.answer(t(STALE_TAP))
        return
    await register.sync()
    await render(call, *await file_screen())


@router.callback_query(F.data == "bill:reg:off")
async def cb_file_off_ask(call: CallbackQuery):
    await ack(call)
    text = t("Отключить список из файла? Записи с напоминанием останутся — дальше они меняются здесь, в чате. "
             "Список «Списываются сами» исчезнет.")
    if integrations.env_value("billing_register"):
        text += t("\n\nЭто значение задано и в .env на сервере — его я тоже перестану использовать, пока не "
                  "введёшь новое здесь или не нажмёшь «↩️ Брать из .env».")
    await render(call, text, InlineKeyboardMarkup(inline_keyboard=[
        [_file_button("🗑 Да, отключить", "bill:reg:offok"), _file_button(CANCEL, FILE)]]))


@router.callback_query(F.data == "bill:reg:offok")
async def cb_file_off(call: CallbackQuery):
    if not await ack(call, t("Отключено")):
        await call.message.answer(t(STALE_TAP))
        return
    await integrations.switch_off("billing_register")
    await register.sync()       # no file now: its entries become ordinary ones, the copy goes
    await render(call, *await file_screen())


@router.callback_query(F.data == "bill:reg:env")
async def cb_file_env(call: CallbackQuery):
    if not await ack(call, t("Снова беру из .env")):
        await call.message.answer(t(STALE_TAP))
        return
    if integrations.source("billing_register") == "off":
        await integrations.set_value("billing_register", None)
    await register.sync()
    await render(call, *await file_screen())
