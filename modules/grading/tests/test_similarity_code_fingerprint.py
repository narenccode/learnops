"""Code fingerprints (design §3.1; FR-G-04). Every file and text here is made up for the tests.

Nothing here reads a real submission, and nothing runs any of the code in the sample files: the
tokenizer only reads text.
"""

from __future__ import annotations

import ast
import hashlib
import os
from pathlib import Path

import pytest

from grading.similarity import code_fingerprint as cf
from grading.similarity.code_fingerprint import (
    CodeResult,
    code_method_version,
    fingerprint_tree,
    language_for,
    tokenize,
)
from grading.similarity.fingerprint import (
    Fingerprint,
    FingerprintError,
    Method,
    containment,
)

METHOD = Method(k=5, window=4)


def texts(source: str, language: str) -> list[str]:
    return [token for token, _ in tokenize(source, language)]


def write(root: Path, files: dict[str, str]) -> Path:
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(
            content.encode("utf-8")
        )  # as written: no line-end change on Windows
    return root


# --- which language a file is --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "language"),
    [
        ("app.py", "python"),
        ("src/App.JSX", "javascript"),
        ("a.js", "javascript"),
        ("a.mjs", "javascript"),
        ("a.cjs", "javascript"),
        ("a.ts", "javascript"),
        ("a.tsx", "javascript"),
        ("index.html", "html"),
        ("index.HTM", "html"),
        ("site.css", "css"),
        ("README.md", "text"),
        ("notes.txt", "text"),
        ("Main.java", "text"),
        ("Makefile", "text"),
    ],
)
def test_language_follows_the_file_extension(name: str, language: str) -> None:
    assert language_for(name) == language


# --- Python ---------------------------------------------------------------------------------------

ADD = "def add(a, b):\n    return a + b\n"


def test_renamed_names_give_the_same_tokens() -> None:
    renamed = "def plus(x, y):\n    return x + y\n"
    assert texts(ADD, "python") == texts(renamed, "python")


def test_comments_and_blank_lines_do_not_count() -> None:
    commented = "# adds two numbers\n\ndef add(a, b):  # the sum\n    return a + b\n\n"
    assert texts(ADD, "python") == texts(commented, "python")


def test_strings_and_numbers_are_placeholders() -> None:
    one = "x = 'hello' + \"there\" + 41\n"
    two = "y = 'other' + \"text\" + 7.5\n"
    assert texts(one, "python") == texts(two, "python") == [
        "ID", "=", "STR", "+", "STR", "+", "NUM",
    ]  # fmt: skip


def test_keywords_and_operators_are_kept() -> None:
    assert texts("if a:\n    pass\n", "python") == ["if", "ID", ":", "pass"]
    assert texts("while a:\n    pass\n", "python") != texts(
        "if a:\n    pass\n", "python"
    )
    assert texts("a == b", "python") == ["ID", "==", "ID"]
    assert texts("a != b", "python") != texts("a == b", "python")


def test_a_triple_quoted_string_is_one_token_and_lines_still_count() -> None:
    source = 'def f():\n    """Line one.\n    Line two."""\n    return 1\n'
    assert tokenize(source, "python") == [
        ("def", 1), ("ID", 1), ("(", 1), (")", 1), (":", 1),
        ("STR", 2), ("return", 4), ("NUM", 4),
    ]  # fmt: skip


def test_string_prefixes_belong_to_the_string() -> None:
    assert texts("a = f\"x{b}\" + rb'raw'", "python") == [
        "ID",
        "=",
        "STR",
        "+",
        "STR",
    ]


def test_an_unterminated_string_stops_at_the_end_of_its_line() -> None:
    assert tokenize("a = 'oops\nb = 1\n", "python") == [
        ("ID", 1), ("=", 1), ("STR", 1), ("ID", 2), ("=", 2), ("NUM", 2),
    ]  # fmt: skip


def test_an_unterminated_block_does_not_loop() -> None:
    assert texts('a = """never closed\nmore\n', "python") == ["ID", "=", "STR"]


def test_line_numbers_are_the_line_each_token_starts_on() -> None:
    assert tokenize("a = 1\n\n\nb = 2\n", "python")[3] == ("ID", 4)


