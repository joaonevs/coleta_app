import { launch, sleep, clickText, BASE } from "./lib.mjs";
const { browser, page, errors } = await launch();
const R = []; const ok = (n, d = "") => { R.push(["OK ", n, d]); console.log("OK  ", n, d); }; const bad = (n, e) => { R.push(["ERRO", n, e]); console.log("ERRO", n, "->", e); };
const step = async (n, fn) => { try { const d = await fn(); ok(n, d ?? ""); } catch (e) { bad(n, e.message.split("\n")[0]); try { await page.screenshot({ path: `fail-${n.replace(/\W+/g, "_")}.png` }); } catch {} } };
const go = async (h) => { await page.goto(`${BASE}/#/${h}`); await sleep(900); };
const txt = (sel) => page.$eval(sel, (e) => e.textContent.trim());
await page.goto(BASE, { waitUntil: "networkidle0" });
await page.type("input[type=password]", "chave-de-teste"); await clickText(page, "button", "Entrar");
await page.waitForSelector(".sidebar", { timeout: 8000 }); await sleep(800);

await step("painel", async () => { await page.screenshot({ path: "p1-painel.png" }); return `${await page.$$eval(".stat", (s) => s.length)} cartões; barras: ${await page.$$eval(".bar", (b) => b.length)}`; });
await step("documentos: busca", async () => { await go("documentos"); await page.type("input[type=search]", "markdown"); await sleep(1400); const n = await page.$$eval("tbody tr.click", (r) => r.length); await page.screenshot({ path: "p2-documentos.png" }); if (!n) throw new Error("nenhum resultado"); return `${n} linhas`; });
await step("documentos: gaveta", async () => { await page.click("tbody tr.click"); await page.waitForSelector(".drawer .textbox"); await sleep(500); await page.screenshot({ path: "p3-doc-gaveta.png" }); const v = await page.$$eval(".drawer .list-item", (x) => x.length); await page.keyboard.press("Escape"); await sleep(300); return `versões listadas: ${v}`; });
await step("fontes", async () => { await go("fontes"); await page.screenshot({ path: "p4-fontes.png" }); return `${await page.$$eval("tbody tr", (r) => r.length)} fonte(s)`; });
await step("pesquisas: descoberta", async () => { await go("pesquisas"); await page.screenshot({ path: "p5-pesquisas.png" }); await clickText(page, "button", "Executar descoberta"); await sleep(1200); const t = await page.$$eval(".toast", (x) => x.map((e) => e.textContent)); return t.join(" | "); });
await step("verificação: lista", async () => { await go("verificacao"); await sleep(500); await page.screenshot({ path: "p6-verificacao.png" }); return `${await page.$$eval("tbody tr.click", (r) => r.length)} afirmações`; });
await step("verificação: série como evidência", async () => {
  await clickText(page, "tbody tr.click td", "IPCA"); await page.waitForSelector(".drawer blockquote"); await sleep(400);
  await clickText(page, ".drawer .tab", "De séries"); await clickText(page, ".drawer button", "Sugerir séries"); await page.waitForSelector(".drawer input[type=radio]", { timeout: 6000 });
  await page.click(".drawer input[type=radio]"); await sleep(300);
  const prefill = await page.$$eval(".drawer .form-grid input[type=text]", (i) => i.map((x) => x.value));
  await clickText(page, ".drawer button", "Registrar evidência da série"); await page.waitForSelector(".drawer .ev.contradicao, .drawer .ev.apoio", { timeout: 6000 }); await sleep(500);
  await page.screenshot({ path: "p7-claim-serie.png" }); return `pré-preenchido período/valor: ${prefill.join(" / ")}`; });
await step("verificação: revisão humana", async () => {
  await page.keyboard.press("Escape"); await sleep(300); await clickText(page, ".tab", "Fila de revisão"); await sleep(900);
  await page.screenshot({ path: "p8-revisao.png" });
  const n = await page.$$eval(".card .btn-primary", (b) => b.length);
  await page.type('input[placeholder="Seu nome"]', "Ana Revisora"); await page.type("textarea", "Conferi o edital original e o valor confere.");
  await clickText(page, "button", "Registrar decisão"); await sleep(1200);
  return `cartões de revisão: ${n}; toast: ${(await page.$$eval(".toast", (x) => x.map((e) => e.textContent))).join("|")}`; });
