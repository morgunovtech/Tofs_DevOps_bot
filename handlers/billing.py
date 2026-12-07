"""💳 Оплата серверов («⚙️ Настройки»): what is paid, how much and when —
the list, a card per service, the five-step form and the checks of the
server. The reminders and the renewal are services.billing."""

from datetime import date

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from db.database import get_all_sites
from handlers.common import CANCEL, STALE_TAP, ack, cancel_kb, cb_args, cb_int, mark, render
from services import billing
from services.billing import Service
from utils.i18n import t
from utils.text import day_words, esc
from utils.urls import host_of, site_label

router = Router(name="billing")

LIST = "bill:list"
INTRO = ("Хостинг без API не скажет, что на балансе кончаются деньги, — сервер просто перестанет отвечать. "
         "Запиши сюда, сколько и когда списывается: напомню 🟠 за 7 и 3 дня и 🔴 в день списания.")


class BillingForm(StatesGroup):
    name = State()
    amount = State()
    due = State()
    period = State()
    panel = State()


def _back_to_list() -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton(text=t("← Оплата серверов"), callback_data=LIST)]


async def list_screen() -> tuple[str, InlineKeyboardMarkup]:
    now = billing.today()
    known = await billing.services()
    lines = [t("💳 Оплата серверов"), ""]
    lines += [billing.line(s, now) for s in known] or [t(INTRO)]
    rows = [[InlineKeyboardButton(text=f"⚙️ {s.name}"[:40], callback_data=f"bill:show:{s.id}")] for s in known]
    if len(known) < billing.MAX_SERVICES:
        rows.append([InlineKeyboardButton(text=t("➕ Сервер или подписка"), callback_data="bill:add")])
    rows.append([InlineKeyboardButton(text=t("← Настройки"), callback_data="menu_settings")])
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
    lines = [f"💳 {esc(s.name)}", "",
             t("{icon} Следующее списание — {date} ({when}), {amount}, {period}.").format(
                 icon=billing.icon(s, now), date=day_words(s.due_date, year=True), when=billing.when_words(s.due_date, now),
                 amount=esc(s.amount), period=billing.period_words(s.months)),
             t("Панель: {host}").format(host=esc(host_of(s.panel))) if s.panel else t("Панель не задана."), ""]
    if labels:
        lines += [t("Проверки этого сервера: {labels}.").format(labels=esc(", ".join(labels))),
                  t("Если после даты списания перестанут отвечать все — назову в тревоге причину: похоже на "
                    "неоплату. Отвечают на следующий день после списания — сам сдвину дату на период вперёд.")]
    else:
        lines.append(t("Проверки сервера не выбраны: я не узнаю, что его заблокировали, и сам дату не сдвину — "
                       "после оплаты нажми «✅ Оплачено»."))
    nxt = billing.shift(s.due_date, s.day, s.months)
    rows = [billing.pay_row(s.panel, f"↗️ {host_of(s.panel)}" if s.panel else "",
                            t("✅ Оплачено — следующее {date}").format(date=day_words(nxt)), billing.paid_cb(s)),
            [InlineKeyboardButton(text=t("🔗 Проверки сервера"), callback_data=f"bill:chk:{s.id}"),
             InlineKeyboardButton(text=t("🗑 Убрать"), callback_data=f"bill:del:{s.id}")],
            _back_to_list()]
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def _service(call: CallbackQuery, arg: str | None) -> Service | None:
    s = await billing.get(cb_int(arg)) if cb_int(arg) is not None else None
    if s is None:
        await ack(call, t("Такой записи больше нет"), show_alert=True)
    return s


async def _to_change(call: CallbackQuery, arg: str | None) -> Service | None:
    """The service a tap is about to change: answered first — a tap queued
    while the bot was down changes nothing — and read after the answer, so
    nothing awaits between this read and the caller's save."""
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
    when = day_words(s.due_date, year=True)
    if args[-1] == "a":
        await render(call, t("✅ {name}: записал оплату. Следующее списание — {date}, {amount}.").format(
            name=esc(s.name), date=when, amount=esc(s.amount)))
    else:
        await render(call, *await card(s))


@router.callback_query(F.data.startswith("bill:del:"))
async def cb_del(call: CallbackQuery):
    if s := await _service(call, call.data.split(":")[2]):
        await ack(call)
        await render(call, t("🗑 Убрать «{name}»? Напоминаний об оплате больше не будет.").format(name=esc(s.name)),
                     InlineKeyboardMarkup(inline_keyboard=[
                         [InlineKeyboardButton(text=t("🗑 Да, убрать"), callback_data=f"bill:rm:{s.id}")],
                         [InlineKeyboardButton(text=t(CANCEL), callback_data=f"bill:show:{s.id}")]]))


@router.callback_query(F.data.startswith("bill:rm:"))
async def cb_rm(call: CallbackQuery):
    if s := await _to_change(call, call.data.split(":")[2]):
        await billing.remove(s.id)
        await render(call, *await list_screen())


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
    s.checks = [u for u in s.checks if u != site["url"]] if site["url"] in s.checks else [*s.checks, site["url"]]
    await billing.save(s)
    await render(call, *await checks_screen(s))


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
    text, kb = await checks_screen(s)
    await render(target, t("✅ Записал «{name}».").format(name=esc(s.name)) + "\n\n" + text, kb)
