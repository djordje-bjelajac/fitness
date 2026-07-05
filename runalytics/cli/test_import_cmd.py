from unittest.mock import MagicMock

from click.testing import CliRunner

from runalytics.bootstrap import App
from runalytics.cli.import_cmd import import_cmd
from runalytics.domain.models import ImportResult


def test_import_reports_result() -> None:
    service = MagicMock()
    service.import_new.return_value = ImportResult(fetched=2, imported=1, skipped=1)
    app = App(
        activity_source=MagicMock(),
        recommendation_service=MagicMock(),
        import_service=service,
    )

    result = CliRunner().invoke(import_cmd, [], obj=app)

    assert result.exit_code == 0
    assert "Imported 1" in result.output


def test_import_without_credentials_exits_nonzero() -> None:
    app = App(
        activity_source=MagicMock(),
        recommendation_service=MagicMock(),
        import_service=None,
    )

    result = CliRunner().invoke(import_cmd, [], obj=app)

    assert result.exit_code != 0
    assert "auth" in result.output
