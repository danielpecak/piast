"""IndividualSet: an order-preserving set of people, keyed by xref id."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from collections.abc import Set as AbstractSet
from typing import Any

from piast.model.individual import Individual


class IndividualSet(AbstractSet[Individual]):
    """A set of individuals that remembers the order they were added in.

    Exists so that the results of graph walks compose with plain set
    algebra — ``ancestors(X) - ancestors(Y)``, ``descendants(X) &
    ancestors(Z)`` — instead of every caller re-inventing an
    xref-keyed dict. It is a full ``collections.abc.Set``, so ``|``,
    ``&``, ``-``, ``^``, ``<=``, ``==`` and ``isdisjoint`` all work, and
    the right-hand operand may be any iterable of individuals (notably
    the plain ``list`` that ``Individual.ancestors()`` returns).

    Two properties set it apart from ``set``:

    - **Order is preserved.** BFS order out of ``ancestors()`` carries
      real information (closest generation first) and would be lost in a
      hash set. ``|`` yields the left operand's members first, then the
      new ones; ``&`` and ``-`` keep the left operand's order.
    - **Membership is by ``xref_id``, not object identity.** Two wrappers
      around the same record are one person. The flip side: individuals
      from *different* documents that happen to share an xref would
      collapse into one, so a set is meant to hold people from a single
      document.

    Instances are immutable in practice — every operator returns a new
    set — and therefore unhashable, like every other mutable-content
    container.
    """

    def __init__(self, individuals: Iterable[Individual] = ()) -> None:
        """Initializes a set from ``individuals``, in the given order.

        Args:
            individuals: The people to include; duplicates (by
                ``xref_id``) collapse into the first occurrence, keeping
                that position.
        """
        self._by_xref: dict[str, Individual] = {}
        for person in individuals:
            self._by_xref.setdefault(person.xref_id, person)

    def __iter__(self) -> Iterator[Individual]:
        """Iterates the members in insertion order."""
        return iter(self._by_xref.values())

    def __len__(self) -> int:
        """The number of distinct individuals in the set."""
        return len(self._by_xref)

    def __contains__(self, item: object) -> bool:
        """Whether ``item`` is a member.

        Args:
            item: An ``Individual``, or an xref id such as ``"@I1@"`` —
                membership is by xref either way, so both are accepted.

        Returns:
            ``True`` if the set holds a person with that xref id.
        """
        if isinstance(item, Individual):
            return item.xref_id in self._by_xref
        if isinstance(item, str):
            return item in self._by_xref
        return False

    # The four operators are overridden purely to pin down what they
    # return — the mixin versions build the same sets but are declared
    # as returning a bare ``AbstractSet``. Their operands stay
    # ``Iterable[Any]``, exactly as ``collections.abc.Set`` declares its
    # own: narrowing them to ``Iterable[Individual]`` would violate the
    # base class's contract, and it is the looser signature that lets a
    # plain ``ancestors()`` list appear on the right-hand side.

    def __or__(self, other: Iterable[Any]) -> IndividualSet:
        """This set's members followed by ``other``'s new ones."""
        return IndividualSet([*self, *other])

    def __and__(self, other: Iterable[Any]) -> IndividualSet:
        """The members present in both, in this set's order."""
        other_set = other if isinstance(other, IndividualSet) else IndividualSet(other)
        return IndividualSet(person for person in self if person in other_set)

    def __sub__(self, other: Iterable[Any]) -> IndividualSet:
        """The members of this set that are not in ``other``, in this set's order."""
        other_set = other if isinstance(other, IndividualSet) else IndividualSet(other)
        return IndividualSet(person for person in self if person not in other_set)

    def __xor__(self, other: Iterable[Any]) -> IndividualSet:
        """The members in exactly one of the two sets, this set's first."""
        other_set = other if isinstance(other, IndividualSet) else IndividualSet(other)
        return (self - other_set) | (other_set - self)

    def __repr__(self) -> str:
        return f"IndividualSet([{', '.join(repr(xref) for xref in self._by_xref)}])"
