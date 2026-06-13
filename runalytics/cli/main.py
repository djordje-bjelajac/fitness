from pathlib import Path

import click

from runalytics.bootstrap import DEFAULT_DATA_DIR, create_app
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
    help="Directory of *_run.fit files.",
)
@click.pass_context
def cli(ctx: click.Context, data_dir: Path) -> None:
    """runalytics - a data-driven approach to running."""
    ctx.obj = create_app(data_dir)


cli.add_command(runs)
cli.add_command(recommend)
cli.add_command(pace)
