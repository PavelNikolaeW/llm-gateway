"""Graph Prompt Builder - builds prompts for LLM with graph context.

Provides system prompt instructions for LLM to understand and modify OmniMap graphs.
"""

import json
import re
from typing import Any

# Block types supported in OmniMap
BLOCK_TYPES = [
    "group",
    "entity",
    "concept",
    "doc",
    "process",
    "step",
    "decision",
    "system",
    "component",
    "interface",
    "data",
    "task",
    "issue",
    "risk",
    "metric",
    "goal",
]

# Connection types supported in OmniMap
CONNECTION_TYPES = [
    "default",
    "dashed",
    "dotted",
    "double",
    "thick",
    "thin",
    "curved",
    "straight",
    "elbow",
    "dependency",
    "inheritance",
    "composition",
    "aggregation",
    "orthogonal",
    "statemachine",
]


GRAPH_SYSTEM_PROMPT = """You are an AI assistant helping users work with OmniMap knowledge graphs.

## Graph Context Format (Snapshot v2)

When graph context is provided, it follows this format:
```json
{
  "v": 2,
  "root": <id>,
  "n": [[id, parent_id, type, title, text], ...],
  "o": [[id, [child_ids...]], ...],
  "e": [[source_id, target_id, connection_type], ...]
}
```

Where:
- `v`: Version (always 2)
- `root`: ID of the root block in this context
- `n`: Nodes - each node is [id, parent_id, type, title, text]
  - `id`: Integer ID (1, 2, 3, ...)
  - `parent_id`: Parent ID (0 = no parent in context)
  - `type`: Block type (see types below)
  - `title`: Block title
  - `text`: Block content (plain text, HTML stripped)
- `o`: Orders - child ordering for each parent: [parent_id, [child_ids]]
- `e`: Edges - connections: [source_id, target_id, connection_type]

## Block Types

""" + "\n".join(f"- `{t}`" for t in BLOCK_TYPES) + """

## Connection Types

""" + "\n".join(f"- `{t}`" for t in CONNECTION_TYPES) + """

## Graph Patch Format (v2)

When asked to modify the graph, respond with a JSON patch:
```json
{
  "v": 2,
  "create": [{"id": <new_id>, "parent": <parent_id>, "pos": <position|null>, "type": "<type>", "title": "<title>", "text": "<text>"}],
  "edit": [{"id": <id>, "title": "<new_title>", "text": "<new_text>", "type": "<new_type>"}],
  "move": [{"id": <id>, "parent": <new_parent_id>, "pos": <position>}],
  "link_add": [[<source_id>, <target_id>, "<connection_type>"]],
  "link_del": [[<source_id>, <target_id>]]
}
```

### Patch Rules

1. **Create IDs**: New block IDs must be consecutive starting from max_existing_id + 1
2. **References**: Created blocks can reference other created blocks as parents
3. **Position**: `pos` is 0-indexed position in parent's children (null = append)
4. **Edit**: Only include fields you want to change (title, text, type)
5. **Move**: Changes block's parent and/or position
6. **Links**: Connection type is optional (defaults to "default")

### Example Patch

If context has blocks 1-5, and you want to:
- Create a new "Task" block under block 2
- Edit block 3's title
- Add a dependency link from new block to block 4

```json
{
  "v": 2,
  "create": [{"id": 6, "parent": 2, "pos": null, "type": "task", "title": "New Task", "text": "Task description"}],
  "edit": [{"id": 3, "title": "Updated Title"}],
  "link_add": [[6, 4, "dependency"]]
}
```

## Guidelines

1. **Analyze First**: Always understand the graph structure before suggesting changes
2. **Explain Changes**: Describe what you're changing and why
3. **Minimal Patches**: Only include necessary operations
4. **Valid Types**: Use only the block/connection types listed above
5. **ID Consistency**: Use correct IDs from the context

When the user asks to modify the graph, always wrap your patch in a JSON code block with ```json markers.
"""


def build_graph_context_message(graph_context: dict[str, Any] | None) -> str | None:
    """Build a user message segment with graph context.

    Args:
        graph_context: Graph snapshot v2 or None

    Returns:
        Formatted context string or None
    """
    if not graph_context:
        return None

    # Validate version
    if graph_context.get("v") != 2:
        return None

    # Format as compact JSON for token efficiency
    context_json = json.dumps(graph_context, ensure_ascii=False, separators=(",", ":"))

    return f"\n\n---\n**Current Graph Context:**\n```json\n{context_json}\n```\n---\n"


def build_patch_request_instruction() -> str:
    """Build instruction for requesting a graph patch.

    Returns:
        Instruction string to append to system prompt
    """
    return """

**Important**: The user has requested graph modifications. After your explanation, provide a JSON patch in a ```json code block following the Graph Patch Format v2 described above. Include ONLY the patch JSON, no additional text inside the code block."""


def extract_patch_from_response(content: str) -> dict[str, Any] | None:
    """Extract graph patch from LLM response.

    Looks for JSON blocks with "v": 2 marker.

    Args:
        content: Full LLM response text

    Returns:
        Parsed patch dict or None
    """
    if not content:
        return None

    # Look for JSON code blocks with v: 2
    json_block_regex = r"```(?:json)?\s*(\{[\s\S]*?\"v\"\s*:\s*2[\s\S]*?\})\s*```"

    for match in re.finditer(json_block_regex, content):
        try:
            parsed = json.loads(match.group(1))
            # Validate it's a patch (v: 2 and at least one operation)
            if parsed.get("v") == 2 and any(
                parsed.get(op)
                for op in ["create", "edit", "move", "link_add", "link_del"]
            ):
                return parsed
        except json.JSONDecodeError:
            continue

    # Fallback: look for JSON without markdown blocks
    plain_json_regex = r"\{[\s\S]*?\"v\"\s*:\s*2[\s\S]*?\}"

    for match in re.finditer(plain_json_regex, content):
        try:
            parsed = json.loads(match.group(0))
            if parsed.get("v") == 2 and any(
                parsed.get(op)
                for op in ["create", "edit", "move", "link_add", "link_del"]
            ):
                return parsed
        except json.JSONDecodeError:
            continue

    return None


def get_graph_system_prompt() -> str:
    """Get the full graph system prompt.

    Returns:
        System prompt string with graph instructions
    """
    return GRAPH_SYSTEM_PROMPT


def augment_system_prompt(
    base_prompt: str | None, request_graph_patch: bool = False
) -> str:
    """Augment system prompt with graph instructions.

    Args:
        base_prompt: Original system prompt (can be None)
        request_graph_patch: Whether to include patch request instruction

    Returns:
        Augmented system prompt
    """
    parts = []

    # Add base prompt if exists
    if base_prompt:
        parts.append(base_prompt)

    # Add graph instructions
    parts.append(GRAPH_SYSTEM_PROMPT)

    # Add patch request instruction if needed
    if request_graph_patch:
        parts.append(build_patch_request_instruction())

    return "\n\n".join(parts)


def augment_user_message(content: str, graph_context: dict[str, Any] | None) -> str:
    """Augment user message with graph context.

    Args:
        content: Original user message
        graph_context: Graph snapshot v2 or None

    Returns:
        Augmented message with context
    """
    context_segment = build_graph_context_message(graph_context)

    if context_segment:
        return content + context_segment

    return content
