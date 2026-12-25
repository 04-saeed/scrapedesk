"""One worker per run. Persist aggregate observations only, never request paths or headers."""

import logging
import sqlite3
import time

from scrapy import signals
from twisted.internet.task import LoopingCall

from app import db, netguard, redact
from app.engine import guard


class RunMeter:
    @classmethod
    def from_crawler(cls, crawler):
        meter = cls()
        meter.crawler = crawler
        crawler.signals.connect(meter.opened, signal=signals.spider_opened)
        crawler.signals.connect(meter.request, signal=signals.request_reached_downloader)
        crawler.signals.connect(meter.response, signal=signals.response_downloaded)
        crawler.signals.connect(meter.closed, signal=signals.spider_closed)
        return meter

    def opened(self, spider):
        self.run_id = spider.outcome.run_id
        self.prior = db.read_meter(self.run_id) or {}
        self.started = time.monotonic()
        self.ok = self.errors = 0
        self.api_attempts = self.prior.get("api_attempts", 0)
        self.stage = "Starting"
        self.origin = ""
        self.timer = LoopingCall(self.flush)
        self.timer.start(1)

    def request(self, request):
        if request.meta.get("api_attempt"):
            self.api_attempts += 1
        target = netguard.parse_url(request.url)
        self.origin = redact.redact(f"{target.scheme}://{target.host_header}")
        self.stage = ("Checking site rules" if target.path == "/robots.txt" else
                      "Loading detail" if "listing_row" in request.meta else "Loading source")

    def response(self, response):
        self.ok += int(200 <= response.status < 300)
        self.errors += int(response.status >= 400)
        self.stage = "Processing response"

    def flush(self):
        exceptions = self.crawler.stats.get_value("downloader/exception_count", 0)
        snapshot = {"stage": self.stage, "origin": self.origin,
                    "api_attempts": self.api_attempts,
                    "requests": self.prior.get("requests", 0) + self.crawler.stats.get_value("downloader/request_count", 0),
                    "success": self.prior.get("success", 0) + self.ok,
                    "failed": self.prior.get("failed", 0) + self.errors + exceptions,
                    "bytes": self.prior.get("bytes", 0) + guard.BUDGET.used,
                    "seconds": round(self.prior.get("seconds", 0) + time.monotonic() - self.started, 3)}
        try:
            db.save_meter(self.run_id, snapshot)
        except sqlite3.OperationalError:
            logging.getLogger(__name__).warning("Could not update run statistics.")

    def closed(self):
        if self.timer.running:
            self.timer.stop()
        self.stage = "Finished processing"
        self.flush()
