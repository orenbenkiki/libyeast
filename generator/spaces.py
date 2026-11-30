# SPDX-License-Identifier: MIT
"""
The space of states a parse can decide in, and the subsets of it a grammar's guards name.

A guard asks about a single axis of a small space. The character in front of the parse is an axis. Whether the character
behind the parse is an `ns-char` is a boolean axis. A further axis is a boolean. A boolean says whether the parse is at
a line start. The booleans hold the bookkeeping bits and the comparisons between the parse's quantities. A deciding
parse is at a single point of that space. `normalize._admits` answers the subset a guard lets through. A subset is a
`SubSpace`.

The axes named by `BOOKKEEPING_AXES` and `COMPARISON_AXES` are booleans. A `GuardAnswers` is an assignment to them. It
answers the questions a guard can ask. A `SubSpace` records the characters admitted under such an assignment. The axes
are finite. `SubSpace` takes the union, the intersection and the difference per assignment. `SubSpace.does_hold` decides
containment. The operations widen no answer and narrow none.

**A comparison of the parse's quantities is an axis. A quantity is not an axis.** The indentation and the column are
integers of no fixed range. A quantity is no coordinate here, and no guard reads a quantity. A guard asks how a pair of
quantities compare, or how the indentation compares against `0`. `COMPARISON_AXES` holds those questions.

Free booleans would admit states no parse can be in. An ordering is transitive. A column is not negative, and a line
start is column `0`. `ALL_GUARD_ANSWERS` holds the assignments those integers make. The module enumerates them once from
the quantities themselves. That enumeration does the arithmetic.

The characters are `chars.py`'s spans. The invalid byte is one of them, as the `(-1, -1)` interval. The end of the
stream is a value of the axis too. A way entered at the end of the stream is a way entered somewhere.

**There is a single `_Characters` per distinct answer, and a subspace holds a reference per assignment.** A grammar
admits the same few sets over and over. A table holds a distinct set once, and a lookup hands out a reference. Equal
sets are then the same object, and `is` decides equality. An operation on a pair of sets looks that pair up. The span
arithmetic runs once per distinct pair of sets. A union, an intersection or a difference of a pair of distinct subspaces
still steps through the assignments.
"""

import dataclasses
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import NamedTuple

import chars

ALL_CHARACTERS = ((-1, chars.MAX_CODEPOINT),)  # The invalid byte and the codepoints. Together they are the characters.


@dataclasses.dataclass(frozen=True, order=True)
class GuardAnswers:
    """
    A guard gets these booleans as answers at a point of the parse.

    `BOOKKEEPING_AXES` say where the parse is and what it just did. `COMPARISON_AXES` say how the parse's quantities
    compare.

    The parse tracks the indentation `n` and the column. It also tracks `consumed_length` and the floor `floor`.
    `COMPARISON_READS` names those quantities. A guard compares a pair of quantities, or compares `n` against `0`.
    `comparisons` settles the comparisons below.
    """

    is_at_line_start: bool
    is_after_ns_char: bool
    did_match_full_span: bool
    did_consume_since_open: bool
    is_indented: bool  # `0 < n`.
    is_not_too_indented: bool  # `column <= n`.
    is_consumed_length_past_the_indent: bool  # `n < consumed_length`.
    is_consumed_length_under_the_indent: bool  # `consumed_length < n`.
    is_column_at_least_the_floor: bool  # `floor <= column`.
    is_indent_at_least_the_floor: bool  # `floor <= n`.


class _Quantities(NamedTuple):
    """
    The parse's quantities. A caller names the quantities by slot rather than by position, in the order `comparisons`
    takes them.

    The enumeration here covers the same quantities that `comparisons` reads, and the same quantities that an action
    write in `normalize` produces. A caller names its slot. The name says which quantity is which, rather than the order
    the writer put them in.
    """

    n: int
    column: int
    consumed_length: int
    floor: int


# The depth to which the enumeration below extends the quantities. The ranks here tell the quantities apart.
# `check_spaces` enumerates wider and holds what it finds to the depth here.
_RANKS = 8


def _quantified(is_at_line_start: bool) -> tuple[_Quantities, ...]:
    """
    The parse's quantities take the form of `(n, column, consumed_length, floor)` tuples, whether or not a line start
    applies.

    These tuples state the bounds that `_every_ordering` names, as the tuples themselves rather than as a comparison. A
    caller can then work out a take's effect as an arithmetic on the quantities, and read the result back as
    comparisons.
    """
    columns = (0,) if is_at_line_start else range(1, _RANKS)
    return tuple(
        _Quantities(n, column, consumed_length, floor)
        for n in range(-1, _RANKS)
        for column in columns
        for consumed_length in range(0, column + 1)
        for floor in range(0, _RANKS)
    )


