import { useEffect, useMemo, useRef, useState } from "react";
import { Button, Typography } from "antd";
import * as d3 from "d3";

import "./style.css";

const { Text, Title } = Typography;

const MARGIN = { top: 110, right: 60, bottom: 10, left: 150 }; // Right: room for the last rotated column label.
const MIN_CELL = 14; // Below this the labels overlap; the matrix scrolls instead.
const MAX_CELL = 40;

// Cell shade by count: 0, 1, 2, 3–4, 5–9, 10+.
const COUNT_STEPS = [1, 2, 3, 5, 10];
const COUNT_LABELS = ["1", "2", "3–4", "5–9", "10+"];
const BLUES = ["#eee", "#c6dbef", "#9ecae1", "#6baed6", "#3182bd", "#08519c"];
const PINKS = ["#eee", "#fcc5c0", "#fa9fb5", "#f768a1", "#dd3497", "#ae017e"];
const blueScale = d3.scaleThreshold().domain(COUNT_STEPS).range(BLUES);
const pinkScale = d3.scaleThreshold().domain(COUNT_STEPS).range(PINKS);
const DIAGONAL_EMPTY = "#d9d9d9";
const DARK_FROM = 5; // Counts this high get white text.
const GRID_PATTERN_ID = "matrix-grid-pattern";

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const keyOf = paper => paper.citation_key ?? paper.id;

const cellColor = (model, source, target) => {
  const value = model.matrix[source][target];
  if (!value && source === target) return DIAGONAL_EMPTY;
  return (model.flaggedAuthors.has(target) ? pinkScale : blueScale)(value);
};

// Rows and columns: the authors of the manuscript's references in `citation`.
const buildModel = (graphData, citation) => {
  if (!graphData?.nodes?.length || !graphData.links || !citation) return null;
  const references = citation.filter(c => c.hop === 1);
  const referenceAuthors = new Set(references.flatMap(c => c.author || []));
  const nodes = graphData.nodes.filter(node => referenceAuthors.has(node.id));
  if (nodes.length === 0) return null;

  const matrix = {};
  nodes.forEach(source => {
    matrix[source.id] = {};
    nodes.forEach(target => { matrix[source.id][target.id] = 0; });
  });
  graphData.links.forEach(link => {
    if (matrix[link.source] && link.target in matrix[link.source]) {
      matrix[link.source][link.target] = link.value;
    }
  });

  // Most citing authors first, then by name.
  const rowTotal = id => d3.sum(nodes, target => matrix[id][target.id]);
  const name = node => node.name || "Unknown author";
  const ordered = [...nodes].sort(
    (a, b) => rowTotal(b.id) - rowTotal(a.id) || name(a).localeCompare(name(b))
  );

  return {
    ids: ordered.map(node => node.id),
    names: new Map(ordered.map(node => [node.id, name(node)])),
    matrix,
    flaggedAuthors: new Set(citation.filter(c => c.has_issue).flatMap(c => c.author || [])),
    referenceCount: references.length,
    flaggedReferenceCount: references.filter(c => c.has_issue).length,
  };
};

// Which papers each author's papers cite, so a cell can list the paper pairs
// behind its count: the pairs author_citation_counts() counts in the backend.
const buildPaperIndex = allCitations => {
  const byKey = new Map();
  const citingByAuthor = new Map();
  (allCitations || []).forEach(paper => {
    byKey.set(keyOf(paper), paper);
    if (!paper.enriched_references?.length) return;
    (paper.author || []).forEach(authorId => {
      if (!citingByAuthor.has(authorId)) citingByAuthor.set(authorId, []);
      citingByAuthor.get(authorId).push(paper);
    });
  });
  return { byKey, citingByAuthor };
};

const findPairs = (index, source, target) => {
  const pairs = [];
  (index.citingByAuthor.get(source) || []).forEach(citing => {
    citing.enriched_references.forEach(ref => {
      const cited = ref.citation_key && index.byKey.get(ref.citation_key);
      if (cited && (cited.author || []).includes(target)) pairs.push({ citing, cited });
    });
  });
  return pairs;
};

