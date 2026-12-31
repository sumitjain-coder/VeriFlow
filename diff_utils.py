"""
DIFF POSITION MAPPING
-----------------------
GitHub's inline review comments don't use normal file line numbers.
They use "position": the line's offset within that file's diff
patch, counted in a specific way. This file's only job is
converting "line 42 in auth.py" into "position 7 in the diff" so
GitHub knows exactly where to attach a comment.

How the counting works, in plain terms:
  - We walk through the patch text line by line.
  - The line just below the FIRST "@@" header is position 1. Every
    line after that counts, including later "@@" headers.
  - Only "added" lines (starting with "+") and "context" lines
    (unchanged lines shown for reference, starting with a space)
    correspond to a real line number in the NEW version of the file.
  - "Removed" lines (starting with "-") still increase position,
    but don't correspond to any line in the new file, so we skip
    mapping them.
"""

import re

HUNK_HEADER_PATTERN = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def build_line_to_position_map(patch_text):
    """
    Given one file's patch text, returns a dict like:
        { 14: 7, 15: 8, 16: 9, ... }
    mapping "line number in the new file" -> "position in the diff".

    If a line number the AI mentioned isn't in this map, it means
    that line wasn't actually touched by this diff (or the AI
    guessed slightly wrong) — callers should handle that gracefully.
    """
    line_to_position = {}
    position = None  # stays None until the first hunk header
    current_new_line = None

    for line in patch_text.split("\n"):
        # GitHub counts from the line BELOW the first "@@" (that line is
        # position 1). Later "@@" headers do count as positions.
        position = 0 if position is None else position + 1

        hunk_match = HUNK_HEADER_PATTERN.match(line)
        if hunk_match:
            # The number after "+" is where the NEW file starts for this
            # hunk. Subtract 1 because we increment before using it.
            current_new_line = int(hunk_match.group(1)) - 1
            continue

        if current_new_line is None:
            position = None  # preamble before the first hunk
            continue

        # Only added ("+") and context (" ") lines exist in the new file.
        # Removed lines, "\\ No newline at end of file" and the empty
        # string after a trailing newline do not.
        if not line.startswith(("+", " ")):
            continue

        current_new_line += 1
        line_to_position[current_new_line] = position

    return line_to_position