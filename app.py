"""DevSearch web server. Run with: python app.py"""
import os
from functools import lru_cache

from flask import Flask, jsonify, render_template, request

from devsearch.openalex import SearchError, fetch_works
from devsearch.pipeline import process

app = Flask(__name__)


@lru_cache(maxsize=256)  # repeat searches do not use up the daily allowance
def run_search(query):
    return process(query, fetch_works(query, os.environ.get("OPENALEX_API_KEY")))


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/api/search")
def search():
    query = " ".join(request.args.get("q", "").split()).lower()
    if not 3 <= len(query) <= 200:
        return jsonify(error="Enter between 3 and 200 characters."), 400
    try:
        return jsonify(results=run_search(query)[:25])
    except SearchError as error:
        return jsonify(error=str(error)), 502


@app.after_request
def security_headers(response):
    response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)))
