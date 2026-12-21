// Build synthetic UI fixtures in a NEW empty output directory; no remote requests.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
import { newDesign, newMessage } from '../scripts/model.mjs';
const skill = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const out = process.argv[2];
if (!out || !path.isAbsolute(out)) throw Error('Pass an absolute, new/empty output directory');
fs.mkdirSync(out,{recursive:true});
if (fs.readdirSync(out).length) throw Error('Output directory must be empty');
function run(...args) { const r=spawnSync(process.execPath,[path.join(skill,'scripts/lw.mjs'),...args],{encoding:'utf8'}); if(r.status!==0) throw Error(r.stderr || r.stdout); return JSON.parse(r.stdout); }
const reports=[];
for(const [kind,name] of [['message','新商品のご案内'],['richmenu','2タブのサービスメニュー']]) {
  const base=path.join(out,kind);fs.mkdirSync(base);
  const r=run('new','--base',base,'--name',name,'--kind',kind);
  const d=newDesign(kind,name);
  if(kind==='message') {
    d.altText='暮らしを彩る、新しいコレクションのご案内です';
    d.creativeId='demo_collection';
    d.variables=['first_name'];
    d.messages=[newMessage('text'),newMessage('flex_product_carousel'),newMessage('buttons')];
    Object.assign(d.messages[0].cards[0],{body:'{{ profile.first_name | default: "お客様" }}さん、新しい季節のコレクションをご紹介します。\nあなたらしいアイテムを見つけてください。'});
    d.messages[1].cards=Array.from({length:3},(_,i)=>({...newMessage('flex_product_carousel').cards[0],title:['Natural Collection','Everyday Essentials','Weekend Favorites'][i],brand:'SAMPLE STORE',body:'ここは合成データのデモです。実際の商品・オファーではありません。',buttonLabel:'コレクションを見る',imageUrl:'',linkUrl:''}));
  } else {
    d.creativeId='demo_menu';
    const rm=d.richMenu;rm.layout='grid-tabs';rm.chatBarText='サービスメニュー';
    rm.tabs=[{...rm.tabs[0],name:'お買いもの',alias:'shopping',imageUrl:''},{...structuredClone(rm.tabs[0]),name:'マイページ',alias:'mypage',imageUrl:''}];
    rm.tabs.forEach(t=>t.actions=Array.from({length:6},(_,i)=>({type:'uri',label:['新着商品','カテゴリ','お気に入り','クーポン','ご利用ガイド','お問い合わせ'][i],uri:''})));
  }
  fs.writeFileSync(r.design,JSON.stringify(d,null,2)+'\n');
  const built=run('editor','--base',base,'--draft',r.slug);
  fs.copyFileSync(built.editor,path.join(out,kind+'.html'));
  reports.push({kind,editorId:built.editorId,case:base,slug:r.slug,editor:path.join(out,kind+'.html')});
}
fs.writeFileSync(path.join(out,'index.html'),'<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="icon" href="data:,"><title>LINE editor sandbox test</title><body style="margin:0"><iframe title="LINE Editor sandbox" sandbox="allow-scripts" src="message.html" style="border:0;width:100vw;height:100vh"></iframe></body></html>');
fs.writeFileSync(path.join(out,'richmenu-sandbox.html'),'<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="icon" href="data:,"><title>Rich menu sandbox test</title><body style="margin:0"><iframe title="Rich menu sandbox" sandbox="allow-scripts" src="richmenu.html" style="border:0;width:100vw;height:100vh"></iframe></body></html>');
console.log(JSON.stringify({out,reports,synthetic:true,remoteRegistration:false},null,2));
