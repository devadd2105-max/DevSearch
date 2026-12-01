"""DevSearch web server. Run with: python app.py"""
import math
import os
import threading
import time
from collections import OrderedDict, deque
from concurrent.futures import Future

from flask import Flask, jsonify, render_template, request
from werkzeug.middleware.proxy_fix import ProxyFix

from devsearch.openalex import SearchError, fetch_works
from devsearch.pipeline import process
from devsearch.spelling import suggest

MAX_RESULTS = 50
CACHE_SIZE = 256
CACHE_SECONDS = 3600
RATE_LIMIT = 30  # searches per visitor per minute
FEW_RESULTS = 5  # below this, look for a typing mistake

app = Flask(__name__)


def trust_one_proxy(flask_app, environ=os.environ):
    """Behind a proxy every visitor has the proxy's address, so they would share one rate limit.

    The forwarded address is only believed where a proxy is known to set it, because
    anyone connecting directly could invent it.
    """
    if environ.get("CODESPACES") == "true" or environ.get("TRUST_PROXY") == "1":
        flask_app.wsgi_app = ProxyFix(flask_app.wsgi_app, x_for=1, x_proto=0, x_host=0)


trust_one_proxy(app)


class SearchCache:
    """Thread-safe cache. Identical searches arriving together make one upstream call."""

    def __init__(self):
        self.clear()

    def clear(self):
        self.entries = OrderedDict()
        self.pending = {}
        self.lock = threading.Lock()

    def get(self, key, compute):
        with self.lock:
            entry = self.entries.get(key)
            if entry and time.monotonic() - entry[0] < CACHE_SECONDS:
                self.entries.move_to_end(key)
                return entry[1]
            shared = self.pending.get(key)
            if shared is None:
                mine = self.pending[key] = Future()
        if shared is not None:
            return shared.result()  # the same answer, or the same error
        try:
            value = compute()
        except BaseException as error:
            with self.lock:
                self.pending.pop(key, None)
            mine.set_exception(error)  # errors reach those waiting but are not cached
            raise
        with self.lock:
            self.entries[key] = (time.monotonic(), value)
            while len(self.entries) > CACHE_SIZE:
                self.entries.popitem(last=False)
            self.pending.pop(key, None)
        mine.set_result(value)
        return value


class RateLimiter:
    def __init__(self, limit=RATE_LIMIT, window=60, capacity=10_000):
        self.limit, self.window, self.capacity = limit, window, capacity
        self.clear()

    def clear(self):
        self.hits = OrderedDict()
        self.lock = threading.Lock()

    def wait(self, who):
        """Record a search. Return 0 if it is allowed, else the seconds to wait."""
        now = time.monotonic()
        with self.lock:
            recent = self.hits.setdefault(who, deque())
            self.hits.move_to_end(who)
            while len(self.hits) > self.capacity:  # forget the least recent visitor only
                self.hits.popitem(last=False)
            while recent and now - recent[0] >= self.window:
                recent.popleft()
            if len(recent) >= self.limit:
                return max(1, math.ceil(self.window - (now - recent[0])))
            recent.append(now)
            return 0


cache = SearchCache()
limiter = RateLimiter()


def run_search(query):
    def compute():
        return process(query, fetch_works(query, os.environ.get("OPENALEX_API_KEY")))[:MAX_RESULTS]

    return cache.get(query, compute)


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/api/search")
def search():
    query = " ".join(request.args.get("q", "").split()).lower()
    if not 3 <= len(query) <= 200:
        return jsonify(error="Enter between 3 and 200 characters."), 400
    wait = limiter.wait(request.remote_addr)
    if wait:
        return jsonify(error="Too many searches. Wait a minute, then try again."), 429, {"Retry-After": str(wait)}
    try:
        results = run_search(query)
        suggestion = suggest(query) if len(results) < FEW_RESULTS else ""
        return jsonify(results=results, suggestion=suggestion)
    except SearchError as error:
        # SearchError messages never contain the request URL or the key.
        app.logger.warning("Upstream search failed: %s", error)
        return jsonify(error=str(error)), 502
    except Exception:
        app.logger.exception("Search failed")
        return jsonify(error="DevSearch hit an unexpected problem. Try another search."), 500


@app.errorhandler(404)
@app.errorhandler(405)
def api_errors(error):
    if request.path.startswith("/api/"):
        return jsonify(error=error.name), error.code
    return error


@app.after_request
def security_headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; object-src 'none'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), threaded=True)
