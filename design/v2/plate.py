"""Doré's rose as a component: the markup, the two masks, and the script that pauses it off screen.

Shared by the landing (landing.py) and the app screens (screens.py, more.py). See plate.css for the states.
"""

import build as b

RINGS = '<i class="out"></i><i class="rd"></i><i class="rc"></i><i class="rb"></i><i class="ra"></i><i class="core"></i>'


def plate(state: str = "", gl: bool = False) -> str:
    """The rose: a still outer field, four bands that turn, the light, and the two figures in red.

    `state` is "" (full), "void", "lost" or "off". With `gl`, a fragment shader takes over where WebGL is
    available (see GL_JS); the masked layers stay as the fallback. The plate is decoration: the words beside it
    carry the meaning.
    """
    return f'<div class="plate {state}" aria-hidden="true"{" data-gl" if gl else ""}>{RINGS}<i class="pair"></i></div>'


def data_uri(name: str) -> str:
    """An SVG from art/ as a CSS url(): the page is opened from disk, where a mask must be same-origin."""
    svg = (b.HERE / "art" / name).read_text().strip().replace('"', "'")
    return 'url("data:image/svg+xml,' + svg.replace("%", "%25").replace("#", "%23").replace("<", "%3C").replace(">", "%3E") + '")'


def css() -> str:
    return (b.HERE / "plate.css").read_text() + f":root {{ --rose: {data_uri('rose.svg')}; --pair: {data_uri('pair.svg')}; }}"


JS = """
// a plate turns only while its frame is on screen
const seen = new IntersectionObserver((entries) => { for (const en of entries) en.target.classList.toggle('live', en.isIntersecting); }, {rootMargin: '200px'});
for (const frame of document.querySelectorAll('.screen:has(.plate)')) seen.observe(frame);
"""

# The hero plate drawn by a fragment shader. Same picture as the CSS layers (the bands and their periods are the
# same numbers), plus what CSS cannot do: the ink is lit by a lamp that follows the pointer, a slow wave of light
# leaves the centre, and sparks drift out of it. One texture, one draw call, device pixel ratio capped at 1.5,
# stopped while off screen or in a hidden tab; one still frame under reduced motion.
GL_JS = r"""
(() => {
  const q = new URLSearchParams(location.search);
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches || q.has('t');
  const raw = getComputedStyle(document.documentElement).getPropertyValue('--rose').trim();
  const art = raw.slice(raw.indexOf('"') + 1, raw.lastIndexOf('"'));
  const VERT = 'attribute vec2 p; varying vec2 uv; void main() { uv = vec2(p.x * .5 + .5, .5 - p.y * .5); gl_Position = vec4(p, 0., 1.); }';
  const FRAG = `
    precision highp float;
    uniform sampler2D tex; uniform float t; uniform vec3 ptr; uniform float px;
    varying vec2 uv;
    const vec2 C = vec2(.4894, .5391);   // the light, in plate widths
    const float A = 1.228;               // the plate is this much taller than wide
    const vec3 PAPER = vec3(.906, .922, .894), WARM = vec3(1., .93, .8), EMBER = vec3(.957, .329, .243);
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
  for (const plate of document.querySelectorAll('.plate[data-gl]')) {
    const canvas = document.createElement('canvas');
    const gl = canvas.getContext('webgl', {premultipliedAlpha: true, antialias: false});
    if (!gl || !art) continue;
    const ratio = Math.min(devicePixelRatio || 1, 1.5);
    const w = Math.round(plate.offsetWidth * ratio), h = Math.round(plate.offsetHeight * ratio);
    if (!w || !h) continue;
    const img = new Image();
    img.onload = () => {
      const flat = document.createElement('canvas'); flat.width = w; flat.height = h;
      flat.getContext('2d').drawImage(img, 0, 0, w, h);
      const shader = (type, code) => { const sh = gl.createShader(type); gl.shaderSource(sh, code); gl.compileShader(sh); return sh; };
      const prog = gl.createProgram();
      gl.attachShader(prog, shader(gl.VERTEX_SHADER, VERT)); gl.attachShader(prog, shader(gl.FRAGMENT_SHADER, FRAG)); gl.linkProgram(prog);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return;
      canvas.className = 'shade'; canvas.width = w; canvas.height = h;
      gl.useProgram(prog); gl.viewport(0, 0, w, h);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
      const loc = gl.getAttribLocation(prog, 'p'); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
      gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, flat);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
      const U = (n) => gl.getUniformLocation(prog, n);
      gl.uniform1f(U('px'), 1 / plate.offsetWidth);
      plate.prepend(canvas); plate.classList.add('gl-on');
      // the lamp: eased towards the pointer, and faded in and out with it
      const lamp = {x: .3, y: .4, on: 0, tx: .3, ty: .4, to: q.has('lamp') ? 1 : 0};
      const stage = plate.closest('.hero, .screen') || plate;
      stage.addEventListener('pointermove', (ev) => { const b = plate.getBoundingClientRect(); lamp.tx = (ev.clientX - b.left) / b.width; lamp.ty = (ev.clientY - b.top) / b.width; lamp.to = 1; });
      stage.addEventListener('pointerleave', () => { lamp.to = 0; });
      const draw = (sec) => {
        lamp.x += (lamp.tx - lamp.x) * .12; lamp.y += (lamp.ty - lamp.y) * .12; lamp.on += (lamp.to - lamp.on) * .08;
        gl.uniform1f(U('t'), sec); gl.uniform3f(U('ptr'), lamp.x, lamp.y, lamp.on);
        gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      };
      if (still) { lamp.on = lamp.to; lamp.x = lamp.tx; lamp.y = lamp.ty; draw(20 + (+q.get('t') || 0)); return; }
      let seen = true, raf = 0;
      const tick = (ms) => { raf = 0; if (!seen || document.hidden) return; draw(20 + ms / 1000); raf = requestAnimationFrame(tick); };
      const wake = () => { if (!raf) raf = requestAnimationFrame(tick); };
      new IntersectionObserver(([en]) => { seen = en.isIntersecting; wake(); }).observe(plate);
      document.addEventListener('visibilitychange', wake);
      wake();
    };
    img.src = art.replace('viewBox=', `width='${w}' height='${h}' viewBox=`);
  }
})();
"""
