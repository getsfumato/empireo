/** The hero plate drawn by a fragment shader. Same picture as the CSS layers (the bands and their periods are the
 * same numbers), plus a lamp that follows the pointer, a slow wave of light leaving the centre, and sparks drifting
 * out of it. One texture, one draw call, device pixel ratio capped at 1.5, stopped while off screen or in a hidden
 * tab; one still frame under reduced motion. Resolves to a function that tears it down, or to null when WebGL or the
 * art is not available (the layers stay). */
const VERT = "attribute vec2 p; varying vec2 uv; void main() { uv = vec2(p.x * .5 + .5, .5 - p.y * .5); gl_Position = vec4(p, 0., 1.); }";
const FRAG = `
  precision highp float;
  uniform sampler2D tex; uniform float t; uniform vec3 ptr; uniform float px;
  varying vec2 uv;
  const vec2 C = vec2(.4894, .5391);   // the light, in plate widths
  const float A = 1.228;               // the plate is this much taller than wide
  uniform vec3 PAPER, WARM, EMBER;
  float hash(float n) { return fract(sin(n * 127.1) * 43758.5453); }
  void main() {
    vec2 p = vec2(uv.x, uv.y * A), d = p - C;
    float r = length(d);
    float turn = r < .1 ? 0. : r < .19 ? 1. / 150. : r < .245 ? 1. / 240. : r < .32 ? 1. / 400. : r < .375 ? 1. / 640. : 0.;
    float a = -6.2831853 * turn * t, s = sin(a), c = cos(a);
    vec2 src = C + vec2(c * d.x - s * d.y, s * d.x + c * d.y);
    float ink = texture2D(tex, vec2(src.x, src.y / A)).a * (r < .375 ? 1. : .86);
    vec2 l = p - ptr.xy;
    float lamp = ptr.z * exp(-dot(l, l) / .028);
    float wave = .5 + .5 * sin(r * 34. - t * .8);
    float glow = exp(-r * r / .02);
    float lit = min(.86 + .06 * wave * smoothstep(.5, .1, r) + .1 * glow + .2 * lamp, 1.08);
    vec3 rgb = mix(PAPER, WARM, clamp(lamp * .7 + glow * .25, 0., 1.)) * lit * ink;
    float alpha = ink;
    float halo = (.07 + .03 * sin(t * .6)) * exp(-r * r / .008) + .05 * lamp;
    rgb += WARM * halo * (1. - alpha); alpha += halo * (1. - alpha);
    for (int i = 0; i < 26; i++) {
      float f = float(i), life = 7. + 6. * hash(f), k = fract(t / life + hash(f + 9.));
      float th = 6.2831853 * hash(f + 3.) + k * (hash(f + 5.) - .5) * 1.6;
      vec2 at = C + (.03 + k * (.3 + .2 * hash(f + 7.))) * vec2(cos(th), sin(th));
      float size = px * (1.1 + 1.3 * hash(f + 11.));
      float e = exp(-dot(p - at, p - at) / (size * size)) * sin(3.14159 * k) * (.65 + .35 * sin(t * 3. + f));
      rgb += mix(EMBER, WARM, .3) * e * (1. - .5 * alpha); alpha += e * (1. - alpha);
    }
    gl_FragColor = vec4(min(rgb, vec3(1.)), min(alpha, 1.));
  }`;

const ART = "/art/rose.svg";

/** The rose as a bitmap of exactly the size the plate is drawn at. An SVG with only a viewBox has no size of its own
 * for a canvas, so the size is written into it first. */
async function raster(width: number, height: number, signal: AbortSignal): Promise<HTMLCanvasElement | null> {
  const response = await fetch(ART, { signal });
  if (!response.ok) return null;
  const svg = (await response.text()).replace("viewBox=", `width="${width}" height="${height}" viewBox=`);
  const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
  try {
    const img = new Image();
    img.decoding = "async";
    img.src = url;
    await img.decode();
    const flat = document.createElement("canvas");
    flat.width = width;
    flat.height = height;
    flat.getContext("2d")?.drawImage(img, 0, 0, width, height);
    return flat;
  } finally {
    URL.revokeObjectURL(url);
  }
}

