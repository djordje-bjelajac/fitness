import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from runalytics.cli.format import format_pace
from runalytics.domain.exceptions import RunalyticsError
from runalytics.domain.models import RunRecommendations

console = Console()


@click.command()
@click.option(
    "--weeks",
    type=int,
    default=8,
    show_default=True,
    help="Recency window for the metrics; 0 uses your entire history.",
)
@click.pass_context
def recommend(ctx: click.Context, weeks: int) -> None:
    """Show data-driven distance and pace recommendations for upcoming runs."""
    service = ctx.obj.recommendation_service
    window = None if weeks <= 0 else weeks

    try:
        rec = service.recommend(window_weeks=window)
    except RunalyticsError as e:
        console.print(f"[bold red]Error:[/] {e}")
        raise SystemExit(1) from e

    _print_recommendations(rec)


def _print_recommendations(rec: RunRecommendations) -> None:
    if rec.window_weeks is not None:
        scope = (
            f"last [bold]{rec.window_weeks}[/] wks · "
            f"[bold]{rec.windowed_run_count}[/] of {rec.run_count} runs"
        )
    else:
        scope = f"[bold]{rec.run_count}[/] runs (all-time)"
    header = f"{scope} · ~[bold]{rec.weekly_volume_km:.1f}[/] km/week"
    console.print(Panel(header, title="Your training so far", expand=False))

    if rec.pace_bands is not None:
        bands = rec.pace_bands
        easy_range = f"{format_pace(bands.easy_min)}–{format_pace(bands.easy_max)}"
        table = Table(title="Your pace bands", show_header=False, box=None, padding=(0, 2))
        table.add_column(style="bold cyan")
        table.add_column()
        table.add_row("Easy / recovery", easy_range)
        table.add_row("Steady (typical)", format_pace(bands.steady))
        table.add_row("Tempo / quality", format_pace(bands.tempo))
        console.print(table)

    plan = Table(title="Next runs")
    plan.add_column("Session", style="cyan")
    plan.add_column("Distance", justify="right")
    plan.add_column("Pace", justify="right")
    plan.add_column("Why")
    if rec.pace_bands is not None:
        bands = rec.pace_bands
        easy_range = f"{format_pace(bands.easy_min)}–{format_pace(bands.easy_max)}"
        plan.add_row(
            "Easy",
            f"{rec.typical_run_km:.1f} km",
            easy_range,
            "Most of your weekly volume",
        )
        plan.add_row(
            "Long",
            f"{rec.long_run_target_km:.1f} km",
            format_pace(bands.easy_max),
            "Build endurance, stay conversational",
        )
        plan.add_row(
            "Tempo",
            f"{max(3.0, rec.typical_run_km * 0.6):.1f} km",
            format_pace(bands.tempo),
            "1×/week max — quality, not volume",
        )
    console.print(plan)

    console.print(
        f"\n[bold]Volume:[/] aim for [bold]{rec.weekly_target_km:.1f} km[/] this week "
        f"(~10% over recent {rec.weekly_volume_km:.1f} km/week). "
        f"Longest so far {rec.longest_km:.1f} km → next long run cap "
        f"[bold]{rec.long_run_target_km:.1f} km[/]."
    )

    if rec.trend_min_km_per_week is not None:
        direction = "faster" if rec.trend_min_km_per_week < 0 else "slower"
        secs = abs(rec.trend_min_km_per_week) * 60
        console.print(
            f"[bold]Trend:[/] average pace getting {direction} by ~{secs:.0f} s/km per week."
        )
    else:
        console.print("[bold]Trend:[/] need a few more runs to read a pace trend.")

    if rec.windowed_run_count < 8:
        console.print(
            "\n[dim]Few runs in this window — these are conservative. Widen with "
            "--weeks (0 = all-time) or log more runs to tighten them.[/dim]"
        )
