import click
from rich.console import Console
from rich.table import Table

from runalytics.cli.format import format_duration, format_pace
from runalytics.domain.exceptions import RunalyticsError

console = Console()


@click.command()
@click.pass_context
def runs(ctx: click.Context) -> None:
    """Show the run log: one row per recorded run."""
    service = ctx.obj.recommendation_service

    try:
        history = service.list_runs()
    except RunalyticsError as e:
        console.print(f"[bold red]Error:[/] {e}")
        raise SystemExit(1) from e

    if not history:
        console.print("[dim]No runs found. Drop *_run.fit files into the data directory.[/dim]")
        return

    table = Table(title="Run log")
    table.add_column("Date", style="cyan")
    table.add_column("Distance", justify="right")
    table.add_column("Time", justify="right")
    table.add_column("Pace", justify="right")
    table.add_column("Avg HR", justify="right")
    table.add_column("Avg Power", justify="right")
    table.add_column("Elev +", justify="right")

    for run in history:
        table.add_row(
            run.start_time.date().isoformat(),
            f"{run.distance_km:.2f} km",
            format_duration(run.duration_seconds),
            format_pace(run.avg_pace_min_km),
            f"{run.avg_heart_rate:.0f}" if run.avg_heart_rate else "—",
            f"{run.avg_power:.0f} W" if run.avg_power else "—",
            f"{run.elevation_gain_m:.0f} m",
        )

    console.print(table)
