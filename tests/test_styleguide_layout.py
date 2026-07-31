"""The printed layout must reproduce the official Style Guide artwork.

For every reference bill of the Style Guide the test renders the slip, reads
its own PDF back with :mod:`swiss_qr_payment.probe`, and compares each text
run with the corresponding run in SIX's own 1:1 artwork.

Two questions are asked separately:

* *absolute* -- is the element at the right place on the slip?
* *relative* -- is it at the right place with respect to the other elements?
  Measuring everything from the receipt title cancels out how the artwork
  happens to sit on its page and leaves only the layout.
"""

from __future__ import annotations

import pytest

fitz = pytest.importorskip("fitz")

from conftest import STYLE_GUIDE  # noqa: E402
from specimens import SPECIMENS  # noqa: E402
from swiss_qr_payment import PrintOptions, layout_bill  # noqa: E402
from swiss_qr_payment.fonts import resolve_font  # noqa: E402
from swiss_qr_payment.probe import find_slip, text_runs, vector_paths  # noqa: E402
from swiss_qr_payment.render import render_pdf  # noqa: E402

DEFAULT_TOLERANCE = 0.3  # mm
EXTENT_TOLERANCE = 0.6  # mm, Liberation Sans measured against Arial

# Page 22 is the one specimen whose artwork does not follow the baseline grid
# the other five agree on.  Measured against that grid its titles sit 0.58 mm
# too low, its receipt information block 0.49 mm too high, its receipt amount
# section 0.52 mm and its payment part amount section 1.02 mm too low, and
# its "CHF" in the payment part 1.61 mm too low.  Its *vector* geometry (the
# blank fields) is on the grid, and is checked exactly further down.
PAGE_TOLERANCE = {22: 1.7}

pytestmark = pytest.mark.skipif(
    not STYLE_GUIDE.exists(),
    reason=f"the Style Guide is not available at {STYLE_GUIDE}",
)


def _probe(document, page_index: int):
    page = document[page_index]
    origin = find_slip(page)
    return text_runs(page, origin), vector_paths(page, origin)


def _rendered(specimen):
    options = PrintOptions(page="slip", language="en", separator="none")
    drawing = layout_bill(specimen.bill, options)
    data = render_pdf(drawing, resolve_font(options.font_family))
    return _probe(fitz.open(stream=data, filetype="pdf"), 0)


def _reference(page_index: int):
    return _probe(fitz.open(STYLE_GUIDE), page_index)


def _anchor(runs) -> tuple[float, float]:
    for run in runs:
        if run.text.strip() == "Receipt":
            return run.x, run.baseline
    raise AssertionError("the receipt title is missing")


def _pair(mine, theirs):
    """Match runs by text content; return the pairs and both remainders."""
    remaining = [run for run in theirs if run.text.strip()]
    pairs = []
    mine_only = []
    for run in mine:
        if not run.text.strip():
            continue
        for index, candidate in enumerate(remaining):
            if candidate.text.strip() == run.text.strip():
                pairs.append((run, remaining.pop(index)))
                break
        else:
            mine_only.append(run)
    return pairs, mine_only, remaining


def _joined(runs) -> str:
    return "".join(run.text for run in sorted(runs, key=lambda r: r.baseline)).replace(
        " ", ""
    )


def _unique_baselines(runs) -> list[float]:
    seen: list[float] = []
    for run in sorted(runs, key=lambda r: r.baseline):
        if not seen or abs(run.baseline - seen[-1]) > 0.05:
            seen.append(run.baseline)
    return seen


#: The only right aligned element of the slip; compare its right edge, not
#: its left one, which depends on the width of the font.
RIGHT_ALIGNED = {"Acceptance point"}