# The quantity names, in the order `_Quantities` declares its slots. `COMPARISON_READS` gives the quantities a
# comparison axis reads.
#
# A reader holding a parse rather than a `GuardAnswers` looks up the quantities an axis reads. A reader lacking a value
# for such a quantity cannot answer the axis. That reader says so rather than guessing.
#
# The quantities sit beside the comparisons. A comparison and its quantities state a single fact.
QUANTITIES = _Quantities._fields
# The quantities a comparison reads, in the order `COMPARISON_AXES` names them.
COMPARISON_READS = (
    ("n",),
    ("column", "n"),
    ("n", "consumed_length"),
    ("consumed_length", "n"),
    ("floor", "column"),
    ("floor", "n"),
)


def comparisons(quantities: Sequence[int]) -> tuple[bool, ...]:
    """
    The comparison axes `(n, column, consumed_length, floor)` settles, in the order `GuardAnswers` holds them.

    A reader of the grammar or of a parse gets them from here. A parse and the enumeration read the same axes. A
    comparison written again beside a caller is a second thing to keep in step.

    `check_spaces._check_guard_answers` does write them again, and says why. That module is an oracle. An oracle
    computing what it checks would check nothing.
    """
    named = _Quantities(*quantities)
    return (
        0 < named.n,
        named.column <= named.n,
        named.n < named.consumed_length,
        named.consumed_length < named.n,
        named.floor <= named.column,
        named.floor <= named.n,
    )


def _every_ordering(is_at_line_start: bool) -> list[tuple[bool, ...]]:
    """
    The ways the parse's quantities can compare against one another, as the tuples `comparisons` answers.

    This works the orderings out from the quantities rather than declaring them. The answers are then consistent by
    construction. An ordering is transitive, and no set of integers the facts below allow makes a tuple that is not
    here.

    The facts below bound the orderings. They hold true of a parse rather than of the grammar's current shape.

    - **A column is where the parse is in its line, and a line start is column `0`.** Anywhere else the column is at
      least `1`. `_all_guard_answers` names the exception. A take keeps
      both facts. `interpreter.Emitter.try_consume` moves the column. A break goes to column `0` and a line start. Any
      other character takes a column and leaves the line start behind. A byte-order mark the grammar asks for moves
      neither column nor line start.
    - **The indentation does not fall below `-1`.** `l-bare-document` enters the root at `-1` and has pushed nothing
      there. The grammar does compute lower. Under `block-out`, `seq-spaces` puts a block sequence at `n - 1`.
      `interpreter._indent` clamps the value it hands back at `-1`. A parse then reaches no state outside these
      orderings.
    - **What a consume took and the floor are lengths.** Neither is negative.
    - **A consume falls within the line the parse is on.** The consumed length is at most the column. A site reading the
      consumed length reads it right after a run that takes no break and no byte-order mark, as
      `check_spaces._check_grammar` checks. A break would reset the column under the consume. A byte-order mark takes no
      column of its own.
    """
    return sorted({comparisons(quantities) for quantities in _quantified(is_at_line_start)})


def _all_guard_answers() -> tuple[GuardAnswers, ...]:
    """
    The answers a parse can get. An answer pairs an ordering above with a way the bookkeeping axes can go.

    A pair of the bookkeeping axes do not vary freely. Both record a fact about the parse's last step.

    - **Nothing an `ns-char` names comes behind a line start.** A break, a byte-order mark, or the input's start comes
      behind a line start. `Emitter` opens the input at a line start. `nb-char` leaves out a break and a byte-order
      mark. `ns-char` is `nb-char` without `s-white`.
    - **A run that took its whole limit leaves the parse mid-line.** A limited run takes no break, as
      `check_spaces._check_grammar` checks. A consume, `try_consume`, takes a single character. A parse that took such a
      run therefore ends past the run, on the line the run started.
    - **The end of the input is not a line start.** A break that ends the input leaves the parse at column `0` and off a
      line start. `interpreter.Emitter.is_at_line_start` answers false there. Such a parse gets answers that no parse
      away from the end gets. Those answers come last.
    """
    away_from_the_end = (
        GuardAnswers(is_at_line_start, is_after_ns_char, did_match_full_span, did_consume_since_open, *compared)
        for is_at_line_start in (False, True)
        for is_after_ns_char in ((False,) if is_at_line_start else (False, True))
        for did_match_full_span in ((False,) if is_at_line_start else (False, True))
        for did_consume_since_open in (False, True)
        for compared in _every_ordering(is_at_line_start)
    )
    at_the_end = (
        GuardAnswers(False, False, False, did_consume_since_open, *compared)
        for did_consume_since_open in (False, True)
        for compared in _every_ordering(True)
    )
    return tuple(dict.fromkeys((*away_from_the_end, *at_the_end)))


