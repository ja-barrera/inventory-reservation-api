import pytest

from inventory.infrastructure.database import validate_environment


@pytest.mark.parametrize(
    "name",
    ["AWS_PROFILE", "AWS_ACCESS_KEY_ID", "S3_ENDPOINT", "PROFILE", "DATABASE_URL"],
)
def test_reject_external_configuration(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.setenv(name, "unexpected")
    with pytest.raises(RuntimeError):
        validate_environment()
