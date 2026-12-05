/* Five bounded observers in one Frida script and one selected R1 constructor. */
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const request = await new Promise(resolve => {
  let raw = '';
  process.stdin.setEncoding('utf8');
  process.stdin.on('data', chunk => raw += chunk);
  process.stdin.on('end', () => resolve(JSON.parse(raw)));
});
const frida = await import(pathToFileURL(request.frida).href);
const streams = ['thermal', 'terrain', 'late', 'force', 'motion'];
const state = Object.fromEntries(streams.map(name => [name, {armed: false, complete: false, packets: 0}]));
const terrainPhases = ['entry', 'collision', 'terrain_input', 'terrain_materials',
  'terrain_output', 'terrain_grid_output', 'terrain_height_inputs',
  'terrain_grid_corrected', 'segment_bvh',
  ...Array.from({length: 6}, (_, i) => [`broadphase_query_${i}`, `broadphase_buckets_${i}`]).flat()];
let session, script, timer, resolveDone, rejectDone, ended = false;
const done = new Promise((resolve, reject) => {resolveDone = resolve; rejectDone = reject;});
function save(name, file, data) {
  const target = path.join(request.out, name, file);
  fs.writeFileSync(target + '.tmp', data, {flag: 'wx'});
  fs.renameSync(target + '.tmp', target);
}
function fail(error) {if (!ended) {ended = true; rejectDone(error);}}
try {
  for (const name of streams) fs.mkdirSync(path.join(request.out, name));
  session = await frida.attach(request.pid);
  script = await session.createScript(request.script);
  script.message.connect((message, data) => {
    try {
      if (message.type === 'error') throw Error(JSON.stringify(message));
      const p = message.payload, name = p.stream, s = state[name];
      if (!s || ended || (p.runtime !== undefined && p.runtime !== request.runtime))
        throw Error('Stream/runtime identity');
      if (p.kind === 'armed') {
        if (s.armed) throw Error('Repeated arm');
        s.armed = true;
        if (streams.every(k => state[k].armed)) console.log('ARMED linked R1 thermal + terrain + admission + force + motion/wear recorder');
      } else if (p.kind === 'start' && name === 'thermal') {
        save(name, 'start.json', JSON.stringify(p, null, 2));
      } else if (p.kind === 'packet' && name === 'thermal') {
        if (p.sequence !== s.packets || s.packets >= 512 || !data ||
            data.byteLength !== p.total_bytes || p.total_bytes > 250000) throw Error('Thermal packet budget');
        const raw = Buffer.from(data), stem = String(s.packets++).padStart(3, '0');
        p.sha256 = createHash('sha256').update(raw).digest('hex');
        save(name, stem + '.bin', raw);
        save(name, stem + '.json', JSON.stringify(p, null, 2));
      } else if (p.kind === 'snapshot' && name !== 'thermal') {
        if (!data || data.byteLength !== p.total_bytes ||
            p.total_bytes > (name === 'force' ? 1000000 : name === 'motion' ? 250000 : 430000)) throw Error('Snapshot budget');
        if (name === 'terrain' && p.phase !== terrainPhases[s.packets]) throw Error('Terrain phase order');
        if (name === 'force' && p.phase !== ['989870_enter', '989870_leave'][s.packets]) throw Error('Force phase order');
        if (name === 'late' && !['triangle_input', 'triangle_output', 'admission_pre', 'admission_post', 'empty_list'].includes(p.phase))
          throw Error('Late phase');
        if (name === 'motion' && (!Number.isInteger(p.step) || p.step < 1 || p.step > 16 ||
            !['runtime_enter','runtime_leave','collision_enter','collision_leave','force_enter','force_leave','gas_enter','gas_leave','coupling_enter','coupling_leave','frame_enter','frame_leave'].includes(p.phase) ||
            p.sequence !== s.packets || s.packets >= 192)) throw Error('Motion phase/step/sequence');
        const raw = Buffer.from(data);
        p.sha256 = createHash('sha256').update(raw).digest('hex');
        let prefix = '';
        if (name === 'late' && p.phase !== 'empty_list') {
          if (!Number.isInteger(p.ordinal) || p.ordinal < 0 || p.ordinal >= 512)
            throw Error('Late ordinal bound');
          prefix = String(p.ordinal).padStart(3, '0') + '/';
          fs.mkdirSync(path.join(request.out, name, prefix), {recursive: true});
        }
        if (name === 'motion') {
          prefix = String(p.step).padStart(2, '0') + '/';
          fs.mkdirSync(path.join(request.out, name, prefix), {recursive: true});
        }
        save(name, prefix + p.phase + '.bin', raw);
        save(name, prefix + p.phase + '-ranges.json', JSON.stringify(p, null, 2));
        s.packets++;
      } else if (p.kind === 'complete') {
        if (s.complete) throw Error('Repeated complete');
        if (name === 'terrain' && s.packets !== terrainPhases.length) throw Error('Terrain incomplete');
        if (name === 'force' && s.packets !== 2) throw Error('Force incomplete');
        if (name === 'thermal' && p.packets !== s.packets) throw Error('Thermal incomplete');
        if (name === 'late' && (p.result !== 'all_triangle_calls' ||
            s.packets !== (p.triangle_count ? p.triangle_count * 4 : 1)))
          throw Error('Late producer/admission incomplete');
        if (name === 'motion' && (s.packets !== p.packets ||
            !['no_positive_wear_bound','positive_wear_followed_by_force',
              'positive_wear_no_followup_bound'].includes(p.result)))
          throw Error('Motion/wear incomplete');
        s.complete = true;
        save(name, 'completion.json', JSON.stringify(p, null, 2));
        if (streams.every(k => state[k].complete)) {ended = true; resolveDone();}
      } else if (p.kind === 'failure') throw Error(name + ': ' + p.error);
      else throw Error('Unexpected stream event');
    } catch (error) {fail(error);}
  });
  timer = setTimeout(() => fail(Error('Linked R1 capture timeout')), request.timeout * 1000);
  await script.load();
  await done;
} catch (error) {
  console.error(String(error));
  process.exitCode = 1;
  try {fs.writeFileSync(path.join(request.out, 'failure.json'), JSON.stringify({error: String(error), state}, null, 2));} catch {}
} finally {
  clearTimeout(timer);
  try {if (script) await script.unload();} finally {if (session) await session.detach();}
}