ALL_GUARD_ANSWERS = _all_guard_answers()

# `AXES` names the axes of `GuardAnswers` in declaration order. A caller building a `GuardAnswers` from a mapping reads
# the axes here.
AXES = tuple(field.name for field in dataclasses.fields(GuardAnswers))

# The kinds of axis. A bookkeeping axis is a bit the parse holds. That bit says where the parse is and what it has just
# done. A comparison axis says how a pair of the parse's quantities compare, or how the indentation compares against
# `0`.
#
# This names both groups rather than taking a group as the axes the other leaves. An axis added to `GuardAnswers` and
# put in neither group draws a refusal here. A group taken as a leftover would swallow that axis silently.
BOOKKEEPING_AXES = ("is_at_line_start", "is_after_ns_char", "did_match_full_span", "did_consume_since_open")
# The axes a comparison decides. `COMPARISON_READS` gives the quantities an axis reads.
COMPARISON_AXES = (
    "is_indented",
    "is_not_too_indented",
    "is_consumed_length_past_the_indent",
    "is_consumed_length_under_the_indent",
    "is_column_at_least_the_floor",
    "is_indent_at_least_the_floor",
)
if set(BOOKKEEPING_AXES) | set(COMPARISON_AXES) != set(AXES):
    raise ValueError("an axis of `GuardAnswers` is in neither group, or a name here is no axis of a `GuardAnswers`")
if len(COMPARISON_READS) != len(COMPARISON_AXES) or any(
    name not in QUANTITIES for reads in COMPARISON_READS for name in reads
):
    raise ValueError("`COMPARISON_READS` leaves a comparison axis without the quantities it reads")

# the index of a `GuardAnswers` in `ALL_GUARD_ANSWERS`.
_AT = {guard_answers: at for at, guard_answers in enumerate(ALL_GUARD_ANSWERS)}

HELD = frozenset(ALL_GUARD_ANSWERS)  # the answers a parse ever gets.

# The answers a parse at a line start gets where the input ends there instead.
_AT_THE_END_OF = {
    guard_answers: dataclasses.replace(guard_answers, is_at_line_start=False)
    for guard_answers in ALL_GUARD_ANSWERS
    if guard_answers.is_at_line_start
}

# The orderings a parse off a line start holds away from the end of the input, at column `1` or more.
_ORDERINGS_OFF_A_LINE_START = frozenset(_every_ordering(False))

# The answers only a parse at the end of the input gets.
_ONLY_AT_THE_END = frozenset(
    guard_answers
    for guard_answers in ALL_GUARD_ANSWERS
    if not guard_answers.is_at_line_start
    and tuple(getattr(guard_answers, axis) for axis in COMPARISON_AXES) not in _ORDERINGS_OFF_A_LINE_START
)


@dataclasses.dataclass(frozen=True)
class _Characters:
    """
    The characters a `SubSpace` admits under a `GuardAnswers`, and whether it admits the end of the stream.

    `held` builds a `_Characters` and keeps it in `_KNOWN`. A pair of `_Characters` holding the same characters and the
    same `is_at_end` is a single object.

    `is` then decides equality without walking either span. `_INTERSECTED` remembers the intersection of a pair of
    `_Characters`.
    """

    spans: tuple[tuple[int, int], ...] = ()
    is_at_end: bool = False

    def __bool__(self) -> bool:
        """Whether this admits any character or the end of the stream."""
        return bool(self.spans) or self.is_at_end


# A character set as merged and sorted `(low, high)` pairs. `chars` hands a set over in this form.
_Spans = tuple[tuple[int, int], ...]