await step("dados: séries e gráfico", async () => { await go("dados"); await sleep(600); await page.screenshot({ path: "p9-dados.png" }); await clickText(page, "tbody tr.click td", "IPCA"); await page.waitForSelector(".drawer svg", { timeout: 6000 }); await sleep(500); await page.screenshot({ path: "p10-serie.png" }); const pts = await page.$$eval(".drawer svg circle", (c) => c.length); await page.keyboard.press("Escape"); return `pontos no gráfico: ${pts}`; });
await step("assistente: pergunta sem cobertura", async () => {
  await go("assistente"); await page.type("textarea", "Qual foi o orçamento federal de 2026?"); await page.keyboard.press("Enter");
  await page.waitForSelector(".sugg-box", { timeout: 40000 }); await sleep(600); await page.screenshot({ path: "p11-assistente-sugestoes.png" });
  const sug = await page.$$eval(".sugg", (s) => s.map((e) => e.querySelector("b").textContent + " [" + [...e.querySelectorAll(".badge")].map((b) => b.textContent).join(", ") + "]"));
  return "sugestões: " + sug.join(" ; "); });
await step("assistente: cadastrar sugestão (com confirmação)", async () => {
  const boxes = await page.$$(".sugg input[type=checkbox]"); const labels = await page.$$eval(".sugg", (s) => s.map((e) => e.querySelector("b").textContent));
  const gi = labels.indexOf("GitHub"); if (gi < 0) throw new Error("GitHub não foi sugerido: " + labels.join(","));
  for (let i = 0; i < boxes.length; i++) { const checked = await boxes[i].evaluate((b) => b.checked); if ((i === gi) !== checked) await boxes[i].click(); }
  const collect = await page.evaluateHandle(() => [...document.querySelectorAll(".sugg-box label.check")].find((l) => l.textContent.includes("Coletar logo")).querySelector("input"));
  if (await collect.evaluate((i) => i.checked)) await collect.click();
  await clickText(page, ".sugg-box button", "Sim, cadastrar"); await page.waitForSelector(".modal", { timeout: 4000 }); await sleep(300);
  await page.screenshot({ path: "p12-confirmacao.png" });
  await clickText(page, ".modal-foot button", "Sim, cadastrar"); await sleep(5000);
  await page.screenshot({ path: "p13-cadastrado.png" });
  return "resultado: " + (await page.$$eval(".sugg .strong", (e) => e.map((x) => x.textContent))).join(" | "); });
await step("assistente: resposta com citações", async () => {
  await page.type("textarea", "which packages mention python markdown?"); await page.keyboard.press("Enter");
  await page.waitForSelector(".msg.bot:last-of-type .cite, .msg.bot .cite", { timeout: 40000 }); await sleep(700);
  const cites = await page.$$eval(".msg.bot .bubble .cite", (c) => c.map((x) => x.textContent));
  await page.evaluate(() => { const b = [...document.querySelectorAll(".msg.bot .bubble .cite")].pop(); b.click(); }); await sleep(900);
  await page.screenshot({ path: "p14-assistente-citacoes.png" });
  const src = await page.$$eval(".sources-box .src", (s) => s.length); return `marcadores: ${cites.join(",")}; fontes listadas: ${src}`; });
await step("fontes: nova base aparece", async () => { await go("fontes"); const names = await page.$$eval("tbody tr td:first-child .cell-title", (t) => t.map((x) => x.textContent)); if (!names.includes("GitHub")) throw new Error("GitHub ausente: " + names); return names.join(", "); });
await step("configurações", async () => { await go("configuracoes"); await page.screenshot({ path: "p15-config.png" }); return await page.$$eval(".kv dd .badge", (b) => b.map((x) => x.textContent).join(" | ")); });
await step("tema escuro", async () => { await go("painel"); await page.click('button[aria-label="Tema escuro"]'); await sleep(400); await page.screenshot({ path: "p16-escuro.png" }); await page.click('button[aria-label="Tema claro"]'); });
await page.setViewport({ width: 390, height: 844 });
await step("celular", async () => { await go("fontes"); await page.screenshot({ path: "p17-celular.png" }); await page.click('button[aria-label="Abrir menu"]'); await sleep(400); await page.screenshot({ path: "p18-celular-menu.png" }); const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 2); return overflow ? "AVISO: rolagem horizontal da página" : "sem rolagem horizontal"; });
console.log("\nERROS DE CONSOLE/PÁGINA:", errors.length ? errors : "nenhum");
console.log(`\n${R.filter((r) => r[0] === "OK ").length} passos ok, ${R.filter((r) => r[0] === "ERRO").length} com erro`);
await browser.close();
