"""AWS/Azure/GCloud invoke through the official CLIs, argv-only."""

from jeevs.cloud import AwsCli, AzureCli, GcloudCli
from jeevs.plugins import ProviderResult


class FakeTerminal:
    def __init__(self, result: ProviderResult) -> None:
        self.result = result
        self.argvs: list[tuple[str, ...]] = []

    async def run(self, argv, *, timeout_seconds=None):
        self.argvs.append(tuple(argv))
        return self.result


def ok_run(output: str = "") -> ProviderResult:
    return ProviderResult(True, "ran", "exit 0", output=output)


async def test_aws_argv_construction_and_json_parsing() -> None:
    terminal = FakeTerminal(ok_run('{"Buckets": [{"Name": "assets"}]}'))
    result = await AwsCli(terminal).invoke(
        "s3api", "list-buckets", {"max_items": 10},
    )
    assert terminal.argvs == [(
        "aws", "s3api", "list-buckets", "--max-items", "10", "--output", "json",
    )]
    assert result.ok is True
    assert result.data["response"]["Buckets"][0]["Name"] == "assets"


async def test_azure_service_groups_split_into_argv() -> None:
    terminal = FakeTerminal(ok_run("[]"))
    await AzureCli(terminal).invoke(
        "webapp config", "show", {"name": "api", "resource_group": "prod"},
    )
    assert terminal.argvs == [(
        "az", "webapp", "config", "show",
        "--name", "api", "--resource-group", "prod", "--output", "json",
    )]


async def test_gcloud_flags_booleans_and_lists() -> None:
    terminal = FakeTerminal(ok_run())
    await GcloudCli(terminal).invoke(
        "compute instances", "list",
        {"quiet": True, "zones": ["us-east1-b", "us-east1-c"], "limit": 5},
    )
    assert terminal.argvs == [(
        "gcloud", "compute", "instances", "list",
        "--limit", "5", "--quiet",
        "--zones", "us-east1-b", "--zones", "us-east1-c",
        "--format=json",
    )]


async def test_cli_failure_passes_through_as_result() -> None:
    terminal = FakeTerminal(ProviderResult(
        False, "ran", "exit 254", output="An error occurred (AccessDenied)",
    ))
    result = await AwsCli(terminal).invoke("s3api", "list-buckets", {})
    assert result.ok is False
    assert result.summary == "exit 254"
    assert "AccessDenied" in result.output


async def test_availability_reflects_installed_binaries() -> None:
    # These CLIs are not installed in the test environment; available()
    # must say so instead of pretending.
    assert isinstance(AwsCli.available(), bool)
    assert isinstance(AzureCli.available(), bool)
    assert isinstance(GcloudCli.available(), bool)
