#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
A checker of `checkers`. This checker refuses a fragment or a string literal that writes a sentence twice.
`a-sentence-is-written-once-per-fragment` is the rule.

A writer edits a copy of a sentence and misses the other copy. The copy left behind goes quietly false. A sentence that
`gate.A_MARK` matches declares an exception, and this checker skips it. The checker also skips a sentence of fewer than
`_FEWEST_WORDS` words. A list number such as `1.` is one, and a lone code span is another.
`collect_fragments.is_about_the_tree` turns `CHANGELOG.md` down. The checker reads no file that function turns down.

`.claude/settings.json` sets the `PYTHONPATH` that puts `generator` on the path.
"""

import collections

import collect_fragments
import gate
import prose_rules

# The fewest words a sentence holds for this checker to count it. A shorter sentence repeats in parallel steps, such as
# the instruction `Report it.`.
_FEWEST_WORDS = 3


def refusal_for(prose: str, path: str) -> str | None:
    """
    The refusal the rule gives for `prose` at `path`, or None where no sentence repeats.

    Public. `checkers.refusals_for_edit` runs this over a fragment the edit touches. It runs this over a string literal
    of the edit too.
    """
    if not collect_fragments.is_about_the_tree(path):
        return None
    said = [
        sentence
        for sentence in prose_rules.sentences(prose)
        if len(sentence.split()) >= _FEWEST_WORDS and not gate.A_MARK.search(sentence)
    ]
    repeated = [sentence for sentence, count in collections.Counter(said).items() if count > 1]
    if not repeated:
        return None
    return (
        f"The prose this edit leaves in {path} repeats a sentence:\n\n"
        + "\n".join(f"  {sentence}" for sentence in repeated)
        + "\n\nDelete a copy. Where both places want the detail, the first says it and the second cites the first."
        "\n\nRule: a-sentence-is-written-once-per-fragment."
    )