_KNOWN: dict[tuple[_Spans, bool], _Characters] = {}  # a single `_Characters` per spans-and-end pair.
_INTERSECTED: dict[tuple[_Characters, _Characters], _Characters] = {}  # the characters a pair of them both admit.
_JOINED: dict[tuple[_Characters, _Characters], _Characters] = {}  # the union of a pair of `_Characters`.
_DROPPED: dict[tuple[_Characters, _Characters], _Characters] = {}  # the characters only the first admits.


def held(spans: Iterable[tuple[int, int]] = (), is_at_end: bool = False) -> _Characters:
    """The `_Characters` admits `spans` and, where `is_at_end`, the end of the stream."""
    admitted = tuple(chars.merged_spans(spans))
    key = (admitted, is_at_end)
    known = _KNOWN.get(key)
    if known is None:
        _KNOWN[key] = known = _Characters(admitted, is_at_end)
    return known


_NONE = held()
_ANYTHING = held(ALL_CHARACTERS, True)  # `_ANYTHING` admits the characters and the end of the stream.
_THE_END = held((), True)  # `_THE_END` admits the end of the stream and no character.

# The characters a parse can sit in front of under an answer, in the order specified by `ALL_GUARD_ANSWERS`. A line
# start holds a character. An answer in `_ONLY_AT_THE_END` holds the end of the stream. Any other answer holds a
# character or the end of the stream.
_POSSIBLE = tuple(
    (
        held(ALL_CHARACTERS)
        if guard_answers.is_at_line_start
        else _THE_END if guard_answers in _ONLY_AT_THE_END else _ANYTHING
    )
    for guard_answers in ALL_GUARD_ANSWERS
)


def _intersected(one: _Characters, other: _Characters) -> _Characters:
    """
    The characters both admit. `_INTERSECTED` remembers the answer against the pair.
    """
    if one is other:
        return one
    if one is _NONE or other is _NONE:
        return _NONE
    known = _INTERSECTED.get((one, other))
    if known is None:
        _INTERSECTED[one, other] = known = held(
            chars.intersected_spans(one.spans, other.spans), one.is_at_end and other.is_at_end
        )
    return known


def _dropped(one: _Characters, other: _Characters) -> _Characters:
    """The characters the first admits and the second refuses. `_DROPPED` remembers the answer against the pair."""
    if one is other or one is _NONE:
        return _NONE
    if other is _NONE:
        return one
    known = _DROPPED.get((one, other))
    if known is None:
        _DROPPED[one, other] = known = held(
            chars.subtracted_spans(list(one.spans), list(other.spans)), one.is_at_end and not other.is_at_end
        )
    return known


def _joined(one: _Characters, other: _Characters) -> _Characters:
    """The characters either admits. `_JOINED` remembers the answer against the pair."""
    if one is other:
        return one
    if one is _NONE:
        return other
    if other is _NONE:
        return one
    known = _JOINED.get((one, other))
    if known is None:
        _JOINED[one, other] = known = held([*one.spans, *other.spans], one.is_at_end or other.is_at_end)
    return known


@dataclasses.dataclass(frozen=True)
class SubSpace:
    """
    A set of the states a parse can decide in. The set names what it admits under a `GuardAnswers`.

    The tuple `admitted` holds a single `_Characters` per `GuardAnswers`, in the order of `ALL_GUARD_ANSWERS`. A
    `_Characters` holds the spans of an answer.

    A pair of subspaces holding the same states are therefore equal. A `_Characters` is the same object wherever it
    holds the same characters. `NOWHERE` is the empty subspace.
    """

    admitted: tuple[_Characters, ...] = ()

    def __post_init__(self) -> None:
        """Fill a subspace built with nothing named. The filled subspace admits no character under any answers."""
        if not self.admitted:
            object.__setattr__(self, "admitted", (_NONE,) * len(ALL_GUARD_ANSWERS))

    def __bool__(self) -> bool:
        """Whether the subspace holds a state at all."""
        return any(self.admitted)

    def __or__(self, other: "SubSpace") -> "SubSpace":
        """The states either subspace holds."""
        if self is other:
            return self
        return SubSpace(tuple(map(_joined, self.admitted, other.admitted)))

    def __and__(self, other: "SubSpace") -> "SubSpace":
        """The states both subspaces hold."""
        if self is other:
            return self
        return SubSpace(tuple(map(_intersected, self.admitted, other.admitted)))

    def __sub__(self, other: "SubSpace") -> "SubSpace":
        """The states this subspace holds and `other` refuses."""
        if self is other:
            return NOWHERE
        return SubSpace(tuple(map(_dropped, self.admitted, other.admitted)))

    def does_hold(self, other: "SubSpace") -> bool:
        """Whether the states `other` holds are ones this subspace holds."""
        return self | other == self

    def characters_anywhere(self) -> _Characters:
        """The characters this subspace admits under some answer, as a `_Characters`, empty where it admits none."""
        joined = _NONE
        for admitted in self.admitted:
            joined = _joined(joined, admitted)
        return joined

    def under(self, guard_answers: GuardAnswers) -> _Characters:
        """The characters this subspace admits under `guard_answers`, as a `_Characters`, empty where it admits none."""
        return self.admitted[_AT[guard_answers]]


