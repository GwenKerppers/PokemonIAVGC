#!/usr/bin/env node
/*
 * Exporta o catálogo de um mod do Pokémon Showdown (ex.: `champions`) para JSON, já com as
 * heranças do mod aplicadas, no mesmo formato por id do catálogo do jogo base (`data/catalog/`).
 *
 * Uso (o Showdown precisa estar compilado: `npm install && node build`):
 *   node scripts/export_showdown_catalog.js <pasta-do-showdown> <pasta-de-saída> [--commit HASH] [--date AAAA-MM-DD] [--frozen ARQUIVO.json]
 *
 * `--frozen`: listas de Pokémon legais de regulações que o Showdown já não modela (ver scripts/champions_frozen_pools.json);
 * essas regulações usam a lista congelada em vez do validador.
 * Regulações exportadas (mod -> formato do Showdown): ver REGULATIONS abaixo. A legalidade de cada
 * espécie vem do próprio validador do Showdown (`TeamValidator.validateSet`), não de listas à mão.
 * Quem chama (scripts/build_champions_catalog.py) é quem baixa e compila o Showdown.
 */
const fs = require('fs');
const path = require('path');

const args = process.argv.slice(2);
if (args.length < 2) {
  console.error('uso: node export_showdown_catalog.js <pasta-do-showdown> <pasta-de-saída> [--commit HASH] [--date AAAA-MM-DD]');
  process.exit(2);
}
const [showdownDir, outDir] = args;
const opt = (name) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : null; };
const frozenFile = opt('--frozen');
const FROZEN = frozenFile ? JSON.parse(fs.readFileSync(frozenFile, 'utf8')) : {};

// Ordem: a última é a regulação padrão do catálogo (a mais recente). Desde 2026-12-02 o mod `champions` é o da
// M-D e a M-C é o mesmo mod com uma lista de banimentos no formato; a M-B ainda tem o mod próprio `championsregmb`.
const REGULATIONS = [
  {id: 'M-B', mod: 'championsregmb', format: '[Gen 9 Champions] VGC 2026 Reg M-B'},
  {id: 'M-C', mod: 'champions', format: '[Gen 9 Champions] VGC 2026 Reg M-C'},
  {id: 'M-D', mod: 'champions', format: '[Gen 9 Champions] VGC 2026 Reg M-D'},
];
const MAIN_MOD = 'champions';

const sim = require(path.join(path.resolve(showdownDir), 'dist', 'sim'));
const {TeamValidator} = require(path.join(path.resolve(showdownDir), 'dist', 'sim', 'team-validator'));
const {Dex} = sim;

// Campos que só repetem texto ou estado interno do Showdown e não são usados pelo motor.
const DROP = new Set(['desc', 'shortDesc', 'fullname', 'effectType', 'exists', 'noCopy', 'affectsFainted', 'sourceEffect',
  'gen', 'isNonstandard_', 'cosmeticFormes_']);

// Padrões da classe `Move` do Showdown (valem `false`/o tipo do golpe): só ocupam espaço e o catálogo do
// jogo base não os traz. Entram no JSON apenas quando o golpe os liga de verdade (`true`).
const MOVE_FLAGS_DEFAULT_FALSE = ['hasSheerForceBoost', 'ignoreNegativeOffensive', 'ignorePositiveDefensive',
  'ignoreOffensive', 'spreadHit', 'forceSTAB'];

function plain(obj) {
  const out = {};
  for (const [key, value] of Object.entries(obj)) {
    if (typeof value === 'function' || DROP.has(key) || value === undefined) continue;
    out[key] = value;
  }
  return out;
}

function byId(list) {
  const out = {};
  for (const item of list) out[item.id] = plain(item);
  return out;
}

/** PP máximo do Champions: (PP/5 + 1) * 4, a menos que o golpe não aceite PP Up (mesma conta do mod). */
function maxPP(move) {
  return move.noPPBoosts ? move.pp : Math.floor(move.pp / 5 + 1) * 4;
}

