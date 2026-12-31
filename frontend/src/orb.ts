const vertexSource = `
attribute vec2 a_position;
varying vec2 v_position;
void main() {
  v_position = a_position;
  gl_Position = vec4(a_position, 0.0, 1.0);
}`;

const fragmentSource = `
precision highp float;
varying vec2 v_position;
uniform float u_time;
uniform float u_pixel;

mat3 turn(float a, float b) {
  float ca = cos(a), sa = sin(a), cb = cos(b), sb = sin(b);
  return mat3(cb, sa * sb, -ca * sb, 0.0, ca, sa, sb, -sa * cb, ca * cb);
}

// A broad translucent ribbon with one fine, luminous edge on the sphere.
vec3 ribbon(vec3 n, vec3 axis, float width) {
  float d = dot(n, axis);
  float edge = exp(-abs(d) * 100.0);
  float silk = exp(-pow((d - width * 0.40) / width, 2.0) * 2.0);
  float light = 0.18 + 0.82 * pow(max(n.z, 0.0), 0.45);
  return vec3(0.12, 0.29, 0.78) * silk * light * 0.68
       + vec3(0.64, 0.80, 1.0) * edge * light * 1.18;
}

void main() {
  vec2 p = v_position * 1.24;
  float rr = dot(p, p);
  float r = sqrt(rr);
  float halo = exp(-max(r - 0.98, 0.0) * 13.0) * 0.12;
  if (rr > 1.0) {
    float alpha = halo * (1.0 - smoothstep(1.0, 1.24, r));
    gl_FragColor = vec4(vec3(0.035, 0.11, 0.43) * alpha, alpha);
    return;
  }
  vec3 n = vec3(p, sqrt(max(0.0, 1.0 - rr)));
  mat3 rotation = turn(0.15 + u_time * 0.11, -0.65 + u_time * 0.07);
  vec3 a = rotation * normalize(vec3(-0.30, 0.84, 0.45));
  vec3 b = rotation * normalize(vec3(-0.12, 0.62, -0.66));
  vec3 color = vec3(0.004, 0.010, 0.031);
  color += ribbon(n, a, 0.35);
  color += ribbon(n, b, 0.26) * 0.78;
  // Back faces stay faint: the object reads as glass, rather than wire rings.
  vec3 back = vec3(p, -n.z);
  color += (ribbon(back, a, 0.35) + ribbon(back, b, 0.26)) * 0.12;
  float fresnel = pow(1.0 - n.z, 3.2);
  float key = pow(max(dot(n, normalize(vec3(-0.72, 0.55, 0.12))), 0.0), 6.0);
  color += vec3(0.08, 0.20, 0.57) * fresnel * 0.32;
  color += vec3(0.63, 0.80, 1.0) * fresnel * key * 2.5;
  float rim = exp(-abs(1.0 - r) / (u_pixel * 1.6));
  color += vec3(0.32, 0.50, 0.90) * rim * (0.12 + key * 1.2);
  float alpha = 1.0 - smoothstep(1.0 - u_pixel * 1.5, 1.0, r);
  gl_FragColor = vec4(color * alpha, alpha);
}`;

/** Decorative only: one GPU draw, no React updates or layout work per frame. */
export function startOrb(canvas: HTMLCanvasElement, dim: boolean) {
  const gl = canvas.getContext("webgl", {
    alpha: true,
    antialias: false,
    depth: false,
    stencil: false,
    premultipliedAlpha: true,
    powerPreference: "low-power",
  });
  if (!gl) return;
  const compile = (type: number, source: string) => {
    const shader = gl.createShader(type);
    if (!shader) return null;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (gl.getShaderParameter(shader, gl.COMPILE_STATUS)) return shader;
    gl.deleteShader(shader);
    return null;
  };
  const vertex = compile(gl.VERTEX_SHADER, vertexSource);
  const fragment = compile(gl.FRAGMENT_SHADER, fragmentSource);
  const program = gl.createProgram();
  if (!vertex || !fragment || !program) {
    if (vertex) gl.deleteShader(vertex);
    if (fragment) gl.deleteShader(fragment);
    if (program) gl.deleteProgram(program);
    return;
  }
  gl.attachShader(program, vertex);
  gl.attachShader(program, fragment);
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    gl.deleteProgram(program);
    gl.deleteShader(vertex);
    gl.deleteShader(fragment);
    return;
  }
  const buffer = gl.createBuffer();
  if (!buffer) {
    gl.deleteProgram(program);
    gl.deleteShader(vertex);
    gl.deleteShader(fragment);
    return;
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(
    gl.ARRAY_BUFFER,
    new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]),
    gl.STATIC_DRAW,
  );
  gl.useProgram(program);
  const position = gl.getAttribLocation(program, "a_position");
  gl.enableVertexAttribArray(position);
  gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
  const time = gl.getUniformLocation(program, "u_time");
  const pixel = gl.getUniformLocation(program, "u_pixel");
  const media = window.matchMedia("(prefers-reduced-motion: reduce)");
  let frame = 0,
    elapsed = 0,
    previous = 0,
    stopped = false,
    contextLost = false;
  const draw = (now: number) => {
    if (stopped || contextLost || gl.isContextLost()) return;
    if (previous) elapsed += Math.min(now - previous, 50) / 1000;
    previous = now;
    gl.uniform1f(time, media.matches || dim ? 0 : elapsed);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    canvas.dataset.ready = "true";
    if (!media.matches && !dim && !document.hidden)
      frame = requestAnimationFrame(draw);
  };
  const restart = () => {
    cancelAnimationFrame(frame);
    previous = 0;
    if (!document.hidden) draw(performance.now());
  };
  const resize = () => {
    const size = Math.max(
      1,
      Math.round(
        canvas.clientWidth *
          Math.min(Math.max(window.devicePixelRatio || 1, 1.5), 2),
      ),
    );
    if (canvas.width !== size || canvas.height !== size) {
      canvas.width = size;
      canvas.height = size;
      gl.viewport(0, 0, size, size);
      gl.uniform1f(pixel, 2.48 / size);
    }
    restart();
  };
  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  resize();
  const lost = (event: Event) => {
    event.preventDefault();
    contextLost = true;
    cancelAnimationFrame(frame);
    delete canvas.dataset.ready;
  };
  // Remounting the decorative canvas after restoration is unnecessary; keep fallback.
  canvas.addEventListener("webglcontextlost", lost);
  media.addEventListener("change", restart);
  document.addEventListener("visibilitychange", restart);
  return () => {
    stopped = true;
    cancelAnimationFrame(frame);
    observer.disconnect();
    media.removeEventListener("change", restart);
    document.removeEventListener("visibilitychange", restart);
    canvas.removeEventListener("webglcontextlost", lost);
    delete canvas.dataset.ready;
    gl.deleteBuffer(buffer);
    gl.deleteProgram(program);
    gl.deleteShader(vertex);
    gl.deleteShader(fragment);
  };
}
