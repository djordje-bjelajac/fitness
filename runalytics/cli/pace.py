import click
from rich.console import Console
from rich.table import Table

from runalytics.cli.format import format_duration, format_pace
from runalytics.domain.exceptions import RunalyticsError
from runalytics.domain.models import Effort, PacePlan

console = Console()


@click.command()
@click.argument("distance", type=float)
@click.option(
    "--effort",
    type=click.Choice([e.value for e in Effort]),
    default=Effort.EASY.value,
    show_default=True,
    help="Effort level, mapped to your pace bands.",
)
@click.option(
    "--split",
    "split_pct",
    type=float,
    default=2.0,
    show_default=True,
    help="Negative-split spread as a percentage (0 = even pace).",
)
@click.option(
    "--weeks",
    type=int,
    default=8,
    show_default=True,
    help="Recency window for the pace bands; 0 uses your entire history.",
)
@click.pass_context
def pace(ctx: click.Context, distance: float, effort: str, split_pct: float, weeks: int) -> None:
    """Recommend a per-kilometer pace plan for your next DISTANCE-km run."""
    service = ctx.obj.recommendation_service
    window = None if weeks <= 0 else weeks

    try:
        plan = service.pace_plan(distance, Effort(effort), split_pct, window_weeks=window)
    except RunalyticsError as e:
        console.print(f"[bold red]Error:[/] {e}")
        raise SystemExit(1) from e

    _print_plan(plan)


def _print_plan(plan: PacePlan) -> None:
    table = Table(title=f"{plan.effort.value.title()} pace plan · {plan.distance_km:g} km")
    table.add_column("Km", justify="right", style="cyan")
    table.add_column("Pace", justify="right")
    table.add_column("Cumulative", justify="right")

    covered = 0.0
    for split in plan.splits:
        covered += split.distance_km
        table.add_row(
            f"{covered:g}",
            format_pace(split.pace_min_km),
            format_duration(split.cumulative_seconds),
        )

    console.print(table)

    hr = f"target HR ~{plan.hr_target:.0f} bpm" if plan.hr_target is not None else "HR —"
    console.print(
        f"[bold]Average:[/] {format_pace(plan.target_pace_min_km)} · "
        f"[bold]finish[/] ~{format_duration(plan.total_seconds)} · {hr}"
    )
