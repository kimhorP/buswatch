"""Bot text in English and Khmer.

Keys are shared across the bot and the watcher so every user-facing string has
a single source of truth. ``tr(key, lang, **kwargs)`` falls back to English, then
to the key itself, so a missing translation never crashes a handler.
"""

from __future__ import annotations

from datetime import datetime

from buswatch.models import Direction, classify_vehicle

DEFAULT_LANG = "en"

# Code -> label shown on the language keyboard.
LANGS: dict[str, str] = {"en": "English", "km": "ខ្មែរ"}

_STRINGS: dict[str, dict[str, str]] = {
    # --- help ---
    "greeting": {
        "en": (
            "Hello {name}, how can I help you with seat availability?\n"
            "Send /info to see available commands."
        ),
        "km": (
            "សួស្តី {name}! តើខ្ញុំអាចជួយអ្នកក្នុងការឆែកមើលសំបុត្រឡានដោយរបៀបណា?\n"
            "សូមចុច /info ដើម្បីមើលពាក្យបញ្ជាដែលមាន។"
        ),
    },
    "info_intro": {
        "en": (
            "I am a bot that helps track bus tickets between Phnom Penh and Siem Reap. "
            "I alert you when seats are low."
        ),
        "km": (
            "ខ្ញុំជា Bot សម្រាប់ជួយតាមដានសំបុត្រឡានរវាងភ្នំពេញ និងសៀមរាប។ "
            "ខ្ញុំនឹងជូនដំណឹងដល់អ្នកនៅពេលកៅអីជិតអស់។"
        ),
    },
    "info_commands_header": {
        "en": "Available commands:",
        "km": "ពាក្យបញ្ជាដែលមាន៖",
    },
    "info_watch": {
        "en": "/watch [dd-mm-yy]: watch a date + direction + company for low seats",
        "km": "/watch [dd-mm-yy]: ថ្ងៃធ្វើដំណើរ + ទិសដៅ + ក្រុមហ៊ុន នៅពេលកៅអីជិតអស់",
    },
    "info_unwatch": {
        "en": "/unwatch: stop receiving alerts",
        "km": "/unwatch: ឈប់ទទួលការរំលឹក",
    },
    "info_check": {
        "en": "/check [dd-mm-yy]: instant seat availability lookup",
        "km": "/check [dd-mm-yy]: ពិនិត្យមើលសំបុត្រឡានភ្លាមៗ",
    },
    "info_language": {
        "en": "/language: change the bot language",
        "km": "/language: ប្តូរភាសារបស់ Bot",
    },
    "info_date_format": {
        "en": "Date format: {hint}",
        "km": "ទម្រង់កាលបរិច្ឆេទ៖ {hint}",
    },
    "date_hint": {
        "en": "dd-mm-yy (e.g. 20-10-26)",
        "km": "dd-mm-yy (ឧ. 20-10-26)",
    },
    # --- date / direction prompts ---
    "date_unreadable": {
        "en": "Couldn't read that date. Please use format {hint}.",
        "km": "ខ្ញុំមិនស្គាល់ទម្រង់កាលបរិច្ឆេទនេះទេ។ សូមប្រើទម្រង់ {hint}។",
    },
    "ask_watch_direction": {
        "en": "Which direction do you want to watch?",
        "km": "តើអ្នកចង់តាមដានទិសដៅណាដែរ?",
    },
    "ask_watch_date": {
        "en": "What date do you want to watch? Send it as {hint}.",
        "km": "តើអ្នកចង់តាមដានថ្ងៃណាដែរ? សូមបញ្ចូលជាទម្រង់ {hint}។",
    },
    "ask_check_direction": {
        "en": "Check which direction?",
        "km": "តើអ្នកចង់ពិនិត្យទិសដៅណាដែរ?",
    },
    "ask_check_date": {
        "en": "What date do you want to check? Send it as {hint}.",
        "km": "តើអ្នកចង់ពិនិត្យថ្ងៃណាដែរ? សូមបញ្ចូលជាទម្រង់ {hint}។",
    },
    "which_company": {
        "en": "Which company?",
        "km": "តើក្រុមហ៊ុនមួយណាដែរ?",
    },
    # --- unwatch ---
    "nothing_watched": {
        "en": "You're not watching anything right now. Run /watch to set a direction.",
        "km": "អ្នកមិនទាន់បានតាមដានឡានណាមួយនៅឡើយទេ។ សូមចុច /watch ដើម្បីកំណត់ការតាមដាន។",
    },
    "stopped_watching": {
        "en": (
            "🛑 Stopped watching. You won't get seat alerts anymore.\n"
            "Run /watch to start again."
        ),
        "km": (
            "🛑 បានឈប់តាមដានហើយ។ អ្នកនឹងលែងទទួលបានការជូនដំណឹងអំពីកៅអីទៀតហើយ។\n"
            "សូមចុច /watch ដើម្បីចាប់ផ្តើមតាមដានម្តងទៀត។"
        ),
    },
    "could_not_remove": {
        "en": "Couldn't remove that watch. Try again.",
        "km": "មិនអាចលុបការតាមដាននោះបានទេ។ សូមព្យាយាមម្តងទៀត។",
    },
    "which_watch_to_stop": {
        "en": "Which watch do you want to stop?",
        "km": "តើអ្នកចង់ឈប់តាមដានមួយណាដែរ?",
    },
    "today_tomorrow": {
        "en": "today+tomorrow",
        "km": "ថ្ងៃនេះ+ថ្ងៃស្អែក",
    },
    "stopped_that_direction": {
        "en": "🛑 Stopped watching that direction.",
        "km": "🛑 បានឈប់តាមដានទិសដៅនោះហើយ។",
    },
    "watch_not_found": {
        "en": "Watch not found. It may have already been removed.",
        "km": "រកមិនឃើញការតាមដាននេះទេ។ វាប្រហែលជាត្រូវបានលុបរួចហើយ។",
    },
    # --- check flow ---
    "fetching": {
        "en": "Fetching {company} {direction} on {date} …",
        "km": "កំពុងស្វែងរកជើងឡាន {company} ({direction}) នៅថ្ងៃទី {date} …",
    },
    "fetch_failed": {
        "en": "Fetch failed for {company}. Try again.",
        "km": "មិនអាចទាញយកទិន្នន័យសម្រាប់ {company} បានទេ។ សូមព្យាយាមម្តងទៀត។",
    },
    "no_trips": {
        "en": "No trips found.",
        "km": "រកមិនឃើញជើងឡានហ្នឹងទេ។",
    },
    "pick_vehicle": {
        "en": "Pick a vehicle type:",
        "km": "សូមជ្រើសរើសប្រភេទឡាន៖",
    },
    "pick_time": {
        "en": "Pick a time slot:",
        "km": "សូមជ្រើសរើសម៉ោងចេញដំណើរ៖",
    },
    "expired_check": {
        "en": "Expired. Run /check again.",
        "km": "អស់សុពលភាពហើយ។ សូមចុច /check ម្តងទៀត។",
    },
    "expired_watch_or_check": {
        "en": "Expired. Run /watch or /check again.",
        "km": "អស់សុពលភាពហើយ។ សូមចុច /watch ឬ /check ម្តងទៀត។",
    },
    # --- watch confirmation ---
    "watch_confirmed": {
        "en": (
            "Watching <b>{company} {direction}</b> on {date}.\n"
            "Alerts at ≤{threshold} seats, polled every {interval}."
        ),
        "km": (
            "កំពុងតាមដាន <b>{company} ({direction})</b> នៅថ្ងៃទី {date}។\n"
            "នឹងជូនដំណឹងពេលកៅអីនៅសល់ ≤{threshold} ដោយពិនិត្យរៀងរាល់ {interval}។"
        ),
    },
    # --- results ---
    "sold_out": {
        "en": "sold out",
        "km": "សំបុត្រលក់អស់ហើយ",
    },
    "seats_left": {
        "en": "{n} left",
        "km": "{n} កៅអី",
    },
    "slot_seats": {
        "en": "{time} ({n} left)",
        "km": "{time} (នៅសល់ {n})",
    },
    "slot_sold_out": {
        "en": "{time} (sold out)",
        "km": "{time} (សំបុត្រលក់អស់ហើយ)",
    },
    "all_short": {
        "en": "all",
        "km": "ទាំងអស់",
    },
    "all_companies": {
        "en": "all companies",
        "km": "គ្រប់ក្រុមហ៊ុនទាំងអស់",
    },
    "label_route": {
        "en": "Route",
        "km": "ផ្លូវធ្វើដំណើរ",
    },
    "label_date": {
        "en": "Date",
        "km": "កាលបរិច្ឆេទ",
    },
    "label_time": {
        "en": "Time",
        "km": "ម៉ោង",
    },
    "label_bus_type": {
        "en": "Bus Type",
        "km": "ប្រភេទឡាន",
    },
    "label_seats": {
        "en": "Remaining Seats",
        "km": "កៅអីដែលនៅសល់",
    },
    "label_price": {
        "en": "Price",
        "km": "តម្លៃ",
    },
    "low_seats_header": {
        "en": "🪑 Low seats · {direction}",
        "km": "🪑 សំបុត្រជិតអស់ហើយ · {direction}",
    },
    # --- language ---
    "choose_language": {
        "en": "Choose your language:",
        "km": "សូមជ្រើសរើសភាសា៖",
    },
    "language_set": {
        "en": "Language set to English.",
        "km": "បានប្តូរទៅជាភាសាខ្មែររួចរាល់។",
    },
}

