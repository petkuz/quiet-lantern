import fs from 'node:fs';
import path from 'node:path';
import {execFileSync} from 'node:child_process';
import {unlock} from '../docs/crypto.js';
import {encodeKeyOctal} from './key-encoding.mjs';
import {createHash} from 'node:crypto';
import {appendDachaHarbor,withoutLegacyIdleTimeout} from './relay-compat.mjs';
const dir=path.join(process.env.LOCALAPPDATA,'quiet-lantern');
const password=fs.readFileSync(path.join(dir,'page-password'),'utf8').trim();
const box=JSON.parse(fs.readFileSync('docs/payload.json','utf8'));
const profiles=await unlock(password,box);
const bases={};
for(const profile of ['city','dacha','home']) {
 bases[profile]=fs.readFileSync(path.join(dir,'private',profile+'-installer.sh'),'utf8');
 const expected=profile==='dacha'?appendDachaHarbor(bases.dacha):bases[profile];
 if(profiles[profile]!==expected || /@@[A-Z_]+@@/.test(profiles[profile])) throw Error('Payload mismatch');
}
const files=execFileSync('git',['ls-files','--cached','--others','--exclude-standard','-z'],{encoding:'utf8'}).split('\0').filter(f=>f&&fs.existsSync(f));
const keys=['city','dacha','home'].map(p=>fs.readFileSync(path.join(dir,'private',p+'.key')));
const baseline=path.join(dir,'private','compat-release4');
if(fs.existsSync(baseline)) {
 const hashes=JSON.parse(fs.readFileSync(path.join(baseline,'hashes.json'),'utf8'));
 const legacy=await unlock(password,JSON.parse(fs.readFileSync(path.join(baseline,'payload.json'),'utf8')));
 for(const p of ['city','dacha']) {
  if(bases[p]!==withoutLegacyIdleTimeout(legacy[p]) || bases[p]!==withoutLegacyIdleTimeout(fs.readFileSync(path.join(baseline,p+'-installer.sh'),'utf8')) || createHash('sha256').update(fs.readFileSync(path.join(dir,'private',p+'.key'))).digest('hex')!==hashes[p].keySHA256) throw Error('Father compatibility changed beyond idle-timeout removal');
 }
 console.log('Father keys unchanged; installer baseline differs only by the permitted idle-timeout removal.');
}
const secretStrings=[password,...keys.flatMap(key=>[key.toString('base64'),encodeKeyOctal(key)])];
const history=execFileSync('git',['log','--all','-p','--no-ext-diff'],{encoding:'utf8',maxBuffer:4*1024*1024});
for(const text of [...files.filter(f=>!f.endsWith('.png')).map(f=>fs.readFileSync(f,'utf8')),history]) {
 if(secretStrings.some(secret=>text.includes(secret)) || /BEGIN (OPENSSH|RSA|EC) PRIVATE KEY/.test(text)) throw Error('Private material detected; stop publication');
}
console.log('Payload matches private generated installers; no unresolved markers or plaintext credentials in tracked files/history.');
