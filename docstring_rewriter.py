"""Doc-string rewriter using libcst."""

import re
import textwrap
from pathlib import Path
from typing import Union

import libcst as cst


def rewrite_code_blocks(doc: str) -> str:
    """Rewrite Sphinx code-block directives to fenced code blocks.

    Transforms:
        .. code-block:: python ```
    to:
        ```python

    Args:
        doc: The docstring content to transform

    Returns:
        The transformed docstring with fenced code blocks
    """
    lines = doc.splitlines()
    out = []
    i = 0
    n = len(lines)

    # Regex to detect the start of a Sphinx code block
    pattern = re.compile(r'^(\s*)\.\.\s+code-block::\s+python\s*$')

    while i < n:
        line = lines[i]
        match = pattern.match(line)
        if not match:
            out.append(line)
            i += 1
            continue

        # Found a code-block start
        block_indent = match.group(1)
        i += 1

        # Skip any blank lines immediately after the directive (common in Sphinx)
        while i < n and lines[i].strip() == "":
            i += 1

        # Determine expected code indent (should be block_indent + 4 spaces typically)
        if i < n:
            first_code_line = lines[i]
            if first_code_line.strip():
                code_indent_len = len(first_code_line) - len(first_code_line.lstrip())
            else:
                code_indent_len = len(block_indent) + 4
        else:
            code_indent_len = len(block_indent) + 4

        # Gather all indented lines that belong to this block
        code_lines = []
        while i < n:
            candidate = lines[i]
            # A code line must be at least as indented as the first code line
            if candidate.strip() == "":
                code_lines.append("")  # keep blank lines
                i += 1
                continue
            candidate_indent = len(candidate) - len(candidate.lstrip())
            if candidate_indent >= code_indent_len:
                code_lines.append(candidate)
                i += 1
            else:
                # indentation dropped → block ends
                break

        # Dedent the collected code to remove the common leading whitespace
        dedented_text = textwrap.dedent("\n".join(code_lines))
        dedented = dedented_text.splitlines()

        # Write the fenced block with proper indentation
        out.append(f"{block_indent}```python")
        for line in dedented:
            if line:
                out.append(f"{block_indent}{line}")
            else:
                out.append("")
        out.append(f"{block_indent}```")

    return "\n".join(out)


def parse_docstring(docstring: str) -> str:
    """Parse and transform a doc-string.

    Converts Sphinx code-block directives to fenced code blocks.

    Args:
        docstring: The original doc-string to transform

    Returns:
        The transformed doc-string
    """
    return rewrite_code_blocks(docstring)


class DocstringRewriter(cst.CSTTransformer):
    """Transformer to rewrite doc-strings in Python code."""

    def _update_docstring(self, node: Union[cst.FunctionDef, cst.ClassDef]) -> Union[cst.FunctionDef, cst.ClassDef]:
        """Update the doc-string of a function or class node."""
        # Get the body of the function/class
        if not node.body.body:
            return node

        first_statement = node.body.body[0]

        # Check if first statement is a docstring
        if not isinstance(first_statement, cst.SimpleStatementLine):
            return node

        if not first_statement.body:
            return node

        expr = first_statement.body[0]
        if not isinstance(expr, cst.Expr):
            return node

        if not isinstance(expr.value, (cst.SimpleString, cst.ConcatenatedString)):
            return node

        # Extract the docstring content
        old_docstring_node = expr.value

        if isinstance(old_docstring_node, cst.SimpleString):
            # Extract the string value
            quote_char = old_docstring_node.quote
            raw_value = old_docstring_node.value

            # Parse quote type (""", ''', ", ')
            if raw_value.startswith('"""') or raw_value.startswith("'''"):
                quote_type = raw_value[:3]
                docstring_content = raw_value[3:-3]
            elif raw_value.startswith('"') or raw_value.startswith("'"):
                quote_type = raw_value[0]
                docstring_content = raw_value[1:-1]
            else:
                return node

            # Transform the docstring
            new_content = parse_docstring(docstring_content)

            # If unchanged, return original node
            if new_content == docstring_content:
                return node

            # Create new docstring node
            new_value = f'{quote_type}{new_content}{quote_type}'
            new_docstring_node = old_docstring_node.with_changes(value=new_value)

            # Update the expression
            new_expr = expr.with_changes(value=new_docstring_node)
            new_statement = first_statement.with_changes(body=[new_expr])

            # Update the body
            new_body_statements = [new_statement] + list(node.body.body[1:])
            new_body = node.body.with_changes(body=new_body_statements)

            return node.with_changes(body=new_body)

        return node

    def leave_FunctionDef(
        self, original_node: cst.FunctionDef, updated_node: cst.FunctionDef
    ) -> cst.FunctionDef:
        """Process function definitions."""
        return self._update_docstring(updated_node)

    def leave_ClassDef(
        self, original_node: cst.ClassDef, updated_node: cst.ClassDef
    ) -> cst.ClassDef:
        """Process class definitions."""
        return self._update_docstring(updated_node)


def rewrite_file(file_path: Path) -> bool:
    """Rewrite doc-strings in a single Python file.

    Args:
        file_path: Path to the Python file to process

    Returns:
        True if the file was modified, False otherwise
    """
    source_code = file_path.read_text(encoding="utf-8")

    try:
        module = cst.parse_module(source_code)
    except cst.ParserSyntaxError as e:
        print(f"Error parsing {file_path}: {e}")
        return False

    # Transform the module
    transformer = DocstringRewriter()
    new_module = module.visit(transformer)

    # Check if anything changed
    new_code = new_module.code
    if new_code != source_code:
        file_path.write_text(new_code, encoding="utf-8")
        return True

    return False


def rewrite_docstrings(path: Path, dry_run: bool = False) -> None:
    """Walk through a directory and rewrite doc-strings in all Python files.

    Args:
        path: Directory or file path to process
        dry_run: If True, only report what would be changed without modifying files
    """
    if path.is_file():
        if path.suffix == ".py":
            files = [path]
        else:
            print(f"Skipping non-Python file: {path}")
            return
    else:
        files = list(path.rglob("*.py"))

    if not files:
        print(f"No Python files found in {path}")
        return

    print(f"Processing {len(files)} Python file(s)...")

    modified_count = 0
    for file_path in files:
        if dry_run:
            # For dry run, just parse and check
            source_code = file_path.read_text(encoding="utf-8")
            try:
                module = cst.parse_module(source_code)
                transformer = DocstringRewriter()
                new_module = module.visit(transformer)
                if new_module.code != source_code:
                    print(f"Would modify: {file_path}")
                    modified_count += 1
            except cst.ParserSyntaxError as e:
                print(f"Error parsing {file_path}: {e}")
        else:
            if rewrite_file(file_path):
                print(f"Modified: {file_path}")
                modified_count += 1

    if dry_run:
        print(f"\nDry run: {modified_count} file(s) would be modified")
    else:
        print(f"\nModified {modified_count} file(s)")