def _possible(admitted: Iterable[_Characters]) -> SubSpace:
    """
    The subspace admitting `admitted`, less what `_POSSIBLE` rules out. `|`, `&` and `-` keep a result inside
    `_POSSIBLE`.
    """
    return SubSpace(tuple(map(_intersected, admitted, _POSSIBLE)))


NOWHERE = SubSpace()  # the empty subspace.
# `_ANYTHING` under the answers a guard gets. `_possible` drops the states `_POSSIBLE` rules out.
COMPLETE = _possible((_ANYTHING,) * len(ALL_GUARD_ANSWERS))
# The states that admit a character. These are the states but the end of the stream. The end of the stream takes
# nothing. A way that must take is a way no parse enters from there.
ANY_CHARACTER = SubSpace((held(ALL_CHARACTERS),) * len(ALL_GUARD_ANSWERS))


def characters(spans: Iterable[tuple[int, int]] = (), is_at_end: bool = False) -> SubSpace:
    """
    The subspace admits `spans`. The subspace also admits the end of the stream where `is_at_end` is true. `_possible`
    intersects that subspace with `_POSSIBLE`.
    """
    return _possible((held(spans, is_at_end),) * len(ALL_GUARD_ANSWERS))


def not_characters(spans: Iterable[tuple[int, int]]) -> SubSpace:
    """
    The subspace admitting the characters `spans` refuses, and the end of the stream.

    This says a negative lookahead. The subspace refuses the characters `spans` names, and passes where the input holds
    no character at all. The end of the input matches nothing. The lookahead passes there for free.
    """
    return characters(chars.subtracted_spans(list(ALL_CHARACTERS), list(spans)), is_at_end=True)


# `_holding` fills this cache once. A key pairs the line-start answer with the comparison answers. A value lists
# quantity tuples away from the end of the input.
_HOLDING: dict[tuple[bool, tuple[bool, ...]], list[_Quantities]] = {}
# the quantity tuples at column `0`, by the comparisons they answer. `_all_guard_answers` says which parse holds them.
_HOLDING_AT_THE_END: dict[tuple[bool, ...], list[_Quantities]] = {}


def _holding(guard_answers: GuardAnswers) -> Sequence[_Quantities]:
    """
    The `(n, column, consumed_length, floor)` tuples on which `guard_answers` holds. These tuples invert the reading
    `comparisons` gives.
    """
    if not _HOLDING:
        for at_line_start in (False, True):
            for quantities in _quantified(at_line_start):
                _HOLDING.setdefault((at_line_start, comparisons(quantities)), []).append(quantities)
        for quantities in _quantified(True):
            _HOLDING_AT_THE_END.setdefault(comparisons(quantities), []).append(quantities)
    compared = tuple(getattr(guard_answers, axis) for axis in COMPARISON_AXES)
    away_from_the_end = list(_HOLDING.get((guard_answers.is_at_line_start, compared), ()))
    is_after_a_break = not (
        guard_answers.is_at_line_start or guard_answers.is_after_ns_char or guard_answers.did_match_full_span
    )
    return away_from_the_end + _HOLDING_AT_THE_END.get(compared, []) if is_after_a_break else away_from_the_end


TOP = _RANKS - 1  # the value a quantity saturates at. The comparisons stop changing above it, as `check_spaces` holds.


# the answers a `(bits, quantities)` comes to. `reached_by` reads this through `_guard_answers_at` once per pair a move
# yields.
_GUARD_ANSWERS_AT: dict[tuple[tuple[bool, ...], tuple[int, ...]], GuardAnswers] = {}


