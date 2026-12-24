from types import SimpleNamespace

import pytest

from scripts import check_advisories as audit


def test_active_graph(monkeypatch):
    dependencies = {"root": ["child[feature]", "child", "inactive; python_version < '2'"],
                    "child": ["root", "leaf; extra == 'feature'"], "leaf": []}

    def lookup(name):
        return SimpleNamespace(version="1", requires=dependencies[name], read_text=lambda _: None)

    monkeypatch.setattr(audit.metadata, "distribution", lookup)
    assert audit.installed_graph(["Root==1"]) == ["child==1", "leaf==1", "root==1"]
    with pytest.raises(ValueError):
        audit.installed_graph(["Root==2"])


def test_local_distribution_rejected(monkeypatch):
    local = SimpleNamespace(version="1", requires=[], read_text=lambda _: "local metadata")
    monkeypatch.setattr(audit.metadata, "distribution", lambda _: local)
    with pytest.raises(ValueError):
        audit.installed_graph(["local==1"])