const sameSelection = (a, b) =>
  a?.type === b?.type &&
  (a?.type === "author" ? a.id === b.id : a?.source === b?.source && a?.target === b?.target);

const PaperTitle = ({ paper }) => {
  if (paper.hop === 0) return <Text strong>This manuscript</Text>;
  return (
    <span>
      {paper.hop === 1 && paper.cite_number != null && <Text strong>[{paper.cite_number}] </Text>}
      {paper.title || "Untitled"}
      {paper.year ? ` (${paper.year})` : ""}
    </span>
  );
};

const CountBadge = ({ model, source, target }) => {
  const value = model.matrix[source][target];
  return (
    <span
      className="matrix-count"
      style={{ background: cellColor(model, source, target), color: value >= DARK_FROM ? "#fff" : "#222" }}
    >
      {value}
    </span>
  );
};

const Legend = ({ model }) => {
  const columns = model.ids;
  const ramps = [];
  if (columns.some(id => model.flaggedAuthors.has(id))) {
    ramps.push({ colors: PINKS, label: "Column author wrote a flagged reference" });
  }
  if (columns.some(id => !model.flaggedAuthors.has(id))) {
    ramps.push({ colors: BLUES, label: "Other column authors" });
  }
  return (
    <div className="matrix-legend">
      {ramps.map(({ colors, label }) => (
        <div key={label} className="matrix-legend-row">
          <div className="matrix-legend-ramp">
            {COUNT_LABELS.map((step, i) => (
              <span key={step}>
                <i className="matrix-swatch" style={{ background: colors[i + 1] }} />
                {step}
              </span>
            ))}
          </div>
          {ramps.length > 1 && <Text type="secondary">{label}</Text>}
        </div>
      ))}
      <div className="matrix-legend-row matrix-legend-inline">
        <i className="matrix-swatch" style={{ background: DIAGONAL_EMPTY }} />
        <span>Diagonal: authors citing their own papers</span>
      </div>
    </div>
  );
};

const MatrixGuide = ({ model }) => {
  const authors = plural(model.ids.length, "author");
  const whose = model.flaggedReferenceCount === model.referenceCount
    ? `the ${plural(model.referenceCount, "flagged reference")}`
    : `the manuscript's ${plural(model.referenceCount, "reference")}`;
  return (
    <>
      <Title level={5}>How to read this matrix</Title>
      <p>
        Rows and columns list the same {authors}, in the same order: the authors of {whose}.
      </p>
      <p>
        A cell's number counts how many times papers by the <b>row</b> author cite papers by
        the <b>column</b> author. The count covers this manuscript, its references, and the
        papers those references cite.
      </p>
      <Legend model={model} />
      <p>Authors who wrote a paper together often have matching rows.</p>
      <Title level={5}>Explore</Title>
      <ul className="matrix-guide-list">
        <li><b>Click a cell</b> to see the papers behind its number.</li>
        <li><b>Click a name</b> to see whom that author cites and who cites them.</li>
        <li>Click it again, or click empty space, to come back here.</li>
      </ul>
    </>
  );
};

