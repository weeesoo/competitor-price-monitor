"""Where alerts go.

Three sinks ship: the console for a human watching a run, a JSONL file that a
cron job or a dashboard tails, and a webhook for Slack, Telegram or a client's
own system.  The webhook takes an injectable ``poster`` so the tests never touch
the network.
"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Callable, Protocol

from .diff import KIND_LABELS
from .models import Alert

SEVERITY_MARKS = {"critical": "!!!", "warning": " ! ", "info": "   "}


class AlertSink(Protocol):
    def send(self, alert: Alert) -> None:  # pragma: no cover - interface
        ...


class ConsoleSink:
    def __init__(self, stream=None) -> None:
        self.stream = stream

    def send(self, alert: Alert) -> None:
        import sys

        stream = self.stream or sys.stdout
        mark = SEVERITY_MARKS.get(alert.severity, "   ")
        print(f"{mark} [{KIND_LABELS.get(alert.kind, alert.kind)}] {alert.message_ar}", file=stream)


class JsonlSink:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def send(self, alert: Alert) -> None:
        payload = {
            "created_at": alert.created_at,
            "kind": alert.kind,
            "severity": alert.severity,
            "product_id": alert.product_id,
            "competitor": alert.competitor,
            "message": alert.message_ar,
            "old_value": alert.old_value,
            "new_value": alert.new_value,
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")


class WebhookSink:
    """POST the alert as JSON.  ``poster`` is injectable for tests."""

    def __init__(self, url: str, poster: Callable[[str, bytes], int] | None = None, timeout: float = 10.0) -> None:
        self.url = url
        self.timeout = timeout
        self._poster = poster or self._default_poster

    def _default_poster(self, url: str, body: bytes) -> int:
        request = urllib.request.Request(
            url, data=body, headers={"Content-Type": "application/json; charset=utf-8"}
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return response.status

    def send(self, alert: Alert) -> None:
        body = json.dumps(
            {
                "text": alert.message_ar,
                "kind": alert.kind,
                "severity": alert.severity,
                "product_id": alert.product_id,
                "competitor": alert.competitor,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        self._poster(self.url, body)


class Dispatcher:
    def __init__(self, sinks: list[AlertSink] | None = None) -> None:
        self.sinks = sinks or []

    def dispatch(self, alerts: list[Alert]) -> int:
        sent = 0
        for alert in alerts:
            for sink in self.sinks:
                sink.send(alert)
            sent += 1
        return sent