# --- JavaScript and TypeScript -------------------------------------------------------------------


def test_both_comment_styles_and_strings_in_javascript() -> None:
    source = (
        "// header\nconst total = add(1, 'a'); /* note\nmore */ let n = `t ${x}`;\n"
    )
    assert texts(source, "javascript") == [
        "const", "ID", "=", "ID", "(", "NUM", ",", "STR", ")", ";",
        "let", "ID", "=", "STR", ";",
    ]  # fmt: skip


def test_an_arrow_and_a_strict_equals_are_single_operators() -> None:
    assert texts("f = (a) => a === 1", "javascript") == [
        "ID",
        "=",
        "(",
        "ID",
        ")",
        "=>",
        "ID",
        "===",
        "NUM",
    ]


def test_typescript_types_are_kept_as_keywords_or_names() -> None:
    one = texts("function f(a: number): string { return 'x'; }", "javascript")
    two = texts("function g(b: number): string { return 'y'; }", "javascript")
    assert one == two and "function" in one and "return" in one


# --- HTML and CSS --------------------------------------------------------------------------------


def test_html_keeps_tags_and_attribute_names_and_drops_comments_and_values() -> None:
    one = '<!-- top -->\n<div class="card" id="a"><p>Hello there</p></div>\n'
    two = '<div class="box" id="b"><p>Other words</p></div>\n'
    assert texts(one, "html") == texts(two, "html")
    assert "div" in texts(one, "html") and "class" in texts(one, "html")


def test_html_script_and_style_blocks_use_their_own_language() -> None:
    page = "<p>x</p>\n<script>\n// hi\nlet a = 1;\n</script>\n<style>\n/* c */\n.a { color: #fff; }\n</style>\n"
    tokens = tokenize(page, "html")
    assert ("let", 4) in tokens and ("NUM", 4) in tokens
    assert ("color", 8) in tokens and ("NUM", 8) in tokens


def test_css_selectors_and_colours_are_placeholders_but_properties_stay() -> None:
    one = "/* a */\n.card #main { color: #ff0000; margin: 4px 'x'; }\n"
    two = ".box #other { color: #00ff00; margin: 9px 'y'; }\n"
    assert texts(one, "css") == texts(two, "css")
    assert texts(one, "css")[0:3] == ["ID", "ID", "{"]
    assert "color" in texts(one, "css") and "margin" in texts(one, "css")


def test_a_hex_colour_in_a_rule_is_a_number_not_a_selector() -> None:
    assert texts("a { color: #abc; }", "css") == [
        "ID",
        "{",
        "color",
        ":",
        "NUM",
        ";",
        "}",
    ]


# --- plain text ----------------------------------------------------------------------------------


def test_text_is_words_folded_to_lower_case_with_numbers_as_placeholders() -> None:
    assert texts("Run the App, then Run it 3 times.", "text") == [
        "run",
        "the",
        "app",
        "then",
        "run",
        "it",
        "NUM",
        "times",
    ]


# --- a whole repository --------------------------------------------------------------------------

LIBRARY = """\
class Library:
    def __init__(self):
        self.books = {}
        self.loans = []

    def add_book(self, title, copies):
        if copies < 1:
            raise ValueError("copies")
        self.books[title] = self.books.get(title, 0) + copies

    def lend(self, title, pupil):
        if self.books.get(title, 0) == 0:
            return False
        self.books[title] -= 1
        self.loans.append((title, pupil))
        return True

    def give_back(self, title, pupil):
        self.loans.remove((title, pupil))
        self.books[title] += 1
"""

WEATHER = """\
import time


def read_sensor(port):
    values = []
    for _ in range(10):
        values.append(port.read())
        time.sleep(0.5)
    return sum(values) / len(values)


def send(radio, message):
    for attempt in range(3):
        if radio.send(message):
            return attempt
    return -1
"""


def containment_of(a: CodeResult, b: CodeResult) -> float:
    return containment(a.fingerprint, b.fingerprint)