const CellDetails = ({ source, target, model, index, authorNames, onSelect }) => {
  const count = model.matrix[source][target];
  const from = model.names.get(source);
  const to = model.names.get(target);
  const self = source === target;
  const groups = d3.groups(index ? findPairs(index, source, target) : [], pair => keyOf(pair.citing));

  let summary;
  if (self) {
    summary = count
      ? `Papers by ${from} cite their own papers ${plural(count, "time")}.`
      : `Papers by ${from} never cite their own papers.`;
  } else {
    summary = count
      ? `Papers by ${from} cite papers by ${to} ${plural(count, "time")}.`
      : `Papers by ${from} never cite papers by ${to}.`;
  }

  return (
    <>
      <Title level={5}>{self ? `${from}, self-citation` : `${from} → ${to}`}</Title>
      <p>{summary}</p>
      {!self && (
        <p>
          Other direction:{" "}
          <button
            type="button"
            className="matrix-link matrix-link-inline"
            onClick={() => onSelect({ type: "cell", source: target, target: source })}
          >
            {to} → {from} <CountBadge model={model} source={target} target={source} />
          </button>
        </p>
      )}
      {groups.length > 0 && (
        <ul className="matrix-pairs">
          {groups.map(([key, pairs]) => (
            <li key={key} className="matrix-pair">
              <PaperTitle paper={pairs[0].citing} />
              <Text type="secondary" className="matrix-note">cites</Text>
              <ul>
                {pairs.map(({ citing, cited }, i) => {
                  const shared = (citing.author || []).filter(id => (cited.author || []).includes(id));
                  return (
                    <li key={`${keyOf(cited)}-${i}`}>
                      <PaperTitle paper={cited} />
                      {cited.hop > 1 && (
                        <Text type="secondary" className="matrix-note">
                          Not in this manuscript's references
                        </Text>
                      )}
                      {!self && shared.length > 0 && (
                        <Text type="warning" className="matrix-note">
                          Self-citation: {shared.map(id => authorNames.get(id) || "unknown author").join(", ")} on both papers
                        </Text>
                      )}
                    </li>
                  );
                })}
              </ul>
            </li>
          ))}
        </ul>
      )}
      {count > 0 && groups.length === 0 && (
        <Text type="secondary">The papers behind this count aren't available.</Text>
      )}
    </>
  );
};

const AuthorLinks = ({ entries, model, onSelect }) => {
  if (entries.length === 0) return <Text type="secondary">Nobody in this matrix.</Text>;
  return (
    <ul className="matrix-links">
      {entries.map(({ other, source, target }) => (
        <li key={other}>
          <button type="button" className="matrix-link" onClick={() => onSelect({ type: "cell", source, target })}>
            <span>{model.names.get(other)}{source === target && " (own papers)"}</span>
            <CountBadge model={model} source={source} target={target} />
          </button>
        </li>
      ))}
    </ul>
  );
};

const AuthorDetails = ({ id, model, papers, onSelect }) => {
  const byCount = (a, b) => model.matrix[b.source][b.target] - model.matrix[a.source][a.target];
  const cites = model.ids
    .filter(other => model.matrix[id][other] > 0)
    .map(other => ({ other, source: id, target: other }))
    .sort(byCount);
  const citedBy = model.ids
    .filter(other => model.matrix[other][id] > 0)
    .map(other => ({ other, source: other, target: id }))
    .sort(byCount);
  const wrote = papers
    .filter(paper => paper.hop === 1 && (paper.author || []).includes(id))
    .sort((a, b) => (a.cite_number ?? Infinity) - (b.cite_number ?? Infinity));

  return (
    <>
      <Title level={5}>{model.names.get(id)}</Title>
      <div className="matrix-section">
        <Text strong>Their references in this manuscript</Text>
        <ul className="matrix-papers">
          {wrote.map(paper => (
            <li key={keyOf(paper)}>
              <PaperTitle paper={paper} />
              {paper.has_issue && <Text type="danger" className="matrix-note">Flagged</Text>}
            </li>
          ))}
        </ul>
      </div>
      <div className="matrix-section">
        <Text strong>Whom they cite</Text> <Text type="secondary">(their row)</Text>
        <AuthorLinks entries={cites} model={model} onSelect={onSelect} />
      </div>
      <div className="matrix-section">
        <Text strong>Who cites them</Text> <Text type="secondary">(their column)</Text>
        <AuthorLinks entries={citedBy} model={model} onSelect={onSelect} />
      </div>
    </>
  );
};