def _guard_answers_at(bits: tuple[bool, ...], quantities: tuple[int, ...]) -> GuardAnswers:
    """
    The answers `bits` and `quantities` come to. An action sets the booleans and moves the quantities.

    A quantity outside the enumeration answers no differently from the edge it passed. The moves therefore saturate
    here, rather than a move clamping for itself.
    """
    guard_answers = _GUARD_ANSWERS_AT.get((bits, quantities))
    if guard_answers is None:
        _GUARD_ANSWERS_AT[bits, quantities] = guard_answers = GuardAnswers(
            *bits, *comparisons(tuple(min(max(value, -1), TOP) for value in quantities))
        )
    return guard_answers


def reached_by(
    move: Callable[[GuardAnswers, _Quantities], Iterable[tuple[tuple[bool, ...], tuple[int, ...]]]],
) -> dict[GuardAnswers, frozenset[GuardAnswers]]:
    """
    `{answers: the answers performing `move` reaches from them}`. This computes the answers an action can leave a parse
    with.

    `reached_by` hands `move` a `GuardAnswers` and a `_Quantities` that `_holding` returns for it. `move` yields the
    states reached from there, as `(bits, quantities)` pairs. An action that can go more than a single way yields a
    state per way. An action those answers refuse yields no state.

    The caller that supplies `move` does the arithmetic. The contents of a `GuardAnswers` and the meaning of the results
    belong here.

    This reads `ALL_GUARD_ANSWERS` rather than the answers some space holds.
    """
    reached: dict[GuardAnswers, frozenset[GuardAnswers]] = {}
    for guard_answers in ALL_GUARD_ANSWERS:
        got: set[GuardAnswers] = set()
        for quantities in _holding(guard_answers):
            for bits, moved in move(guard_answers, quantities):
                landed = _guard_answers_at(bits, moved)
                # The bits depend on one another. A move naming answers no parse gets raises here. A silent drop would
                # read as a state the action cannot reach.
                if landed not in _AT:
                    raise ValueError(f"a move reaching {landed}. no parse gets those answers.")
                got.add(landed)
        reached[guard_answers] = frozenset(got)
    return reached


def after(space: SubSpace, reached: Mapping[GuardAnswers, Iterable[GuardAnswers]], does_take: bool) -> SubSpace:
    """
    A parse performs something in `space`. `after` returns the states that action reaches. The action's `reached` says
    where it goes.

    `does_take` says whether the action consumed a character. That decides the characters the result admits. Past a take
    the result admits any character and the end of the stream. An action taking nothing leaves the question unchanged.

    `_AT_THE_END_OF` names the answers of a parse the action leaves at a line start where the input ends.
    """
    held_by: dict[GuardAnswers, _Characters] = {}
    for guard_answers in ALL_GUARD_ANSWERS:
        admitted = space.under(guard_answers)
        if not admitted:
            continue
        handed_on = _ANYTHING if does_take else admitted
        for landed in reached[guard_answers]:
            held_by[landed] = _joined(held_by.get(landed, _NONE), handed_on)
            if handed_on.is_at_end and landed in _AT_THE_END_OF:
                ended = _AT_THE_END_OF[landed]
                held_by[ended] = _joined(held_by.get(ended, _NONE), _THE_END)
    return _possible(held_by.get(answers, _NONE) for answers in ALL_GUARD_ANSWERS)


def guard_answers_in(wanted_answers: Iterable[GuardAnswers]) -> SubSpace:
    """
    The subspace holds `_ANYTHING` under `wanted_answers` and `_NONE` under the other assignments.

    A caller holding answers rather than axes asks for this. A parse that really reached somewhere becomes a space.
    `check_normalize._fixture_spaces_held` starts `normalize.after_action` from that space. It then asks whether the
    result admits where the action left the parse.

    This module builds the subspace rather than the caller that asks for it. `_NONE` and `_ANYTHING` belong here with
    the subspace.
    """
    wanted = set(wanted_answers)
    return _possible(_ANYTHING if guard_answers in wanted else _NONE for guard_answers in ALL_GUARD_ANSWERS)


def where(**asked: bool) -> SubSpace:
    """
    The subspace admitting any character under the answers whose axes are as `asked` names them.

    A keyword is one of `AXES`. The subspace admits both values of an axis `asked` leaves out. A guard says nothing
    about that axis. `guard_answers_in` asks the same question of answers rather than of axes.
    """
    for axis in asked:
        if axis not in AXES:
            raise ValueError(f"no axis named {axis}: the axes are {', '.join(AXES)}")
    return _possible(
        (
            _ANYTHING
            if all(getattr(guard_answers, asked_axis) == wanted for asked_axis, wanted in asked.items())
            else _NONE
        )
        for guard_answers in ALL_GUARD_ANSWERS
    )