def test_a_copy_with_renamed_names_and_new_comments_matches(tmp_path: Path) -> None:
    original = write(tmp_path / "a", {"lib.py": LIBRARY})
    renamed = (
        LIBRARY.replace("Library", "Shelf")
        .replace("books", "stock")
        .replace("title", "name")
        .replace("pupil", "reader")
        .replace("    def lend", "    # lend a book\n    def lend")
    )
    copy = write(tmp_path / "b", {"shelf.py": renamed})
    assert (
        containment_of(
            fingerprint_tree(original, METHOD), fingerprint_tree(copy, METHOD)
        )
        >= 0.9
    )


def test_unrelated_programs_do_not_match_at_the_default_settings(
    tmp_path: Path,
) -> None:
    """k = 7 and window 4 are the defaults (design §6.3). At k = 5 these two small programs share
    about a fifth of their structure (`def ID ( ID , ID ) :` and the like), which is why k is not
    smaller; the calibration set (a later change) is what sets k and the threshold."""
    default = Method(k=7, window=4)
    one = fingerprint_tree(write(tmp_path / "a", {"lib.py": LIBRARY}), default)
    two = fingerprint_tree(write(tmp_path / "b", {"w.py": WEATHER}), default)
    assert containment_of(one, two) < 0.1


def test_reordered_functions_still_match_in_part(tmp_path: Path) -> None:
    first, second = WEATHER.split("\n\n\n")[1:]
    swapped = "import time\n\n\n" + second.strip() + "\n\n\n" + first.strip() + "\n"
    one = fingerprint_tree(write(tmp_path / "a", {"w.py": WEATHER}), METHOD)
    two = fingerprint_tree(write(tmp_path / "b", {"w.py": swapped}), METHOD)
    assert containment_of(one, two) >= 0.7


def test_marks_hold_hashes_relative_paths_and_lines_never_text(tmp_path: Path) -> None:
    root = write(tmp_path / "r", {"pkg/lib.py": LIBRARY})
    result = fingerprint_tree(root, METHOD)
    assert result.files_used == 1 and result.fingerprint.marks
    for mark in result.fingerprint.marks:
        assert mark.path == "pkg/lib.py" and mark.line >= 1
        assert isinstance(mark.hash, int) and 0 <= mark.hash < 2**48
    dumped = repr(result) + repr(result.fingerprint.to_json())
    assert "books" not in dumped and "ValueError" not in dumped
    assert str(tmp_path) not in dumped
    assert Fingerprint.from_json(result.fingerprint.to_json()) == result.fingerprint


def test_the_same_files_in_any_folder_give_the_same_fingerprint(tmp_path: Path) -> None:
    files = {"a.py": LIBRARY, "sub/b.py": WEATHER, "c.css": ".a { color: red; }\n"}
    one = fingerprint_tree(write(tmp_path / "x", files), METHOD)
    two = fingerprint_tree(
        write(tmp_path / "deep" / "y", dict(reversed(files.items()))), METHOD
    )
    assert one == two


def test_the_method_version_names_the_tokenizer_as_well_as_k_and_window() -> None:
    assert code_method_version(METHOD) == f"{METHOD.version}-{cf.TOKENIZER}"
    assert code_method_version(METHOD) != code_method_version(Method(k=6, window=4))


# --- which files are read -------------------------------------------------------------------------


def test_git_vendored_generated_and_lock_files_are_skipped(tmp_path: Path) -> None:
    root = write(
        tmp_path / "r",
        {
            "main.py": LIBRARY,
            ".git/config": "[core]\n",
            "node_modules/x/index.js": "var a = 1;\n",
            "vendor/lib.py": WEATHER,
            "dist/app.js": "var b = 2;\n",
            "__pycache__/m.txt": "cache\n",
            "package-lock.json": '{"a": 1}\n',
            "yarn.lock": "a@1:\n",
            "poetry.lock": "[[package]]\n",
        },
    )
    result = fingerprint_tree(root, METHOD)
    assert {mark.path for mark in result.fingerprint.marks} == {"main.py"}
    assert result.files_used == 1
    assert result.skipped == {"excluded_folder": 5, "lock_file": 3}


