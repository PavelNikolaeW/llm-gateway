"""Unit tests for graph_prompt_builder module."""

import json

import pytest

from src.domain.graph_prompt_builder import (
    BLOCK_TYPES,
    CONNECTION_TYPES,
    GRAPH_SYSTEM_PROMPT,
    augment_system_prompt,
    augment_user_message,
    build_graph_context_message,
    build_patch_request_instruction,
    extract_patch_from_response,
    get_graph_system_prompt,
)


# Sample graph context for tests
SAMPLE_GRAPH_CONTEXT = {
    "v": 2,
    "root": 1,
    "n": [
        [1, 0, "group", "Root", "Root block"],
        [2, 1, "task", "Task 1", "First task"],
        [3, 1, "task", "Task 2", "Second task"],
    ],
    "o": [[1, [2, 3]]],
    "e": [[2, 3, "dependency"]],
}


class TestBuildGraphContextMessage:
    """Tests for build_graph_context_message function."""

    def test_with_valid_context(self):
        """Should return formatted context string."""
        result = build_graph_context_message(SAMPLE_GRAPH_CONTEXT)

        assert result is not None
        assert "**Current Graph Context:**" in result
        assert "```json" in result
        assert '"v":2' in result  # compact JSON
        assert '"root":1' in result

    def test_with_none(self):
        """Should return None for None input."""
        result = build_graph_context_message(None)
        assert result is None

    def test_with_empty_dict(self):
        """Should return None for empty dict (no version)."""
        result = build_graph_context_message({})
        assert result is None

    def test_with_wrong_version(self):
        """Should return None for wrong version."""
        context = {"v": 1, "root": 1, "n": []}
        result = build_graph_context_message(context)
        assert result is None

    def test_with_missing_version(self):
        """Should return None when version is missing."""
        context = {"root": 1, "n": []}
        result = build_graph_context_message(context)
        assert result is None

    def test_compact_json_format(self):
        """Should use compact JSON (no extra spaces)."""
        result = build_graph_context_message(SAMPLE_GRAPH_CONTEXT)

        # Compact JSON doesn't have spaces after colons/commas
        assert ": " not in result.split("```json")[1].split("```")[0]


class TestBuildPatchRequestInstruction:
    """Tests for build_patch_request_instruction function."""

    def test_returns_instruction_string(self):
        """Should return instruction string."""
        result = build_patch_request_instruction()

        assert isinstance(result, str)
        assert "Important" in result
        assert "graph modifications" in result
        assert "JSON patch" in result


class TestExtractPatchFromResponse:
    """Tests for extract_patch_from_response function."""

    def test_extract_from_markdown_block(self):
        """Should extract patch from markdown JSON block."""
        content = '''Here's the patch:

```json
{
  "v": 2,
  "create": [{"id": 4, "parent": 1, "type": "task", "title": "New"}]
}
```

That's all!'''

        result = extract_patch_from_response(content)

        assert result is not None
        assert result["v"] == 2
        assert len(result["create"]) == 1
        assert result["create"][0]["title"] == "New"

    def test_extract_from_plain_json(self):
        """Should extract patch from plain JSON (no markdown).

        Note: Fallback plain JSON extraction works best when JSON is
        on its own line. Complex nested structures should use markdown blocks.
        """
        # Simple patch without nested arrays works with fallback
        content = '''Here's the patch:
{"v": 2, "link_del": [[1, 2]]}
That's the change.'''

        result = extract_patch_from_response(content)

        assert result is not None
        assert result["v"] == 2
        assert result["link_del"] == [[1, 2]]

    def test_extract_with_move_operation(self):
        """Should extract patch with move operation."""
        content = '```json\n{"v": 2, "move": [{"id": 2, "parent": 3, "pos": 0}]}\n```'

        result = extract_patch_from_response(content)

        assert result is not None
        assert result["move"][0]["id"] == 2

    def test_extract_with_link_operations(self):
        """Should extract patch with link_add and link_del."""
        content = '''```json
{
  "v": 2,
  "link_add": [[1, 2, "dependency"]],
  "link_del": [[3, 4]]
}
```'''

        result = extract_patch_from_response(content)

        assert result is not None
        assert result["link_add"] == [[1, 2, "dependency"]]
        assert result["link_del"] == [[3, 4]]

    def test_returns_none_for_empty_content(self):
        """Should return None for empty string."""
        assert extract_patch_from_response("") is None

    def test_returns_none_for_none(self):
        """Should return None for None input."""
        assert extract_patch_from_response(None) is None

    def test_returns_none_for_no_patch(self):
        """Should return None when no patch in content."""
        content = "Here's some text without any JSON patch."
        assert extract_patch_from_response(content) is None

    def test_returns_none_for_wrong_version(self):
        """Should return None for patch with wrong version."""
        content = '```json\n{"v": 1, "create": []}\n```'
        assert extract_patch_from_response(content) is None

    def test_returns_none_for_no_operations(self):
        """Should return None when no operations in patch."""
        content = '```json\n{"v": 2}\n```'
        assert extract_patch_from_response(content) is None

    def test_returns_none_for_invalid_json(self):
        """Should return None for invalid JSON."""
        content = '```json\n{"v": 2, "create": [invalid]}\n```'
        assert extract_patch_from_response(content) is None

    def test_extracts_first_valid_patch(self):
        """Should extract first valid patch when multiple present."""
        content = '''First block:
```json
{"v": 2, "create": [{"id": 1, "parent": 0, "type": "task", "title": "First"}]}
```

Second block:
```json
{"v": 2, "edit": [{"id": 2, "title": "Second"}]}
```'''

        result = extract_patch_from_response(content)

        assert result is not None
        assert "create" in result  # First patch

    def test_handles_json_block_without_language_tag(self):
        """Should extract from code block without json tag."""
        content = '''```
{"v": 2, "create": [{"id": 5, "parent": 1, "type": "doc", "title": "Doc"}]}
```'''

        result = extract_patch_from_response(content)

        assert result is not None
        assert result["create"][0]["type"] == "doc"

    def test_ignores_graph_context_json(self):
        """Should not extract graph context (v:2 but no operations)."""
        # Graph context has v:2 but no patch operations
        context = json.dumps(SAMPLE_GRAPH_CONTEXT)
        content = f"Here's the context:\n```json\n{context}\n```"

        result = extract_patch_from_response(content)

        # Should return None because context has no operations
        assert result is None


