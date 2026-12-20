import pytest

import mcp_server


ENV_NAMES = (
    "GITHUB_TOKEN",
    "GITHUB_ACCESS_TOKEN",
    "NOTION_TOKEN",
    "NOTION_PAGE_ID",
    "NOTION_ID",
)


class FakeResponse:
    """Stand-in for a requests response."""

    def __init__(self, status_code: int, text: str) -> None:
        self.status_code = status_code
        self.text = text


class FakeNotion:
    """Stand-in for the Notion client that records appends."""

    def __init__(self) -> None:
        self.appends: list[dict] = []
        self.blocks = self
        self.children = self

    def append(self, block_id: str, children: list[dict]) -> None:
        self.appends.append({"block_id": block_id, "children": children})


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    """Clear the configuration environment and the cached Notion client."""
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(mcp_server, "_notion_client", None)


def install_fake_get(monkeypatch, response: FakeResponse, calls: list[dict]) -> None:
    """Replace requests.get with a recorder that returns response."""

    def fake_get(url, headers=None, timeout=None):
        calls.append({"url": url, "headers": headers, "timeout": timeout})
        return response

    monkeypatch.setattr(mcp_server.requests, "get", fake_get)


def test_prompt_mentions_the_pull_request_number():
    text = mcp_server.review_pr_workflow("owner", "repo", 7)
    assert "PR #7" in text


def test_prompt_mentions_the_repository():
    text = mcp_server.review_pr_workflow("tanyadiwedi78-boop", "mcp_pr_reviewer", 3)
    assert "tanyadiwedi78-boop/mcp_pr_reviewer" in text


def test_coding_standards_resource_lists_the_rules():
    text = mcp_server.get_coding_standards()
    assert "Never hardcode API keys" in text


