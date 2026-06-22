from reporace.core.github_parser import (
    GitHubFetchError,
    _TreeEntry,
    filter_candidate_entries,
    parse_github_url,
)

import pytest


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://github.com/owner/repo", ("owner", "repo")),
        ("https://github.com/owner/repo/", ("owner", "repo")),
        ("https://github.com/owner/repo.git", ("owner", "repo")),
        ("git@github.com:owner/repo.git", ("owner", "repo")),
        ("owner/repo", ("owner", "repo")),
    ],
)
def test_parse_github_url(url, expected):
    assert parse_github_url(url) == expected


def test_parse_github_url_invalid_raises():
    with pytest.raises(GitHubFetchError):
        parse_github_url("not a url at all !!!")


def test_filter_candidate_entries_excludes_vendored_and_binary():
    entries = [
        _TreeEntry(path="main.py", sha="a", size=500),
        _TreeEntry(path="node_modules/pkg/index.js", sha="b", size=500),
        _TreeEntry(path="package-lock.json", sha="c", size=500),
        _TreeEntry(path="bundle.min.js", sha="d", size=500),
        _TreeEntry(path="image.png", sha="e", size=500),
        _TreeEntry(path="huge_generated.py", sha="f", size=999_999),
        _TreeEntry(path="empty.py", sha="g", size=0),
    ]
    candidates = filter_candidate_entries(entries, max_files=10)
    paths = {e.path for e in candidates}
    assert paths == {"main.py"}


def test_filter_candidate_entries_caps_max_files_preferring_shallow_paths():
    entries = [_TreeEntry(path=f"deep/nested/path/file_{i}.py", sha=str(i), size=100) for i in range(5)]
    entries.append(_TreeEntry(path="root_file.py", sha="root", size=100))
    candidates = filter_candidate_entries(entries, max_files=1)
    assert candidates[0].path == "root_file.py"