'use strict';
// Background music: tracks live in assets/bgm/<name>.mp3 (prompts in docs/suno/BGM.md, songs in docs/suno/노래-*.md).
// Scenes pick a track from their background; quizzes switch to the exam theme;
// a script can override with "@bgm name" until the next background change.
const BGM=(()=>{
 const KEY='orpheia-bgm-v1';
 const SONGS=['song_ch01','song_ch02','song_ch03','song_ch04','song_ch05','song_ch06','song_ch07','song_ch08','song_ch09','song_ch10','song_ch11','song_ch12','song_ch13','song_ch14','song_ch15','song_ch16','song_ch17','song_ch18','song_ch19','song_ch20','song_ch21','song_ch22','song_ch23','song_ep'];
 const ERA=['bgm_era_ancient','bgm_era_goryeo','bgm_era_joseon','bgm_era_joseon_late','bgm_era_modern','bgm_era_colonial','bgm_era_contemporary'];
 const TRACKS=[...ERA,'bgm_tension','bgm_muk','song_end_hero','song_end_muk','bgm_title','bgm_daily','bgm_night_shift','bgm_outing','bgm_orpheia','bgm_exam','bgm_result','bgm_challenge','bgm_comedy','bgm_romance','bgm_tragic','bgm_yunseul','bgm_ending','bgm_sayeon','bgm_jealous','song_end_orpheia','song_end_fail',...SONGS,'bgm_horror','bgm_exorcist','bgm_babies','bgm_family','bgm_noble','bgm_clinic'];
 // 새 곡 파일이 아직 없으면 대신 틀 곡
 const FB={bgm_tension:'bgm_challenge',bgm_muk:'bgm_challenge',song_end_hero:'bgm_romance',song_end_muk:'bgm_orpheia',...Object.fromEntries(ERA.map(e=>[e,'bgm_outing'])),bgm_horror:'bgm_tragic',bgm_exorcist:'bgm_challenge',bgm_babies:'bgm_comedy',bgm_family:'bgm_daily',bgm_noble:'bgm_romance',bgm_clinic:'bgm_outing',bgm_sayeon:'bgm_challenge',bgm_jealous:'bgm_comedy',song_end_orpheia:'bgm_orpheia',song_end_fail:'bgm_ending'};
 // 배경 이름 규칙: 표에 없으면 접두어로 고른다(새 장을 써도 BGM 표를 고칠 필요가 없게).
 const TRAGIC=/ugeumchi|jeju_43|gwangju_1980|heungnam|samjeondo|gyeongbokgung_ruin|okhoru|jungmyeongjeon|harbin|lushun_prison|jongno_police|kokumin_school|bupyeong|tomak|namhansanseong|jinju_1862|pyeongyang_fall|hwangsan|myeonghakso|cg_ch02_dallae_siege|cg_ch03_(gungnae_messenger|hanseong_refugees)|cg_ch06_poseokjeong|cg_ch07_dongbuk|cg_ch11_ruin|cg_ch12_choa_jeongju|cg_ch14_imo|cg_ch16_hanbyeol_censor|cg_ch17_survey|cg_ch20_school|cg_ch21_(jeju|tentschool)|cg_ch22_bomnae_sitin/;
 const ROMANCE=/cg_yeoul_kiln|drying|cinema(?!_spill)|farewell|yakgwa|dano_wink|cg_ch12_(seola_dance|seola_secret)|cg_ch13_bada_abalone|cg_ch15_ellie_organ|cg_ch19_date|cg_ch20_saebyeok_(hood_off|dawn)|cg_ch21_saebyeok_organ|cg_ch22_bomnae_measure/;
 const COMEDY=/^cg_yeoul_(fall|father|market)$|^cg_ch01_(firespirit|noeul_pounce)$|^cg_ch02_(noeul_tackle|dallae_fall)$|^cg_ch03_(capsize|eunsil|campfire)$|^cg_ch04_(gaon|ara)$|^cg_ch05_haerang_(carry|wet)$|^cg_ch06_(seasick|sara_mask|sara)$|^cg_ch07_(maru|gwageo_caught)$|^cg_ch08_(soebyeol|fashion|fashion_fall)$|^cg_ch09_yeoul_duel$|^cg_ch10_(crossdress|hide_hug|sodam_books)$|^cg_ch11_(recoil|tsubaki)$|^cg_ch12_(hwaseon_fall|choryeon_string|seola_screen|sisters|choa)$|^cg_ch13_(catch|bada)$|^cg_ch14_garam$|^cg_ch15_ellie$|^cg_ch16_rivals_fall$|^cg_ch17_(bori_spill|chunmei)$|^cg_ch18_measure$|^cg_ch19_cinema_spill$|^cg_ch20_tangle$|^cg_ch22_bomnae$|^cg_ch23_moa$/;
 // 시대 장면(bg_era_*)은 장마다 그 시대 탐방곡을 튼다(2026.11.23). 파일이 없으면 FB로 bgm_outing.
 const eraOf=ch=>{const n=+String(ch||'').replace(/\D/g,'');if(!n||n>23)return '';return n<=6?'bgm_era_ancient':n<=9?'bgm_era_goryeo':n<=11?'bgm_era_joseon':n<=13?'bgm_era_joseon_late':n<=16?'bgm_era_modern':n<=20?'bgm_era_colonial':'bgm_era_contemporary';};
 const byRule=n=>{
  if(/^cg_mv_(ch\d\d)/.test(n))return 'song_'+n.match(/^cg_mv_(ch\d\d)/)[1];
  if(n==='cg_yunseul_recording')return 'song_ch09';
  if(n==='cg_ep_release'||n==='cg_ep_all'||/^cg_end_harem/.test(n))return 'bgm_ending';
  if(n==='cg_ep_jealous')return 'bgm_jealous';
  if(n==='cg_end_orpheia')return 'song_end_orpheia';
  if(n==='cg_end_fail')return 'song_end_fail';
  if(n==='cg_end_muk')return 'song_end_muk';
  if(/^cg_end_/.test(n)&&!/_h\d+$/.test(n))return 'song_end_hero';
  // 2026.11 새 장면 곡
  if(/^cg_sp_aunt/.test(n))return 'bgm_babies';
  if(/^cg_sp_el_(catfight|table_slam)/.test(n))return 'bgm_jealous';
  if(n==='cg_sp_el_ambush')return 'bgm_tension';
  if(/^cg_sp_el_(door|confess)/.test(n))return 'bgm_romance';   // 엘리 외전: 밤 복도·방문 앞은 설렘, 나머지는 집 곡
  if(/^cg_sp_el_/.test(n))return 'bgm_family';
  if(n==='cg_sp_ym_tteok')return 'bgm_yunseul';
  if(/^cg_sp_ym_(karaoke|bed)$/.test(n))return 'bgm_romance';
  if(n==='cg_sp_ym_diary')return 'bgm_orpheia';
  if(n==='cg_sp_ym_meltdown')return 'bgm_comedy';
  if(/^cg_sp_ex_(battle|hit\d)/.test(n))return 'bgm_exorcist';
  if(/^cg_sp_ex_(ghost|dawn)|^cg_after_husband|^cg_ch23_(saebyeok_(despair|kneel|rain_door|h\d)|sangcheol_tears)|^cg_sp0[356]_saebyeok_h|^cg_(ch10|ch14|ch15|sp05|sp06|end)_goyo_(haunt|float|h\d)|^cg_ch14_celeste_meet$/.test(n))return 'bgm_horror';
  if(/^cg_ep_sayeon_|^cg_ch06_sayeon_archive/.test(n))return 'bgm_sayeon';
  if(/^cg_ep_muk_|^cg_end_muk_h|^cg_muk_|ink_spread/.test(n))return 'bgm_muk';
  if(/^cg_ch12_choa_h|^cg_sp0[56]_choa_h|^cg_ch0[478]_(hideout|seori|danbi)$|^cg_ch12_(byeokseo|choa_meet)$|^cg_ch22_suspect$/.test(n))return 'bgm_tension';
  if(/_h\d+$|^cg_sp_nt2?_/.test(n))return 'bgm_romance';   // 본편·외전·엔딩 정사(H) 및 밤 장면
  if(/orpheia|dive_hand|timeline_dive/.test(n))return 'bgm_orpheia';
  if(/haneui/.test(n)&&!/harem/.test(n))return 'bgm_noble';
  if(/dodam|after_clinic/.test(n)&&!/harem/.test(n))return 'bgm_clinic';
  if(/^cg_kk_/.test(n))return 'bgm_romance';   // 꽁냥 장면 CG(2026.11.23)
  if(/^cg_after_/.test(n))return 'bgm_family';
  if(/comment_flame/.test(n))return 'bgm_challenge';
  if(/studio/.test(n))return 'bgm_night_shift';
  if(/yunseul/.test(n))return 'bgm_yunseul';
  if(/ullim/.test(n))return 'bgm_orpheia';
  if(TRAGIC.test(n))return 'bgm_tragic';
  if(ROMANCE.test(n))return 'bgm_romance';
  if(COMEDY.test(n))return 'bgm_comedy';
  if(/^(bg_era_|cg_ch\d\d_)/.test(n))return eraOf(api.chapter)||'bgm_outing';
  return '';
 };
 const SCENE={
  bg_study_room:'bgm_night_shift',bg_training_room:'bgm_daily',bg_training_room_night:'bgm_night_shift',bg_center_lobby:'bgm_daily',bg_cafeteria:'bgm_daily',bg_break_room:'bgm_night_shift',
  bg_home_living:'bgm_family',bg_home_kitchen:'bgm_family',bg_sp_alley_night:'bgm_night_shift',
  bg_cherry_street:'bgm_outing',bg_riverside_day:'bgm_outing',bg_snow_street:'bgm_outing',bg_spring_cherry:'bgm_orpheia',
  bg_exam_hall:'bgm_exam',bg_exam_room:'bgm_exam',bg_my_room_night:'bgm_night_shift',bg_lecture_room:'bgm_daily',bg_study_cafe:'bgm_night_shift',bg_street_evening:'bgm_outing',bg_museum_hall:'bgm_orpheia',
  cg_ch01_dolmen:'bgm_orpheia',cg_ch02_baekje:'bgm_orpheia',cg_ch03_palace_night:'bgm_orpheia',cg_ch04_goryeo_port:'bgm_orpheia',
  cg_ep_exam_eve:'bgm_night_shift',cg_ep_result:'bgm_result',cg_ep_night:'bgm_orpheia',
  // 2026.11.24 주인님 지정: 장면 분위기에 맞춘 곡(이름 규칙보다 먼저)
  cg_ch03_irang:'bgm_romance',cg_ch04_campfire:'bgm_era_ancient',cg_ch06_sayeon_night:'bgm_era_ancient',
  cg_ch08_soebyeol_news:'bgm_era_goryeo',cg_ch08_ullim_hum:'bgm_orpheia',cg_ch12_maehyang_dawn:'bgm_romance',
  cg_ch14_goyo:'bgm_romance',cg_ch14_garam_grief:'bgm_tragic',cg_ch14_bori_song:'bgm_era_modern',cg_ch15_goyo_farewell:'bgm_tragic',cg_ch20_chunmei:'bgm_era_colonial',
  cg_ch21_saebyeok_hug:'bgm_romance',cg_ch23_mother:'bgm_tragic',cg_ch23_saebyeok_confess:'bgm_tragic',
  cg_end_harem_saebyeok:'bgm_tragic',cg_end_saebyeok_kiss:'bgm_romance',cg_sp_aunt_lullaby:'bgm_family',
  cg_sp_ex_house:'bgm_family',cg_sp_ex_lineage:'bgm_orpheia',cg_sp_ex_arcade:'bgm_comedy',
  cg_sp_sb_wake:'bgm_tragic',cg_sp_sb_kitchen:'bgm_family',cg_sp_sb_night:'bgm_horror',
 };
 let set={volume:.5,muted:false};
 try{Object.assign(set,JSON.parse(localStorage.getItem(KEY)||'{}'));}catch{}
 const persist=()=>{try{localStorage.setItem(KEY,JSON.stringify(set));}catch{}};
 const ready=new Set(),src=n=>asset(`bgm/${n}.mp3`);
 // 파일 확인: HEAD가 404면 없음. HEAD를 막는 서버(405·403 등)나 네트워크 오류면 Range GET으로 한 번 더 보고, 그래도 판단이 안 되면 있다고 보고 재생을 시도한다(실패하면 그때 제외).
 const exists=async n=>{
  if(location.protocol==='file:')return true;
  try{const h=await fetch(src(n),{method:'HEAD'});if(h.ok)return true;if(h.status===404)return false;}catch{}
  try{const c=new AbortController(),g=await fetch(src(n),{headers:{Range:'bytes=0-0'},signal:c.signal});c.abort();return g.ok||g.status===206;}catch{return true;}
 };
 const probed=Promise.all(TRACKS.map(n=>exists(n).then(ok=>{if(ok)ready.add(n);})));
 const decks=[new Audio(),new Audio()];decks.forEach(a=>{a.loop=true;a.preload='none';a.volume=0;});
 let front=0,cur='',wanted='',unlocked=false,queued=false;
 // 앞 곡의 play()가 늦게 끝나도(네트워크 지연) 그 사이 다른 곡으로 바뀌었으면 그 덱은 멈춘다. 예전엔 늦게 끝난 play가 볼륨을 다시 올려 두 곡이 겹쳤다.
 // 덱마다 페이드는 하나만 돈다: 새 페이드가 시작되면 그 덱의 이전 페이드(와 끝난 뒤의 pause)는 취소된다.
 // (곡이 0.7초 안에 연달아 바뀔 때, 앞 곡 페이드아웃의 pause가 방금 시작한 새 곡을 멈추던 문제를 막는다.)
 function fade(a,to,ms,done){const id=a._f=(a._f||0)+1,from=a.volume,t0=performance.now();const step=t=>{if(a._f!==id)return;const k=Math.min(1,(t-t0)/ms);a.volume=Math.max(0,Math.min(1,from+(to-from)*k));if(k<1)requestAnimationFrame(step);else done?.();};requestAnimationFrame(step);}
 const level=()=>set.muted?0:set.volume;
 function apply(){
  queued=false;
  if(!unlocked)return;
  let name=wanted;
  if(name&&!ready.has(name)&&FB[name])name=FB[name];
  if((name||'')===cur)return;
  const old=decks[front];cur=name||'';
  fade(old,0,700,()=>{if(old!==decks[front])old.pause();});
  if(!cur||!ready.has(cur))return;
  try{api.onplay&&api.onplay(cur);}catch{}
  front^=1;const a=decks[front];a._f=(a._f||0)+1;a.src=src(cur);a.currentTime=0;a.volume=0;   // a._f 증가: 이 덱에서 돌던 이전 페이드를 끊는다
  a.play().then(()=>{if(a!==decks[front]||cur!==name){a.pause();return;}fade(a,level(),900);decks.forEach(d=>{if(d!==a&&!d.paused&&d.volume===0)d.pause();});}).catch(e=>{console.warn('bgm',name,e.name);if(e.name==='NotSupportedError')ready.delete(name);if(e.name==='NotAllowedError'){unlocked=false;arm();}if(cur===name)cur='';});
 }
 function play(name){
  wanted=name||'';
  if(!unlocked||queued)return;
  queued=true;
  queueMicrotask(apply);
 }
 const scene=bg=>{const n=String(bg||'').replace(/\.(png|webp)$/,'');if(/^cg_ev_/.test(n)||n==='bg_black')return;   // 역사 장면 CG·암전 배경은 지금 흐르는 곡을 그대로 둔다
 let t=SCENE[n]||byRule(n)||'bgm_daily';if(t.startsWith('song_')&&!ready.has(t))t='bgm_result';play(t);};
 // Browsers only allow audio after a user gesture.
 const unlock=()=>{if(unlocked)return;unlocked=true;probed.then(()=>{cur='';apply();});};
 // Shift·Ctrl 같은 키나 Esc는 브라우저가 「사용자 조작」으로 안 쳐 줘서 재생이 거부될 수 있다(NotAllowedError). 그러면 다시 잠그고 다음 클릭·키 입력 때 재시도한다.
 const arm=()=>{for(const ev of ['pointerdown','keydown'])document.addEventListener(ev,unlock,{once:true,capture:true});};
 arm();
 probed.then(()=>{if(unlocked){cur='';apply();}});
 function setVolume(v){set.volume=v;persist();decks[front].volume=level();}
 function setMuted(m){set.muted=m;persist();decks[front].volume=level();}
 const status=()=>({found:ready.size,total:TRACKS.length,current:cur,unlocked});
 const api={current:()=>cur,play,scene,setVolume,setMuted,settings:()=>({...set}),tracks:TRACKS,songs:SONGS,ready,status,whenReady:()=>probed,onplay:null,chapter:''};
 return api;
})();
