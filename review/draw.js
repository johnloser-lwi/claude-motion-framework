"use strict";
// Normalized drawings shared by the clip and full timeline players.
function drawShapes(g, W, H, shapes, clear) {
  if (clear) g.clearRect(0, 0, W, H);
  for (const s of shapes) {
    const lw = Math.max(2, s.w * H);
    g.save();
    g.strokeStyle = s.color;
    g.fillStyle = s.color;
    g.lineWidth = lw;
    g.lineCap = "round";
    g.lineJoin = "round";
    g.shadowColor = "rgba(0,0,0,.55)";
    g.shadowBlur = lw * 1.2;
    const P = s.pts.map(([x, y]) => [x * W, y * H]);
    const [a, b] = [P[0], P[P.length - 1]];
    g.beginPath();
    if (s.tool === "pen") {
      P.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y)));
      g.stroke();
    } else if (s.tool === "rect") {
      g.strokeRect(Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.abs(b[0] - a[0]), Math.abs(b[1] - a[1]));
    } else if (s.tool === "ellipse") {
      g.ellipse(
        (a[0] + b[0]) / 2,
        (a[1] + b[1]) / 2,
        Math.abs(b[0] - a[0]) / 2 || 1,
        Math.abs(b[1] - a[1]) / 2 || 1,
        0,
        0,
        Math.PI * 2,
      );
      g.stroke();
    } else if (s.tool === "arrow") {
      g.moveTo(a[0], a[1]);
      g.lineTo(b[0], b[1]);
      g.stroke();
      const ang = Math.atan2(b[1] - a[1], b[0] - a[0]),
        hl = Math.max(lw * 4, 14);
      g.beginPath();
      g.moveTo(b[0], b[1]);
      g.lineTo(b[0] - hl * Math.cos(ang - 0.45), b[1] - hl * Math.sin(ang - 0.45));
      g.lineTo(b[0] - hl * Math.cos(ang + 0.45), b[1] - hl * Math.sin(ang + 0.45));
      g.closePath();
      g.fill();
    }
    g.restore();
  }
}
