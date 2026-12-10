"""Tests for English/Khmer translations and date/vehicle localization."""

from buswatch.i18n import direction_label, pretty_date, tr, vehicle_label
from buswatch.models import Direction


def test_english_defaults():
    assert direction_label(Direction.PP_SR) == "Phnom Penh → Siem Reap"
    assert tr("sold_out") == "sold out"
    assert tr("seats_left", n=3) == "3 left"


def test_khmer_translation():
    assert direction_label(Direction.PP_SR, "km") == "ភ្នំពេញ → សៀមរាប"
    assert direction_label(Direction.SR_PP, "km") == "សៀមរាប → ភ្នំពេញ"
    assert tr("sold_out", "km") == "សំបុត្រលក់អស់ហើយ"
    assert tr("seats_left", "km", n=3) == "3 កៅអី"
    assert tr("slot_seats", "km", time="06:00", n=3) == "06:00 (នៅសល់ 3)"
    assert tr("language_set", "km") == "បានប្តូរទៅជាភាសាខ្មែររួចរាល់។"


def test_unknown_language_falls_back_to_english():
    assert tr("sold_out", "fr") == "sold out"
    assert direction_label(Direction.PP_SR, "fr") == "Phnom Penh → Siem Reap"


def test_pretty_date_uses_khmer_months():
    assert pretty_date("2026-10-22", "km") == "22 តុលា 2026"
    assert pretty_date("2026-10-22") == "22 Oct 2026"
    assert pretty_date("not-a-date", "km") == "not-a-date"


def test_vehicle_labels_localized():
    assert vehicle_label("Minivan 15 Seats", "km") == "ឡានតូច"
    assert vehicle_label("Sleeping Bus 34 Beds", "km") == "ឡានគេងយប់"
    assert vehicle_label("Air Bus 35 Seat", "km") == "ឡានក្រុង"
    assert vehicle_label("Minivan 15 Seats") == "Minivan"
