// Procedural landscape for the offline library.
function landscape(c) {
  if (!c) return;
  const ctx = c.getContext("2d"),
    w = (c.width = 1800),
    h = (c.height = 540);
  let seed = 412,
    rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const fill = (g) => {
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, w, h);
    },
    gradient = (g, ...colors) => {
      colors.forEach((v, i) => g.addColorStop(i / (colors.length - 1), v));
      return g;
    };
  fill(
    gradient(
      ctx.createRadialGradient(1260, 390, 0, 1260, 390, 1010),
      "#ffc9da",
      "#9a73f6",
      "#41328b",
      "#1c1941",
      "#131220",
    ),
  );
  for (let i = 0; i < 1100; i++) {
    ctx.fillStyle = "rgba(255,255,255," + rand() + ")";
    const x = rand() * w,
      y = rand() * h,
      s = rand() * 1.8;
    ctx.fillRect(x, y, s, s);
    if (i % 90 === 0) {
      ctx.fillRect(x - 5, y, 11, 1);
      ctx.fillRect(x, y - 5, 1, 11);
    }
  }
  ctx.save();
  ctx.translate(1290, 217);
  ctx.rotate(-0.29);
  function rings(start, end) {
    for (let i = 0; i < 160; i++) {
      ctx.beginPath();
      let r = 333 + rand() * 202;
      ctx.ellipse(0, 0, r, r * 0.147, 0, start, end);
      ctx.strokeStyle = "rgba(222,208,255," + rand() * 0.42 + ")";
      ctx.lineWidth = rand() * 2;
      ctx.stroke();
    }
  }
  rings(Math.PI, 2 * Math.PI);
  ctx.beginPath();
  ctx.arc(0, 0, 178, 0, Math.PI * 2);
  ctx.shadowColor = "#ccc1ff";
  ctx.shadowBlur = 34;
  ctx.fillStyle = gradient(
    ctx.createRadialGradient(70, -64, 14, 40, -40, 235),
    "#171338",
    "#211849",
    "#36236b",
    "#8654c6",
    "#ffe7f8",
  );
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.save();
  ctx.clip();
  for (let i = 0; i < 1000; i++) {
    ctx.fillStyle = "rgba(204,164,255," + rand() * 0.044 + ")";
    ctx.fillRect(-200, rand() * 400 - 200, 400, rand() * 3);
  }
  ctx.restore();
  rings(0, Math.PI);
  ctx.restore();
  for (let k = 0; k < 5; k++) {
    let v = 0;
    ctx.beginPath();
    ctx.moveTo(0, h);
    for (let i = 0; i <= w; i += 3) {
      v = 0.96 * v + rand() * 12 - 6;
      let y =
        344 +
        k * 47 +
        v +
        32 * Math.sin(i / 98 + k) +
        11 * Math.sin(i / 25 + k) -
        Math.abs(i - 1260) * 0.19;
      ctx.lineTo(i, y);
    }
    ctx.lineTo(w, h);
    ctx.closePath();
    ctx.fillStyle = ["#6c4ca4", "#493780", "#34265e", "#201b43", "#121127"][k];
    ctx.fill();
  }
  fill(
    gradient(
      ctx.createLinearGradient(0, 0, 1170, 0),
      "#141426",
      "#15142af5",
      "#181636cf",
      "#17132e00",
    ),
  );
}
