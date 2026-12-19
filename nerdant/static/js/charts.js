// Small SVG line/scatter charts, no libraries. Used for the live sensor chart and the survey history chart.
(function () {
  "use strict";
  var NS = "http://www.w3.org/2000/svg";

  function svg(tag, attrs, text) {
    var e = document.createElementNS(NS, tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text !== undefined && text !== null) { e.textContent = text; }
    return e;
  }

  // "Nice" axis tick values between min and max.
  function ticks(min, max, count) {
    if (!(max > min)) { max = min + 1; }
    var raw = (max - min) / count, pow = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / pow;
    var step = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * pow, out = [];
    for (var v = Math.ceil(min / step) * step; v <= max + step * 1e-9; v += step) { out.push(Math.round(v / step) * step); }
    return out;
  }

  function clock(t) { return new Date(t).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }); }
  function day(t) { return new Date(t).toLocaleDateString([], { month: "short", day: "numeric" }); }

  // opts: points [{t, v, kind, label}], xDomain [min,max], yDomain [min,max], yLabel, connect, ariaLabel, xTickLabel(t)
  function chart(container, opts) {
    container.textContent = "";
    var pts = opts.points.filter(function (p) { return isFinite(p.t) && isFinite(p.v); }).sort(function (a, b) { return a.t - b.t; });
    if (!pts.length) { var p = document.createElement("p"); p.className = "muted small"; p.textContent = opts.emptyText || "No data yet."; container.appendChild(p); return { points: 0 }; }

    var W = 640, H = 240, L = 50, R = 14, T = 12, B = 30;
    var x0 = opts.xDomain ? opts.xDomain[0] : pts[0].t, x1 = opts.xDomain ? opts.xDomain[1] : pts[pts.length - 1].t;
    if (x1 <= x0) { x0 -= 30000; x1 += 30000; }
    var y0 = opts.yDomain ? opts.yDomain[0] : Math.min.apply(null, pts.map(function (q) { return q.v; }));
    var y1 = opts.yDomain ? opts.yDomain[1] : Math.max.apply(null, pts.map(function (q) { return q.v; }));
    if (y1 <= y0) { y1 = y0 + 1; }
    var sx = function (t) { return L + (t - x0) / (x1 - x0) * (W - L - R); };
    var sy = function (v) { return H - B - (Math.min(y1, Math.max(y0, v)) - y0) / (y1 - y0) * (H - B - T); };

    var s = svg("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": opts.ariaLabel || "Chart", "class": "chart-svg" });
    ticks(y0, y1, 4).forEach(function (v) {
      s.appendChild(svg("line", { x1: L, x2: W - R, y1: sy(v), y2: sy(v), "class": "grid" }));
      s.appendChild(svg("text", { x: L - 6, y: sy(v) + 4, "text-anchor": "end", "class": "tick" }, String(v)));
    });
    var span = x1 - x0, fmt = opts.xTickLabel || (span > 36 * 3600 * 1000 ? day : clock);
    for (var i = 0; i < 4; i++) {
      var t = x0 + span * i / 3;
      s.appendChild(svg("text", { x: sx(t), y: H - 8, "text-anchor": i === 0 ? "start" : i === 3 ? "end" : "middle", "class": "tick" }, fmt(t, i)));
    }
    if (opts.yLabel) { s.appendChild(svg("text", { x: 4, y: 10, "class": "tick" }, opts.yLabel)); }
    if (opts.connect && pts.length > 1) {
      s.appendChild(svg("polyline", { points: pts.map(function (q) { return sx(q.t).toFixed(1) + "," + sy(q.v).toFixed(1); }).join(" "), "class": "series-line", fill: "none" }));
    }
    pts.forEach(function (q) {
      var c = svg("circle", { cx: sx(q.t).toFixed(1), cy: sy(q.v).toFixed(1), r: opts.connect ? 2.5 : 5, "class": "pt pt-" + (q.kind || "manual") });
      c.appendChild(svg("title", {}, q.label || (clock(q.t) + ": " + q.v)));
      s.appendChild(c);
    });
    container.appendChild(s);
    return { points: pts.length };
  }

  window.NerdantCharts = { chart: chart, ticks: ticks };
})();