_DIRECTION_LABELS: dict[Direction, dict[str, str]] = {
    Direction.PP_SR: {
        "en": "Phnom Penh → Siem Reap",
        "km": "ភ្នំពេញ → សៀមរាប",
    },
    Direction.SR_PP: {
        "en": "Siem Reap → Phnom Penh",
        "km": "សៀមរាប → ភ្នំពេញ",
    },
}

_VEHICLE_LABELS: dict[str, dict[str, str]] = {
    "Minivan": {"en": "Minivan", "km": "ឡានតូច"},
    "Night bus": {"en": "Night bus", "km": "ឡានគេងយប់"},
    "Bus": {"en": "Bus", "km": "ឡានក្រុង"},
}

_MONTHS_KM = (
    "មករា",
    "កុម្ភៈ",
    "មីនា",
    "មេសា",
    "ឧសភា",
    "មិថុនា",
    "កក្កដា",
    "សីហា",
    "កញ្ញា",
    "តុលា",
    "វិច្ឆិកា",
    "ធ្នូ",
)


def _pick(entry: dict[str, str], lang: str) -> str:
    return entry.get(lang) or entry.get(DEFAULT_LANG) or next(iter(entry.values()), "")


def tr(key: str, lang: str = DEFAULT_LANG, **kwargs: object) -> str:
    """Translated string for ``key``; falls back to English, then the key."""
    entry = _STRINGS.get(key)
    if entry is None:
        return key
    template = _pick(entry, lang)
    return template.format(**kwargs) if kwargs else template


def direction_label(direction: Direction, lang: str = DEFAULT_LANG) -> str:
    return _pick(_DIRECTION_LABELS[direction], lang)


def vehicle_label(vehicle_name: str, lang: str = DEFAULT_LANG) -> str:
    return _pick(_VEHICLE_LABELS[classify_vehicle(vehicle_name)], lang)


def pretty_date(iso: str, lang: str = DEFAULT_LANG) -> str:
    """Format an ISO date for display, with Khmer month names when needed."""
    try:
        day = datetime.fromisoformat(iso[:10])
    except ValueError:
        return iso
    if lang == "km":
        return f"{day.day} {_MONTHS_KM[day.month - 1]} {day.year}"
    return day.strftime("%d %b %Y")