function exportMainData(dex) {
  const species = byId(dex.species.all());
  const moves = {};
  for (const move of dex.moves.all()) {
    const entry = {...plain(move), maxpp: maxPP(move)};
    delete entry.baseMoveType;
    for (const flag of MOVE_FLAGS_DEFAULT_FALSE) if (entry[flag] === false) delete entry[flag];
    moves[move.id] = entry;
  }
  const abilities = byId(dex.abilities.all());
  const items = byId(dex.items.all());
  return {species, moves, abilities, items};
}

function exportLearnsets(dex, speciesIds) {
  const out = {};
  const wanted = new Set();
  for (const id of speciesIds) {
    const s = dex.species.get(id);
    wanted.add(s.id);
    wanted.add(dex.toID(s.baseSpecies));          // formas sem learnset próprio usam o da espécie base
  }
  for (const id of wanted) {
    const data = dex.species.getLearnsetData(id);
    if (data && data.learnset) out[id] = {learnset: data.learnset};
  }
  return out;
}

/** Espécies que o validador do Showdown aceita na regulação (recusas só por golpe não contam). */
function legalSpecies(reg) {
  const dex = Dex.mod(reg.mod);
  const validator = TeamValidator.get(reg.format);
  const legal = [];
  for (const s of dex.species.all()) {
    if (s.isNonstandard) continue;                 // o mod marca como inexistente neste jogo
    if (s.battleOnly && !s.isMega) continue;       // formas só de batalha entram pela forma base
    const own = dex.species.getLearnsetData(s.id);
    const learn = own && own.learnset ? own : dex.species.getLearnsetData(dex.toID(s.baseSpecies));
    const moves = learn && learn.learnset ? Object.keys(learn.learnset) : [];
    const item = s.isMega ? (s.requiredItem || (s.requiredItems && s.requiredItems[0]) || '') : '';
    const set = {
      species: s.name, ability: Object.values(s.abilities)[0], moves: moves.slice(0, 1), level: 50, item,
      evs: {hp: 32, atk: 32, def: 2, spa: 0, spd: 0, spe: 0},         // 66 Stat Points, o total exigido
      ivs: {hp: 31, atk: 31, def: 31, spa: 31, spd: 31, spe: 31}, nature: 'Serious', gender: '',
    };
    const problems = validator.validateSet(set, {});
    if (!problems || problems.every((p) => /can't learn/.test(p))) legal.push(s);
  }
  return legal;
}

/** Itens que o validador do Showdown aceita na regulação num Pokémon qualquer (as pedras e os itens presos a uma espécie
 *  ficam de fora: eles entram pela espécie). */
function legalItems(reg) {
  const dex = Dex.mod(reg.mod);
  const validator = TeamValidator.get(reg.format);
  const out = [];
  for (const item of dex.items.all()) {
    if (item.isNonstandard) continue;
    const set = {
      species: 'Garchomp', ability: 'Rough Skin', moves: ['earthquake'], level: 50, item: item.name,
      evs: {hp: 32, atk: 32, def: 2, spa: 0, spd: 0, spe: 0}, ivs: {hp: 31, atk: 31, def: 31, spa: 31, spd: 31, spe: 31},
      nature: 'Serious', gender: '',
    };
    if (!validator.validateSet(set, {})) out.push(item.id);
  }
  return out;
}

function ruleSummary(reg) {
  const dex = Dex.mod(reg.mod);
  const format = Dex.formats.get(reg.format);
  const actions = (dex.data.Scripts && dex.data.Scripts.actions) || {};
  const table = Dex.formats.getRuleTable(format);
  return {
    format: format.name,
    game_type: format.gameType,
    level: table.adjustLevel || table.maxLevel || 50,
    team_size: table.maxTeamSize,
    picked_team_size: table.pickedTeamSize,
    banned_items: (format.banlist || []).map((name) => Dex.toID(name)),     // itens banidos pelo formato (a M-C bane os que entraram na M-D)
    species_clause: table.has('speciesclause'),
    item_clause: table.has('itemclause'),
    // As mecânicas abaixo vêm do código do mod, não de suposição.
    terastallization: typeof actions.canTerastallize === 'function' ? actions.canTerastallize({}) !== null : true,
    mega_evolution: true,
  };
}

fs.mkdirSync(outDir, {recursive: true});
const write = (name, data) => {
  fs.writeFileSync(path.join(outDir, name), JSON.stringify(data));
  console.log(`  ${name}: ${(fs.statSync(path.join(outDir, name)).size / 1024).toFixed(0)} KB`);
};

const mainDex = Dex.mod(MAIN_MOD);
const main = exportMainData(mainDex);

const regulations = {};
const everyLegal = new Set();
for (const reg of REGULATIONS) {
  let species, megas, source;
  if (FROZEN[reg.id]) {
    const frozen = FROZEN[reg.id];
    const unknown = [...frozen.species, ...frozen.megas].filter((id) => !mainDex.species.get(id).exists);
    if (unknown.length) throw new Error(`${reg.id} congelada tem espécies que o mod não conhece: ${unknown.join(', ')}`);
    species = frozen.species;
    megas = frozen.megas;
    source = {pool_source: 'frozen', frozen_from_commit: frozen.source_commit, frozen_from_date: frozen.source_date};
  } else {
    const legal = legalSpecies(reg);
    species = legal.filter((s) => !s.isMega).map((s) => s.id);
    megas = legal.filter((s) => s.isMega).map((s) => s.id);
    source = {pool_source: 'showdown-validator'};
  }
  [...species, ...megas].forEach((id) => everyLegal.add(id));
  const items = legalItems(reg);
  regulations[reg.id] = {mod: reg.mod, ...ruleSummary(reg), ...source, species, megas, items};
  console.log(`  ${reg.id}: ${species.length} espécies, ${megas.length} Megas e ${items.length} itens legais (${source.pool_source})`);
}

// Todas as formas ligadas às legais (battle-only, regionais, cosméticas) precisam existir no pokedex.
const wanted = new Set();
for (const id of everyLegal) {
  const s = mainDex.species.get(id);
  wanted.add(s.id);
  const base = mainDex.species.get(s.baseSpecies);
  wanted.add(base.id);
  (base.otherFormes || []).forEach((n) => wanted.add(mainDex.species.get(n).id));
  (base.formeOrder || []).forEach((n) => wanted.add(mainDex.species.get(n).id));
}
const speciesOut = {};
for (const id of wanted) if (main.species[id]) speciesOut[id] = main.species[id];

write('pokedex.json', speciesOut);
write('moves.json', main.moves);
write('abilities.json', main.abilities);
write('items.json', main.items);
write('learnsets.json', exportLearnsets(mainDex, wanted));
write('legal.json', {default: REGULATIONS[REGULATIONS.length - 1].id, regulations});
write('meta.json', {
  source: 'smogon/pokemon-showdown',
  showdown_commit: opt('--commit'),
  showdown_commit_date: opt('--date'),
  main_mod: MAIN_MOD,
  regulations: REGULATIONS.map((r) => ({id: r.id, mod: r.mod, format: r.format})),
  counts: {species: Object.keys(speciesOut).length, moves: Object.keys(main.moves).length,
    abilities: Object.keys(main.abilities).length, items: Object.keys(main.items).length},
  mechanics: {
    stat_points_total: 66, stat_points_per_stat: 32,
    hp_formula: 'base + stat_points + 75 (nível 50)', other_stat_formula: 'base + stat_points + 20 (nível 50), depois a natureza',
    pp_formula: '(pp/5 + 1) * 4, com pp base limitado a 20, salvo golpes sem PP Up',
    terastallization: ruleSummary(REGULATIONS[REGULATIONS.length - 1]).terastallization,
  },
});
