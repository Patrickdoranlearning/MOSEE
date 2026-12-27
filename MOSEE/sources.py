"""
No rating from partial data: remember every request that never got through.

yfinance and our own fetchers turn a dropped connection into an empty table, which looks
the same as "this company has no such figures". A rating was then saved without the newest
year, the SEC history or the industry, and nothing said so. Every request goes through
attempt(), and the engine gives no result while one of them is still unanswered.
"""

import functools
import sys
import threading
import time
from http.client import HTTPException
from typing import Callable, Dict, NamedTuple, Optional
from urllib.error import HTTPError

RETRY_DELAYS = (1, 3)               # seconds
# The server answered, but not about the stock: refused, timed out, throttled or broken.
BUSY = frozenset({403, 408, 429, *range(500, 600)})
KEEP_SECONDS = 3600


class Failure(NamedTuple):
    source: str
    error: str
    at: float
    run: Optional[float]  # start of the run that made the request; None from a helper thread


# A request that later succeeds is removed, so a retry by an outer layer (the rate
# limiter's backoff) leaves nothing behind. Shared, because yfinance downloads on its own
# threads. The live service can rate two stocks at once in one process, so a run never
# removes what another noted: at worst both stop, never neither.
_unanswered: Dict[object, Failure] = {}
_run = threading.local()


class SourceUnavailable(Exception):
    """A data source could not be reached, so any rating would rest on partial data."""

    def __init__(self, message: str, throttled: bool = False):
        super().__init__(message)
        self.throttled = throttled  # asked to slow down: worth waiting and asking again


def forget() -> None:
    """Start a run: only failures from here on count."""
    previous, _run.started = getattr(_run, 'started', 0), time.monotonic()
    if any(failure.at >= previous for failure in list(_unanswered.values())):
        _drop_cached_answers()
    for request, failure in list(_unanswered.items()):
        if failure.at < _run.started - KEEP_SECONDS:
            _unanswered.pop(request, None)


def note_failure(source: str, request, error) -> None:
    _unanswered[request] = Failure(source, str(error), time.monotonic(), getattr(_run, 'started', None))


def _drop_cached_answers() -> None:
    """yfinance keeps empty tables, and would hand them back on the next try as if real."""
    from MOSEE.data_retrieval import rate_limiter
    rate_limiter.clear_cache()


def _answered(request) -> None:
    failure = _unanswered.get(request)
    if failure and failure.run in (None, getattr(_run, 'started', None)):
        _unanswered.pop(request, None)


def _is_timeout(error) -> bool:
    cause = getattr(error, 'reason', None)  # urllib wraps it
    return any('timeout' in type(e).__name__.lower() for e in (error, cause))


def attempt(source: str, request, call: Callable, busy=BUSY, retry_timeouts=False):
    """
    Run one request, retrying dropped connections. Failures are noted, then raised.

    Timeouts are not retried by default: three 30-second waits would use up most of the
    live service's 120 seconds.
    """
    for delay in (*RETRY_DELAYS, None):
        try:
            value = call()
        except Exception as error:
            if isinstance(error, HTTPError):
                lost = error.code in busy
            else:
                lost = (isinstance(error, (OSError, HTTPException))
                        or type(error).__name__ == 'YFRateLimitError')
            if not lost:
                _answered(request)
                raise
            # The rate limiter has its own, longer backoff.
            retry = 'RateLimit' not in type(error).__name__ and (retry_timeouts or not _is_timeout(error))
            if delay is None or not retry:
                note_failure(source, request, error)
                raise
            time.sleep(delay)
        else:
            _answered(request)
            return value


def require_all_sources() -> None:
    """Raise SourceUnavailable if any request since forget() is still unanswered."""
    started = getattr(_run, 'started', 0)
    lost = [failure for failure in list(_unanswered.values()) if failure.at >= started]
    if not lost:
        return
    for failure in lost:
        print(f"  [{failure.source}] not reached: {failure.error[:200]}")
    names = ' and '.join(sorted({failure.source for failure in lost}))
    _drop_cached_answers()
    throttled = all('429' in f.error or 'rate limit' in f.error.lower() for f in lost)
    raise SourceUnavailable(f"Could not reach {names}, so the rating was not updated. Try again in a few minutes.",
                            throttled)


def complete_or_nothing(analyse):
    """Decorator for the engine: a result only when every source answered."""
    @functools.wraps(analyse)
    def run(*args, **kwargs):
        forget()
        result = analyse(*args, **kwargs)
        require_all_sources()
        return result
    return run


def watch_yahoo() -> None:
    """Send every yfinance request through attempt(). yfinance hides its own errors."""
    from yfinance.data import YfData

    # 401: yfinance lost its sign-in cookie, usually to a dropped connection, and would
    # report empty company details. A dead ticker is a 404.
    busy = BUSY | {401}
    original = YfData.get
    if getattr(original, '_watched', False):
        return

    @functools.wraps(original)
    def get(self, url, *args, **kwargs):
        def call():
            response = original(self, url, *args, **kwargs)
            if getattr(response, 'status_code', None) in busy:
                # Raised, not returned: yfinance would cache the empty response.
                raise ConnectionError(f"HTTP {response.status_code}")
            return response
        request = ('yahoo', url, repr(args), repr(kwargs))
        try:
            return attempt('Yahoo', request, call)
        except Exception as error:
            if request in _unanswered:
                error.unanswered_url = url
            raise

    get._watched = True
    YfData.get = get
    _ask_for_statements_once()


def _ask_for_statements_once() -> None:
    """
    Newer yfinance answers any failed statement request by asking again in pieces. When the
    first one never got through, attempt() has already retried what is worth retrying: the
    pieces are a second long wait, and the first would still count as unanswered. Every other
    use of the pieces is left alone, such as a web address too long for the server.
    """
    from yfinance.scrapers.fundamentals import Financials

    original = getattr(Financials, '_fetch_fundamentals_chunked', None)
    if original is None:
        return

    @functools.wraps(original)
    def in_pieces(self, address, *args, **kwargs):
        # yfinance calls this while handling the first request's error. It also comes here
        # with no error at all, when another thread has just switched the pieces on.
        error = sys.exc_info()[1]
        if getattr(error, 'unanswered_url', '').startswith(address):
            raise error
        return original(self, address, *args, **kwargs)

    Financials._fetch_fundamentals_chunked = in_pieces
