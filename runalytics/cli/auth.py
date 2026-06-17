import click
from rich.console import Console

from runalytics.adapters.strava_auth import StravaAuth
from runalytics.config.settings import StravaConfig
from runalytics.domain.exceptions import RunalyticsError

console = Console()


@click.command()
@click.option("--client-id", envvar="STRAVA_CLIENT_ID", help="Strava API client id.")
@click.option("--client-secret", envvar="STRAVA_CLIENT_SECRET", help="Strava API client secret.")
@click.option("--code", default=None, help="Authorization code from the redirect URL.")
def auth(client_id: str | None, client_secret: str | None, code: str | None) -> None:
    """Authorize Strava access (one-time OAuth) and store the refresh token."""
    if not client_id or not client_secret:
        console.print(
            "[red]Provide --client-id and --client-secret "
            "(or set STRAVA_CLIENT_ID / STRAVA_CLIENT_SECRET).[/red]"
        )
        raise SystemExit(1)

    if code is None:
        url = StravaAuth.build_authorize_url(client_id)
        console.print("1. Open this URL and approve access:")
        console.print(f"   [cyan]{url}[/cyan]")
        console.print("2. Copy the `code` parameter from the redirected URL.")
        console.print("3. Re-run: [bold]runalytics auth --code <code>[/bold]")
        return

    try:
        refresh_token = StravaAuth.exchange_code(client_id, client_secret, code)
        path = StravaConfig(client_id, client_secret, refresh_token).save()
    except RunalyticsError as e:
        console.print(f"[bold red]Error:[/] {e}")
        raise SystemExit(1) from e

    console.print(f"[green]Authorized. Credentials saved to {path}.[/green]")
