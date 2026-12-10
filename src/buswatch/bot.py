"""Telegram bot: /start, /info, /watch, /check, /unwatch, /language commands."""

from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, MenuButtonCommands, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from buswatch.config import POLL_INTERVAL, THRESHOLD, load_settings
from buswatch.db import Database
from buswatch.i18n import (
    DEFAULT_LANG,
    LANGS,
    direction_label,
    pretty_date,
    tr,
    vehicle_label,
)
from buswatch.models import Direction, NormalizedTrip, classify_vehicle
from buswatch.sources import ALL_SOURCES
from buswatch.sources.base import SourceError
from buswatch.watcher import watcher_loop
from buswatch.web import serve as web_serve

log = logging.getLogger("buswatch.bot")

# Flow state, keyed by chat_id (multi-user: each chat has its own).
# /check flow: date + direction + company + results; /watch flow: date.
_check_state: dict[int, dict] = {}
_watch_state: dict[int, dict] = {}
# chat_id -> "check" | "watch": we asked for a date, waiting for a text reply.
_date_wait: dict[int, str] = {}


def _parse_user_date(text: str) -> date | None:
    """Parse a user-supplied dd-mm-yy date; None if malformed."""
    try:
        return datetime.strptime(text.strip(), "%d-%m-%y").date()
    except ValueError:
        return None


def _format_user_date(d: date) -> str:
    return d.strftime("%d-%m-%y")


def poll_interval_label() -> str:
    """Human-readable POLL_INTERVAL, e.g. '15m' or '1h'."""
    total_minutes = int(POLL_INTERVAL.total_seconds() // 60)
    if total_minutes % 60 == 0:
        return f"{total_minutes // 60}h"
    if total_minutes < 60:
        return f"{total_minutes}m"
    return f"{total_minutes // 60}h {total_minutes % 60}m"


async def _lang_for(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> str:
    db: Database = context.bot_data["db"]
    return await db.get_user_language(chat_id)


def _direction_keyboard(lang: str = DEFAULT_LANG) -> InlineKeyboardMarkup:
    if lang == "km":
        labels = (
            direction_label(Direction.PP_SR, lang),
            direction_label(Direction.SR_PP, lang),
        )
    else:
        labels = ("PP → SR", "SR → PP")
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(labels[0], callback_data="dir:PP_SR"),
                InlineKeyboardButton(labels[1], callback_data="dir:SR_PP"),
            ]
        ]
    )


def _company_keyboard(lang: str = DEFAULT_LANG) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("CamboLink21", callback_data="co:CamboLink21"),
                InlineKeyboardButton("Saly VIP", callback_data="co:SalyVIP"),
            ],
            [InlineKeyboardButton("Larryta", callback_data="co:Larryta")],
        ]
    )


def _watch_company_keyboard(lang: str = DEFAULT_LANG) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("CamboLink21", callback_data="co:CamboLink21"),
                InlineKeyboardButton("Saly VIP", callback_data="co:SalyVIP"),
            ],
            [InlineKeyboardButton("Larryta", callback_data="co:Larryta")],
            [InlineKeyboardButton(tr("all_companies", lang), callback_data="co:all")],
        ]
    )


def _language_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(LANGS["en"], callback_data="lang:en"),
                InlineKeyboardButton(LANGS["km"], callback_data="lang:km"),
            ]
        ]
    )


def _greeting(name: str, lang: str) -> str:
    return tr("greeting", lang, name=name)


def _info_text(lang: str) -> str:
    return "\n".join(
        [
            tr("info_intro", lang),
            "",
            tr("info_commands_header", lang),
            tr("info_watch", lang),
            tr("info_unwatch", lang),
            tr("info_check", lang),
            tr("info_language", lang),
            "",
            tr("info_date_format", lang, hint=tr("date_hint", lang)),
        ]
    )


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message and update.effective_chat:
        await _track_user(update, context)
        lang = await _lang_for(context, update.effective_chat.id)
        name = "there"
        if update.effective_user and update.effective_user.first_name:
            name = update.effective_user.first_name
        await update.message.reply_text(_greeting(name, lang))


