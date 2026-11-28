import json

from blogsift.cli import main


def test_init_platforms_and_errors(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["init", "."]) == 0
    assert json.loads((tmp_path / "blogsift.json").read_text())["data_root"] == "data"
    assert main(["platforms"]) == 0
    assert "langchain" in capsys.readouterr().out
    assert main(["list", "--platform", "missing"]) == 2
    assert "no platform 'missing'" in capsys.readouterr().err
    assert main(["status"]) == 0
    assert main(["doctor", "--platform", "x_missing"]) == 2
