"""awstools CLI. Read-only commands run freely; anything destructive needs --apply."""

from __future__ import annotations

import logging
import os

import typer
from rich.console import Console
from rich.table import Table

from awstools import cpu as cpu_mod
from awstools import inventory as inv_mod
from awstools import s3audit, snapshot, stale, uptime

app = typer.Typer(no_args_is_help=True, help="StackForge AWS automation, safe by default.")
console = Console()

DEFAULT_REGION = os.environ.get("AWS_DEFAULT_REGION", "us-east-1")
RegionOpt = typer.Option(DEFAULT_REGION, "--region", "-r", help="AWS region.")
OwnerOpt = typer.Option(None, "--owner", help="Only resources tagged Owner=<value>.")


@app.callback()
def main(verbose: bool = typer.Option(False, "--verbose", "-v")) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    # boto's own debug noise is not useful here
    logging.getLogger("botocore").setLevel(logging.WARNING)


def _table(title: str, rows: list[dict[str, str]]) -> None:
    if not rows:
        console.print(f"[bold]{title}[/bold]: nothing found")
        return
    t = Table(title=title)
    for col in rows[0]:
        t.add_column(col, overflow="fold")  # wrap, never hide IDs
    for row in rows:
        t.add_row(*row.values())
    console.print(t)


@app.command()
def inventory(region: str = RegionOpt, owner: str | None = OwnerOpt) -> None:
    """List EC2 instances and flag missing Environment/Project/Owner tags."""
    rows = inv_mod.get_inventory(region, owner)
    _table(f"EC2 inventory ({region})", rows)
    bad = [r for r in rows if r["missing"] != "none"]
    if bad:
        console.print(f"[yellow]{len(bad)} instance(s) missing required tags[/yellow]")


@app.command("snapshot")
def snapshot_cmd(
    region: str = RegionOpt,
    dry_run: bool = typer.Option(False, "--dry-run", help="Show what would happen."),
) -> None:
    """Snapshot every EBS volume tagged Backup=true (once per day per volume)."""
    ids = snapshot.snapshot_volumes(region=region, dry_run=dry_run)
    if dry_run:
        console.print("[cyan]dry-run: no snapshots created[/cyan]")
    elif ids:
        console.print(f"[green]created {len(ids)} snapshot(s)[/green] {' '.join(ids)}")
    else:
        console.print("[green]no new snapshots needed (none tagged, or already done today)[/green]")


@app.command()
def prune(
    region: str = RegionOpt,
    older_than_days: int = typer.Option(30, "--older-than-days"),
    apply: bool = typer.Option(False, "--apply", help="Actually delete. Default is dry-run."),
) -> None:
    """Delete awstools snapshots older than N days. Dry-run unless --apply."""
    deleted = snapshot.prune_old_snapshots(region, older_than_days, dry_run=not apply)
    if not apply:
        console.print("[cyan]dry-run: nothing deleted. Add --apply to delete.[/cyan]")
    else:
        console.print(f"[green]deleted {len(deleted)} snapshot(s)[/green]")


@app.command("s3-audit")
def s3_audit(
    prefix: str | None = typer.Option(None, "--prefix", help="Only buckets starting with this."),
) -> None:
    """Check buckets for public-access block and versioning. Exit 1 on any violation."""
    results = s3audit.audit_buckets(prefix)
    rows = [
        {
            "bucket": r.name,
            "public blocked": "yes" if r.public_blocked else "NO",
            "versioning": "yes" if r.versioning else "NO",
            "result": "compliant" if r.compliant else "VIOLATION",
        }
        for r in results
    ]
    _table("S3 audit", rows)
    bad = sum(not r.compliant for r in results)
    console.print(f"{len(results) - bad}/{len(results)} bucket(s) compliant")
    if bad:
        raise typer.Exit(1)


@app.command()
def cpu(
    region: str = RegionOpt, hours: int = typer.Option(1, "--hours"), owner: str | None = OwnerOpt
) -> None:
    """Average CPU per running instance from CloudWatch, flagged high or low."""
    _table(f"CPU last {hours}h ({region})", cpu_mod.cpu_report(region, hours, owner))


@app.command("uptime")
def uptime_cmd(
    urls: list[str] = typer.Argument(..., help="URLs to check."),
    region: str = RegionOpt,
    slack_webhook: str | None = typer.Option(
        None, envvar="SLACK_WEBHOOK_URL", help="Read from SLACK_WEBHOOK_URL. Never paste it inline."
    ),
    no_metrics: bool = typer.Option(False, "--no-metrics", help="Skip CloudWatch."),
) -> None:
    """Check URLs, send Up=1/0 to CloudWatch, alert Slack if any fail. Exit 1 on failure."""
    checks = uptime.check_urls(urls)
    _table(
        "Uptime",
        [
            {
                "url": c.url,
                "status": str(c.status),
                "ms": f"{c.latency_ms:.0f}",
                "ok": "yes" if c.ok else "NO",
            }
            for c in checks
        ],
    )
    if not no_metrics:
        uptime.emit_metrics(checks, region)
    failed = [c for c in checks if not c.ok]
    if failed:
        msg = "UPTIME ALERT: " + ", ".join(f"{c.url} ({c.status or 'no response'})" for c in failed)
        if slack_webhook:
            uptime.post_to_slack(slack_webhook, msg)
            console.print("[red]alert sent to Slack[/red]")
        else:
            console.print("[yellow]no SLACK_WEBHOOK_URL set, alert only logged[/yellow]")
        logging.getLogger("awstools.uptime").error(msg)
        raise typer.Exit(1)


@app.command("stale")
def stale_cmd(
    region: str = RegionOpt,
    days: int = typer.Option(7, "--days"),
    owner: str | None = OwnerOpt,
    apply: bool = typer.Option(False, "--apply", help="Terminate them. Default only lists."),
    yes: bool = typer.Option(False, "--yes", help="Skip the confirm prompt."),
) -> None:
    """List instances stopped for N+ days. --apply terminates them after a prompt."""
    rows = stale.find_stale(region, days, owner)
    _table(f"Stopped {days}+ day(s) ({region})", rows)
    if not apply or not rows:
        return
    ids = [r["id"] for r in rows]
    if not yes:
        typer.confirm(f"Terminate {len(ids)} instance(s)?", abort=True)
    stale.terminate(region, ids)


if __name__ == "__main__":
    app()
