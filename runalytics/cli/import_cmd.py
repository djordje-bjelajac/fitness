import click
from rich.console import Console

from runalytics.domain.exceptions import RunalyticsError

console = Console()


@click.command(name="import")
@click.option(
    "--full", is_flag=True, default=False, help="Backfill all activities (not just new)."
)
@click.pass_context
def import_cmd(ctx: click.Context, full: bool) -> None:
    """Import activities from Strava into the local store."""
    service = ctx.obj.import_service
    if service is None:
        console.print("[red]No Strava credentials configured. Run `runalytics auth` first.[/red]")
        raise SystemExit(1)

    try:
        result = service.import_new(full)
    except RunalyticsError as e:
        console.print(f"[bold red]Error:[/] {e}")
        raise SystemExit(1) from e

    activities = "activity" if result.imported == 1 else "activities"
    console.print(
        f"[green]Imported {result.imported} new {activities}[/], "
        f"skipped {result.skipped} already present (fetched {result.fetched})."
    )
