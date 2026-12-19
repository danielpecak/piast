"""Whole-document analysis: selections, components, extraction, privacy.

Everything here operates on a ``GedcomDocument`` or on people picked out
of one, and is deliberately kept out of the core model classes so those
stay small. The entry points, in the order a subsetting session tends to
use them:

- ``piast.analysis.search`` — ``find_by_name``, which knows both what a
  record calls someone (married names included) and how
  ``piast.matching`` compares names;
- ``piast.analysis.sets.IndividualSet`` — an order-preserving set of
  people supporting ``|``, ``&``, ``-``, ``^``;
- ``piast.analysis.subset`` — ``direct_ancestors``, ``hourglass``;
- ``piast.analysis.graph.FamilyGraph`` — the person-family graph built
  once, with shortest paths between two people;
- ``piast.analysis.kinship`` — ``common_ancestors``,
  ``most_recent_common_ancestors``;
- ``piast.analysis.cuts`` — ``bridges``, ``cut_individuals``,
  ``cut_families``: where the tree hangs by a single tie;
- ``piast.analysis.components`` — ``connected_components``, optionally
  after cutting a person, a family, or a single person-family link;
- ``piast.analysis.extract`` — turn a set of people back into a
  standalone ``GedcomDocument`` that can be ``save()``d;
- ``piast.analysis.merge`` — ``merge_documents``: write such a subset
  back into the file it was cut from, once it has been worked on;
- ``piast.analysis.diff`` — ``diff_documents``: what differs between two
  versions of a file, including one a merge has just produced;
- ``piast.analysis.privacy`` — find and anonymize the living before
  handing a file to anyone else;
- ``piast.analysis.places`` — ``event_places``, ``group_by_place``,
  ``migrations``: where the file says things happened, resolved against
  a ``piast.geo`` gazetteer and ready for ``piast.export`` to map.
"""
