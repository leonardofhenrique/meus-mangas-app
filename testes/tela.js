// Testes da tela, rodados dentro do painel de teste pelo Edge invisivel.
// Cada verificacao vira {nome, ok, detalhe}; no fim tudo volta para o Python em /__resultado.
(async () => {
  const resultados = [];
  const espera = ms => new Promise(r => setTimeout(r, ms));
  const checar = (nome, ok, detalhe) => resultados.push({ nome, ok: !!ok, detalhe: ok ? '' : JSON.stringify(detalhe) });
  const tentar = async (nome, fn) => { try { await fn(); } catch (e) { checar(nome, false, 'erro: ' + e.message); } };
  const enviar = () => fetch('/__resultado', { method: 'POST', body: JSON.stringify({ resultados, erros: window.__erros || [] }) });

  // espera o painel carregar os dados
  for (let i = 0; i < 100 && !(typeof dados !== 'undefined' && dados && dados.titulos); i++) await espera(100);
  if (typeof dados === 'undefined' || !dados) { checar('painel carregou os dados', false, 'dados não chegaram'); return enviar(); }
  checar('painel carregou os dados', dados.titulos.length === 6, dados.titulos.length);
  await espera(300);

  await tentar('versão no rodapé', async () => {
    const t = $('rodape').textContent;
    checar('versão no rodapé', /Meus mangás v\d+\.\d+\b/.test(t) && !/v\d+\.\d+\.0\b/.test(t), t.slice(-40));
  });

  await tentar('colar lista (vírgulas e faixas)', async () => {
    const lista = 'Volume - Capitulos\n' +
      ['0, 1, 2, 3', '4, 5, 6, 7', '8, 9, 10', '11, 12, 13, 14', '15, 16, 17, 18', '19, 20, 21, 22', '23, 24, 25',
       '26, 27, 28', '29, 30, 31', '32, 33, 34', '35, 36, 37', '38, 39, 40, 41', '42, 43, 44, 45', '46, 47, 48, 49',
       '50 - 53', '54 - 56', '57 - 60', '61 - 64', '65 - 67', '68 - 71', '72 - 75', '76 - 78', '79 - 81', '82 - 84',
       '85 - 88', '89 - 92', '93 - 95', '96 - 98', '99 - 101'].map((c, i) => `Volume ${i + 1} - ${c}`).join('\n');
    const a = lerListaVolumes(lista);
    checar('colar lista: os 29 volumes da sua lista', Object.keys(a.faixas).length === 29 && !a.ruins.length, a);
    checar('colar lista: vírgula vira faixa', JSON.stringify([a.faixas[1], a.faixas[14], a.faixas[15], a.faixas[29]]) === '[[0,3],[46,49],[50,53],[99,101]]', a.faixas);
    const b = lerListaVolumes('vol 1 -- 1 - 9\nVol. 2: 10-18\nVolume 3 = caps 19 a 27\nvol 5 -- 41\nv6 c042-c050.5\nlixo qualquer 3');
    checar('colar lista: formatos antigos', JSON.stringify(b.faixas) === '{"1":[1,9],"2":[10,18],"3":[19,27],"5":[41,41],"6":[42,50.5]}', b.faixas);
    checar('colar lista: linha não entendida aparece', b.ruins.length === 1 && b.ruins[0] === 'lixo qualquer 3', b.ruins);
  });

  await tentar('topo com a mesma largura', async () => {
    const medidas = {};
    for (const a of ['biblioteca', 'revisar', 'importar', 'config']) {
      aba = a; render(); await espera(150);
      const h = document.querySelector('header.topo').getBoundingClientRect();
      medidas[a] = [Math.round(h.width), Math.round($('atualizar').getBoundingClientRect().right)];
    }
    const ref = JSON.stringify(medidas.biblioteca);
    checar('topo com a mesma largura em todas as abas', Object.values(medidas).every(m => JSON.stringify(m) === ref), medidas);
    aba = 'biblioteca'; render(); await espera(100);
    const m = document.querySelector('body > main');
    checar('só o conteúdo rola (a janela não)', getComputedStyle(m).overflowY === 'auto' && getComputedStyle(document.body).overflow === 'hidden', getComputedStyle(m).overflowY);
  });

  await tentar('painel do título', async () => {
    aba = 'biblioteca'; render(); await espera(100);
    const card = [...document.querySelectorAll('#colecao [data-t]')].find(c => c.dataset.t.endsWith('|Alpha Saga'));
    card.click(); await espera(150);
    checar('clicar na capa abre o título', !$('lado').hidden && $('lado').querySelector('h2').textContent === 'Alpha Saga', $('lado').hidden);
    const anime = [...$('lado').querySelectorAll('.origens')].map(e => e.textContent).find(t => t.includes('📺')) || '';
    checar('anime: volume e onde continuar', anime.includes('cap. 7 (vol. 2)') && anime.includes('continuar no cap. 8'), anime);
    const delta = dados.titulos.find(t => t.titulo === 'Delta (Volume)');
    sel = delta.uid; render(); await espera(100);
    const anime2 = [...$('lado').querySelectorAll('.origens')].map(e => e.textContent).find(t => t.includes('📺')) || '';
    checar('anime: manhwa mostra a versão original', anime2.includes('versão manhwa (original)') && !anime2.includes('vol.'), anime2);
    sel = null; render();
  });

  await tentar('contador do Revisar', async () => {
    const c = $('cont-rev');
    const n = +(c.textContent || 0);
    checar('contador do Revisar aparece quando tem aviso', n > 0 && !c.hidden, [n, c.hidden]);
    c.hidden = true;
    checar('contador escondido some de verdade', getComputedStyle(c).display === 'none', getComputedStyle(c).display);
    render();
  });

  await tentar('lista do buscando', async () => {
    const [t1, t2, t3] = dados.titulos;
    t1.busca_info = 'buscando'; t2.busca_capas = 'na fila'; t3.busca = 'erro: o site caiu';
    render(); await espera(100);
    const txt = $('estado').textContent;
    checar('"N buscando…" conta só o que está buscando', /2\s*buscando/.test(txt) && txt.includes('1 com erro'), txt);
    checar('busca com erro não conta como buscando', !emBusca(t3) && emBusca(t1), [emBusca(t3), emBusca(t1)]);
    $('estado').querySelector('[data-abre-menu]').click(); await espera(100);
    const itens = $('lista-busca').querySelectorAll('[data-ir]');
    checar('clicar abre a lista do que está buscando', $('menu-busca').classList.contains('aberto') && itens.length === 3, itens.length);
    const lista = $('lista-busca').textContent;
    checar('lista separa agora, fila e erro', lista.includes('Buscando agora') && lista.includes('Na fila') && lista.includes('Deu erro'), lista);
    itens[0].click(); await espera(100);
    checar('clicar na lista abre o título', sel === t1.uid && !$('menu-busca').classList.contains('aberto'), sel);
    delete t1.busca_info; delete t2.busca_capas; delete t3.busca; sel = null; render();
  });

  await tentar('filtros', async () => {
    $('btn-filtros').click(); await espera(100);
    checar('botão Filtros abre', $('pop-filtros').classList.contains('aberto'), false);
    document.body.click(); await espera(50);
  });

  await tentar('aba Importar', async () => {
    checar('modo antigo: botão Atualizar aparece', !$('atualizar').hidden, $('atualizar').hidden);
    document.querySelector('#abas [data-aba="importar"]').click();
    for (let i = 0; i < 50 && !(imp.esperando && !imp.lendo); i++) await espera(100);
    const t = $('aba-importar').innerText;
    checar('aba Importar mostra o que está esperando nas origens', t.includes('Esperando nas origens') && t.includes('Alpha Saga') && t.includes('Beta Quest'), t.slice(0, 300));
    const caixa = document.querySelector('[data-imp-marcar$="Beta Quest"]');
    caixa.click(); await espera(50);
    checar('marcar uma série libera a prévia', !$('imp-previa').disabled && imp.marcados.size === 1, imp.marcados.size);
    caixa.click(); aba = 'biblioteca'; render();
  });

  await tentar('configurações', async () => {
    aba = 'config'; render(); await espera(100);
    const s = $('cfg-intervalo');
    checar('intervalo de busca: 7, 15, 30 dias ou nunca', s && [...s.options].map(o => o.value).join() === '7,15,30,0', s && s.innerHTML);
    const q = $('cfg-qualidade');
    checar('qualidade do JPEG nas configurações (padrão 85)', q && q.value === '85' && [...q.options].length === 5, q && q.value);
    checar('escolher o que a Biblioteca mostra', document.querySelectorAll('[data-cfg-modo]').length === 2, 0);
    aba = 'biblioteca'; render();
  });

  await enviar();
})();
