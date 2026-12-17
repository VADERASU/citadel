import { getReviewAnchors, groupReviewMarkers, resolveReviewAnchor } from "./anomalyAnchor";

const pageRect = { left: 0, top: 0, width: 612, height: 792 };
const box = (x, width = 9) => ({ x, y: 30, width, height: 8 });

test("groups overlapping citation markers and leaves adjacent markers clickable", () => {
  const entries = [
    { issue: { id: "relevance" }, anchor: { marker_bbox: box(10) } },
    { issue: { id: "ring" }, anchor: { marker_bbox: box(10.5) } },
    { issue: { id: "adjacent" }, anchor: { marker_bbox: box(20) } },
  ];
  const groups = groupReviewMarkers(entries, null, pageRect);

  expect(groups.map(group => group.entries.map(entry => entry.issue.id))).toEqual([
    ["relevance", "ring"],
    ["adjacent"],
  ]);
});

test("uses the assessed occurrence instead of every mention of the cited paper", () => {
  const position = { page: 1, bbox: box(10), issues: ["relevance"] };
  const citation = { id: "source", cite_positions: [position] };
  const anchor = { page: 2, marker_bbox: box(20), sentence: "The claim under review." };
  const issue = { id: "relevance", paper: ["source"] };

  expect(getReviewAnchors({ ...issue, anchors: [anchor] }, [citation])).toEqual([anchor]);
  expect(getReviewAnchors(issue, [citation])).toEqual([position]);
});

test("highlights the matched characters even when the marker has its own coordinates", () => {
  const layer = document.createElement("div");
  layer.innerHTML = "<span>Previous sentence. The claim cites </span><span>[2]. Another sentence.</span>";
  const firstLine = layer.firstChild.firstChild;
  const range = jest.spyOn(document, "createRange").mockImplementation(() => {
    let startNode;
    let start;
    let end;
    return {
      setStart(node, index) {
        startNode = node;
        start = index;
      },
      setEnd(node, index) {
        end = index;
      },
      getBoundingClientRect() {
        const offset = startNode === firstLine ? 0 : firstLine.length;
        return { left: offset + start, top: 30, width: end - start, height: 8 };
      },
    };
  });

  try {
    const anchor = { marker_bbox: box(35, 3), sentence: "The claim cites [2].", ref_label: "[2]" };
    const { marker, passage } = resolveReviewAnchor(anchor, layer, pageRect, true);

    expect(marker).toEqual([box(35, 3)]);
    expect(passage).toEqual([box(19, 16), box(35, 4)]);
  } finally {
    range.mockRestore();
  }
});

// Ranges measure one unit per character, laid end to end across the layer's text.
const mockRanges = (layer) => {
  const nodes = Array.from(layer.querySelectorAll("span")).map(span => span.firstChild);
  const offsetOf = node => nodes.slice(0, nodes.indexOf(node)).reduce((sum, n) => sum + n.length, 0);
  return jest.spyOn(document, "createRange").mockImplementation(() => {
    let startNode;
    let start;
    let end;
    return {
      setStart(node, index) {
        startNode = node;
        start = index;
      },
      setEnd(node, index) {
        end = index;
      },
      getBoundingClientRect() {
        return { left: offsetOf(startNode) + start, top: 30, width: end - start, height: 8 };
      },
    };
  });
};

test("highlights the part of a sentence on this page up to where it runs onto the next", () => {
  const before = "Do they warrant scrutiny? ";
  const onPage = "When reviewers cannot inspect manuscripts meticulously, problems slip through, "
    + "and reliance on retracted";
  const layer = document.createElement("div");
  layer.innerHTML = `<span>${before}${onPage}</span><span>Manuscript submitted to ACM</span>`;
  const range = mockRanges(layer);

  try {
    const anchor = { sentence: `${onPage} sources [3].`, ref_label: "[3]" };
    const { passage } = resolveReviewAnchor(anchor, layer, pageRect, true);

    expect(passage).toEqual([{ x: before.length, y: 30, width: onPage.length, height: 8 }]);
  } finally {
    range.mockRestore();
  }
});

test("highlights the end of a sentence that started on the page before", () => {
  const onPage = "papers that their own authors withdrew after publication [3].";
  const layer = document.createElement("div");
  layer.innerHTML = `<span>${onPage} Each check is simple.</span>`;
  const range = mockRanges(layer);

  try {
    const anchor = { sentence: `Reviewers miss reliance on retracted ${onPage}`, ref_label: "[3]" };
    const { passage } = resolveReviewAnchor(anchor, layer, pageRect, true);

    // Matched by letters and digits, so the closing "]." is left out.
    expect(passage).toEqual([{ x: 0, y: 30, width: onPage.indexOf("3]") + 1, height: 8 }]);
  } finally {
    range.mockRestore();
  }
});
