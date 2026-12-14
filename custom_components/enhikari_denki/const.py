"""Constants for the enひかり電気 integration."""

from datetime import timedelta

DOMAIN = "enhikari_denki"
MANUFACTURER = "株式会社縁人"
CURRENCY = "JPY"

# Statements are published once a month, so there is no point polling often.
UPDATE_INTERVAL = timedelta(hours=12)
