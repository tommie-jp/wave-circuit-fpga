"""The image lines that let GitHub show the figures of the fences."""

import shutil

import pytest

from scripts import figures
from scripts.figures import figure_paths, find_fences, main, with_figures

ONE_OF_EACH = """# 題

```circuit
title: 図01
```

本文。

```graph
x: 時間 ms 0..1
```

```bash
echo not a figure
```
"""


def test_finds_only_the_fences_that_become_figures():
    fences = find_fences(ONE_OF_EACH.split("\n"))

    assert [(fence.kind, fence.open, fence.close) for fence in fences] == [
        ("circuit", 2, 4),
        ("graph", 8, 10),
    ]


def test_ignores_a_fence_that_is_never_closed():
    assert find_fences(["```circuit", "title: 図01"]) == []


def test_names_a_single_figure_after_the_file():
    fences = find_fences(ONE_OF_EACH.split("\n"))

    assert figure_paths("04-計算方法", fences) == [
        "out/circuit/04-計算方法.svg",
        "out/graph/04-計算方法.svg",
    ]


def test_numbers_the_figures_when_a_file_has_several_of_one_kind():
    text = "```circuit\na\n```\n\n```graph\nb\n```\n\n```circuit\nc\n```\n"
    fences = find_fences(text.split("\n"))

    assert figure_paths("01-回路", fences) == [
        "out/circuit/01-回路-1.svg",
        "out/graph/01-回路.svg",
        "out/circuit/01-回路-2.svg",
    ]


def test_puts_an_image_line_right_after_each_figure_fence():
    result = with_figures(ONE_OF_EACH, "04-計算方法")

    assert "```\n\n![回路図](out/circuit/04-計算方法.svg)\n\n本文。" in result
    assert "```\n\n![グラフ](out/graph/04-計算方法.svg)\n\n```bash" in result
    assert result.count("![") == 2


def test_writing_the_image_lines_twice_changes_nothing():
    once = with_figures(ONE_OF_EACH, "04-計算方法")

    assert with_figures(once, "04-計算方法") == once


def test_replaces_an_image_line_that_points_to_an_old_name():
    stale = ONE_OF_EACH.replace(
        "```\n\n本文。", "```\n\n![回路図](out/circuit/old-name-3.svg)\n\n本文。"
    )

    result = with_figures(stale, "04-計算方法")

    assert "old-name" not in result
    assert result == with_figures(ONE_OF_EACH, "04-計算方法")


def test_leaves_other_images_alone():
    text = ONE_OF_EACH + "\n![写真](photo.jpg)\n"

    assert "![写真](photo.jpg)" in with_figures(text, "04-計算方法")


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("  ```circuit\na\n  ```", "circuit"),
        ("~~~graph\na\n~~~", "graph"),
        ("```circuit 図01\na\n```", "circuit"),
        ("````graph\n```\n````", "graph"),
    ],
    ids=["indented", "tildes", "info string", "four backticks"],
)
def test_reads_the_other_spellings_of_a_fence(text, kind):
    fences = find_fences(text.split("\n"))

    assert [fence.kind for fence in fences] == [kind]
    assert fences[0].close == len(text.split("\n")) - 1


def test_does_not_take_a_word_that_only_starts_with_the_kind():
    assert find_fences(["```circuitry", "a", "```"]) == []


def test_skips_a_figure_fence_shown_inside_another_fence():
    text = "````markdown\n```circuit\na\n```\n````"

    assert find_fences(text.split("\n")) == []


def test_keeps_the_indent_of_the_fence_on_the_image_line():
    result = with_figures("- 項目\n\n  ```circuit\n  a\n  ```\n", "05-例")

    assert "  ```\n\n  ![回路図](out/circuit/05-例.svg)\n" in result


def test_keeps_a_blank_line_the_writer_put_before_an_image():
    text = "本文。\n\n![回路図](out/circuit/05-例.svg)\n"

    assert with_figures(text, "05-例") == "本文。\n\n"


def test_handles_a_file_without_fences():
    assert with_figures("", "05-例") == ""
    assert with_figures("本文だけ。\n", "05-例") == "本文だけ。\n"


def test_main_refuses_an_unknown_argument(capsys):
    assert main(["--force"]) == 2
    assert "--check" in capsys.readouterr().err


def test_puts_a_label_line_right_after_each_figure_fence_opens():
    result = with_figures(ONE_OF_EACH, "04-計算方法")

    assert "```circuit\n# 回路図 (tommie-fence の circuit フェンス)\ntitle: 図01" in result
    assert "```graph\n# グラフ (tommie-fence の graph フェンス)\nx: 時間" in result
    assert "```bash\necho not a figure" in result


def test_labels_an_english_file_in_english():
    result = with_figures(ONE_OF_EACH, "00-readme-figures.en")

    assert "```circuit\n# Schematic (tommie-fence circuit fence)\ntitle: 図01" in result
    assert "```graph\n# Graph (tommie-fence graph fence)\nx: 時間" in result
    assert "![Schematic](out/circuit/00-readme-figures.en.svg)" in result
    assert "![Graph](out/graph/00-readme-figures.en.svg)" in result


def test_replaces_a_label_line_written_in_the_other_language():
    english = with_figures(ONE_OF_EACH, "00-readme-figures.en")

    assert with_figures(english, "04-計算方法") == with_figures(ONE_OF_EACH, "04-計算方法")


def test_keeps_a_comment_the_writer_put_at_the_top_of_a_fence():
    text = "```circuit\n# 入力は 1 kHz\ntitle: 図01\n```\n"

    result = with_figures(text, "05-例")

    assert result.startswith(
        "```circuit\n# 回路図 (tommie-fence の circuit フェンス)\n# 入力は 1 kHz\ntitle: 図01\n```"
    )


def test_keeps_the_indent_of_the_fence_on_the_label_line():
    result = with_figures("- 項目\n\n  ```circuit\n  a\n  ```\n", "05-例")

    assert "  ```circuit\n  # 回路図 (tommie-fence の circuit フェンス)\n  a\n" in result


PLANTUML = "```plantuml\n@startuml\nA -> B\n@enduml\n```\n"


def test_draws_plantuml_fences_and_labels_them_with_its_comment():
    result = with_figures(PLANTUML, "14-例")

    assert result.startswith("```plantuml\n' 図 (PlantUML の plantuml フェンス)\n@startuml\n")
    assert "```\n\n![図](out/plantuml/14-例.svg)\n" in result
    assert with_figures(result, "14-例") == result


@pytest.mark.skipif(shutil.which("plantuml") is None, reason="needs plantuml")
def test_renders_a_plantuml_fence_to_svg(tmp_path):
    document = tmp_path / "14-例.md"
    document.write_text(PLANTUML, encoding="utf-8")

    figures._render_plantuml([document], tmp_path)

    assert "<svg" in (tmp_path / "14-例.svg").read_text(encoding="utf-8")


@pytest.mark.skipif(shutil.which("plantuml") is None, reason="needs plantuml")
def test_a_broken_plantuml_fence_is_an_error(tmp_path):
    document = tmp_path / "14-例.md"
    document.write_text("```plantuml\n@startuml\nA -> -> ->\n@enduml\n```\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="14-例"):
        figures._render_plantuml([document], tmp_path)