const AdjacencyMatrixPanel = ({ graphData, author, citation, allCitations }) => {
  const canvasRef = useRef(null);
  const gridRef = useRef(null);
  const tooltipRef = useRef(null);
  const layoutRef = useRef(null);
  const [selection, setSelection] = useState(null);

  const model = useMemo(() => buildModel(graphData, citation), [graphData, citation]);
  const index = useMemo(
    () => (allCitations?.length ? buildPaperIndex(allCitations) : null),
    [allCitations]
  );
  const authorNames = useMemo(
    () => new Map((author || []).map(a => [a.id, a.standardized_name])),
    [author]
  );

  // A selection whose authors are no longer in the matrix shows nothing.
  const active = useMemo(() => {
    if (!model || !selection) return null;
    const known = id => id in model.matrix;
    if (selection.type === "author") return known(selection.id) ? selection : null;
    return known(selection.source) && known(selection.target) ? selection : null;
  }, [model, selection]);

  // Draw the matrix when its data changes. The names sit in their own SVGs
  // that stick to the top and left while a large matrix scrolls.
  useEffect(() => {
    const container = canvasRef.current;
    const grid = d3.select(gridRef.current);
    const colHead = grid.select(".matrix-col-head");
    const rowHead = grid.select(".matrix-row-head");
    const body = grid.select(".matrix-body");
    const tooltip = d3.select(tooltipRef.current);
    [colHead, rowHead, body].forEach(svg => svg.selectAll("*").remove());
    d3.select(container).on("click", null);
    layoutRef.current = null;
    if (!model) {
      grid.style("display", "none");
      return;
    }

    const n = model.ids.length;
    const fit = Math.min(
      (container.clientWidth - MARGIN.left - MARGIN.right) / n,
      (container.clientHeight - MARGIN.top - MARGIN.bottom) / n
    );
    const cell = Math.max(MIN_CELL, Math.min(MAX_CELL, Math.floor(fit)));
    const size = n * cell;
    grid
      .style("display", "grid")
      .style("grid-template-columns", `${MARGIN.left}px ${size + MARGIN.right}px`)
      .style("grid-template-rows", `${MARGIN.top}px ${size + MARGIN.bottom}px`);
    colHead.attr("width", size + MARGIN.right).attr("height", MARGIN.top);
    rowHead.attr("width", MARGIN.left).attr("height", size + MARGIN.bottom);
    body.attr("width", size + MARGIN.right).attr("height", size + MARGIN.bottom);
    const pos = d3.scaleBand().domain(model.ids).range([0, size]);
    layoutRef.current = { pos, cell, size };

    const select = next => setSelection(prev => (sameSelection(prev, next) ? null : next));

    const showTip = (event, lines) => {
      tooltip.selectAll("*").remove();
      lines.forEach(([text, muted]) => tooltip.append("div").classed("muted", !!muted).text(text));
      tooltip.style("display", "block");
      moveTip(event);
    };
    const moveTip = event => {
      const box = container.getBoundingClientRect();
      const width = tooltipRef.current.offsetWidth;
      let x = event.clientX - box.left + 14;
      if (x + width > container.clientWidth) x = event.clientX - box.left - width - 14;
      tooltip
        .style("left", `${x + container.scrollLeft}px`)
        .style("top", `${event.clientY - box.top + container.scrollTop + 14}px`);
    };
    const hideTip = () => tooltip.style("display", "none");

    // Empty cells are one patterned rectangle rather than an element each,
    // which keeps a matrix of a few hundred authors quick to draw and select.
    body
      .append("defs")
      .append("pattern")
      .attr("id", GRID_PATTERN_ID)
      .attr("width", cell)
      .attr("height", cell)
      .attr("patternUnits", "userSpaceOnUse")
      .append("rect")
      .attr("width", cell)
      .attr("height", cell)
      .attr("fill", "#eee")
      .attr("stroke", "#fff")
      .attr("stroke-width", 1);
    body.append("rect").attr("width", size).attr("height", size).attr("fill", `url(#${GRID_PATTERN_ID})`);

    const filled = [];
    model.ids.forEach(source => model.ids.forEach(target => {
      const value = model.matrix[source][target];
      if (value > 0 || source === target) filled.push({ source, target, value });
    }));
    body
      .append("g")
      .selectAll("rect")
      .data(filled)
      .join("rect")
      .attr("class", "matrix-cell")
      .attr("x", d => pos(d.target))
      .attr("y", d => pos(d.source))
      .attr("width", cell)
      .attr("height", cell)
      .attr("fill", d => cellColor(model, d.source, d.target));
    body
      .append("g")
      .attr("class", "matrix-cell-values")
      .style("font-size", `${Math.round(Math.min(12, cell * 0.42))}px`)
      .selectAll("text")
      .data(filled.filter(d => d.value > 0))
      .join("text")
      .attr("x", d => pos(d.target) + cell / 2)
      .attr("y", d => pos(d.source) + cell / 2)
      .attr("dy", ".35em")
      .attr("text-anchor", "middle")
      .attr("fill", d => (d.value >= DARK_FROM ? "#fff" : "#222"))
      .text(d => d.value);

    // Fade for a selection: four rectangles around its row and column.
    body.append("g").selectAll("rect").data([0, 1, 2, 3]).join("rect")
      .attr("class", "matrix-mask").style("display", "none");
    body.append("rect").attr("class", "matrix-outline matrix-selected-outline")
      .attr("width", cell).attr("height", cell).style("display", "none");
    const hoverOutline = body.append("rect").attr("class", "matrix-outline matrix-hover-outline")
      .attr("width", cell).attr("height", cell).style("display", "none");

    const rowLabels = rowHead
      .selectAll("text")
      .data(model.ids)
      .join("text")
      .attr("class", "matrix-label matrix-row-label")
      .attr("x", MARGIN.left - 6)
      .attr("y", id => pos(id) + cell / 2)
      .attr("dy", ".35em")
      .attr("text-anchor", "end")
      .text(id => model.names.get(id));

    const colLabels = colHead
      .selectAll("text")
      .data(model.ids)
      .join("text")
      .attr("class", "matrix-label matrix-col-label")
      .attr("transform", id => `translate(${pos(id) + cell / 2},${MARGIN.top - 6}) rotate(-65)`)
      .attr("dy", ".35em")
      .attr("text-anchor", "start")
      .text(id => model.names.get(id));

    // One transparent layer finds the cell under the pointer.
    const cellAt = event => {
      const [x, y] = d3.pointer(event);
      const row = Math.floor(y / cell);
      const col = Math.floor(x / cell);
      if (row < 0 || col < 0 || row >= n || col >= n) return null;
      const source = model.ids[row];
      const target = model.ids[col];
      return { source, target, value: model.matrix[source][target] };
    };
    let hovered = null;
    const clearHover = () => {
      hovered = null;
      hoverOutline.style("display", "none");
      rowLabels.classed("is-hover", false);
      colLabels.classed("is-hover", false);
      hideTip();
    };
    body
      .append("rect")
      .attr("class", "matrix-hit")
      .attr("width", size)
      .attr("height", size)
      .on("mousemove", event => {
        const d = cellAt(event);
        if (!d) return clearHover();
        if (hovered?.source === d.source && hovered?.target === d.target) return moveTip(event);
        hovered = d;
        hoverOutline.attr("x", pos(d.target)).attr("y", pos(d.source)).style("display", null);
        rowLabels.classed("is-hover", id => id === d.source);
        colLabels.classed("is-hover", id => id === d.target);
        const from = model.names.get(d.source);
        const to = model.names.get(d.target);
        showTip(event, [
          [d.source === d.target ? `${from}, citing their own papers` : `${from} → ${to}`],
          [plural(d.value, "citation")],
          [d.value ? "Click to see the papers" : "Click for details", true],
        ]);
      })
      .on("mouseleave", clearHover)
      .on("click", event => {
        event.stopPropagation();
        const d = cellAt(event);
        if (d) select({ type: "cell", source: d.source, target: d.target });
      });

    grid
      .selectAll(".matrix-label")
      .on("mouseenter", (event, id) => {
        d3.select(event.currentTarget).classed("is-hover", true);
        showTip(event, [[`Click to see whom ${model.names.get(id)} cites and who cites them`, true]]);
      })
      .on("mousemove", moveTip)
      .on("mouseleave", event => {
        d3.select(event.currentTarget).classed("is-hover", false);
        hideTip();
      })
      .on("click", (event, id) => {
        event.stopPropagation();
        select({ type: "author", id });
      });

    d3.select(container).on("click", () => setSelection(null));
  }, [model]);

  // Show the selection: fade everything off the selected author's (or
  // cell's) row and column, and bring a selected cell into view.
  useEffect(() => {
    const layout = layoutRef.current;
    if (!model || !layout) return;
    const { pos, cell, size } = layout;
    const grid = d3.select(gridRef.current);
    const body = grid.select(".matrix-body");
    const row = active?.type === "author" ? active.id : active?.source;
    const col = active?.type === "author" ? active.id : active?.target;

    grid.selectAll(".matrix-row-label").classed("is-active", id => id === row);
    grid.selectAll(".matrix-col-label").classed("is-active", id => id === col);

    const masks = body.selectAll(".matrix-mask");
    if (active) {
      const x = pos(col);
      const y = pos(row);
      const after = v => size - v - cell;
      masks
        .data([[0, 0, x, y], [x + cell, 0, after(x), y], [0, y + cell, x, after(y)], [x + cell, y + cell, after(x), after(y)]])
        .attr("x", b => b[0]).attr("y", b => b[1]).attr("width", b => b[2]).attr("height", b => b[3])
        .style("display", null);
    } else {
      masks.style("display", "none");
    }

    const outline = body.select(".matrix-selected-outline");
    if (active?.type !== "cell") {
      outline.style("display", "none");
      return;
    }
    const x = pos(active.target);
    const y = pos(active.source);
    outline.attr("x", x).attr("y", y).style("display", null);

    // Cells picked from the side panel may be scrolled out of sight.
    const canvas = canvasRef.current;
    const viewWidth = canvas.clientWidth - MARGIN.left;
    const viewHeight = canvas.clientHeight - MARGIN.top;
    const left = x < canvas.scrollLeft || x + cell > canvas.scrollLeft + viewWidth
      ? x - (viewWidth - cell) / 2 : canvas.scrollLeft;
    const top = y < canvas.scrollTop || y + cell > canvas.scrollTop + viewHeight
      ? y - (viewHeight - cell) / 2 : canvas.scrollTop;
    if (left !== canvas.scrollLeft || top !== canvas.scrollTop) {
      canvas.scrollTo({ left, top, behavior: "smooth" });
    }
  }, [model, active]);

  const papers = allCitations?.length ? allCitations : citation || [];

  return (
    <div className="matrix-panel">
      <div ref={canvasRef} className="matrix-canvas">
        <div ref={gridRef} className="matrix-grid">
          <div className="matrix-corner" />
          <svg className="matrix-col-head" />
          <svg className="matrix-row-head" />
          <svg className="matrix-body" />
        </div>
        <div ref={tooltipRef} className="matrix-tooltip" />
      </div>
      {model && (
        <aside className="matrix-sidebar">
          {active && (
            <Button type="link" size="small" className="matrix-back" onClick={() => setSelection(null)}>
              ← How to read this matrix
            </Button>
          )}
          {!active && <MatrixGuide model={model} />}
          {active?.type === "cell" && (
            <CellDetails
              source={active.source}
              target={active.target}
              model={model}
              index={index}
              authorNames={authorNames}
              onSelect={setSelection}
            />
          )}
          {active?.type === "author" && (
            <AuthorDetails id={active.id} model={model} papers={papers} onSelect={setSelection} />
          )}
        </aside>
      )}
    </div>
  );
};

export default AdjacencyMatrixPanel;
