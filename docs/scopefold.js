"use strict";

const groups = Array.from(document.querySelectorAll("tr[data-source]"), row => ({
  row,
  all: Number(row.dataset.all),
  policy: Number(row.dataset.policy),
  scope: Number(row.dataset.scope)
}));
const palette = ["#ff7952", "#a4ce9a", "#f0e7c9", "#486059"];
const canvas = document.querySelector("canvas");
const fold = document.querySelector("#fold");
const tally = document.querySelector("#total");
const formatter = new Intl.NumberFormat("en-US");
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
let metric = "all";
let depth = Number(fold.value) / 100;
let frame = 0;

// The grid shows aggregate counts. Within a source the dots have no individual identity.
const points = [];
const lastRow = Math.max(1, Math.ceil(groups.reduce((total, group) => total + group.all, 0) / 60) - 1);
for (const [group, counts] of groups.entries()) {
  for (let index = 0; index < counts.all; index++) {
    const position = points.length;
    const u = (position % 60) / 59 * 2 - 1;
    const v = Math.floor(position / 60) / lastRow * 2 - 1;
    const ridge = Math.sin(u * 5.4 + v * 1.65 + 0.45) * (0.68 + 0.32 * Math.cos(v * 1.8));
    points.push({ group, index, u, v, ridge });
  }
}

function colorIndex(point) {
  return point.index < groups[point.group][metric] ? point.group : 3;
}

function makeWebGLRenderer(gl) {
  const program = gl.createProgram();
  const sources = [
    [gl.VERTEX_SHADER, `
      attribute vec3 shape;
      attribute vec3 ink;
      uniform float depth;
      uniform vec2 scale;
      uniform float size;
      varying vec3 color;
      void main() {
        float x = 214.0 * shape.x + 51.0 * shape.y * depth;
        float y = 90.0 * shape.y - (32.0 * shape.x + 48.0 * shape.z) * depth;
        gl_Position = vec4(x * scale.x, -y * scale.y, 0.0, 1.0);
        gl_PointSize = size;
        color = ink;
      }`],
    [gl.FRAGMENT_SHADER, `
      precision mediump float;
      varying vec3 color;
      void main() {
        float radius = length(gl_PointCoord - vec2(0.5));
        float alpha = 1.0 - smoothstep(0.31, 0.5, radius);
        gl_FragColor = vec4(color, alpha);
      }`]
  ];
  for (const [type, source] of sources) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
    gl.deleteShader(shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error("Could not link the dot renderer");
  gl.useProgram(program);
  function attribute(name) {
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    const location = gl.getAttribLocation(program, name);
    gl.enableVertexAttribArray(location);
    gl.vertexAttribPointer(location, 3, gl.FLOAT, false, 0, 0);
    return buffer;
  }
  attribute("shape");
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(points.flatMap(p => [p.u, p.v, p.ridge])), gl.STATIC_DRAW);
  const inks = attribute("ink");
  const rgb = palette.map(hex => hex.slice(1).match(/../g).map(value => parseInt(value, 16) / 255));
  const scaleLocation = gl.getUniformLocation(program, "scale");
  const depthLocation = gl.getUniformLocation(program, "depth");
  const sizeLocation = gl.getUniformLocation(program, "size");
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
  let lastMetric;
  return (width, height, unit) => {
    if (lastMetric !== metric) {
      gl.bindBuffer(gl.ARRAY_BUFFER, inks);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(points.flatMap(p => rgb[colorIndex(p)])), gl.DYNAMIC_DRAW);
      lastMetric = metric;
    }
    gl.viewport(0, 0, width, height);
    gl.clearColor(23 / 255, 44 / 255, 41 / 255, 1);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform2f(scaleLocation, 2 * unit / width, 2 * unit / height);
    gl.uniform1f(depthLocation, depth);
    gl.uniform1f(sizeLocation, Math.max(1.2, 2.9 * unit));
    gl.drawArrays(gl.POINTS, 0, points.length);
  };
}

function makeFlatRenderer(context) {
  return (width, height, unit) => {
    context.clearRect(0, 0, width, height);
    for (const point of points) {
      const x = 214 * point.u + 51 * point.v * depth;
      const y = 90 * point.v - (32 * point.u + 48 * point.ridge) * depth;
      context.fillStyle = palette[colorIndex(point)];
      context.beginPath();
      context.arc(width / 2 + x * unit, height / 2 + y * unit, Math.max(.6, 1.2 * unit), 0, 2 * Math.PI);
      context.fill();
    }
  };
}

let surface = canvas;
let paint;
function useFlatCanvas() {
  surface = canvas.cloneNode(false);
  canvas.replaceWith(surface);
  const context = surface.getContext("2d");
  paint = context ? makeFlatRenderer(context) : null;
  if (!paint) surface.closest("figure").hidden = true;
}

try {
  const gl = canvas.getContext("webgl", { alpha: false, antialias: true });
  if (gl) {
    paint = makeWebGLRenderer(gl);
    canvas.addEventListener("webglcontextlost", event => {
      event.preventDefault();
      useFlatCanvas();
      draw();
    }, { once: true });
  } else useFlatCanvas();
} catch {
  useFlatCanvas();
}

function draw() {
  if (!paint) return;
  const rect = surface.getBoundingClientRect();
  const density = Math.min(window.devicePixelRatio || 1, 2);
  const width = Math.max(1, Math.round(rect.width * density));
  const height = Math.max(1, Math.round(rect.height * density));
  if (surface.width !== width) surface.width = width;
  if (surface.height !== height) surface.height = height;
  paint(width, height, Math.min(width / 596, height / 350));
}

function easeFold() {
  const target = Number(fold.value) / 100;
  const remaining = target - depth;
  depth = reducedMotion.matches || Math.abs(remaining) < .002 ? target : depth + remaining * .28;
  draw();
  frame = depth === target ? 0 : requestAnimationFrame(easeFold);
}

fold.addEventListener("input", () => {
  if (!frame) frame = requestAnimationFrame(easeFold);
});
document.querySelector("fieldset").addEventListener("change", event => {
  metric = event.target.value;
  let sum = 0;
  for (const group of groups) {
    group.row.lastElementChild.textContent = formatter.format(group[metric]);
    sum += group[metric];
  }
  tally.textContent = formatter.format(sum);
  draw();
});
window.addEventListener("resize", draw);
if (typeof ResizeObserver !== "undefined") new ResizeObserver(draw).observe(document.querySelector(".plate"));
draw();
