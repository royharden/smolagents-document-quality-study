"""Contract expectations use synthetic literals only."""
import pytest
from smolagents.tools import Tool

from document_quality import DocumentQualityTool


@pytest.mark.parametrize("dictionary", [False, True])
@pytest.mark.parametrize(("text", "expected"), [
    ("", '{"character_count":0,"nonempty_lines":0,"status":"empty"}'),
    ("a\n\nb", '{"character_count":4,"nonempty_lines":2,"status":"ok"}'),
    ("é", '{"character_count":1,"nonempty_lines":1,"status":"ok"}'),
    ("😀", '{"character_count":1,"nonempty_lines":1,"status":"ok"}'),
    ("e\u0301", '{"character_count":2,"nonempty_lines":1,"status":"ok"}'),
    (" \t\n", '{"character_count":3,"nonempty_lines":0,"status":"empty"}'),
    ("a\r\nb", '{"character_count":4,"nonempty_lines":2,"status":"ok"}'),
    (" \na\n\t\nb\n", '{"character_count":8,"nonempty_lines":2,"status":"ok"}'),
])
def test_exact_contract(text, expected, dictionary):
    tool = DocumentQualityTool()
    assert isinstance(tool, Tool)
    assert tool.is_initialized is False
    result = tool({"text": text}) if dictionary else tool(text=text)
    assert result == expected
    assert tool.is_initialized is True
    assert [tool(text=text).encode("utf-8") for _ in range(3)] == [expected.encode("utf-8")] * 3


@pytest.mark.parametrize("dictionary", [False, True])
def test_boundary_and_oversize_without_output(dictionary, capsys):
    tool = DocumentQualityTool()
    assert tool(text="é" * 4096) == '{"character_count":4096,"nonempty_lines":1,"status":"ok"}'
    with pytest.raises(ValueError, match="4096"):
        tool({"text": "é" * 4097}) if dictionary else tool(text="é" * 4097)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("text", [None, 1, False, b"a", [], {}])
def test_nonstring_rejected_without_output(text, capsys):
    with pytest.raises(TypeError, match="string"):
        DocumentQualityTool()(text=text)
    assert capsys.readouterr() == ("", "")