class TestGetGraphSystemPrompt:
    """Tests for get_graph_system_prompt function."""

    def test_returns_system_prompt(self):
        """Should return the graph system prompt."""
        result = get_graph_system_prompt()

        assert result == GRAPH_SYSTEM_PROMPT
        assert isinstance(result, str)

    def test_contains_block_types(self):
        """Should contain all block types."""
        result = get_graph_system_prompt()

        for block_type in BLOCK_TYPES:
            assert f"`{block_type}`" in result

    def test_contains_connection_types(self):
        """Should contain all connection types."""
        result = get_graph_system_prompt()

        for conn_type in CONNECTION_TYPES:
            assert f"`{conn_type}`" in result

    def test_contains_format_documentation(self):
        """Should contain format documentation."""
        result = get_graph_system_prompt()

        assert "Graph Context Format" in result
        assert "Graph Patch Format" in result
        assert "Snapshot v2" in result


class TestAugmentSystemPrompt:
    """Tests for augment_system_prompt function."""

    def test_with_base_prompt(self):
        """Should include base prompt and graph instructions."""
        base = "You are a helpful assistant."
        result = augment_system_prompt(base)

        assert base in result
        assert GRAPH_SYSTEM_PROMPT in result

    def test_without_base_prompt(self):
        """Should work with None base prompt."""
        result = augment_system_prompt(None)

        assert GRAPH_SYSTEM_PROMPT in result
        assert result.startswith(GRAPH_SYSTEM_PROMPT)

    def test_with_empty_base_prompt(self):
        """Should work with empty base prompt."""
        result = augment_system_prompt("")

        assert GRAPH_SYSTEM_PROMPT in result

    def test_with_request_graph_patch(self):
        """Should include patch instruction when requested."""
        result = augment_system_prompt("Base prompt", request_graph_patch=True)

        assert "Base prompt" in result
        assert GRAPH_SYSTEM_PROMPT in result
        assert "graph modifications" in result

    def test_without_request_graph_patch(self):
        """Should not include patch instruction when not requested."""
        result = augment_system_prompt("Base", request_graph_patch=False)

        assert "graph modifications" not in result

    def test_parts_separated_by_newlines(self):
        """Should separate parts with double newlines."""
        base = "Base prompt"
        result = augment_system_prompt(base, request_graph_patch=True)

        # Parts should be joined with \n\n
        assert f"{base}\n\n" in result


class TestAugmentUserMessage:
    """Tests for augment_user_message function."""

    def test_with_graph_context(self):
        """Should append graph context to message."""
        message = "Create a new task"
        result = augment_user_message(message, SAMPLE_GRAPH_CONTEXT)

        assert result.startswith(message)
        assert "**Current Graph Context:**" in result
        assert '"v":2' in result

    def test_without_graph_context(self):
        """Should return original message when no context."""
        message = "Hello"
        result = augment_user_message(message, None)

        assert result == message

    def test_with_empty_context(self):
        """Should return original message for empty context."""
        message = "Test"
        result = augment_user_message(message, {})

        assert result == message

    def test_with_invalid_context(self):
        """Should return original message for invalid context."""
        message = "Test"
        result = augment_user_message(message, {"v": 1})  # Wrong version

        assert result == message

    def test_preserves_original_message(self):
        """Should preserve original message content."""
        message = "Add a block with **markdown** and `code`"
        result = augment_user_message(message, SAMPLE_GRAPH_CONTEXT)

        assert message in result


class TestConstants:
    """Tests for module constants."""

    def test_block_types_not_empty(self):
        """BLOCK_TYPES should have entries."""
        assert len(BLOCK_TYPES) > 0
        assert "task" in BLOCK_TYPES
        assert "group" in BLOCK_TYPES

    def test_connection_types_not_empty(self):
        """CONNECTION_TYPES should have entries."""
        assert len(CONNECTION_TYPES) > 0
        assert "default" in CONNECTION_TYPES
        assert "dependency" in CONNECTION_TYPES

    def test_block_types_are_lowercase(self):
        """All block types should be lowercase."""
        for bt in BLOCK_TYPES:
            assert bt == bt.lower()

    def test_connection_types_are_lowercase(self):
        """All connection types should be lowercase."""
        for ct in CONNECTION_TYPES:
            assert ct == ct.lower()