async def cmd_info(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message and update.effective_chat:
        await _track_user(update, context)
        lang = await _lang_for(context, update.effective_chat.id)
        await update.message.reply_text(_info_text(lang))


async def cmd_language(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message and update.effective_chat:
        await _track_user(update, context)
        lang = await _lang_for(context, update.effective_chat.id)
        await update.message.reply_text(
            tr("choose_language", lang), reply_markup=_language_keyboard()
        )


async def _track_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if user is None:
        return
    db: Database = context.bot_data["db"]
    await db.upsert_user(user.id, user.first_name, user.username)


async def cmd_watch(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message and update.effective_chat:
        await _track_user(update, context)
        chat_id = update.effective_chat.id
        lang = await _lang_for(context, chat_id)
        args = context.args or []
        if args:
            d = _parse_user_date(args[0])
            if d is None:
                await update.message.reply_text(
                    tr("date_unreadable", lang, hint=tr("date_hint", lang))
                )
                return
            _watch_state[chat_id] = {"date": d, "direction": None}
            _date_wait.pop(chat_id, None)
            await update.message.reply_text(
                tr("ask_watch_direction", lang), reply_markup=_direction_keyboard(lang)
            )
            return
        # no date given — ask for it
        _date_wait[chat_id] = "watch"
        await update.message.reply_text(
            tr("ask_watch_date", lang, hint=tr("date_hint", lang))
        )


async def cmd_check(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message and update.effective_chat:
        await _track_user(update, context)
        chat_id = update.effective_chat.id
        lang = await _lang_for(context, chat_id)
        args = context.args or []
        if args:
            d = _parse_user_date(args[0])
            if d is None:
                await update.message.reply_text(
                    tr("date_unreadable", lang, hint=tr("date_hint", lang))
                )
                return
            _check_state[chat_id] = {"date": d}
            _date_wait.pop(chat_id, None)
            await update.message.reply_text(
                tr("ask_check_direction", lang), reply_markup=_direction_keyboard(lang)
            )
            return
        # no date given — ask for it
        _date_wait[chat_id] = "check"
        await update.message.reply_text(
            tr("ask_check_date", lang, hint=tr("date_hint", lang))
        )


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Catch a typed date when a /check or /watch flow is waiting for one."""
    if update.message is None or update.effective_chat is None or update.message.text is None:
        return
    chat_id = update.effective_chat.id
    flow = _date_wait.get(chat_id)
    if flow is None:
        await _track_user(update, context)
        lang = await _lang_for(context, chat_id)
        name = "there"
        if update.effective_user and update.effective_user.first_name:
            name = update.effective_user.first_name
        await update.message.reply_text(_greeting(name, lang))
        return

    lang = await _lang_for(context, chat_id)
    d = _parse_user_date(update.message.text)
    if d is None:
        await update.message.reply_text(
            tr("date_unreadable", lang, hint=tr("date_hint", lang))
        )
        return

    _date_wait.pop(chat_id, None)
    if flow == "watch":
        _watch_state[chat_id] = {"date": d, "direction": None}
        await update.message.reply_text(
            tr("ask_watch_direction", lang), reply_markup=_direction_keyboard(lang)
        )
    else:
        _check_state[chat_id] = {"date": d}
        await update.message.reply_text(
            tr("ask_check_direction", lang), reply_markup=_direction_keyboard(lang)
        )


async def cmd_unwatch(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message and update.effective_chat:
        await _track_user(update, context)
        db: Database = context.bot_data["db"]
        chat_id = update.effective_chat.id
        lang = await _lang_for(context, chat_id)
        watches = await db.get_watches(chat_id)
        if not watches:
            await update.message.reply_text(tr("nothing_watched", lang))
            return
        if len(watches) == 1:
            removed = await db.delete_watch(watches[0]["id"])
            if removed:
                await update.message.reply_text(tr("stopped_watching", lang))
            else:
                await update.message.reply_text(tr("could_not_remove", lang))
        else:
            buttons = []
            for w in watches:
                direction = direction_label(Direction(w["direction"]), lang)
                date_str = w["watch_date"] or tr("today_tomorrow", lang)
                company = w["company"] or tr("all_short", lang)
                buttons.append(
                    [InlineKeyboardButton(
                        f"❌ {direction} · {date_str} · {company}",
                        callback_data=f"unwatch:{w['id']}",
                    )]
                )
            await update.message.reply_text(
                tr("which_watch_to_stop", lang),
                reply_markup=InlineKeyboardMarkup(buttons),
            )


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None or update.effective_chat is None:
        return
    await query.answer()

    chat_id = update.effective_chat.id
    data = query.data or ""

    if data.startswith("lang:"):
        new_lang = data.split(":", 1)[1]
        if new_lang not in LANGS:
            new_lang = DEFAULT_LANG
        db: Database = context.bot_data["db"]
        await db.set_user_language(chat_id, new_lang)
        await query.edit_message_text(tr("language_set", new_lang))
        return

    lang = await _lang_for(context, chat_id)

    if data.startswith("dir:"):
        direction = Direction(data.split(":", 1)[1])
        state = _check_state.get(chat_id)
        wstate = _watch_state.get(chat_id)
        if state is not None and "date" in state:
            # part of a /check flow
            state["direction"] = direction
            await query.edit_message_text(
                f"{_format_user_date(state['date'])} · "
                f"{direction_label(direction, lang)}\n\n{tr('which_company', lang)}",
                reply_markup=_company_keyboard(lang),
            )
        elif wstate is not None and "date" in wstate:
            # part of a /watch flow — ask which company to watch
            wstate["direction"] = direction
            await query.edit_message_text(
                f"{_format_user_date(wstate['date'])} · "
                f"{direction_label(direction, lang)}\n\n{tr('which_company', lang)}",
                reply_markup=_watch_company_keyboard(lang),
            )
        else:
            await query.edit_message_text(tr("expired_watch_or_check", lang))
        return

    if data.startswith("unwatch:"):
        watch_id = int(data.split(":", 1)[1])
        db: Database = context.bot_data["db"]
        removed = await db.delete_watch(watch_id)
        if removed:
            await query.edit_message_text(tr("stopped_that_direction", lang))
        else:
            await query.edit_message_text(tr("watch_not_found", lang))
        return

    if data.startswith("co:"):
        company = data.split(":", 1)[1]
        company_name = None if company == "all" else company

        state = _check_state.get(chat_id)
        wstate = _watch_state.get(chat_id)
        if state is not None and "date" in state and state.get("direction") is not None:
            # part of a /check flow
            state["company"] = company_name
            direction = state["direction"]
            day = state["date"]
            company_display = company_name or tr("all_companies", lang)

            await query.edit_message_text(
                tr(
                    "fetching",
                    lang,
                    company=company_display,
                    direction=direction_label(direction, lang),
                    date=_format_user_date(day),
                )
            )

            try:
                async with httpx.AsyncClient(timeout=30) as http:
                    if company_name is not None:
                        source = next(s for s in ALL_SOURCES if s.company == company_name)
                        trips = await source.fetch(http, day, direction)
                    else:
                        from buswatch.watcher import _fetch_day

                        trips = await _fetch_day(direction, day, http)
            except (SourceError, httpx.HTTPError) as exc:
                log.warning("Check fetch failed: %s", exc)
                msg = tr(
                    "fetch_failed",
                    lang,
                    company=company_name or tr("all_short", lang),
                )
                await query.edit_message_text(msg)
                _check_state.pop(chat_id, None)
                return

            if not trips:
                await query.edit_message_text(tr("no_trips", lang))
                _check_state.pop(chat_id, None)
                return

            # group by vehicle class
            groups: dict[str, list[NormalizedTrip]] = {}
            for trip in trips:
                groups.setdefault(classify_vehicle(trip.vehicle), []).append(trip)

            state["trips"] = trips
            buttons = [
                [
                    InlineKeyboardButton(
                        f"{vehicle_label(group, lang)} ({len(group_trips)})",
                        callback_data=f"veh:{group}",
                    )
                ]
                for group, group_trips in sorted(groups.items())
            ]
            state["groups"] = groups
            await query.edit_message_text(
                tr("pick_vehicle", lang), reply_markup=InlineKeyboardMarkup(buttons)
            )
            return
        elif wstate is not None and "date" in wstate and wstate.get("direction") is not None:
            # part of a /watch flow — save and confirm
            db: Database = context.bot_data["db"]
            day = wstate["date"]
            direction = wstate["direction"]
            await db.add_watch(chat_id, direction, day.isoformat(), company_name)
            _watch_state.pop(chat_id, None)
            watch_company = company_name or tr("all_companies", lang)
            await query.edit_message_text(
                tr(
                    "watch_confirmed",
                    lang,
                    company=watch_company,
                    direction=direction_label(direction, lang),
                    date=_format_user_date(day),
                    threshold=THRESHOLD,
                    interval=poll_interval_label(),
                ),
                parse_mode="HTML",
            )
            return
        else:
            await query.edit_message_text(tr("expired_watch_or_check", lang))
            return

    if data.startswith("veh:"):
        group = data.split(":", 1)[1]
        state = _check_state.get(chat_id)
        if state is None or "groups" not in state:
            await query.edit_message_text(tr("expired_check", lang))
            return
        trips = state["groups"].get(group, [])
        state["filtered"] = trips
        buttons = []
        for i, trip in enumerate(trips):
            if trip.seats_available == 0:
                label = tr("slot_sold_out", lang, time=trip.depart_time)
            else:
                label = tr(
                    "slot_seats",
                    lang,
                    time=trip.depart_time,
                    n=trip.seats_available,
                )
            buttons.append(
                [InlineKeyboardButton(label, callback_data=f"trip:{i}")]
            )
        await query.edit_message_text(
            tr("pick_time", lang), reply_markup=InlineKeyboardMarkup(buttons)
        )
        return

    if data.startswith("trip:"):
        idx = int(data.split(":", 1)[1])
        state = _check_state.pop(chat_id, {})
        trips = state.get("filtered", [])
        if idx >= len(trips):
            await query.edit_message_text(tr("expired_check", lang))
            return
        trip = trips[idx]
        seats = (
            tr("sold_out", lang)
            if trip.seats_available == 0
            else f"{trip.seats_available} / {trip.seats_total or '?'}"
        )
        await query.edit_message_text(
            f"<b>{trip.company}</b>\n\n"
            f"• {tr('label_route', lang)}: {direction_label(trip.direction, lang)}\n"
            f"• {tr('label_date', lang)}: {pretty_date(trip.date, lang)}\n"
            f"• {tr('label_time', lang)}: {trip.depart_time} → {trip.arrive_time}\n"
            f"• {tr('label_bus_type', lang)}: {vehicle_label(trip.vehicle, lang)}\n"
            f"• {tr('label_seats', lang)}: {seats}\n"
            f"• {tr('label_price', lang)}: {trip.price:g} {trip.currency}",
            parse_mode="HTML",
        )
        return


def build_application() -> tuple[Application, Database]:
    settings = load_settings()
    db = Database(settings.db_path)

    app = Application.builder().token(settings.bot_token).build()
    app.bot_data["db"] = db
    app.bot_data["settings"] = settings

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("info", cmd_info))
    app.add_handler(CommandHandler("language", cmd_language))
    app.add_handler(CommandHandler("watch", cmd_watch))
    app.add_handler(CommandHandler("check", cmd_check))
    app.add_handler(CommandHandler("unwatch", cmd_unwatch))
    app.add_handler(CallbackQueryHandler(on_callback))
    # catch date replies (must not swallow commands or button taps)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))

    return app, db


async def run() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    app, db = build_application()

    await db.connect()

    async def send_alert(chat_id: int, text: str) -> None:
        await app.bot.send_message(chat_id=chat_id, text=text, parse_mode="HTML")

    # start watcher + local users web page as background tasks alongside the bot
    async with app:
        settings = app.bot_data["settings"]
        watcher_task = asyncio.create_task(watcher_loop(db, send_alert))
        web_task = asyncio.create_task(web_serve(db, port=settings.web_port))
        updater = app.updater
        if updater is None:
            raise RuntimeError("Application has no updater — builder misconfigured")
        try:
            await app.start()
            await updater.start_polling(drop_pending_updates=True)

            # register the "/" commands menu (shows available commands)
            try:
                await app.bot.set_my_commands(
                    [
                        ("start", "Introduce the bot"),
                        ("info", "Show available commands"),
                        ("language", "Change language"),
                        ("watch", "Watch a date for low seats"),
                        ("unwatch", "Stop receiving alerts"),
                        ("check", "Check seats for a date"),
                    ]
                )
                await app.bot.set_chat_menu_button(menu_button=MenuButtonCommands())
            except Exception:
                log.exception("Could not register command menu")

            # run until interrupted
            await watcher_task
        finally:
            web_task.cancel()
            await updater.stop()
            await app.stop()
            await db.close()