@pytest.mark.parametrize("specimen", SPECIMENS, ids=lambda s: s.name)
def test_text_positions_match_the_style_guide(specimen):
    mine, _ = _rendered(specimen)
    theirs, _ = _reference(specimen.page)
    pairs, mine_only, theirs_only = _pair(mine, theirs)
    tolerance = PAGE_TOLERANCE.get(specimen.page, DEFAULT_TOLERANCE)

    # Nothing may be invented and nothing lost.
    assert _joined(mine_only) == _joined(theirs_only), (
        f"content differs\n  ours:   {[r.text for r in mine_only]}"
        f"\n  theirs: {[r.text for r in theirs_only]}"
    )
    # The only runs that legitimately differ are the alternative procedures:
    # this package always sets the procedure name in bold, which splits the
    # line into two runs, while three of the Style Guide pages fall back to a
    # substituted font and emit a single run.
    alternatives = "".join(specimen.bill.alternative_procedures).replace(" ", "")
    for run in mine_only + theirs_only:
        assert run.text.replace(" ", "") in alternatives, (
            f"{run.text!r} has no counterpart in the artwork"
        )

    my_anchor = _anchor(mine)
    their_anchor = _anchor(theirs)

    failures = []
    for run, reference in pairs:
        if abs(run.size_pt - reference.size_pt) > 0.01:
            failures.append(
                f"{run.text!r}: font size {run.size_pt} pt, "
                f"expected {reference.size_pt} pt"
            )
        if run.text.strip() in RIGHT_ALIGNED:
            mine_edge, their_edge = run.right, reference.right
        else:
            mine_edge, their_edge = run.x, reference.x
        dx = mine_edge - their_edge
        dy = run.baseline - reference.baseline
        if abs(dx) > tolerance or abs(dy) > tolerance:
            failures.append(
                f"{run.text!r}: at ({mine_edge:.3f}, {run.baseline:.3f}) mm, the "
                f"Style Guide has ({their_edge:.3f}, {reference.baseline:.3f}) mm"
            )
        rdx = (mine_edge - my_anchor[0]) - (their_edge - their_anchor[0])
        rdy = (run.baseline - my_anchor[1]) - (reference.baseline - their_anchor[1])
        if abs(rdx) > tolerance or abs(rdy) > tolerance:
            failures.append(
                f"{run.text!r}: offset from the receipt title differs by "
                f"({rdx:+.3f}, {rdy:+.3f}) mm"
            )
    # Where the artwork breaks a long value into lines differently, the lines
    # must at least sit on the same baselines.
    my_baselines = _unique_baselines(mine_only)
    their_baselines = _unique_baselines(theirs_only)
    assert len(my_baselines) == len(their_baselines), (
        f"re-wrapped content occupies {len(my_baselines)} lines, "
        f"the Style Guide uses {len(their_baselines)}"
    )
    for mine_baseline, their_baseline in zip(my_baselines, their_baselines):
        if abs(mine_baseline - their_baseline) > tolerance:
            failures.append(
                f"re-wrapped line at {mine_baseline:.3f} mm, "
                f"the Style Guide has {their_baseline:.3f} mm"
            )
    assert not failures, "\n".join(failures)


@pytest.mark.parametrize(
    "specimen", [s for s in SPECIMENS if s.metrics_comparable], ids=lambda s: s.name
)
def test_text_extents_match_the_style_guide(specimen):
    """Right edges must line up too, which also checks the font metrics."""
    mine, _ = _rendered(specimen)
    theirs, _ = _reference(specimen.page)
    pairs, _, _ = _pair(mine, theirs)
    offset = _anchor(mine)[0] - _anchor(theirs)[0]
    tolerance = max(EXTENT_TOLERANCE, PAGE_TOLERANCE.get(specimen.page, 0.0))

    failures = []
    for run, reference in pairs:
        delta = run.right - reference.right - offset
        if abs(delta) > tolerance:
            failures.append(
                f"{run.text!r}: right edge {run.right:.3f} mm, "
                f"the Style Guide has {reference.right:.3f} mm ({delta:+.3f})"
            )
    assert not failures, "\n".join(failures)


def test_acceptance_point_is_right_aligned_to_the_content_edge():
    mine, _ = _rendered(SPECIMENS[0])
    run = next(r for r in mine if r.text.strip() == "Acceptance point")
    assert run.right == pytest.approx(57.0, abs=0.05)
    assert run.baseline == pytest.approx(85.0, abs=0.01)


def _corner_marks(paths):
    return {
        (round(p.x, 2), round(p.y, 2), round(p.width, 2), round(p.height, 2))
        for p in paths
        if 0.2 < max(p.width, p.height) <= 3.05
        and min(p.width, p.height) < 0.35
        and p.fill == (0.0, 0.0, 0.0)
    }


def test_blank_fields_match_the_style_guide():
    """Every corner mark of the blank amount and debtor fields."""
    specimen = next(s for s in SPECIMENS if s.page == 22)
    _, my_paths = _rendered(specimen)
    _, their_paths = _reference(22)

    mine = _corner_marks(my_paths)
    theirs = _corner_marks(their_paths)
    assert len(theirs) == 32, (
        f"expected 32 corner marks (four blank fields) in the artwork, "
        f"got {len(theirs)}"
    )

    failures = []
    for mark in sorted(theirs):
        candidates = [
            other
            for other in mine
            if abs(mark[2] - other[2]) <= 0.05 and abs(mark[3] - other[3]) <= 0.05
        ]
        if not candidates:
            failures.append(f"no corner mark of the shape {mark[2]} x {mark[3]} mm")
            continue
        match = min(
            candidates,
            key=lambda other: abs(mark[0] - other[0]) + abs(mark[1] - other[1]),
        )
        if abs(mark[0] - match[0]) > 0.6 or abs(mark[1] - match[1]) > 0.6:
            failures.append(f"corner mark {mark} has no counterpart, closest is {match}")
    assert not failures, "\n".join(failures)