def test_binary_and_non_utf8_files_are_skipped(tmp_path: Path) -> None:
    root = write(tmp_path / "r", {"main.py": LIBRARY})
    (root / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00")
    (root / "latin.txt").write_bytes("caf\xe9 au lait\n".encode("latin-1") * 20)
    result = fingerprint_tree(root, METHOD)
    assert result.files_used == 1 and result.skipped == {"binary": 1, "not_utf8": 1}


def test_a_file_over_the_size_cap_is_skipped_and_counted(tmp_path: Path) -> None:
    root = write(tmp_path / "r", {"main.py": LIBRARY, "big.txt": "word " * 1000})
    result = fingerprint_tree(root, METHOD, max_file_bytes=len(LIBRARY) + 10)
    assert result.files_used == 1 and result.skipped == {"too_large": 1}


def test_a_starter_file_is_left_out_by_the_hash_of_its_bytes(tmp_path: Path) -> None:
    root = write(tmp_path / "r", {"main.py": LIBRARY, "starter.py": WEATHER})
    digest = hashlib.sha256(WEATHER.encode("utf-8")).hexdigest()
    result = fingerprint_tree(root, METHOD, starter_hashes=frozenset({digest}))
    assert {m.path for m in result.fingerprint.marks} == {"main.py"}
    assert result.skipped == {"starter": 1}


def test_a_starter_hash_does_not_match_a_file_that_differs_by_one_byte(
    tmp_path: Path,
) -> None:
    root = write(tmp_path / "r", {"main.py": LIBRARY + " "})
    digest = hashlib.sha256(LIBRARY.encode("utf-8")).hexdigest()
    result = fingerprint_tree(root, METHOD, starter_hashes=frozenset({digest}))
    assert result.files_used == 1 and result.skipped == {}


def test_a_link_is_never_followed(tmp_path: Path) -> None:
    outside = write(tmp_path / "outside", {"secret.py": WEATHER})
    root = write(tmp_path / "r", {"main.py": LIBRARY})
    try:
        os.symlink(outside / "secret.py", root / "link.py")
        os.symlink(outside, root / "linked_dir", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("this machine does not allow symbolic links")
    result = fingerprint_tree(root, METHOD)
    assert {m.path for m in result.fingerprint.marks} == {"main.py"}
    assert result.skipped == {"link": 2}


def test_no_usable_file_is_refused_not_an_empty_fingerprint(tmp_path: Path) -> None:
    root = write(tmp_path / "r", {".git/config": "x\n", "package-lock.json": "{}\n"})
    with pytest.raises(FingerprintError) as raised:
        fingerprint_tree(root, METHOD)
    assert raised.value.code == "no_files"
    with pytest.raises(FingerprintError) as missing:
        fingerprint_tree(tmp_path / "nowhere", METHOD)
    assert missing.value.code == "not_a_folder"


def test_too_many_files_or_too_many_bytes_is_refused(tmp_path: Path) -> None:
    root = write(tmp_path / "r", {f"f{i}.py": LIBRARY for i in range(5)})
    with pytest.raises(FingerprintError) as many:
        fingerprint_tree(root, METHOD, max_files=3)
    assert many.value.code == "too_many_files"
    with pytest.raises(FingerprintError) as large:
        fingerprint_tree(root, METHOD, max_total_bytes=len(LIBRARY) * 2)
    assert large.value.code == "repository_too_large"


def test_a_repository_of_one_tiny_file_has_no_marks_and_is_refused(
    tmp_path: Path,
) -> None:
    with pytest.raises(FingerprintError) as raised:
        fingerprint_tree(write(tmp_path / "r", {"a.py": "x = 1\n"}), METHOD)
    assert raised.value.code == "no_files"


# --- the file stays usable inside the sandbox image ---------------------------------------------


def test_the_module_imports_only_the_standard_library_and_the_fingerprint_file() -> (
    None
):
    source = Path(cf.__file__).read_text(encoding="utf-8")
    allowed = {"grading.similarity.fingerprint", "fingerprint"}
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name.split(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                assert node.module in allowed
                continue
            module = node.module or ""
            if module in allowed:
                continue
            names = [module.split(".")[0]]
        else:
            continue
        assert all(
            name in __import__("sys").stdlib_module_names for name in names
        ), names