def test_github_token_reads_the_documented_name(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_documented")
    assert mcp_server.github_token() == "ghp_documented"


def test_github_token_falls_back_to_the_legacy_name(monkeypatch):
    monkeypatch.setenv("GITHUB_ACCESS_TOKEN", "ghp_legacy")
    assert mcp_server.github_token() == "ghp_legacy"


def test_github_token_raises_when_missing():
    with pytest.raises(RuntimeError, match="GITHUB_TOKEN"):
        mcp_server.github_token()


def test_notion_settings_reads_the_documented_page_id(monkeypatch):
    monkeypatch.setenv("NOTION_TOKEN", "secret_notion")
    monkeypatch.setenv("NOTION_PAGE_ID", "page_documented")
    assert mcp_server.notion_settings() == ("secret_notion", "page_documented")


def test_notion_settings_falls_back_to_the_legacy_page_id(monkeypatch):
    monkeypatch.setenv("NOTION_TOKEN", "secret_notion")
    monkeypatch.setenv("NOTION_ID", "page_legacy")
    assert mcp_server.notion_settings() == ("secret_notion", "page_legacy")


def test_notion_settings_raises_without_token(monkeypatch):
    monkeypatch.setenv("NOTION_PAGE_ID", "page")
    with pytest.raises(RuntimeError, match="NOTION_TOKEN"):
        mcp_server.notion_settings()


def test_notion_settings_raises_without_page_id(monkeypatch):
    monkeypatch.setenv("NOTION_TOKEN", "secret_notion")
    with pytest.raises(RuntimeError, match="NOTION_PAGE_ID"):
        mcp_server.notion_settings()


def test_validate_owner_accepts_a_normal_account():
    assert mcp_server.validate_owner("tanyadiwedi78-boop") == "tanyadiwedi78-boop"


def test_validate_owner_rejects_a_space():
    with pytest.raises(ValueError, match="invalid GitHub owner"):
        mcp_server.validate_owner("tanya diwedi")


def test_validate_owner_rejects_a_path():
    with pytest.raises(ValueError, match="invalid GitHub owner"):
        mcp_server.validate_owner("../../etc")


def test_validate_repo_accepts_a_normal_repository():
    assert mcp_server.validate_repo("mcp_pr_reviewer") == "mcp_pr_reviewer"


def test_validate_repo_rejects_dot_dot():
    with pytest.raises(ValueError, match="invalid GitHub repository"):
        mcp_server.validate_repo("..")


def test_validate_pull_number_accepts_one():
    assert mcp_server.validate_pull_number(1) == 1


def test_validate_pull_number_rejects_zero():
    with pytest.raises(ValueError, match="invalid pull request number"):
        mcp_server.validate_pull_number(0)


def test_validate_pull_number_rejects_a_boolean():
    with pytest.raises(ValueError, match="invalid pull request number"):
        mcp_server.validate_pull_number(True)


def test_validate_pull_number_rejects_a_string():
    with pytest.raises(ValueError, match="invalid pull request number"):
        mcp_server.validate_pull_number("12")


def test_truncate_diff_keeps_a_small_diff():
    assert mcp_server.truncate_diff("--- a\n+++ b\n") == "--- a\n+++ b\n"


def test_truncate_diff_cuts_a_large_diff_and_says_how_much():
    text = "x" * (mcp_server.MAX_DIFF_CHARS + 500)
    result = mcp_server.truncate_diff(text)
    assert result.startswith("x" * mcp_server.MAX_DIFF_CHARS)
    assert "[diff truncated: 500 characters omitted]" in result


def test_wrap_untrusted_adds_both_markers():
    result = mcp_server.wrap_untrusted("--- a\n+++ b\n")
    assert result.startswith(mcp_server.UNTRUSTED_OPEN)
    assert result.endswith(mcp_server.UNTRUSTED_CLOSE)


def test_fetch_pr_diff_passes_a_timeout(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_test")
    calls: list[dict] = []
    install_fake_get(monkeypatch, FakeResponse(200, "--- a\n+++ b\n"), calls)
    mcp_server.fetch_pr_diff("owner", "repo", 4)
    assert calls[0]["timeout"] == mcp_server.GITHUB_TIMEOUT_SECONDS


def test_fetch_pr_diff_sends_the_diff_media_type_and_token(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_test")
    calls: list[dict] = []
    install_fake_get(monkeypatch, FakeResponse(200, "--- a\n+++ b\n"), calls)
    mcp_server.fetch_pr_diff("owner", "repo", 4)
    assert calls[0]["headers"]["Accept"] == "application/vnd.github.v3.diff"
    assert calls[0]["headers"]["Authorization"] == "Bearer ghp_test"
    assert calls[0]["url"] == "https://api.github.com/repos/owner/repo/pulls/4"


def test_fetch_pr_diff_raises_on_an_api_error(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_test")
    calls: list[dict] = []
    install_fake_get(monkeypatch, FakeResponse(404, "Not Found"), calls)
    with pytest.raises(RuntimeError, match="404"):
        mcp_server.fetch_pr_diff("owner", "repo", 4)


def test_fetch_pr_diff_returns_a_wrapped_diff(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_test")
    calls: list[dict] = []
    install_fake_get(monkeypatch, FakeResponse(200, "--- a\n+++ b\n"), calls)
    result = mcp_server.fetch_pr_diff("owner", "repo", 4)
    assert mcp_server.UNTRUSTED_OPEN in result
    assert "+++ b" in result


def test_fetch_pr_diff_rejects_a_bad_owner_before_any_request(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_test")
    calls: list[dict] = []
    install_fake_get(monkeypatch, FakeResponse(200, "--- a\n+++ b\n"), calls)
    with pytest.raises(ValueError, match="invalid GitHub owner"):
        mcp_server.fetch_pr_diff("../etc", "repo", 4)
    assert calls == []


def test_split_for_notion_respects_the_text_limit():
    text = "y" * 5000
    pieces = mcp_server.split_for_notion(text)
    assert len(pieces) == 3
    assert all(len(piece) <= mcp_server.NOTION_TEXT_LIMIT for piece in pieces)
    assert "".join(pieces) == text


def test_split_for_notion_returns_nothing_for_empty_text():
    assert mcp_server.split_for_notion("") == []


def test_notion_paragraphs_rejects_an_empty_review():
    with pytest.raises(ValueError, match="empty"):
        mcp_server.notion_paragraphs("")


def test_notion_paragraphs_splits_long_text_into_one_block():
    blocks = mcp_server.notion_paragraphs("z" * 5000)
    assert len(blocks) == 1
    assert len(blocks[0]["paragraph"]["rich_text"]) == 3


def test_notion_paragraphs_starts_a_new_block_after_the_children_limit():
    text = "w" * (mcp_server.NOTION_TEXT_LIMIT * mcp_server.NOTION_CHILDREN_LIMIT + 1)
    blocks = mcp_server.notion_paragraphs(text)
    assert len(blocks) == 2
    assert len(blocks[0]["paragraph"]["rich_text"]) == mcp_server.NOTION_CHILDREN_LIMIT
    assert len(blocks[1]["paragraph"]["rich_text"]) == 1


def test_save_review_appends_to_the_configured_page(monkeypatch):
    monkeypatch.setenv("NOTION_TOKEN", "secret_notion")
    monkeypatch.setenv("NOTION_PAGE_ID", "page_123")
    fake = FakeNotion()

    def make_client(auth=None):
        return fake

    monkeypatch.setattr(mcp_server, "Client", make_client)
    result = mcp_server.save_review("looks good")
    assert fake.appends[0]["block_id"] == "page_123"
    assert "1 block" in result


def test_save_review_reuses_one_client(monkeypatch):
    monkeypatch.setenv("NOTION_TOKEN", "secret_notion")
    monkeypatch.setenv("NOTION_PAGE_ID", "page_123")
    created: list[str] = []

    def make_client(auth=None):
        created.append(auth)
        return FakeNotion()

    monkeypatch.setattr(mcp_server, "Client", make_client)
    mcp_server.save_review("first")
    mcp_server.save_review("second")
    assert created == ["secret_notion"]