export async function startShade(plate: HTMLElement, signal: AbortSignal): Promise<(() => void) | null> {
  const canvas = document.createElement("canvas");
  // the drawing buffer is kept so the picture survives while no frame is being drawn (a hidden tab, reduced motion)
  const gl = canvas.getContext("webgl", { premultipliedAlpha: true, antialias: false, preserveDrawingBuffer: true });
  if (!gl) return null;
  const ratio = Math.min(window.devicePixelRatio || 1, 1.5);
  const width = Math.round(plate.offsetWidth * ratio);
  const height = Math.round(plate.offsetHeight * ratio);
  if (!width || !height) return null;
  const flat = await raster(width, height, signal);
  if (!flat || signal.aborted) return null;

  const compile = (type: number, code: string) => {
    const shader = gl.createShader(type)!;
    gl.shaderSource(shader, code);
    gl.compileShader(shader);
    return shader;
  };
  const program = gl.createProgram()!;
  gl.attachShader(program, compile(gl.VERTEX_SHADER, VERT));
  gl.attachShader(program, compile(gl.FRAGMENT_SHADER, FRAG));
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null;

  canvas.className = "shade";
  canvas.width = width;
  canvas.height = height;
  gl.useProgram(program);
  const palette = getComputedStyle(plate);
  for (const [name, token] of Object.entries({ PAPER: "--lit", WARM: "--vermilion-pale", EMBER: "--vermilion-lit" })) {
    const hex = palette.getPropertyValue(token).trim();
    if (!/^#[0-9a-f]{6}$/i.test(hex)) return null;
    const rgb = Number.parseInt(hex.slice(1), 16);
    gl.uniform3f(gl.getUniformLocation(program, name), (rgb >> 16) / 255, ((rgb >> 8) & 255) / 255, (rgb & 255) / 255);
  }
  gl.viewport(0, 0, width, height);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  const position = gl.getAttribLocation(program, "p");
  gl.enableVertexAttribArray(position);
  gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, flat);
  for (const [key, value] of [
    [gl.TEXTURE_MIN_FILTER, gl.LINEAR],
    [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
    [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE],
    [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
  ]) {
    gl.texParameteri(gl.TEXTURE_2D, key, value);
  }
  const uniform = { t: gl.getUniformLocation(program, "t"), ptr: gl.getUniformLocation(program, "ptr"), px: gl.getUniformLocation(program, "px") };
  gl.uniform1f(uniform.px, 1 / plate.offsetWidth);
  plate.prepend(canvas);

  // the lamp: eased towards the pointer, and faded in and out with it
  const lamp = { x: 0.3, y: 0.4, on: 0, tx: 0.3, ty: 0.4, to: 0 };
  const stage = plate.closest<HTMLElement>(".hero") ?? plate;
  const onMove = (event: PointerEvent) => {
    const box = plate.getBoundingClientRect();
    lamp.tx = (event.clientX - box.left) / box.width;
    lamp.ty = (event.clientY - box.top) / box.width;
    lamp.to = 1;
  };
  const onLeave = () => {
    lamp.to = 0;
  };
  const draw = (seconds: number) => {
    lamp.x += (lamp.tx - lamp.x) * 0.12;
    lamp.y += (lamp.ty - lamp.y) * 0.12;
    lamp.on += (lamp.to - lamp.on) * 0.08;
    gl.uniform1f(uniform.t, seconds);
    gl.uniform3f(uniform.ptr, lamp.x, lamp.y, lamp.on);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  };
  const end = () => {
    canvas.remove();
    gl.getExtension("WEBGL_lose_context")?.loseContext();
  };

  // one frame straight away: a tab opened in the background runs no animation frames, and the layers are about to
  // be hidden behind this canvas
  draw(20);
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return end;

  let seen = true;
  let frame = 0;
  const tick = (ms: number) => {
    frame = 0;
    if (!seen || document.hidden) return;
    draw(20 + ms / 1000);
    frame = requestAnimationFrame(tick);
  };
  const wake = () => {
    if (!frame) frame = requestAnimationFrame(tick);
  };
  const observer = new IntersectionObserver(([entry]) => {
    seen = entry.isIntersecting;
    wake();
  });
  observer.observe(plate);
  stage.addEventListener("pointermove", onMove);
  stage.addEventListener("pointerleave", onLeave);
  document.addEventListener("visibilitychange", wake);
  wake();
  return () => {
    observer.disconnect();
    stage.removeEventListener("pointermove", onMove);
    stage.removeEventListener("pointerleave", onLeave);
    document.removeEventListener("visibilitychange", wake);
    if (frame) cancelAnimationFrame(frame);
    end();
  };
}
