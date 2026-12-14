"""Client for the enひかり電気 statement page (ご利用明細確認)."""

from dataclasses import dataclass
from datetime import date
import re

from aiohttp import ClientError, ClientSession, ClientTimeout
from bs4 import BeautifulSoup, Tag

BASE_URL = "https://enhikari.jp/denki/index.php"
LOGIN_URL = f"{BASE_URL}/login"

_TIMEOUT = ClientTimeout(total=30)
_MONTH_RE = re.compile(r"(\d{4})年(\d{1,2})月分")

_ROW_BASIC_CHARGE = "enひかり電気基本料"
_ROW_ENERGY_CHARGE = "ご利用料金"
_ROW_RENEWABLE_LEVY = "再エネ賦課金"
_ROW_DISCOUNT = "政府の支援による値引き"


class EnHikariDenkiError(Exception):
    """Base error for the enひかり電気 client."""


class EnHikariDenkiConnectionError(EnHikariDenkiError):
    """The site could not be reached."""


class EnHikariDenkiAuthError(EnHikariDenkiError):
    """The customer ID or password was rejected."""


class EnHikariDenkiParseError(EnHikariDenkiError):
    """The page did not have the expected structure."""


@dataclass(frozen=True, slots=True, kw_only=True)
class MonthlyStatement:
    """One month of the statement. Amounts are in JPY, tax included."""

    month: date
    total: float
    usage_kwh: float | None = None
    basic_charge: float | None = None
    energy_charge: float | None = None
    renewable_levy: float | None = None
    renewable_levy_rate: float | None = None
    discount: float = 0.0


def _number(text: str) -> float | None:
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


def _parse_item(item: Tag) -> MonthlyStatement | None:
    title = item.select_one(".title")
    total = item.select_one(".total-price")
    if title is None or total is None:
        return None
    month = _MONTH_RE.search(title.get_text())
    total_value = _number(total.get_text(strip=True))
    if month is None or total_value is None:
        return None

    # label -> (amount, value of the right-most column)
    rows: dict[str, tuple[float | None, float | None]] = {}
    for row in item.select("tr"):
        cells = [cell.get_text(strip=True) for cell in row.select("td")]
        if len(cells) >= 2:
            extra = _number(cells[-1]) if len(cells) > 2 else None
            rows[cells[0]] = (_number(cells[1]), extra)

    none = (None, None)
    return MonthlyStatement(
        month=date(int(month[1]), int(month[2]), 1),
        total=total_value,
        basic_charge=rows.get(_ROW_BASIC_CHARGE, none)[0],
        energy_charge=rows.get(_ROW_ENERGY_CHARGE, none)[0],
        usage_kwh=rows.get(_ROW_ENERGY_CHARGE, none)[1],
        renewable_levy=rows.get(_ROW_RENEWABLE_LEVY, none)[0],
        renewable_levy_rate=rows.get(_ROW_RENEWABLE_LEVY, none)[1],
        discount=rows.get(_ROW_DISCOUNT, none)[0] or 0.0,
    )


def parse_statements(soup: BeautifulSoup) -> list[MonthlyStatement]:
    """Return the statements on the page, oldest first."""
    history = soup.select_one("#charge-history")
    if history is None:
        raise EnHikariDenkiParseError("Statement section not found")
    # The page renders every statement twice (desktop and mobile layouts).
    # The desktop one carries the usage column, so prefer it.
    items = history.select(".hidden-xs .charge-item") or history.select(".charge-item")
    statements: dict[date, MonthlyStatement] = {}
    for item in items:
        if (statement := _parse_item(item)) is None:
            raise EnHikariDenkiParseError("Unexpected statement layout")
        statements.setdefault(statement.month, statement)
    return sorted(statements.values(), key=lambda statement: statement.month)


class EnHikariDenkiClient:
    """Log in to the statement page and read the monthly statements."""

    def __init__(self, session: ClientSession, customer_id: str, password: str) -> None:
        """Initialize. The session must not share its cookie jar."""
        self._session = session
        self._customer_id = customer_id
        self._password = password

    async def async_get_statements(self) -> list[MonthlyStatement]:
        """Log in and return the statements, oldest first."""
        # Start from a clean session so the login page is always served.
        self._session.cookie_jar.clear()
        login_page = await self._request("GET", LOGIN_URL)
        token = login_page.select_one('input[name="_token"]')
        if token is None:
            raise EnHikariDenkiParseError("Login form not found")

        page = await self._request(
            "POST",
            LOGIN_URL,
            data={
                "_token": token["value"],
                "login": self._customer_id,
                "password": self._password,
            },
        )
        if page.select_one("#charge-history") is None and page.select_one(
            'input[name="password"]'
        ):
            raise EnHikariDenkiAuthError("Invalid customer ID or password")
        return parse_statements(page)

    async def _request(
        self, method: str, url: str, data: dict[str, str] | None = None
    ) -> BeautifulSoup:
        try:
            async with self._session.request(
                method, url, data=data, timeout=_TIMEOUT
            ) as response:
                response.raise_for_status()
                return BeautifulSoup(await response.text(), "html.parser")
        except (ClientError, TimeoutError) as err:
            raise EnHikariDenkiConnectionError(f"Request to {url} failed") from err
