"""Uptime sentinel: check URLs, push latency to CloudWatch, alert Slack on failure."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import requests

from awstools import aws

log = logging.getLogger(__name__)


@dataclass
class Check:
    url: str
    status: int  # 0 means we never got a response (DNS, timeout, refused)
    latency_ms: float

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300


def check_urls(urls: list[str], timeout: int = 5) -> list[Check]:
    out: list[Check] = []
    for url in urls:
        t0 = time.perf_counter()
        try:
            status = requests.get(url, timeout=timeout).status_code
        except requests.RequestException as e:
            log.warning("%s unreachable: %s", url, e.__class__.__name__)
            status = 0
        ms = (time.perf_counter() - t0) * 1000
        log.info("checked %s -> %s in %.0fms", url, status, ms)
        out.append(Check(url, status, ms))
    return out


def post_to_slack(webhook: str, text: str) -> None:
    resp = requests.post(webhook, json={"text": text}, timeout=5)
    resp.raise_for_status()  # a silent failed alert is worse than no alert


def emit_metrics(checks: list[Check], region: str) -> None:
    cw = aws.cloudwatch(region)
    cw.put_metric_data(
        Namespace="awstools/uptime",
        MetricData=[
            {
                "MetricName": "Up",
                "Dimensions": [{"Name": "Url", "Value": c.url}],
                "Value": 1.0 if c.ok else 0.0,
            }
            for c in checks
        ],
    )
    log.info("sent %d metric(s) to CloudWatch namespace awstools/uptime", len(checks))
