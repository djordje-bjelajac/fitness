from pathlib import Path

import click

from runalytics.bootstrap import DEFAULT_DATA_DIR, create_app
from runalytics.cli.auth import auth
from runalytics.cli.import_cmd import import_cmd
from runalytics.cli.pace import pace
from runalytics.cli.recommend import recommend
from runalytics.cli.runs import runs


@click.group()
@click.option(
    "--data",
    "data_dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=DEFAULT_DATA_DIR,
    show_default=True,
    help="Directory of *_run.fit files (and the strava/ import store).",
)
@click.option(
    "--source",
    type=click.Choice(["fit", "strava"]),
    default="fit",
    show_default=True,
    help="Read runs from local FIT files or the imported Strava store.",
)
@click.pass_context
def cli(ctx: click.Context, data_dir: Path, source: str) -> None:
    """runalytics - a data-driven approach to running."""
    ctx.obj = create_app(data_dir, source=source)


cli.add_command(runs)
cli.add_command(recommend)
cli.add_command(pace)
cli.add_command(auth)
cli.add_command(import_cmd)
